"""Verify the packaged PyInstaller `fla-agent.exe` end-to-end over real stdio JSONL v1."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT.parent / "monitor" / "reports" / "desktop-runs"
if not (ROOT.parent / "monitor" / "server.py").is_file():
    REPORTS = ROOT / "artifacts" / "reports"


def run_sidecar_session(exe: Path, data_dir: Path, browsers_dir: Path, projects_dir: Path) -> dict[str, object]:
    env = os.environ.copy()
    env.update(
        FLA_DATA_DIR=str(data_dir),
        FLA_HOST_NONCE="p7-packaged-nonce",
        PLAYWRIGHT_BROWSERS_PATH=str(browsers_dir),
    )
    proc = subprocess.Popen(
        [str(exe)],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    assert proc.stdin and proc.stdout and proc.stderr

    def call(method: str, params: dict | None = None, *, expect_error: str | None = None):
        req_id = uuid.uuid4().hex
        proc.stdin.write(json.dumps({"v": 1, "id": req_id, "method": method, "params": params or {}}, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            assert line, f"Packaged sidecar exited unexpectedly on {method}"
            msg = json.loads(line)
            if "event" in msg:
                continue
            assert msg["id"] == req_id
            if expect_error:
                assert msg["error"]["code"] == expect_error, msg
                return msg["error"]
            assert "error" not in msg, msg
            return msg["result"]

    try:
        health = call("system.health")
        assert health["protocol_version"] == 1
        assert health["backend_version"] == "0.3.0"
        assert health["schema_version"] == 9
        assert health["fts5"] is True

        proj = call(
            "project.create",
            {"name": "随包中文项目", "_authorized_path": str(projects_dir), "_host_nonce": "p7-packaged-nonce"},
        )
        pid = proj["project_id"]

        preview = call("preview.capture", {"project_id": pid, "entry": "index.html", "test_mode": False})
        assert preview["status"] == "pass"
        assert base64.b64decode(preview["png_base64"]).startswith(b"\x89PNG")

        resp = call("preview.responsive", {"project_id": pid, "entry": "index.html"})
        assert resp["status"] == "pass" and resp["all_no_overflow"] is True

        main_js = call("file.read", {"project_id": pid, "path": "main.js"})
        saved = call(
            "file.save",
            {
                "project_id": pid,
                "path": "main.js",
                "text": "function add(a, b) { return a + b; }\n",
                "base_hash": main_js["hash"],
                "expected_revision": main_js["revision"],
                "operation_id": "packaged-save-1",
            },
        )
        logic = call(
            "logic.run_cases",
            {"project_id": pid, "path": "main.js", "cases": [{"name": "sum", "call": "add(2, 3)", "expected": 5}]},
        )
        assert logic["status"] == "pass" and logic["passed"] == 1

        mem = call("memory.list")
        assert mem["memory_enabled"] is True
        adapters = call("release.adapters")
        assert all(item["status"] == "not_configured" for item in adapters.values())

        # 验证缺失浏览器目录时的打包端降级提示（不崩、不影响快照）
        broken_env_proj = call("snapshot.create", {"project_id": pid, "label": "随包验证快照"})
        assert broken_env_proj["snapshot_id"]

        shutdown = call("system.shutdown")
        assert shutdown["shutdown"] is True
        assert proc.wait(timeout=5) == 0
        stderr_text = proc.stderr.read()
        assert stderr_text == "", stderr_text
        return {
            "status": "pass",
            "backend_version": health["backend_version"],
            "schema_version": health["schema_version"],
            "browser_version": preview.get("browser_version"),
            "responsive_viewports": len(resp.get("viewports", [])),
            "logic_passed": logic["passed"],
            "revision": saved["revision"],
        }
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def run_degraded_browser_check(exe: Path, data_dir: Path, projects_dir: Path) -> dict[str, object]:
    env = os.environ.copy()
    env.update(
        FLA_DATA_DIR=str(data_dir),
        FLA_HOST_NONCE="p7-degraded-nonce",
        PLAYWRIGHT_BROWSERS_PATH=str(data_dir / "no-browsers"),
    )
    proc = subprocess.Popen(
        [str(exe)],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    assert proc.stdin and proc.stdout and proc.stderr

    def call(method: str, params: dict | None = None):
        req_id = uuid.uuid4().hex
        proc.stdin.write(json.dumps({"v": 1, "id": req_id, "method": method, "params": params or {}}, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            assert line
            msg = json.loads(line)
            if "event" in msg:
                continue
            assert msg["id"] == req_id
            return msg

    try:
        assert "result" in call("system.health")
        proj = call(
            "project.create",
            {"name": "降级随包测试", "_authorized_path": str(projects_dir), "_host_nonce": "p7-degraded-nonce"},
        )["result"]
        err_msg = call("preview.capture", {"project_id": proj["project_id"], "entry": "index.html", "test_mode": False})
        assert err_msg["error"]["code"] == "BROWSER_UNAVAILABLE", err_msg
        assert "不受影响" in err_msg["error"]["message"]
        snap = call("snapshot.create", {"project_id": proj["project_id"], "label": "降级仍可快照"})
        assert "result" in snap
        assert call("system.shutdown")["result"]["shutdown"] is True
        assert proc.wait(timeout=5) == 0
        assert proc.stderr.read() == ""
        return {"degraded_code": err_msg["error"]["code"], "snapshot_still_works": True}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def main() -> None:
    exe = Path(os.environ.get("FLA_TEST_SIDECAR", ROOT / "apps/desktop/src-tauri/resources/agent/fla-agent.exe"))
    browsers = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", ROOT / "apps/desktop/src-tauri/resources/browsers"))
    if not exe.is_file():
        raise FileNotFoundError(f"Packaged sidecar not found: {exe}")
    with tempfile.TemporaryDirectory(prefix="fla-p7-packaged-") as tmp:
        base = Path(tmp)
        projects = base / "中文项目"
        projects.mkdir()
        projects2 = base / "中文项目2"
        projects2.mkdir()
        normal = run_sidecar_session(exe, base / "data", browsers, projects)
        degraded = run_degraded_browser_check(exe, base / "data-degraded", projects2)
        summary = {"exe": str(exe), "normal": normal, "degraded": degraded}
        smoke_out = REPORTS / "p7-packaged-smoke.json"
        smoke_out.parent.mkdir(parents=True, exist_ok=True)
        smoke_out.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
