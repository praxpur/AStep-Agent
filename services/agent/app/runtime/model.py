"""模型访问层。

- ``ModelClient``：唯一协议 ``complete(messages, schema) -> dict``。
- ``FakeModel``：脚本化响应队列，支持异常/可调用项，测试专用。
- ``CompatibleChatClient``：OpenAI 兼容 HTTP 客户端，强制超时、响应体大小上限，
  把 401/403/429/5xx 映射为 ``ProviderError``。测试通过注入 transport 或直接使用
  FakeModel，绝不发起真实网络请求。
"""
from __future__ import annotations

import json
from typing import Any, Callable, Iterable, Protocol, runtime_checkable

import httpx

from ..providers import is_allowed_provider_url

DEFAULT_TIMEOUT = 90.0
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


@runtime_checkable
class ModelClient(Protocol):
    def complete(
        self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None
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
        self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None
    ) -> dict[str, Any]:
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
    def _payload(self, messages, schema):
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
        }
        if schema is not None and self.native_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": schema, "strict": True},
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

    def _post(self, url: str, payload: dict) -> bytes:
        try:
            with self._client.stream(
                "POST", url, json=payload, headers=self._headers()
            ) as response:
                status = response.status_code
                if status in (401, 403):
                    raise ProviderError(
                        "provider_unavailable",
                        "模型凭据被拒绝，请在主进程重新配置（HTTP %d）" % status,
                        details={"status": status},
                    )
                if status == 429:
                    raise ProviderError(
                        "provider_unavailable",
                        "模型请求过于频繁或额度不足，请稍后重试（HTTP 429）",
                        retryable=True,
                        details={"status": status, "retry_after": response.headers.get("retry-after")},
                    )
                if status >= 500:
                    raise ProviderError(
                        "provider_unavailable",
                        f"模型服务暂时不可用（HTTP {status}）",
                        retryable=True,
                        details={"status": status},
                    )
                if status >= 400:
                    raise ProviderError(
                        "provider_unavailable",
                        f"模型请求被拒绝（HTTP {status}）",
                        details={"status": status},
                    )
                buffer = bytearray()
                for chunk in response.iter_bytes():
                    buffer.extend(chunk)
                    if len(buffer) > self.max_response_bytes:
                        raise ProviderError(
                            "SIZE_LIMIT",
                            "模型响应超过大小上限，已中止读取",
                            details={"limit": self.max_response_bytes},
                        )
                return bytes(buffer)
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "provider_unavailable", "模型请求超时，已中止并保留当前结果", retryable=True
            ) from exc
        except httpx.HTTPError as exc:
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
        self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = self.base_url + "/chat/completions"
        raw = self._post(url, self._payload(messages, schema))
        try:
            envelope = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelOutputError("模型响应不是有效 UTF-8 JSON", raw[:2000].decode("utf-8", "replace")) from exc
        content = self._strip_json_fence(self._extract_content(envelope))
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ModelOutputError("模型返回内容不是 JSON", content) from exc
        if not isinstance(parsed, dict):
            raise ModelOutputError("模型返回内容必须是 JSON 对象", content)
        return parsed
