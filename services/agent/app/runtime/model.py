"""模型访问层。

- ``ModelClient``：唯一协议 ``complete(messages, schema) -> dict``。
- ``FakeModel``：脚本化响应队列，支持异常/可调用项，测试专用。
- ``CompatibleChatClient``：OpenAI 兼容 HTTP 客户端，强制超时、响应体大小上限，
  把 401/403/429/5xx 映射为 ``ProviderError``。测试通过注入 transport 或直接使用
  FakeModel，绝不发起真实网络请求。
"""
from __future__ import annotations

import codecs
import json
import time
from typing import Any, Callable, Iterable, Protocol, runtime_checkable

import httpx

from ..providers import extract_upstream_error, is_allowed_provider_url
from ..roles.schemas import simplify_json_schema

DEFAULT_TIMEOUT = 150.0
DEFAULT_MAX_RESPONSE_BYTES = 1_000_000


class ProviderError(Exception):
    """模型提供方不可用或响应不可解析。code 供 service 映射为可机读原因。"""

    def __init__(self, code: str, message: str, *, retryable: bool = False, details=None):
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = details or {}
        super().__init__(message)


class ModelOutputError(ValueError):
    """模型返回了非 JSON 或非对象；交给 schema 修复流程，而不是直接判定提供方故障。"""

    def __init__(self, message: str, raw: str = ""):
        self.raw = raw[:4000]
        super().__init__(message)


class ModelCancelledError(Exception):
    """模型请求在发送前或流式接收过程中被取消。"""


class _RetryNonStream(Exception):
    """内部控制异常：网关不支持 stream=true 时触发一次性非流式回退。"""


class _RetryTextOnly(Exception):
    """内部控制异常：模型不支持多模态 image_url 时自动剥离图片并降级为纯文本重试。"""


@runtime_checkable
class ModelClient(Protocol):
    """Progress callbacks receive character count and the cumulative response prefix."""
    def complete(
        self,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None = None,
        cancel_event: Any = None,
        on_progress: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]: ...


class FakeModel:
    """按顺序返回脚本响应。

    ``responses`` 元素可以是：
    - dict：直接返回；
    - Exception 实例：抛出（用于模拟 429/超时）；
    - 可调用对象：``fn(messages, schema)``，返回 dict 或抛异常。
    每次调用记录到 ``calls``，便于断言预算与提示内容。
    """

    def __init__(
        self,
        responses: Iterable[Any] = (),
        *,
        on_call: Callable[[int, "FakeModel"], None] | None = None,
    ):
        self._queue: list[Any] = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.on_call = on_call

    @property
    def remaining(self) -> int:
        return len(self._queue)

    def push(self, response: Any) -> None:
        self._queue.append(response)

    def complete(
        self,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None = None,
        cancel_event: Any = None,
        on_progress: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]:
        if cancel_event is not None and cancel_event.is_set():
            raise ModelCancelledError("模型请求已取消")
        self.calls.append({"messages": messages, "schema": schema})
        index = len(self.calls)
        if self.on_call is not None:
            self.on_call(index, self)
        if not self._queue:
            raise ProviderError(
                "provider_unavailable", "FakeModel 脚本已用尽，拒绝真实网络回退", retryable=False
            )
        item = self._queue.pop(0)
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            result = item(messages, schema)
        else:
            result = item
        if not isinstance(result, dict):
            raise ModelOutputError("模型输出必须是 JSON 对象", str(result))
        if on_progress is not None:
            serialized = json.dumps(result, ensure_ascii=False)
            on_progress(len(serialized), serialized)
        return result


class CompatibleChatClient:
    """OpenAI 兼容 ``/chat/completions`` 实现。

    安全与稳定性约束：
    - 构造时固定超时；单次请求不可无限等待；
    - 流式累计响应体，超过 ``max_response_bytes`` 立即中止；
    - 429/401/403/5xx 统一转为 ProviderError，不做自动重试（由预算与用户决定）；
    - 不跟随重定向（避免把 Authorization 带到其他主机）。
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        *,
        native_schema: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
    ):
        allowed, is_loopback = is_allowed_provider_url(base_url)
        if not allowed:
            raise ValueError("模型地址必须是无凭据 HTTPS 地址或本机回环 HTTP 地址")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.native_schema = bool(native_schema)
        self.max_response_bytes = int(max_response_bytes)
        self._owned = client is None
        if client is not None:
            self._client = client
        else:
            client_kwargs: dict[str, Any] = {
                "timeout": httpx.Timeout(timeout),
                "transport": transport,
                "follow_redirects": False,
                "headers": {"Accept": "application/json"},
            }
            if transport is None and is_loopback:
                client_kwargs["trust_env"] = False
            self._client = httpx.Client(**client_kwargs)

    def close(self) -> None:
        if self._owned:
            self._client.close()

    def __enter__(self) -> "CompatibleChatClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------ 内部
    @staticmethod
    def _has_multimodal_images(messages: list[dict[str, Any]]) -> bool:
        for msg in messages:
            content = msg.get("content") if isinstance(msg, dict) else None
            if isinstance(content, list) and any(
                isinstance(part, dict) and part.get("type") == "image_url"
                for part in content
            ):
                return True
        return False

    @staticmethod
    def _strip_multimodal_images(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        stripped_msgs: list[dict[str, Any]] = []
        note = (
            "\n\n[系统补充说明：当前配置的模型接口不支持多模态图片直读，已自动降级为纯文本上下文；"
            "请仅依据 project_assets 中的像素尺寸、编码格式、字节体积及文本素材摘录如实回答，切勿臆测未看见的画面细节。]"
        )
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if isinstance(content, list):
                has_img = any(
                    isinstance(part, dict) and part.get("type") == "image_url"
                    for part in content
                )
                text_parts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        txt = str(part.get("text") or "")
                        if txt.startswith("【项目图片素材：") and txt.endswith("】"):
                            continue
                        if txt:
                            text_parts.append(txt)
                joined = "\n\n".join(text_parts)
                if has_img:
                    joined = (joined + note) if joined else note.lstrip()
                stripped_msgs.append({**msg, "content": joined})
            else:
                stripped_msgs.append(dict(msg))
        return stripped_msgs

    def _payload(
        self,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        *,
        stream: bool = True,
    ) -> dict[str, Any]:
        payload_messages = messages
        if schema is not None and not self.native_schema:
            copied = [dict(m) for m in messages]
            schema_hint = (
                "\n\n输出 JSON Schema 约束（仅输出符合该结构的纯 JSON 对象，禁止额外字段或 Markdown 代码块）：\n"
                + json.dumps(simplify_json_schema(schema), ensure_ascii=False)
            )
            if not copied:
                copied = [{"role": "system", "content": schema_hint.lstrip()}]
            else:
                target_idx = next(
                    (idx for idx, item in enumerate(copied) if item.get("role") == "system"),
                    0,
                )
                existing = copied[target_idx].get("content")
                if isinstance(existing, list):
                    existing_str = "".join(
                        str(p.get("text") or "")
                        for p in existing
                        if isinstance(p, dict) and p.get("type") == "text"
                    )
                    if "JSON Schema" not in existing_str and "json_schema" not in existing_str:
                        copied[target_idx]["content"] = [
                            *existing,
                            {"type": "text", "text": schema_hint},
                        ]
                else:
                    existing_str = str(existing or "")
                    if "JSON Schema" not in existing_str and "json_schema" not in existing_str:
                        copied[target_idx]["content"] = existing_str + schema_hint
            payload_messages = copied
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": payload_messages,
            "temperature": 0,
            "stream": stream,
        }
        if schema is not None and self.native_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "result",
                    "schema": simplify_json_schema(schema),
                    "strict": True,
                },
            }
        return payload

    @staticmethod
    def _strip_json_fence(text: str) -> str:
        stripped = text.strip()
        if not stripped.startswith("```"):
            return stripped
        lines = stripped.splitlines()
        if len(lines) >= 3 and lines[0].startswith("```") and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
        return stripped

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    @staticmethod
    def _extract_delta_text(data: Any) -> str:
        if not isinstance(data, dict):
            return ""
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""
        choice = choices[0]
        if not isinstance(choice, dict):
            return ""
        delta = choice.get("delta")
        if isinstance(delta, dict):
            content = delta.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return "".join(
                    item["text"]
                    for item in content
                    if isinstance(item, dict) and isinstance(item.get("text"), str)
                )
        return ""

    def _raise_http_error(
        self, status: int, headers: httpx.Headers, detail: str
    ) -> None:
        suffix = f"：{detail}" if detail else ""
        if status in (401, 403):
            raise ProviderError(
                "provider_unavailable",
                f"模型凭据被拒绝，请在主进程重新配置（HTTP {status}）{suffix}",
                details={"status": status, "upstream_error": detail},
            )
        if status == 429:
            raise ProviderError(
                "provider_unavailable",
                f"模型请求过于频繁或额度不足，请稍后重试（HTTP 429）{suffix}",
                retryable=True,
                details={
                    "status": status,
                    "retry_after": headers.get("retry-after"),
                    "upstream_error": detail,
                },
            )
        if status >= 500:
            raise ProviderError(
                "provider_unavailable",
                f"模型服务暂时不可用（HTTP {status}）{suffix}",
                retryable=True,
                details={"status": status, "upstream_error": detail},
            )
        raise ProviderError(
            "provider_unavailable",
            f"模型请求被拒绝（HTTP {status}）{suffix}",
            details={"status": status, "upstream_error": detail},
        )

    def _post(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        cancel_event: Any = None,
        on_progress: Callable[[int, str], None] | None = None,
        allow_non_stream_retry: bool = False,
        allow_text_only_retry: bool = False,
    ) -> str:
        if cancel_event is not None and cancel_event.is_set():
            raise ModelCancelledError("模型请求已取消")
        try:
            with self._client.stream(
                "POST", url, json=payload, headers=self._headers()
            ) as response:
                status = response.status_code
                if status >= 400:
                    err_buf = bytearray()
                    try:
                        for chunk in response.iter_bytes():
                            err_buf.extend(chunk)
                            if len(err_buf) >= 4096:
                                break
                    except httpx.HTTPError:
                        pass
                    detail = extract_upstream_error(bytes(err_buf[:4096]), self.api_key)
                    if (
                        status == 400
                        and allow_non_stream_retry
                        and payload.get("stream") is True
                        and "stream" in detail.lower()
                    ):
                        raise _RetryNonStream()
                    if (
                        allow_text_only_retry
                        and status in (400, 415, 422)
                        and self._has_multimodal_images(payload.get("messages") or [])
                    ):
                        raise _RetryTextOnly()
                    self._raise_http_error(status, response.headers, detail)

                content_type = (response.headers.get("content-type") or "").lower()
                is_sse: bool | None = True if "text/event-stream" in content_type else None
                total_bytes = 0
                raw_buffer = bytearray()
                decoder = codecs.getincrementaldecoder("utf-8")("replace")
                line_buf = ""
                acc_parts: list[str] = []
                acc_len = 0
                last_progress_at: float | None = None
                last_reported_len = 0

                def _process_sse_line(line: str) -> None:
                    nonlocal acc_len, last_progress_at, last_reported_len
                    if not line.startswith("data:"):
                        return
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        return
                    try:
                        chunk_obj = json.loads(data_str)
                    except json.JSONDecodeError as exc:
                        raise ModelOutputError(
                            "模型流式响应不是有效 JSON", data_str[:2000]
                        ) from exc
                    if (
                        isinstance(chunk_obj, dict)
                        and "error" in chunk_obj
                        and not chunk_obj.get("choices")
                    ):
                        detail = extract_upstream_error(
                            data_str.encode("utf-8"), self.api_key
                        )
                        msg = (
                            f"模型流式返回错误：{detail}"
                            if detail
                            else "模型流式返回错误"
                        )
                        raise ProviderError(
                            "provider_unavailable",
                            msg,
                            details={"upstream_error": detail},
                        )
                    delta_text = self._extract_delta_text(chunk_obj)
                    if delta_text:
                        acc_parts.append(delta_text)
                        acc_len += len(delta_text)
                        now = time.monotonic()
                        if on_progress is not None and (
                            last_progress_at is None
                            or (now - last_progress_at) >= 0.10
                        ):
                            acc = "".join(acc_parts)
                            on_progress(acc_len, acc)
                            last_progress_at = now
                            last_reported_len = acc_len

                def _handle_sse_text(text_chunk: str, *, flush: bool = False) -> None:
                    nonlocal line_buf
                    if text_chunk:
                        line_buf += text_chunk
                    while True:
                        nl_idx = line_buf.find("\n")
                        if nl_idx == -1:
                            break
                        line = line_buf[:nl_idx].rstrip("\r")
                        line_buf = line_buf[nl_idx + 1 :]
                        _process_sse_line(line)
                    if flush and line_buf:
                        line = line_buf.rstrip("\r")
                        line_buf = ""
                        _process_sse_line(line)

                for chunk in response.iter_bytes():
                    if cancel_event is not None and cancel_event.is_set():
                        raise ModelCancelledError("模型请求已取消")
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > self.max_response_bytes:
                        raise ProviderError(
                            "SIZE_LIMIT",
                            "模型响应超过大小上限，已中止读取",
                            details={"limit": self.max_response_bytes},
                        )
                    if is_sse is None:
                        raw_buffer.extend(chunk)
                        stripped_bytes = bytes(raw_buffer).lstrip()
                        if not stripped_bytes:
                            continue
                        if stripped_bytes.startswith(b"data:"):
                            is_sse = True
                            _handle_sse_text(
                                decoder.decode(bytes(raw_buffer), final=False)
                            )
                            raw_buffer.clear()
                        elif len(stripped_bytes) >= 5 or stripped_bytes[:1] in (
                            b"{",
                            b"[",
                        ):
                            is_sse = False
                    elif is_sse:
                        _handle_sse_text(decoder.decode(chunk, final=False))
                    else:
                        raw_buffer.extend(chunk)

                if cancel_event is not None and cancel_event.is_set():
                    raise ModelCancelledError("模型请求已取消")

                if is_sse is None:
                    stripped_bytes = bytes(raw_buffer).lstrip()
                    if stripped_bytes.startswith(b"data:"):
                        is_sse = True
                        _handle_sse_text(
                            decoder.decode(bytes(raw_buffer), final=False)
                        )
                        raw_buffer.clear()
                    else:
                        is_sse = False

                if is_sse:
                    _handle_sse_text(decoder.decode(b"", final=True), flush=True)
                    acc = "".join(acc_parts)
                    if not acc:
                        raise ModelOutputError("模型响应缺少文本内容")
                    if on_progress is not None and len(acc) > last_reported_len:
                        on_progress(len(acc), acc)
                    return acc

                raw = bytes(raw_buffer)
                try:
                    envelope = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ModelOutputError(
                        "模型响应不是有效 UTF-8 JSON",
                        raw[:2000].decode("utf-8", "replace"),
                    ) from exc
                content = self._extract_content(envelope)
                if on_progress is not None:
                    on_progress(len(content), content)
                return content
        except (ProviderError, ModelOutputError, ModelCancelledError, _RetryNonStream, _RetryTextOnly):
            raise
        except httpx.TimeoutException as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise ModelCancelledError("模型请求已取消") from exc
            raise ProviderError(
                "provider_unavailable", "模型请求超时，已中止并保留当前结果", retryable=True
            ) from exc
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise ModelCancelledError("模型请求已取消") from exc
            raise ProviderError(
                "provider_unavailable", "模型连接失败，已中止并保留当前结果", retryable=True
            ) from exc

    @staticmethod
    def _extract_content(data: Any) -> str:
        if not isinstance(data, dict):
            raise ModelOutputError("模型响应不是 JSON 对象")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ModelOutputError("模型响应缺少 choices")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        if not isinstance(message, dict):
            raise ModelOutputError("模型响应缺少 message")
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    parts.append(item["text"])
            if parts:
                return "".join(parts)
        raise ModelOutputError("模型响应缺少文本内容")

    # ------------------------------------------------------------------ 协议
    def complete(
        self,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None = None,
        cancel_event: Any = None,
        on_progress: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]:
        url = self.base_url + "/chat/completions"
        current_messages = messages
        use_stream = True
        can_drop_images = self._has_multimodal_images(current_messages)
        raw_content = ""
        for _ in range(4):
            try:
                raw_content = self._post(
                    url,
                    self._payload(current_messages, schema, stream=use_stream),
                    cancel_event=cancel_event,
                    on_progress=on_progress,
                    allow_non_stream_retry=use_stream,
                    allow_text_only_retry=can_drop_images,
                )
                break
            except _RetryNonStream:
                use_stream = False
            except _RetryTextOnly:
                current_messages = self._strip_multimodal_images(current_messages)
                can_drop_images = False
        content = self._strip_json_fence(raw_content)
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ModelOutputError("模型返回内容不是 JSON", content) from exc
        if not isinstance(parsed, dict):
            raise ModelOutputError("模型返回内容必须是 JSON 对象", content)
        return parsed
