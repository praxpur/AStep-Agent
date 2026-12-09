import asyncio
import base64
import httpx
import pytest

from app.image_generation import generate_image
from app.protocol import Fault

PNG = b"\x89PNG\r\n\x1a\nexample"


def test_discovers_model_and_generates():
    calls = []
    def handler(request):
        calls.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "gemini-3.1-flash-image"}]})
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(PNG).decode()}]})
    result = asyncio.run(generate_image("http://127.0.0.1:8045/v1", "key", "水墨封面", transport=httpx.MockTransport(handler)))
    assert result["mime"] == "image/png"
    assert calls == [("GET", "/v1/models"), ("POST", "/v1/images/generations")]


def test_discovers_other_image_models_and_strips_data_uri_prefix():
    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "gpt-4o"}, {"id": "custom-flux-image-v2"}]})
        return httpx.Response(
            200,
            json={"data": [{"b64_json": "data:image/png;base64," + base64.b64encode(PNG).decode()}]},
        )

    result = asyncio.run(generate_image("https://example.test/v1", "key", "诗词插画", transport=httpx.MockTransport(handler)))
    assert result["model"] == "custom-flux-image-v2"
    assert result["mime"] == "image/png"
    assert result["base64"] == base64.b64encode(PNG).decode()


def test_rejects_unknown_model_and_bad_data():
    def missing(request):
        return httpx.Response(200, json={"data": []})
    with pytest.raises(Fault) as exc:
        asyncio.run(generate_image("https://example.test/v1", "key", "图片", transport=httpx.MockTransport(missing)))
    assert exc.value.code == "IMAGE_MODEL_UNAVAILABLE"

    def invalid(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "gemini-3.1-flash-image"}]})
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(b"<svg>").decode()}]})
    with pytest.raises(Fault) as exc:
        asyncio.run(generate_image("https://example.test/v1", "key", "图片", transport=httpx.MockTransport(invalid)))
    assert exc.value.code == "IMAGE_INVALID"
import json
from pathlib import Path
from app.image_generation import ImageDrafts
from app.main import dispatch
from app.protocol import Request
from app.workspace import Workspace

def test_draft_import_conflict_and_origin(tmp_path):
    root = tmp_path / "projects"
    root.mkdir()
    work = Workspace(tmp_path / "data", "test-nonce")
    work.image_drafts = ImageDrafts()
    project = work.create({"name": "诗词", "_authorized_path": str(root), "_host_nonce": "test-nonce"})
    project_id = project["project_id"]
    sample = {"mime": "image/png", "model": "gemini-3.1-flash-image", "base64": base64.b64encode(PNG).decode()}
    async def call(method, **params):
        return await dispatch(Request(v=1, id=method.replace(".", "-"), method=method, params=params), {}, work)
    async def exercise():
        draft = work.image_drafts.add(project_id, project["revision"], "水墨封面", sample)
        chunk = await call("image.chunk", project_id=project_id, draft_id=draft["draft_id"], offset=0)
        assert base64.b64decode(chunk["data"]) == PNG
        assert not (Path(project["root"]) / "assets").exists()
        result = await call("image.import", project_id=project_id, draft_id=draft["draft_id"], operation_id="operation-one", author="学生自绘", license="CC-BY-4.0")
        assert (Path(project["root"]) / result["path"]).read_bytes() == PNG
        assert result["source_review"] == "recorded"
        source = work.db.execute("SELECT model,prompt FROM generated_asset_sources WHERE project_id=?", (project_id,)).fetchone()
        assert tuple(source) == ("gemini-3.1-flash-image", "水墨封面")
        files_info = work.files(project_id)
        assert any(a["path"] == result["path"] and a["author"] == "学生自绘" and a["license"] == "CC-BY-4.0" for a in files_info["assets"])
        stale = work.image_drafts.add(project_id, result["revision"], "旧图", sample)
        (Path(project["root"]) / "index.html").write_text("外部修改", encoding="utf-8")
        with pytest.raises(Fault) as exc:
            await call("image.import", project_id=project_id, draft_id=stale["draft_id"], operation_id="operation-two")
        assert exc.value.code == "REVISION_CONFLICT"
        assert (Path(project["root"]) / "index.html").read_text(encoding="utf-8") == "外部修改"
    try:
        asyncio.run(exercise())
    finally:
        work.close()


def test_image_generation_sanitizes_http_errors():
    def models_401(request):
        return httpx.Response(
            401,
            json={"error": {"message": "bad key secret-img-key and sk-img1234567890abcd"}},
        )

    with pytest.raises(Fault) as exc:
        asyncio.run(
            generate_image(
                "https://example.test/v1",
                "secret-img-key",
                "水墨山河",
                transport=httpx.MockTransport(models_401),
            )
        )
    assert exc.value.code == "IMAGE_PROVIDER_ERROR"
    assert "secret-img-key" not in str(exc.value)
    assert "sk-img1234567890abcd" not in str(exc.value)
    assert "[已隐藏凭据]" in str(exc.value)

    def gen_500(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        return httpx.Response(502, text="upstream down secret-img-key")

    with pytest.raises(Fault) as exc2:
        asyncio.run(
            generate_image(
                "https://example.test/v1",
                "secret-img-key",
                "水墨山河",
                transport=httpx.MockTransport(gen_500),
            )
        )
    assert exc2.value.code == "IMAGE_PROVIDER_ERROR"
    assert "secret-img-key" not in str(exc2.value)
    assert "upstream down" in str(exc2.value)


def test_image_url_fallback_origin_and_security():
    seen_auth_headers: list[str | None] = []

    def cross_origin_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        if request.url.path == "/v1/images/generations":
            return httpx.Response(
                200,
                json={"data": [{"b64_json": None, "url": "https://cdn.other.test/img.png"}]},
            )
        seen_auth_headers.append(request.headers.get("authorization"))
        return httpx.Response(200, content=PNG)

    res = asyncio.run(
        generate_image(
            "https://api.example.test/v1",
            "secret-img-key",
            "水墨山河",
            transport=httpx.MockTransport(cross_origin_handler),
        )
    )
    assert res["mime"] == "image/png"
    assert base64.b64decode(res["base64"]) == PNG
    assert seen_auth_headers == [None]

    # Same-origin loopback HTTP is allowed and keeps Authorization; non-loopback HTTP is rejected
    loopback_auth: list[str | None] = []

    def loopback_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        if request.url.path == "/v1/images/generations":
            return httpx.Response(
                200, json={"data": [{"url": "http://127.0.0.1:8045/files/out.png"}]}
            )
        loopback_auth.append(request.headers.get("authorization"))
        return httpx.Response(200, content=PNG)

    res2 = asyncio.run(
        generate_image(
            "http://127.0.0.1:8045/v1",
            "secret-img-key",
            "水墨山河",
            transport=httpx.MockTransport(loopback_handler),
        )
    )
    assert res2["mime"] == "image/png"
    assert loopback_auth == ["Bearer secret-img-key"]

    def evil_http_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        return httpx.Response(200, json={"data": [{"url": "http://evil.test/img.png"}]})

    with pytest.raises(Fault) as bad_url:
        asyncio.run(
            generate_image(
                "http://127.0.0.1:8045/v1",
                "secret-img-key",
                "水墨山河",
                transport=httpx.MockTransport(evil_http_handler),
            )
        )
    assert bad_url.value.code == "IMAGE_PROVIDER_ERROR"

    def bad_magic_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        if request.url.path == "/v1/images/generations":
            return httpx.Response(200, json={"data": [{"url": "https://cdn.other.test/bad.png"}]})
        return httpx.Response(200, content=b"<html>not an image</html>")

    with pytest.raises(Fault) as bad_magic:
        asyncio.run(
            generate_image(
                "https://api.example.test/v1",
                "secret-img-key",
                "水墨山河",
                transport=httpx.MockTransport(bad_magic_handler),
            )
        )
    assert bad_magic.value.code == "IMAGE_INVALID"

    # Rejects http:// loopback URL when base_url is https://, and rejects 302 redirects
    def loopback_from_https_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        return httpx.Response(200, json={"data": [{"url": "http://127.0.0.1:8045/img.png"}]})

    with pytest.raises(Fault) as bad_scheme:
        asyncio.run(
            generate_image(
                "https://api.example.test/v1",
                "secret-img-key",
                "水墨山河",
                transport=httpx.MockTransport(loopback_from_https_handler),
            )
        )
    assert bad_scheme.value.code == "IMAGE_PROVIDER_ERROR"

    def redirect_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-image-1"}]})
        if request.url.path == "/v1/images/generations":
            return httpx.Response(200, json={"data": [{"url": "https://cdn.other.test/redir.png"}]})
        return httpx.Response(302, headers={"location": "https://evil.test/steal"})

    with pytest.raises(Fault) as redir_err:
        asyncio.run(
            generate_image(
                "https://api.example.test/v1",
                "secret-img-key",
                "水墨山河",
                transport=httpx.MockTransport(redirect_handler),
            )
        )
    assert redir_err.value.code == "IMAGE_PROVIDER_ERROR"


def test_ranks_prefixed_models_and_falls_back_on_404():
    tried_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "models/gemini-2.5-flash-image"},
                        {"id": "models/gemini-3.1-flash-image"},
                        {"id": "models/imagen-4.0-generate-001"},
                    ]
                },
            )
        body = json.loads(request.content)
        tried_models.append(body["model"])
        if body["model"] != "models/imagen-4.0-generate-001":
            return httpx.Response(404, json={"error": {"message": "not supported for predict"}})
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(PNG).decode()}]})

    result = asyncio.run(
        generate_image(
            "https://example.test/v1",
            "secret-img-key",
            "水墨山水",
            transport=httpx.MockTransport(handler),
        )
    )
    assert tried_models == [
        "models/gemini-3.1-flash-image",
        "models/gemini-2.5-flash-image",
        "models/imagen-4.0-generate-001",
    ]
    assert result["model"] == "models/imagen-4.0-generate-001"
    assert result["mime"] == "image/png"


def test_google_openai_compat_falls_back_to_native_generate_content():
    calls: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, request.headers.get("x-goog-api-key")))
        if request.url.path == "/v1beta/openai/v1/models":
            return httpx.Response(200, json={"data": [{"id": "models/gemini-2.5-flash-image"}]})
        if request.url.path == "/v1beta/openai/v1/images/generations":
            return httpx.Response(
                404,
                json={
                    "error": {
                        "message": "models/gemini-2.5-flash-image is not found for API version v1main, or is not supported for predict."
                    }
                },
            )
        if request.url.path == "/v1beta/models/gemini-2.5-flash-image:generateContent":
            payload = json.loads(request.content)
            assert payload["generationConfig"]["responseModalities"] == ["IMAGE"]
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "已生成图片"},
                                    {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}},
                                ]
                            }
                        }
                    ]
                },
            )
        return httpx.Response(404)

    result = asyncio.run(
        generate_image(
            "https://generativelanguage.googleapis.com/v1beta/openai/v1",
            "secret-google-key",
            "古诗词水墨封面",
            transport=httpx.MockTransport(handler),
        )
    )
    assert result["model"] == "models/gemini-2.5-flash-image"
    assert result["mime"] == "image/png"
    assert base64.b64decode(result["base64"]) == PNG
    assert calls == [
        ("GET", "/v1beta/openai/v1/models", None),
        ("POST", "/v1beta/openai/v1/images/generations", None),
        ("POST", "/v1beta/models/gemini-2.5-flash-image:generateContent", "secret-google-key"),
    ]

