"""P7 Windows 交付、降级容错、版本一致性与验收矩阵核验测试。"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/agent"))

import app.main as main_mod
from app.browser import capture, check_browser_installation
from app.courses import capture_directory, validate_package
from app.git_assist import detect_git, git_status_summary
from app.p5_browser_tools import capture_responsive, run_logic_cases, verify_storage_isolation
from app.p6_release import build_p6_course_package, export_release_bundle, external_adapters_status, release_preflight_check
from app.policy import compile_policy
from app.protocol import Fault, Request
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.storage import Database, MIGRATIONS, SCHEMA_VERSION
from app.workspace import Workspace


def test_missing_browser_directory_degrades_gracefully(monkeypatch, tmp_path):
    missing = tmp_path / "no-such-browsers"
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(missing))

    info = check_browser_installation()
    assert info["ready"] is False
    assert info["reason"] == "missing_directory"
    assert "非浏览器" in info["message"] or "不受影响" in info["message"]

    with pytest.raises(Fault) as cap_err:
        asyncio.run(capture())
    assert cap_err.value.code == "BROWSER_UNAVAILABLE"
    assert cap_err.value.details.get("non_browser_features_available") is True
    assert "Traceback" not in cap_err.value.message

    with pytest.raises(Fault) as resp_err:
        capture_responsive({"index.html": b"<!doctype html><html><body>ok</body></html>"})
    assert resp_err.value.code == "BROWSER_UNAVAILABLE"
    assert resp_err.value.details.get("non_browser_features_available") is True

    with pytest.raises(Fault) as logic_err:
        run_logic_cases("function add(a,b){return a+b;}", [{"call": "add(1,2)", "expected": 3}])
    assert logic_err.value.code == "BROWSER_UNAVAILABLE"

    with pytest.raises(Fault) as stor_err:
        verify_storage_isolation({"index.html": b"<!doctype html><html><body>ok</body></html>"})
    assert stor_err.value.code == "BROWSER_UNAVAILABLE"


def test_corrupted_browser_executable_degrades_without_traceback(monkeypatch, tmp_path):
    browsers_dir = tmp_path / "broken-browsers"
    if os.name == "nt":
        exe = browsers_dir / "chromium-1255" / "chrome-win64" / "chrome.exe"
    else:
        exe = browsers_dir / "chromium-1255" / "chrome-linux" / "chrome"
    exe.parent.mkdir(parents=True)

    # 1) 0 字节损坏文件：预检直接拦截
    exe.write_bytes(b"")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(browsers_dir))
    with pytest.raises(Fault) as empty_err:
        asyncio.run(capture())
    assert empty_err.value.code == "BROWSER_UNAVAILABLE"
    assert "损坏" in empty_err.value.message

    # 2) 非空但非法二进制：worker 启动失败时输出结构化中文错误而非 raw traceback
    exe.write_bytes(b"NOT_A_VALID_EXECUTABLE_BINARY" * 32)
    with pytest.raises(Fault) as corrupt_err:
        asyncio.run(capture())
    assert corrupt_err.value.code == "BROWSER_UNAVAILABLE"
    assert "Traceback" not in corrupt_err.value.message
    assert "不受影响" in corrupt_err.value.message or "仍可使用" in corrupt_err.value.message

    with pytest.raises(Fault) as p5_corrupt:
        capture_responsive({"index.html": b"<!doctype html><html><body>ok</body></html>"})
    assert p5_corrupt.value.code == "BROWSER_UNAVAILABLE"
    assert "Traceback" not in p5_corrupt.value.message
    assert "BrowserType.launch" not in p5_corrupt.value.message


def test_non_browser_features_work_when_browser_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "absent-browsers"))
    work = Workspace(tmp_path / "应用数据-无浏览器", "host-nonce")
    try:
        parent = tmp_path / "我的前端作业"
        exports = tmp_path / "导出站点"
        parent.mkdir()
        exports.mkdir()

        created = work.create({"name": "离线中文项目", "_authorized_path": str(parent), "_host_nonce": "host-nonce"})
        pid = created["project_id"]
        f = work.read({"project_id": pid, "path": "index.html"})
        saved = work.save(
            {
                "project_id": pid,
                "path": "index.html",
                "text": f["text"].replace("你好，前端学习者", "无浏览器模式可编辑导出"),
                "base_hash": f["hash"],
                "expected_revision": created["revision"],
                "operation_id": "op-nobrowser-save-1",
            }
        )
        snap = work.dispatch("snapshot.create", {"project_id": pid, "label": "离线快照"})
        assert snap["snapshot_id"]

        check = release_preflight_check(work, pid)
        assert check["status"] == "pass"

        exported = export_release_bundle(
            work,
            pid,
            expected_revision=saved["revision"],
            authorized_path=str(exports),
            host_nonce="host-nonce",
        )
        assert exported["status"] == "exported"
        dest = Path(exported["destination"])
        assert (dest / "index.html").is_file()
        assert "无浏览器模式可编辑导出" in (dest / "index.html").read_text(encoding="utf-8")

        # 此时调用浏览器预览明确报错但不影响已保存数据
        with pytest.raises(Fault) as err:
            asyncio.run(capture(files=work.preview_data({"project_id": pid})["files"]))
        assert err.value.code == "BROWSER_UNAVAILABLE"
        assert work.read({"project_id": pid, "path": "index.html"})["text"].find("无浏览器模式可编辑导出") >= 0
    finally:
        work.close()


def test_chinese_paths_and_sqlite_v1_to_v7_migration_and_rollback(tmp_path):
    data_dir = tmp_path / "用户目录-张三" / "前端学习智能体"
    data_dir.mkdir(parents=True)
    proj_dir = tmp_path / "桌面项目-李白专题"
    proj_dir.mkdir()
    (proj_dir / "index.html").write_text("<!doctype html><html><body>李白</body></html>", encoding="utf-8")

    db_path = data_dir / "app.sqlite"
    conn = sqlite3.connect(db_path)
    conn.executescript("BEGIN IMMEDIATE;\n" + MIGRATIONS[1] + "\nPRAGMA user_version=1;\nCOMMIT;")
    conn.execute(
        "INSERT INTO projects(id,root,name,created_at,revision,browser_state,blocked) VALUES(?,?,?,?,?,?,?)",
        ("proj-v1", str(proj_dir), "李白中文项目", 1234.0, "rev1", "{}", 0),
    )
    conn.execute("INSERT INTO settings(key,value) VALUES(?,?)", ("workspace", json.dumps({"project_id": "proj-v1"})))
    conn.execute(
        "INSERT INTO snapshots(id,project_id,label,manifest,revision,created_at) VALUES(?,?,?,?,?,?)",
        ("snap-v1", "proj-v1", "v1初始快照", "{}", "rev1", 1234.0),
    )
    conn.commit()
    conn.close()

    # 1) 正常 v1 -> v7 升级并保留备份与历史数据
    work = Workspace(data_dir, "host-nonce")
    try:
        assert work.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        backup = db_path.with_suffix(".before-v1.sqlite")
        assert backup.is_file()
        row = work.db.execute("SELECT name, root FROM projects WHERE id='proj-v1'").fetchone()
        assert row["name"] == "李白中文项目"
        assert row["root"] == str(proj_dir)
        assert work.db.execute("SELECT label FROM snapshots WHERE id='snap-v1'").fetchone()["label"] == "v1初始快照"
    finally:
        work.close()

    # 2) 模拟迁移失败与从备份回滚
    bad_db = tmp_path / "bad_migration.sqlite"
    shutil.copyfile(db_path.with_suffix(".before-v1.sqlite"), bad_db)
    bad_conn = sqlite3.connect(bad_db)
    # 制造与 v7 冲突的触发器/表以诱发第 7 步失败
    bad_conn.execute("CREATE TABLE profiles(corrupt_col INTEGER PRIMARY KEY)")
    bad_conn.commit()
    bad_conn.close()

    with pytest.raises(Fault) as mig_err:
        Database(bad_db)
    assert mig_err.value.code == "MIGRATION_FAILED"
    mig_backup = bad_db.with_suffix(".before-v1.sqlite")
    assert mig_backup.is_file()

    # 恢复原纯净 v1 备份文件验证回滚成功且无文件锁阻塞
    Database.restore_backup(bad_db, db_path.with_suffix(".before-v1.sqlite"))
    check_conn = sqlite3.connect(bad_db)
    try:
        assert check_conn.execute("PRAGMA user_version").fetchone()[0] == 1
        assert check_conn.execute("SELECT name FROM projects WHERE id='proj-v1'").fetchone()[0] == "李白中文项目"
    finally:
        check_conn.close()

    # 3) 更高版本数据库降级保护
    future_db = tmp_path / "future.sqlite"
    fc = sqlite3.connect(future_db)
    fc.execute("PRAGMA user_version=99")
    fc.commit()
    fc.close()
    with pytest.raises(Fault) as new_err:
        Database(future_db)
    assert new_err.value.code == "SCHEMA_TOO_NEW"


def test_no_git_and_offline_no_api_operation(monkeypatch, tmp_path):
    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    work = Workspace(tmp_path / "data", "host-nonce")
    try:
        parent = tmp_path / "无Git项目组"
        parent.mkdir()
        proj = work.create({"name": "无Git离线站", "_authorized_path": str(parent), "_host_nonce": "host-nonce"})
        root = Path(proj["root"])

        det = detect_git(root)
        assert det["git_available"] is False
        assert det["fallback"] == "local_snapshots"
        assert det["local_snapshots_supported"] is True

        summary = git_status_summary(root)
        assert summary["git_available"] is False
        assert summary["fallback"] == "local_snapshots"

        # 无 API / 离线状态下外部适配器诚实为 not_configured
        adapters = external_adapters_status()
        assert all(item["status"] == "not_configured" and item["configured"] is False for item in adapters.values())
        assert work.provider_get()["status"] == "not_configured"

        probe_res = asyncio.run(
            main_mod.dispatch(
                Request(v=1, id="probe-offline", method="provider.probe", params={"_host_nonce": "host-nonce", "_api_key": ""}),
                {},
                work,
            )
        )
        assert probe_res["status"] == "not_configured"
        assert probe_res["real_api_verified"] is False
    finally:
        work.close()


def test_sec01_secret_never_leaks_to_sqlite_events_or_exports(monkeypatch, tmp_path):
    secret_val = "sk-p7-secret-do-not-leak-9876543210"
    work = Workspace(tmp_path / "data", "host-nonce")
    try:
        captured_keys: list[str] = []

        class StubClient(FakeModel):
            def __init__(self, base_url: str, model: str, api_key: str, *, native_schema: bool = True):
                captured_keys.append(api_key)
                super().__init__(
                    [
                        {
                            "summary": "检查并生成第10章发布样式",
                            "changes": [
                                {
                                    "path": "style.css",
                                    "content": "body { color: #203f51; }\n",
                                    "rationale": "安全色值",
                                }
                            ],
                            "handoff": None,
                        }
                    ]
                )

            def close(self) -> None:
                pass

        monkeypatch.setattr(main_mod, "CompatibleChatClient", StubClient)
        work.task_service = TaskService(work)
        work.provider_save(
            {
                "base_url": "https://example.test/v1",
                "model": "offline-test-model",
                "native_schema": True,
                "secret_reference": "windows-credential:primary",
                "_host_nonce": "host-nonce",
            }
        )

        course_dir = tmp_path / "p6-course"
        build_p6_course_package(course_dir)
        installed = work.courses.import_directory({"_authorized_path": str(course_dir), "_host_nonce": "host-nonce"})

        parent = tmp_path / "projects"
        exports = tmp_path / "exports"
        parent.mkdir()
        exports.mkdir()
        proj = work.create({"name": "密钥隔离测试站", "_authorized_path": str(parent), "_host_nonce": "host-nonce"})
        pid = proj["project_id"]

        work.task_service.model = FakeModel([{
            "summary": "先确认发布页面样式",
            "change_plan": {"kind": "code", "instructions": "调整发布样式颜色"},
        }])
        plan = work.task_service.start(pid, installed["installation_id"], "P13", "collaborate",
                                       "design", {"student_request": "如何调整发布样式？"})
        assert plan["status"] == "completed"
        # 通过 task_dispatch 注入临时密钥但不落盘
        res = main_mod.task_dispatch(
            "task.start",
            {
                "project_id": pid,
                "installation_id": installed["installation_id"],
                "assignment_id": "P13",
                "mode": "collaborate",
                "intent": "generate",
                "source_run_id": plan["run_id"],
                "decisions": {"p13.columns": "保留诗人年表与作品两栏", "p13.release_version": "当前快照"},
                "_api_key": secret_val,
                "_host_nonce": "host-nonce",
            },
            work,
        )
        assert captured_keys == [secret_val]
        assert res["status"] == "waiting_apply"

        # 确认 SQLite 全库导出的文本、events、runs、导出目录都不含真实密钥
        dump_text = "\n".join(work.db.iterdump())
        assert secret_val not in dump_text

        exported = export_release_bundle(
            work,
            pid,
            expected_revision=proj["revision"],
            authorized_path=str(exports),
            host_nonce="host-nonce",
        )
        dest = Path(exported["destination"])
        for artifact in dest.rglob("*"):
            if artifact.is_file():
                assert secret_val not in artifact.read_text(encoding="utf-8", errors="ignore")

        # 若学生自己在代码里写入密钥，导出会被 SENSITIVE_EXPORT_BLOCKED 拦截
        f = work.read({"project_id": pid, "path": "main.js"})
        saved = work.save(
            {
                "project_id": pid,
                "path": "main.js",
                "text": f'const token = "{secret_val}";\n',
                "base_hash": f["hash"],
                "expected_revision": proj["revision"],
                "operation_id": "op-leak-block-1",
            }
        )
        with pytest.raises(Fault) as sec_err:
            export_release_bundle(
                work,
                pid,
                expected_revision=saved["revision"],
                authorized_path=str(exports),
                host_nonce="host-nonce",
            )
        assert sec_err.value.code == "SENSITIVE_EXPORT_BLOCKED"
    finally:
        work.close()


def test_version_alignment_nsis_and_course_package_integrity(tmp_path):
    root_pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    desktop_pkg = json.loads((ROOT / "apps/desktop/package.json").read_text(encoding="utf-8"))
    tauri_conf = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    cargo_toml = (ROOT / "apps/desktop/src-tauri/Cargo.toml").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    capability = json.loads((ROOT / "apps/desktop/src-tauri/capabilities/workbench.json").read_text(encoding="utf-8"))

    assert root_pkg["version"] == "0.3.0"
    assert desktop_pkg["version"] == "0.3.0"
    assert tauri_conf["version"] == "0.3.0"
    assert 'version = "0.3.0"' in cargo_toml
    assert 'version = "0.3.0"' in pyproject

    # NSIS 安装与卸载默认保留用户项目/AppData
    nsis_cfg = tauri_conf["bundle"]["windows"]["nsis"]
    assert nsis_cfg["installMode"] == "currentUser"
    assert "SimpChinese" in nsis_cfg["languages"]
    assert not list((ROOT / "apps/desktop/src-tauri").glob("*.nsi"))

    # Tauri capability 仅允许监听事件，不开放 shell/fs/http
    assert set(capability["permissions"]) == {"core:event:allow-listen", "core:event:allow-unlisten"}

    # 原教材课程包完好 + P6 全十章十三项目试行包可完整编译
    raw_files = capture_directory(ROOT / "courses/frontend/package")
    manifest, _ = validate_package(raw_files)
    assert manifest.course_id == "frontend.textbook"

    p6_pkg = tmp_path / "p6-full"
    build_p6_course_package(p6_pkg)
    p6_files = capture_directory(p6_pkg)
    p6_manifest, p6_payload = validate_package(p6_files)
    assert len(p6_payload["chapters"]) == 10
    assert len(p6_payload["assignments"]) == 13
    policy_hashes = {
        pol["chapter_id"]: compile_policy(pol, course_version=p6_manifest.course_version).hash
        for pol in p6_payload["policies"]
    }
    assert len(policy_hashes) == 10
    assert len(set(policy_hashes.values())) == 10


def _read_rgba_png_pixel(raw: bytes, x: int, y: int) -> tuple[int, int, int, int]:
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    ihdr = None
    idat = bytearray()
    while pos < len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", data)
        elif ctype == b"IDAT":
            idat.extend(data)
        elif ctype == b"IEND":
            break
    assert ihdr is not None
    w, h, bit_depth, color_type, _, _, interlace = ihdr
    assert bit_depth == 8 and color_type == 6 and interlace == 0
    decompressed = zlib.decompress(bytes(idat))
    bpp = 4
    stride = w * bpp
    rows: list[bytearray] = []
    for row_idx in range(h):
        ftype = decompressed[row_idx * (stride + 1)]
        row = bytearray(decompressed[row_idx * (stride + 1) + 1 : (row_idx + 1) * (stride + 1)])
        prev = rows[row_idx - 1] if row_idx > 0 else bytearray(stride)
        if ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        rows.append(row)
    off = x * bpp
    r, g, b, a = rows[y][off : off + bpp]
    return (r, g, b, a)


def test_desktop_window_workarea_defaults_and_light_icon_config():
    tauri_conf = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    win = tauri_conf["app"]["windows"][0]
    assert win["width"] == 1200
    assert win["height"] == 700
    assert win["height"] <= 720
    assert win["minHeight"] == 600
    assert win["center"] is True

    bundle = tauri_conf["bundle"]
    assert "icons/icon.ico" in bundle["icon"]
    assert bundle["windows"]["nsis"]["installerIcon"] == "icons/icon.ico"

    icons_dir = ROOT / "apps/desktop/src-tauri/icons"
    ico_bytes = (icons_dir / "icon.ico").read_bytes()
    assert len(ico_bytes) != 11278
    reserved, img_type, count = struct.unpack_from("<HHH", ico_bytes, 0)
    assert reserved == 0 and img_type == 1 and count >= 4

    png_256 = None
    for idx in range(count):
        w, h, _, _, _, _, size, offset = struct.unpack_from("<BBBBHHII", ico_bytes, 6 + idx * 16)
        if (w or 256) == 256 and (h or 256) == 256:
            png_256 = ico_bytes[offset : offset + size]
            break
    assert png_256 is not None
    assert _read_rgba_png_pixel(png_256, 0, 0)[3] == 0
    assert _read_rgba_png_pixel(png_256, 40, 40) == (245, 247, 255, 255)

    png_128 = (icons_dir / "128x128.png").read_bytes()
    assert _read_rgba_png_pixel(png_128, 20, 20) == (245, 247, 255, 255)
