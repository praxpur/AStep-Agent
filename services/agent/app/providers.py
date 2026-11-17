"""Compatible Chat Completions schema probe. Credentials are memory-only, never logged."""
import json
import time
from urllib.parse import urlparse
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from .protocol import Fault

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_allowed_provider_url(base_url: str) -> tuple[bool, bool]:
    """校验模型接口地址是否合法，返回 (是否合法, 是否为本机回环地址)。"""
    if not isinstance(base_url, str) or not base_url.strip():
        return False, False
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    is_loopback = host in _LOOPBACK_HOSTS
    scheme_ok = parsed.scheme == "https" or (parsed.scheme == "http" and is_loopback)
    if (
        not scheme_ok
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        return False, is_loopback
    return True, is_loopback


def _strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[0].startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: str = Field(pattern="^ok$")
    message: str = Field(min_length=1, max_length=120)


def parse_output(content):
    try:
        return ProbeResult.model_validate_json(content).model_dump()
    except (ValidationError, ValueError, TypeError):
        raise Fault("SCHEMA_INVALID", "模型输出未通过JSON Schema校验") from None


async def probe(base_url="", model="", api_key="", native_schema=True, transport=None):
    if not base_url or not model or not api_key:
        return {"status": "not_configured", "real_api_verified": False}
    allowed, is_loopback = is_allowed_provider_url(base_url)
    if not allowed:
        raise Fault("PROVIDER_CONFIG", "API地址必须是无凭据的HTTPS地址或本机回环HTTP地址")
    if len(api_key) > 8192 or len(model) > 256:
        raise Fault("PROVIDER_CONFIG", "模型配置超过限制")
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Return only a JSON object with status=ok and a short message. Do not call tools."},
            {"role": "user", "content": "Test structured output; reply in Chinese."},
        ],
        "max_tokens": 1024,
    }
    if native_schema:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "p0_probe", "strict": True, "schema": ProbeResult.model_json_schema()},
        }
    client_kwargs = {"timeout": 60, "follow_redirects": False, "transport": transport}
    if transport is None and is_loopback:
        client_kwargs["trust_env"] = False
    t0 = time.monotonic()
    async with httpx.AsyncClient(**client_kwargs) as client:
        for attempt in range(2):
            try:
                response = await client.post(
                    base_url.rstrip("/") + "/chat/completions",
                    headers={"Authorization": "Bearer " + api_key},
                    json=body,
                )
            except httpx.HTTPError:
                raise Fault("PROVIDER_UNAVAILABLE", "模型连接失败（未记录请求或凭据）") from None
            if response.status_code in {401, 403}:
                raise Fault("AUTH_FAILED", "模型认证失败")
            if response.status_code == 429:
                raise Fault("RATE_LIMITED", "模型限流，请稍后手动重试")
            if response.status_code >= 400:
                raise Fault("PROVIDER_UNAVAILABLE", f"模型服务HTTP {response.status_code}")
            if len(response.content) > 256000:
                raise Fault("SIZE_LIMIT", "模型响应超过限制")
            try:
                content = response.json()["choices"][0]["message"]["content"]
                if isinstance(content, list):
                    content = "".join(
                        item.get("text", "")
                        for item in content
                        if isinstance(item, dict) and isinstance(item.get("text"), str)
                    )
                if not isinstance(content, str):
                    raise ValueError("content not str")
                result = parse_output(_strip_markdown_fence(content))
            except (KeyError, IndexError, TypeError, ValueError, Fault):
                if attempt == 1:
                    raise Fault("SCHEMA_INVALID", "连续两次模型输出未通过Schema校验") from None
                body["messages"].append(
                    {"role": "user", "content": "Invalid output. Return the exact required JSON schema; no Markdown."}
                )
                continue
            return {
                "status": "ok",
                "real_api_verified": transport is None,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "result": result,
                "capabilities": {
                    "text": True,
                    "structured_output": True,
                    "native_schema_requested": native_schema,
                    "vision": "not_tested",
                    "tools": "not_tested",
                },
            }
