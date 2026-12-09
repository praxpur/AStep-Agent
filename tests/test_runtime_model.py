"""模型适配层测试：全部使用 MockTransport / FakeModel，不发起真实网络。"""
from __future__ import annotations

import json
import threading

import httpx
import pytest

from app.runtime.model import (
    CompatibleChatClient,
    DEFAULT_TIMEOUT,
    FakeModel,
    ModelCancelledError,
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


def test_compatible_client_strips_heavy_schema_constraints():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"summary": "ok"})}}]},
        )

    client = _client(handler)
    try:
        client.complete(
            [{"role": "user", "content": "hi"}],
            {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "minLength": 1, "maxLength": 2000},
                    "items": {"type": "array", "maxItems": 50, "items": {"type": "string"}},
                },
            },
        )
    finally:
        client.close()
    props = captured["body"]["response_format"]["json_schema"]["schema"]["properties"]
    assert props["summary"] == {"type": "string"}
    assert props["items"] == {"type": "array", "items": {"type": "string"}}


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


def test_default_timeout_aligns_with_host_limit():
    assert DEFAULT_TIMEOUT == 150.0
    client = CompatibleChatClient("https://provider.invalid", "m")
    try:
        assert client._client.timeout == httpx.Timeout(150.0)
    finally:
        client.close()


def test_sse_streaming_and_throttled_on_progress(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr("app.runtime.model.time.monotonic", lambda: clock[0])

    class ChunkedStream(httpx.SyncByteStream):
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"```json\\n"}}]}\n\n'
            clock[0] = 10.05  # within 0.25s throttle -> should not emit yet
            yield b'data: {"choices":[{"delta":{"content":[{"text":"{\\"ok\\": "}]}}]}\n\n'
            clock[0] = 10.35  # past 0.25s -> emits throttled update
            yield b'data: {"choices":[{"delta":{"content":"true}"}}]}\n\n'
            yield b'data: {"choices":[{"delta":{"content":"\\n```"}}]}\n\n'
            yield b"data: [DONE]\n\n"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["stream"] is True
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=ChunkedStream(),
        )

    events: list[tuple[int, str]] = []
    client = _client(handler)
    try:
        result = client.complete(
            [{"role": "user", "content": "hi"}],
            {"type": "object"},
            on_progress=lambda chars, preview: events.append((chars, preview)),
        )
    finally:
        client.close()

    assert result == {"ok": True}
    assert len(events) >= 2
    assert events[0][0] == len("```json\n")
    assert events[-1][0] == len('```json\n{"ok": true}\n```')
    assert "true}" in events[-1][1]


def test_sse_detection_without_content_type_and_size_limit():
    sse_body = (
        b'data: {"choices":[{"delta":{"content":"{\\"v\\":"}}]}\n'
        b'data: {"choices":[{"delta":{"content":"42}"}}]}\n'
        b"data: [DONE]\n"
    )
    client = _client(lambda req: httpx.Response(200, content=sse_body))
    try:
        assert client.complete([{"role": "user", "content": "hi"}]) == {"v": 42}
    finally:
        client.close()

    limited = _client(lambda req: httpx.Response(200, content=sse_body), max_response_bytes=30)
    try:
        with pytest.raises(ProviderError) as err:
            limited.complete([{"role": "user", "content": "hi"}])
        assert err.value.code == "SIZE_LIMIT"
    finally:
        limited.close()


def test_stream_false_fallback_on_400_mentioning_stream():
    seen_streams: list[bool] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_streams.append(body["stream"])
        if body["stream"]:
            return httpx.Response(400, json={"error": {"message": "stream=true is not supported"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"fallback": True})}}]},
        )

    client = _client(handler)
    try:
        result = client.complete([{"role": "user", "content": "hi"}])
    finally:
        client.close()
    assert result == {"fallback": True}
    assert seen_streams == [True, False]

    # Retry also failing should raise ProviderError without looping
    calls = 0

    def always_fail(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400, json={"error": "stream unsupported"})

    client2 = _client(always_fail)
    try:
        with pytest.raises(ProviderError) as err:
            client2.complete([{"role": "user", "content": "hi"}])
        assert err.value.details["status"] == 400
        assert "stream unsupported" in err.value.details["upstream_error"]
    finally:
        client2.close()
    assert calls == 2


def test_cancel_event_raises_model_cancelled_error():
    ev = threading.Event()
    ev.set()

    fake = FakeModel([{"ok": 1}])
    with pytest.raises(ModelCancelledError):
        fake.complete([{"role": "user", "content": "hi"}], cancel_event=ev)
    assert len(fake.calls) == 0

    client = _client(lambda req: httpx.Response(200, json={}))
    try:
        with pytest.raises(ModelCancelledError):
            client.complete([{"role": "user", "content": "hi"}], cancel_event=ev)
    finally:
        client.close()

    mid_ev = threading.Event()

    class MidCancelStream(httpx.SyncByteStream):
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"{\\"a\\":"}}]}\n'
            mid_ev.set()
            yield b'data: {"choices":[{"delta":{"content":"1}"}}]}\n'

    client2 = _client(
        lambda req: httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=MidCancelStream()
        )
    )
    try:
        with pytest.raises(ModelCancelledError):
            client2.complete([{"role": "user", "content": "hi"}], cancel_event=mid_ev)
    finally:
        client2.close()


def test_http_error_sanitizes_credentials_and_preserves_details():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"retry-after": "12"},
            json={
                "error": {
                    "message": "limit exceeded for secret and Bearer tok-xyz-999 and sk-test1234567890abcd"
                }
            },
        )

    client = _client(handler)
    try:
        with pytest.raises(ProviderError) as err:
            client.complete([{"role": "user", "content": "x"}])
    finally:
        client.close()
    assert err.value.code == "provider_unavailable"
    assert err.value.retryable is True
    assert err.value.details["status"] == 429
    assert err.value.details["retry_after"] == "12"
    upstream = err.value.details["upstream_error"]
    assert "secret" not in upstream
    assert "tok-xyz-999" not in upstream
    assert "sk-test1234567890abcd" not in upstream
    assert "limit exceeded" in upstream
    assert upstream in err.value.message


def test_native_schema_false_injects_schema_without_mutating_messages():
    captured_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"summary": "ok"})}}]},
        )

    original = [
        {"role": "system", "content": "你是前端助教。"},
        {"role": "user", "content": "请回答"},
    ]
    schema = {
        "type": "object",
        "properties": {"summary": {"type": "string", "maxLength": 100}},
        "required": ["summary"],
    }

    client = _client(handler, native_schema=False)
    try:
        res = client.complete(original, schema)
        assert res == {"summary": "ok"}
        # Empty messages prepends system message; already-annotated system message isn't duplicated
        client.complete([], schema)
        already = [{"role": "system", "content": "已有 JSON Schema 说明"}]
        client.complete(already, schema)
    finally:
        client.close()

    # Caller list/dicts not mutated in place
    assert original[0]["content"] == "你是前端助教。"
    assert "response_format" not in captured_bodies[0]
    sys_msg = captured_bodies[0]["messages"][0]["content"]
    assert "输出 JSON Schema 约束" in sys_msg
    assert "maxLength" not in sys_msg

    assert captured_bodies[1]["messages"][0]["role"] == "system"
    assert "输出 JSON Schema 约束" in captured_bodies[1]["messages"][0]["content"]
    assert captured_bodies[2]["messages"][0]["content"] == "已有 JSON Schema 说明"


def test_multimodal_messages_and_auto_fallback_to_text_only():
    captured_bodies: list[dict] = []

    def vision_ok_handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"summary": "图片清晰"})}}]},
        )

    multimodal_msgs = [
        {"role": "system", "content": "你是全局素材助手。"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "看看目录内的素材如何"},
                {"type": "text", "text": "【项目图片素材：images/logo.png (PNG 89x60, 31852 字节)】"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}},
            ],
        },
    ]

    client = _client(vision_ok_handler)
    try:
        res = client.complete(multimodal_msgs, {"type": "object"})
    finally:
        client.close()

    assert res == {"summary": "图片清晰"}
    assert isinstance(captured_bodies[0]["messages"][1]["content"], list)
    assert captured_bodies[0]["messages"][1]["content"][2]["type"] == "image_url"

    # 若上游模型不支持 image_url 并返回 422/400，应自动剥离 image_url 并降级为纯文本重试
    fallback_bodies: list[dict] = []

    def text_only_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        fallback_bodies.append(body)
        if isinstance(body["messages"][1]["content"], list):
            return httpx.Response(422, json={"error": {"message": "image_url is not supported by this model"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"summary": "已按纯文本元数据作答"})}}]},
        )

    fallback_client = _client(text_only_handler)
    try:
        res2 = fallback_client.complete(multimodal_msgs, {"type": "object"})
    finally:
        fallback_client.close()

    assert res2 == {"summary": "已按纯文本元数据作答"}
    assert len(fallback_bodies) == 2
    assert isinstance(fallback_bodies[0]["messages"][1]["content"], list)
    assert isinstance(fallback_bodies[1]["messages"][1]["content"], str)
    assert "看看目录内的素材如何" in fallback_bodies[1]["messages"][1]["content"]
    assert "不支持多模态图片直读" in fallback_bodies[1]["messages"][1]["content"]
    assert "data:image/png;base64" not in fallback_bodies[1]["messages"][1]["content"]
