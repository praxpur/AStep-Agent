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
    "gemini-2.5-flash-image-preview",
    "gemini-2.0-flash-preview-image-generation",
    "gpt-image-1",
    "dall-e-3",
    "dall-e-2",
)
MAX_RESPONSE_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _pick_image_model(available_ids: list[str]) -> str | None:
    available_set = set(available_ids)
    preferred = next((name for name in IMAGE_MODEL_PREFERENCE if name in available_set), None)
    if preferred:
        return preferred
    for model_id in available_ids:
        lower = model_id.lower()
        if any(token in lower for token in ("image", "imagen", "dall-e", "flux")):
            return model_id
    return None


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
    try:
        async with httpx.AsyncClient(**options) as client:
            async with client.stream("GET", base_url.rstrip("/") + "/models") as models:
                if models.status_code >= 400:
                    detail = await _read_error_detail(models, api_key)
                    suffix = f"：{detail}" if detail else ""
                    raise Fault("IMAGE_PROVIDER_ERROR", f"读取模型列表失败（HTTP {models.status_code}）{suffix}")
                model_data = bytearray()
                async for chunk in models.aiter_bytes():
                    model_data.extend(chunk)
                    if len(model_data) > 1024 * 1024:
                        raise Fault("IMAGE_PROVIDER_ERROR", "模型列表超过大小限制")
            payload = json.loads(model_data)
            entries = payload.get("data", []) if isinstance(payload, dict) else []
            available = [str(x.get("id")).strip() for x in entries if isinstance(x, dict) and isinstance(x.get("id"), str) and str(x.get("id")).strip()]
            model = _pick_image_model(available)
            if not model:
                raise Fault("IMAGE_MODEL_UNAVAILABLE", "当前网关没有可识别的生图模型")
            async with client.stream(
                "POST",
                base_url.rstrip("/") + "/images/generations",
                json={"model": model, "prompt": prompt.strip(), "n": 1},
            ) as response:
                if response.status_code >= 400:
                    detail = await _read_error_detail(response, api_key)
                    suffix = f"：{detail}" if detail else ""
                    raise Fault("IMAGE_PROVIDER_ERROR", f"图片生成失败（HTTP {response.status_code}）{suffix}")
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > MAX_RESPONSE_BYTES:
                        raise Fault("IMAGE_TOO_LARGE", "生图服务响应超过大小限制")
            payload = json.loads(content)
            item = payload["data"][0]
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
                        img_buf = bytearray()
                        async for chunk in img_resp.aiter_bytes():
                            img_buf.extend(chunk)
                            if len(img_buf) > MAX_IMAGE_BYTES:
                                raise Fault("IMAGE_TOO_LARGE", "生成图片为空或超过大小限制")
                data = bytes(img_buf)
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
