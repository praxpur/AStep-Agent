import asyncio
import io
import uuid
import zipfile

import httpx
import pytest

from app.protocol import Fault, Request
from app.web_server import WebApplication, serve_http


def test_web_http_workspaces_and_file_exchange(tmp_path, monkeypatch):
    monkeypatch.setenv("FLA_WEB_PROVIDER_URL", "https://example.com/v1")
    monkeypatch.setenv("FLA_WEB_PROVIDER_MODEL", "test-model")
    monkeypatch.setenv("FLA_WEB_API_KEY", "test-server-only-key")

    async def run():
        app = WebApplication(tmp_path / "data", tmp_path / "static", "test-access-code", False, "", 3)
        server = serve_http(app, "127.0.0.1", 0, asyncio.get_running_loop())
        base = f"http://127.0.0.1:{server.server_port}"
        serving = asyncio.create_task(asyncio.to_thread(server.serve_forever))

        def exercise():
            with httpx.Client(base_url=base, headers={"Origin": base}, timeout=30) as first, \
                    httpx.Client(base_url=base, headers={"Origin": base}, timeout=30) as second:
                def request(client, method, params=None):
                    return client.post("/api/rpc", json={"v": 1, "id": uuid.uuid4().hex,
                                                       "method": method, "params": params or {}})

                def rpc(client, method, **params):
                    response = request(client, method, params)
                    assert response.status_code == 200, response.json()
                    return response.json()["result"]

                assert first.get("/healthz").json() == {"status": "ok"}
                assert request(first, "workspace.get").status_code == 401
                assert first.post("/api/login", json={"access_code": "wrong"}).status_code == 401
                assert first.post("/api/login", headers={"Origin": "https://evil.test"},
                                  json={"access_code": "test-access-code"}).status_code == 401
                for client in (first, second):
                    assert client.post("/api/login", json={"access_code": "test-access-code"}).status_code == 200
                profile = rpc(first, "provider.list")["active"]
                assert profile["secret_configured"] and "test-server-only-key" not in str(profile)
                # Per-workspace custom provider configuration is allowed and isolated between sessions.
                saved_provider = rpc(first, "provider.config.save", id="primary",
                                     base_url="https://custom.example/v1", model="first-model",
                                     native_schema=True, secret="first-only-key", clear_secret=False)
                assert saved_provider["secret_configured"] and "first-only-key" not in str(saved_provider)
                assert rpc(first, "provider.list")["active"]["model"] == "first-model"
                assert rpc(second, "provider.list")["active"]["model"] == "test-model"
                assert request(first, "project.open", {"_authorized_path": str(tmp_path)}).json()["error"]["code"] == "METHOD_DENIED"
                bad_upload = first.post("/api/grant/project_open", files={"files": ("demo/../escape.html", b"bad")})
                assert bad_upload.status_code == 400

                upload = first.post("/api/grant/project_open", files=[
                    ("files", ("demo/index.html", b"<h1>Student project</h1>")),
                    ("files", ("demo/style.css", b"h1 { color: red; }")),
                ]).json()["result"]
                project = rpc(first, "project.open", location_token=upload["token"])
                pid = project["project_id"]
                assert project["root"] == "/projects/demo"
                assert request(second, "project.files", {"project_id": pid}).json()["error"]["code"] == "PROJECT_NOT_FOUND"
                assert request(first, "project.open", {"location_token": upload["token"]}).status_code == 400
                assert request(first, "terminal.exec", {"project_id": pid, "command": "pwd; whoami"}).json()["error"]["code"] == "TERMINAL_COMMAND_DENIED"
                assert rpc(first, "terminal.exec", project_id=pid, command="pwd")["stdout"] == "/\n"

                preview = rpc(first, "preview.live", project_id=pid)
                page = first.get(preview["url"])
                assert page.status_code == 200 and "Student project" in page.text
                assert "sandbox allow-scripts" in page.headers["Content-Security-Policy"]
                assert first.get(preview["url"].replace(pid, "invalid")).status_code == 404
                file = rpc(first, "file.read", project_id=pid, path="index.html")
                saved = rpc(first, "file.save", project_id=pid, path="index.html", text="<h1>Saved</h1>",
                            base_hash=file["hash"], expected_revision=file["revision"],
                            operation_id=uuid.uuid4().hex, encoding="utf-8")
                assert "Saved" in first.get(preview["url"]).text

                grant = first.post("/api/grant/export", json={}).json()["result"]
                exported = rpc(first, "export.site", project_id=pid, expected_revision=saved["revision"],
                               location_token=grant["token"])
                assert second.get(exported["download_url"]).status_code == 400
                response = first.get(exported["download_url"])
                with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                    assert archive.read("index.html") == b"<h1>Saved</h1>"
                    assert "SOURCE_MANIFEST.json" in archive.namelist()
                assert first.get(exported["download_url"]).status_code == 400
                return first.cookies.get("astep_session"), pid

        try:
            session, pid = await asyncio.to_thread(exercise)
        finally:
            await asyncio.to_thread(server.shutdown)
            await serving
            server.server_close()
            await asyncio.gather(*(workspace.close() for workspace in app.workspaces.values()))

        restarted = WebApplication(tmp_path / "data", tmp_path / "static", "test-access-code", False, "", 3)
        workspace = await restarted.workspace(session)
        try:
            assert workspace.work.read({"project_id": pid, "path": "index.html"})["text"] == "<h1>Saved</h1>"
        finally:
            await workspace.close()

    asyncio.run(run())


def test_classroom_endpoints_degrade_cleanly_when_disabled(tmp_path, monkeypatch):
    from app import web_server

    monkeypatch.setattr(web_server, "classroom_quick", None)
    monkeypatch.setattr(web_server, "classroom_process", None)
    monkeypatch.setattr(web_server, "assistant_task", None)

    async def exercise():
        app = WebApplication(tmp_path / "data", tmp_path / "static", "", False, "", 2)
        session = await app.login("", None)
        workspace = await app.workspace(session)
        try:
            ws_info = await workspace.request(Request(v=1, id="ws-1", method="workspace.get", params={}))
            assert "workspace" in ws_info and ws_info["projects"] == []
            assert app.expired_homes() == []
            with pytest.raises(Fault, match="未启用课堂实验模块"):
                workspace.experiment({"action": "status"})
            with pytest.raises(Fault, match="未启用课堂实验模块"):
                await app.repeat_experiment(session)
        finally:
            await workspace.close()

    asyncio.run(exercise())
