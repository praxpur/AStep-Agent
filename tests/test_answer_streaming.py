"""Streaming output is a transient reading view, not a validated result."""
import json

import httpx
import pytest

from app.runtime.model import CompatibleChatClient
from app.runtime.streaming import PREVIEW_LIMIT, reading_preview


def test_preview_survives_sse_splits_long_unicode_and_unfinished_strings(monkeypatch):
    text = '按钮居中' * 90 + '\n"引号" \\ 路径 🧩'
    message = {"summary": text, "example_language": "css", "example_code": "a {\n  color: red;\n}"}
    raw = json.dumps(message, ensure_ascii=True)
    chunks = ["```json\n", raw[:19], raw[19:-12], raw[-12:], "\n```"]
    now = [0.0]
    monkeypatch.setattr("app.runtime.model.time.monotonic", lambda: now[0])

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            for chunk in chunks:
                now[0] += 0.15
                data = {"choices": [{"delta": {"content": chunk, "reasoning_content": "PRIVATE"}}]}
                yield ("data: " + json.dumps(data) + "\n\n").encode()
            yield b"data: [DONE]\n\n"

    def handle(_):
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Stream())

    client = CompatibleChatClient("https://test.invalid", "offline", transport=httpx.MockTransport(handle))
    frames = []
    try:
        result = client.complete([], on_progress=lambda n, prefix: frames.append(reading_preview(prefix, "explain_answer")))
    finally:
        client.close()
    assert result == message == frames[-1]
    assert frames[2]["summary"] == text
    assert message["example_code"].startswith(frames[2]["example_code"])
    assert all("PRIVATE" not in str(frame) for frame in frames)


def test_partial_json_never_exposes_locations_actions_or_patches():
    obj = {
        "summary": "先看颜色",
        "findings": [{"message": "颜色有误", "path": "x.css", "evidence": "PRIVATE",
                      "line": 9, "location_verified": True, "hint": "确认选择器"}],
        "changes": [{"content": "PRIVATE"}], "change_plan": {"instructions": "PRIVATE"},
        "suggestions": ["查看预览"], "layout_notes": ["两栏"], "handoff": {"role": "PRIVATE"},
    }
    raw = json.dumps(obj, ensure_ascii=False)
    assert reading_preview(raw, "patch_proposal") == {"summary": "先看颜色"}
    assert reading_preview(raw, "design_spec") == {"summary": "先看颜色", "layout_notes": ["两栏"]}
    assert reading_preview(raw, "diagnostic_report") == {
        "summary": "先看颜色", "findings": [{"message": "颜色有误", "hint": "确认选择器"}],
        "suggestions": ["查看预览"],
    }
    assert reading_preview(raw[:raw.index("误")], "diagnostic_report")["findings"][0]["message"] == "颜色有"
    boundary = json.dumps({"chapter_boundary": True, **obj}, ensure_ascii=False)
    assert reading_preview(boundary, "diagnostic_report") == {"summary": "先看颜色", "chapter_boundary": True}


@pytest.mark.parametrize("prefix", ["", "bad", '["test"]', '{"summary": false', '{"summary": "bad\\q'])
def test_non_readable_prefix_is_ignored(prefix):
    assert reading_preview(prefix, "explain_answer") == {}


def test_preview_is_bounded_and_scrubs_credentials():
    text = json.dumps({"summary": "test-credential", "explanation": "x" * PREVIEW_LIMIT})
    result = reading_preview(text, "explain_answer", "test-credential")
    assert result["summary"] == "[已隐藏凭据]"
    assert len(result["explanation"]) == 6000
