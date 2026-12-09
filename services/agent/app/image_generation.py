"""Image generation through the configured OpenAI-compatible gateway."""
from __future__ import annotations

import base64
import binascii
import json
from urllib.parse import urlparse

import httpx

from .protocol import Fault
from .providers import _LOOPBACK_HOSTS, extract_upstream_error, is_allowed_provider_url
from .paths import sensitive_kinds

IMAGE_MODEL_PREFERENCE = (
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-image-preview",
    "gemini-2.5-flash-image",
    "gemini-2.5-flash-image-preview",
    "gemini-2.0-flash-preview-image-generation",
    "imagen-4.0-generate-001",
    "imagen-3.0-generate-002",
    "gpt-image-1",
    "dall-e-3",
    "dall-e-2",
)
MAX_RESPONSE_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
_IMAGE_TOKENS = ("image", "imagen", "dall-e", "flux")
_RETRYABLE_MODEL_STATUSES = frozenset({400, 404, 422})


def _bare_model_id(model_id: str) -> str:
    return model_id.split("/")[-1].strip()


def _rank_image_models(available_ids: list[str]) -> list[str]:
    by_bare: dict[str, str] = {}
    for model_id in available_ids:
        by_bare.setdefault(_bare_model_id(model_id).lower(), model_id)
    ranked: list[str] = []
    seen: set[str] = set()
    for preferred in IMAGE_MODEL_PREFERENCE:
        matched = by_bare.get(preferred.lower())
        if matched and matched not in seen:
            ranked.append(matched)
            seen.add(matched)
    for model_id in available_ids:
        if model_id in seen:
            continue
        if any(token in model_id.lower() for token in _IMAGE_TOKENS):
            ranked.append(model_id)
            seen.add(model_id)
    return ranked


def _pick_image_model(available_ids: list[str]) -> str | None:
    ranked = _rank_image_models(available_ids)
    return ranked[0] if ranked else None


def _origin(parsed) -> tuple[str, str, int]:
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port
    if port is None:
        port = 443 if scheme == "https" else 80
    return scheme, host, port


async def _read_error_detail(response: httpx.Response, api_key: str) -> str:
    err_buf = bytearray()
    try:
        async for chunk in response.aiter_bytes():
            err_buf.extend(chunk)
            if len(err_buf) >= 4096:
                break
    except httpx.HTTPError:
        pass
    return extract_upstream_error(bytes(err_buf[:4096]), api_key)


async def _read_bounded_bytes(response: httpx.Response, limit: int, fault_code: str, fault_message: str) -> bytes:
    buf = bytearray()
    async for chunk in response.aiter_bytes():
        buf.extend(chunk)
        if len(buf) > limit:
            raise Fault(fault_code, fault_message)
    return bytes(buf)


def _extract_gemini_inline_b64(payload: dict) -> str | None:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        return None
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and isinstance(inline.get("data"), str) and inline["data"].strip():
                return inline["data"].strip()
    return None


async def _try_gemini_native_generate(
    base_parsed,
    api_key: str,
    prompt: str,
    candidates: list[str],
    transport,
) -> tuple[str, str, bytes] | None:
    if (base_parsed.hostname or "").lower() != "generativelanguage.googleapis.com":
        return None
    gemini_models = [m for m in candidates if "gemini" in _bare_model_id(m).lower()][:3]
    if not gemini_models:
        return None
    native_options: dict = {
        "headers": {"x-goog-api-key": api_key, "Content-Type": "application/json"},
        "timeout": 120,
        "follow_redirects": False,
        "transport": transport,
    }
    last_error: Fault | None = None
    async with httpx.AsyncClient(**native_options) as native_client:
        for candidate in gemini_models:
            bare_id = _bare_model_id(candidate)
            endpoint = f"{base_parsed.scheme.lower()}://{base_parsed.netloc}/v1beta/models/{bare_id}:generateContent"
            body = {
                "contents": [{"parts": [{"text": prompt.strip()}]}],
                "generationConfig": {"responseModalities": ["IMAGE"]},
            }
            async with native_client.stream("POST", endpoint, json=body) as resp:
                if resp.status_code >= 400:
                    detail = await _read_error_detail(resp, api_key)
                    suffix = f"：{detail}" if detail else ""
                    fault = Fault("IMAGE_PROVIDER_ERROR", f"图片生成失败（HTTP {resp.status_code}）{suffix}")
                    if resp.status_code in _RETRYABLE_MODEL_STATUSES:
                        if last_error is None:
                            last_error = fault
                        continue
                    raise fault
                raw = await _read_bounded_bytes(resp, MAX_RESPONSE_BYTES, "IMAGE_TOO_LARGE", "生图服务响应超过大小限制")
            payload = json.loads(raw)
            encoded = _extract_gemini_inline_b64(payload)
            if not encoded:
                raise ValueError("invalid image")
            return candidate, encoded, base64.b64decode(encoded, validate=True)
    if last_error is not None:
        raise last_error
    return None


async def generate_image(base_url: str, api_key: str, prompt: str, *, transport=None) -> dict:
    """Discover a supported image model and return a bounded, validated image."""
    allowed, is_loopback = is_allowed_provider_url(base_url)
    if not allowed or not api_key:
        raise Fault("PROVIDER_CONFIG", "请先配置可用的模型网关和凭据")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2000:
        raise Fault("INVALID_PARAMS", "生图描述不能为空，且不能超过2000字")
    if api_key in prompt or sensitive_kinds(prompt):
        raise Fault("SENSITIVE_INPUT", "生图描述可能包含凭据，请移除后重试")
    headers = {"Authorization": "Bearer " + api_key}
    options = {"headers": headers, "timeout": 120, "follow_redirects": False, "transport": transport}
    if transport is None and is_loopback:
        options["trust_env"] = False
    base_parsed = urlparse(base_url)
    model = ""
    encoded = ""
    data = b""
    try:
        async with httpx.AsyncClient(**options) as client:
            async with client.stream("GET", base_url.rstrip("/") + "/models") as models:
                if models.status_code >= 400:
                    detail = await _read_error_detail(models, api_key)
                    suffix = f"：{detail}" if detail else ""
                    raise Fault("IMAGE_PROVIDER_ERROR", f"读取模型列表失败（HTTP {models.status_code}）{suffix}")
                model_data = await _read_bounded_bytes(models, 1024 * 1024, "IMAGE_PROVIDER_ERROR", "模型列表超过大小限制")
            payload = json.loads(model_data)
            entries = payload.get("data", []) if isinstance(payload, dict) else []
            available = [str(x.get("id")).strip() for x in entries if isinstance(x, dict) and isinstance(x.get("id"), str) and str(x.get("id")).strip()]
            candidates = _rank_image_models(available)
            if not candidates:
                raise Fault("IMAGE_MODEL_UNAVAILABLE", "当前网关没有可识别的生图模型")

            gen_payload: dict | None = None
            first_retryable_fault: Fault | None = None
            for candidate in candidates[:4]:
                async with client.stream(
                    "POST",
                    base_url.rstrip("/") + "/images/generations",
                    json={"model": candidate, "prompt": prompt.strip(), "n": 1},
                ) as response:
                    if response.status_code >= 400:
                        detail = await _read_error_detail(response, api_key)
                        suffix = f"：{detail}" if detail else ""
                        fault = Fault("IMAGE_PROVIDER_ERROR", f"图片生成失败（HTTP {response.status_code}）{suffix}")
                        if response.status_code in _RETRYABLE_MODEL_STATUSES:
                            if first_retryable_fault is None:
                                first_retryable_fault = fault
                            continue
                        raise fault
                    content = await _read_bounded_bytes(
                        response, MAX_RESPONSE_BYTES, "IMAGE_TOO_LARGE", "生图服务响应超过大小限制"
                    )
                model = candidate
                gen_payload = json.loads(content)
                break

            if gen_payload is None:
                native_result = await _try_gemini_native_generate(base_parsed, api_key, prompt, candidates, transport)
                if native_result is not None:
                    model, encoded, data = native_result
                else:
                    raise first_retryable_fault or Fault("IMAGE_MODEL_UNAVAILABLE", "当前网关没有可用的生图模型")
            else:
                item = gen_payload["data"][0]
                if not isinstance(item, dict):
                    raise ValueError("invalid image")
                b64_value = item.get("b64_json")
                url_value = item.get("url")
                if isinstance(b64_value, str) and b64_value.strip():
                    encoded = b64_value.strip()
                    if encoded.startswith("data:"):
                        _, sep, raw_b64 = encoded.partition(";base64,")
                        if not sep:
                            raise ValueError("invalid data uri")
                        encoded = raw_b64.strip()
                    data = base64.b64decode(encoded, validate=True)
                elif b64_value is not None and not isinstance(b64_value, str):
                    raise ValueError("invalid image")
                elif isinstance(url_value, str) and url_value.strip():
                    image_url = url_value.strip()
                    img_parsed = urlparse(image_url)
                    img_scheme = img_parsed.scheme.lower()
                    img_host = (img_parsed.hostname or "").lower()
                    img_is_loopback = img_host in _LOOPBACK_HOSTS
                    scheme_ok = img_scheme == "https" or (
                        img_scheme == "http" and is_loopback and img_is_loopback
                    )
                    if (
                        not scheme_ok
                        or not img_parsed.netloc
                        or not img_host
                        or img_parsed.username
                        or img_parsed.password
                    ):
                        raise Fault("IMAGE_PROVIDER_ERROR", "生图服务返回了不受支持的图片地址")
                    same_origin = _origin(img_parsed) == _origin(base_parsed)
                    dl_options: dict = {
                        "timeout": 120,
                        "follow_redirects": False,
                        "transport": transport,
                        "headers": headers if same_origin else {},
                    }
                    if transport is None and img_is_loopback:
                        dl_options["trust_env"] = False
                    async with httpx.AsyncClient(**dl_options) as dl_client:
                        async with dl_client.stream("GET", image_url) as img_resp:
                            if img_resp.status_code >= 300:
                                detail = await _read_error_detail(img_resp, api_key)
                                suffix = f"：{detail}" if detail else ""
                                raise Fault(
                                    "IMAGE_PROVIDER_ERROR",
                                    f"下载生成图片失败（HTTP {img_resp.status_code}）{suffix}",
                                )
                            data = await _read_bounded_bytes(
                                img_resp, MAX_IMAGE_BYTES, "IMAGE_TOO_LARGE", "生成图片为空或超过大小限制"
                            )
                    encoded = base64.b64encode(data).decode("ascii")
                else:
                    raise ValueError("invalid image")
    except Fault:
        raise
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, binascii.Error):
        raise Fault("IMAGE_PROVIDER_ERROR", "图片服务连接失败或返回格式不受支持") from None
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise Fault("IMAGE_TOO_LARGE", "生成图片为空或超过大小限制")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise Fault("IMAGE_INVALID", "生图服务没有返回支持的图片格式")
    return {"model": model, "mime": mime, "base64": encoded, "bytes": len(data)}


class ImageDrafts:
    """Session-local generated images; no project writes until explicit import."""

    def __init__(self):
        self.items = {}

    def add(self, project_id, revision, prompt, result):
        import secrets
        import time
        now = time.monotonic()
        self.items = {key: value for key, value in self.items.items() if value["expires"] > now}
        if len(self.items) >= 3:
            raise Fault("IMAGE_DRAFT_LIMIT", "请先导入或放弃已有图片")
        draft = secrets.token_urlsafe(24)
        self.items[draft] = {
            "project_id": project_id, "revision": revision, "prompt": prompt,
            "result": result, "expires": now + 1800,
        }
        return {"draft_id": draft, "mime": result["mime"], "model": result["model"],
                "length": len(result["base64"]), "revision": revision}

    def get(self, draft_id, project_id):
        import time
        item = self.items.get(draft_id)
        if not item or item["expires"] <= time.monotonic() or item["project_id"] != project_id:
            raise Fault("IMAGE_DRAFT_EXPIRED", "图片已过期或不属于当前项目，请重新生成")
        return item

    def chunk(self, draft_id, project_id, offset):
        item = self.get(draft_id, project_id)
        text = item["result"]["base64"]
        if type(offset) is not int or offset < 0 or offset > len(text):
            raise Fault("INVALID_PARAMS", "图片预览位置无效")
        part = text[offset:offset + 262144]
        return {"data": part, "next_offset": offset + len(part), "done": offset + len(part) == len(text)}

    def discard(self, draft_id, project_id):
        self.get(draft_id, project_id)
        del self.items[draft_id]
