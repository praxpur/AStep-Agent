"""模型适配层测试：全部使用 MockTransport / FakeModel，不发起真实网络。"""
from __future__ import annotations

import json

import httpx
import pytest

from app.runtime.model import (
    CompatibleChatClient,
    FakeModel,
    ModelOutputError,
    ProviderError,
)


def _client(handler, **kwargs):
    return CompatibleChatClient(
        "https://provider.invalid",
        "test-model",
        "secret",
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def test_compatible_client_parses_json_and_sends_schema():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"ok": True})}}]},
        )

    client = _client(handler)
    try:
        result = client.complete([{"role": "user", "content": "hi"}], {"type": "object"})
    finally:
        client.close()
    assert result == {"ok": True}
    assert captured["url"].endswith("/chat/completions")
    assert captured["body"]["response_format"]["type"] == "json_schema"
    assert captured["body"]["messages"][0]["content"] == "hi"


def test_auth_and_rate_limit_map_to_provider_unavailable():
    def unauthorized(request):
        return httpx.Response(401, json={"error": "nope"})

    client = _client(unauthorized)
    try:
        with pytest.raises(ProviderError) as error:
            client.complete([{"role": "user", "content": "x"}])
    finally:
        client.close()
    assert error.value.code == "provider_unavailable"

    def rate_limited(request):
        return httpx.Response(429, headers={"retry-after": "30"}, json={})

    client = _client(rate_limited)
    try:
        with pytest.raises(ProviderError) as error:
            client.complete([{"role": "user", "content": "x"}])
    finally:
        client.close()
    assert error.value.retryable is True
    assert error.value.details["retry_after"] == "30"


def test_response_size_limit_rejects_large_body():
    def huge(request):
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "x" * 5000}}]}
        )

    client = _client(huge, max_response_bytes=200)
    try:
        with pytest.raises(ProviderError) as error:
            client.complete([{"role": "user", "content": "x"}])
    finally:
        client.close()
    assert error.value.code == "SIZE_LIMIT"


def test_non_json_content_is_model_output_error():
    def bad(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})

    client = _client(bad)
    try:
        with pytest.raises(ModelOutputError):
            client.complete([{"role": "user", "content": "x"}])
    finally:
        client.close()


def test_fake_model_is_exhausted_without_network():
    model = FakeModel([{"ok": 1}])
    assert model.complete([], None) == {"ok": 1}
    with pytest.raises(ProviderError) as error:
        model.complete([], None)
    assert error.value.code == "provider_unavailable"
    assert len(model.calls) == 2


def test_client_requires_https():
    with pytest.raises(ValueError):
        CompatibleChatClient("http://provider.invalid", "m")
