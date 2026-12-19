"""工作台重构专项测试：内置知识库自动装配、13角色调度、实时预览服务、外部编辑器与资源管理器。"""
from __future__ import annotations

import asyncio
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/agent"))

import app.curriculum as curr_mod
import app.main as main_mod
from app.protocol import Fault, Request
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.workspace import Workspace


def _call(work: Workspace, method: str, params: dict | None = None):
    req_id = "wb-" + method.replace(".", "_")
    return asyncio.run(main_mod.dispatch(Request(v=1, id=req_id, method=method, params=params or {}), {}, work))


@pytest.fixture
def desk(tmp_path):
    (tmp_path / "projects").mkdir()
    work = Workspace(tmp_path / "data", "host-wb")
    work.task_service = TaskService(work)
    project = work.create({"name": "工作台测试站", "_authorized_path": str(tmp_path / "projects"), "_host_nonce": "host-wb"})
    try:
        yield work, project, tmp_path
    finally:
        work.close()


def test_health_advertises_new_workbench_methods(desk):
    work, _, _ = desk
    health = _call(work, "system.health")
    for m in (
        "curriculum.bootstrap",
        "curriculum.init_starter",
        "curriculum.open_sandbox",
        "project.close",
        "preview.live",
        "workspace.tools.get",
        "workspace.tools.save",
        "workspace.open_external",
    ):
        assert m in health["capabilities"], m


def test_curriculum_bootstrap_and_fallback_package(desk, monkeypatch, tmp_path):
    work, _, _ = desk
    info = _call(work, "curriculum.bootstrap")
    assert info["indexed"] is True
    assert len(info["chapters"]) == 10
    assert len(info["assignments"]) == 13
    assert len(info["roles"]) == 13
    assert {r["id"] for r in info["roles"]} == {
        "environment",
        "semantic",
        "visual",
        "layout",
        "motion",
        "logic",
        "dom",
        "interaction",
        "responsive",
        "release",
        "tutor",
        "review",
        "asset",
    }

    # 第二次调用幂等
    second = _call(work, "curriculum.bootstrap")
    assert second["installation_id"] == info["installation_id"]

    # 模拟独立打包环境找不到 courses/frontend/package 原稿时，兜底生成器依然能成功安装并索引
    monkeypatch.setattr(curr_mod, "resolve_source_package", lambda: None)
    work2 = Workspace(tmp_path / "data-fallback", "host-fb")
    try:
        fb = curr_mod.ensure_builtin_curriculum(work2)
        assert fb["indexed"] is True
        assert len(fb["chapters"]) == 10
        assert len(fb["assignments"]) == 13
        assert len(fb["roles"]) == 13
    finally:
        work2.close()


def test_init_starter_loads_templates_and_creates_safety_snapshot(desk):
    work, project, _ = desk
    res = _call(
        work,
        "curriculum.init_starter",
        {
            "project_id": project["project_id"],
            "assignment_id": "P08",
            "expected_revision": project["revision"],
        },
    )
    assert res["status"] == "applied"
    assert "reduced-motion.css" in res["paths"]
    assert "reduced-motion.css" in res["protected_files"]
    assert res["protected_files"] == sorted(res["protected_files"])

    files = _call(work, "project.files", {"project_id": project["project_id"]})
    paths = {f["path"] for f in files["files"]}
    assert {"index.html", "reduced-motion.css", "css/index.css", "css/main.css"} <= paths

    snaps = _call(work, "snapshot.list", {"project_id": project["project_id"]})["snapshots"]
    assert any("载入章节项目模板" in s["label"] for s in snaps)

    # 过期 revision 被拦截
    with pytest.raises(Fault) as conflict:
        _call(
            work,
            "curriculum.init_starter",
            {
                "project_id": project["project_id"],
                "assignment_id": "P04",
                "expected_revision": project["revision"],
            },
        )
    assert conflict.value.code == "REVISION_CONFLICT"


def test_live_preview_server_serves_html_hot_reload_and_blocks_traversal(desk):
    work, project, _ = desk
    info = _call(work, "preview.live", {"project_id": project["project_id"], "entry": "index.html"})
    assert info["origin"].startswith("http://127.0.0.1:")
    assert info["entry"] == "index.html"
    assert "index.html" in info["entries"]

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(info["url"], timeout=3) as resp:
        assert resp.status == 200
        html = resp.read().decode("utf-8")
        assert "你好，前端学习者" in html
        assert 'data-fla-live="1"' in html
        assert "/__fla_revision/" in html

    rev_url = f"{info['origin']}/__fla_revision/{project['project_id']}"
    with opener.open(rev_url, timeout=3) as r1:
        fp1 = json.loads(r1.read().decode("utf-8"))["revision"]

    # 模拟外部编辑器保存文件后，实时预览直接反映新内容与新指纹
    Path(project["root"], "index.html").write_text(
        "<!doctype html><html><body><h1>外置编辑器已保存</h1></body></html>",
        encoding="utf-8",
    )
    with opener.open(info["url"], timeout=3) as resp2:
        assert "外置编辑器已保存" in resp2.read().decode("utf-8")
    with opener.open(rev_url, timeout=3) as r2:
        fp2 = json.loads(r2.read().decode("utf-8"))["revision"]
    assert fp2 != fp1

    # 路径穿越被拒绝
    req = urllib.request.Request(f"{info['origin']}/p/{project['project_id']}/../../secret.txt")
    with pytest.raises(urllib.error.HTTPError) as http_err:
        opener.open(req, timeout=3)
    assert http_err.value.code in {403, 404}


def test_external_tools_config_and_launch_for_explorer_editor_browser(desk, monkeypatch, tmp_path):
    work, project, _ = desk
    fake_editor = tmp_path / ("my-editor.exe" if sys.platform == "win32" else "my-editor")
    fake_editor.write_text("stub", encoding="utf-8")
    fake_browser = tmp_path / ("my-browser.exe" if sys.platform == "win32" else "my-browser")
    fake_browser.write_text("stub", encoding="utf-8")

    saved = _call(
        work,
        "workspace.tools.save",
        {
            "editor_preset": "custom",
            "editor_path": str(fake_editor),
            "preview_mode": "external_custom",
            "browser_path": str(fake_browser),
        },
    )
    assert saved["editor_preset"] == "custom"
    assert saved["editor_path"] == str(fake_editor.resolve())
    assert saved["preview_mode"] == "external_custom"

    launched: list[list[str]] = []
    monkeypatch.setattr(curr_mod, "_spawn_detached", lambda argv: launched.append(list(argv)))

    exp = _call(
        work,
        "workspace.open_external",
        {"target": "explorer", "project_id": project["project_id"], "path": "index.html"},
    )
    assert exp["opened"] is True
    assert launched[-1][0] in {"explorer.exe", "xdg-open"}

    ed = _call(
        work,
        "workspace.open_external",
        {"target": "editor", "project_id": project["project_id"], "path": "styles.css"},
    )
    assert ed["opened"] is True
    assert launched[-1][0] == str(fake_editor.resolve())
    assert launched[-1][1].endswith("styles.css")

    br = _call(
        work,
        "workspace.open_external",
        {"target": "browser", "project_id": project["project_id"], "entry": "index.html"},
    )
    assert br["opened"] is True
    assert br["url"].startswith("http://127.0.0.1:")
    assert launched[-1] == [str(fake_browser.resolve()), br["url"]]

    # 系统默认浏览器分支
    _call(
        work,
        "workspace.tools.save",
        {
            "editor_preset": "auto",
            "editor_path": "",
            "preview_mode": "external_default",
            "browser_path": "",
        },
    )
    opened_urls: list[str] = []
    monkeypatch.setattr(curr_mod.webbrowser, "open", lambda u: opened_urls.append(u) or True)
    br_default = _call(
        work,
        "workspace.open_external",
        {"target": "browser", "project_id": project["project_id"], "entry": "index.html"},
    )
    assert br_default["executable"] == "system_default"
    assert opened_urls == [br_default["url"]]


def test_multi_role_preferred_role_and_ai_section_scene(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")

    # 1) 在 AI 小节场景下指定跨章导师角色 tutor 进行只读诊断：不阻塞于项目决策问卷
    diag_payload = {
        "summary": "导师诊断：当前页面结构清晰，可补充语义化 header。",
        "findings": [
            {"code": "SEMANTIC_TIP", "message": "建议使用 header 包裹主标题", "path": "index.html", "line": 3, "hint": "添加 <header>"}
        ],
        "suggestions": ["先梳理网页四要素，再补齐结构标签"],
    }
    model = FakeModel([diag_payload])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    res = service.start(
        project["project_id"],
        curr["installation_id"],
        "P04",
        "collaborate",
        "diagnose",
        decisions={"preferred_role": "tutor", "scene": "ai_section", "chapter_id": "ch03", "student_request": "帮我诊断"},
    )
    assert res["status"] == "completed"
    assert res["role_id"] == "tutor"
    assert res["role_title"] == "答疑导师"
    assert "答疑导师" in model.calls[0]["messages"][0]["content"]

    status = service.status(res["run_id"])
    assert status["role_id"] == "tutor"
    assert status["role_title"] == "答疑导师"

    # 2) 在章末项目模式下不传 ai_section，依然触发项目决策点
    proj_run = service.start(
        project["project_id"],
        curr["installation_id"],
        "P04",
        "collaborate",
        "generate",
        decisions={"preferred_role": "visual", "scene": "project"},
    )
    assert proj_run["status"] == "waiting_student"
    assert proj_run["role_id"] == "visual"
    assert proj_run["role_title"] == "视觉设计"


def test_loopback_http_provider_allowed_and_remote_http_denied(desk):
    import httpx
    from app.providers import is_allowed_provider_url, probe
    from app.runtime.model import CompatibleChatClient

    work, _, _ = desk

    assert is_allowed_provider_url("https://example.com/v1") == (True, False)
    assert is_allowed_provider_url("http://127.0.0.1:8045/v1") == (True, True)
    assert is_allowed_provider_url("http://localhost:8045/v1") == (True, True)
    assert is_allowed_provider_url("http://remote.example.com/v1") == (False, False)
    assert is_allowed_provider_url("http://u:p@127.0.0.1:8045/v1")[0] is False

    saved = work.provider_save(
        {
            "base_url": "http://127.0.0.1:8045/v1",
            "model": "gemini-3.8-flash",
            "native_schema": True,
            "_host_nonce": "host-wb",
        }
    )
    assert saved["base_url"] == "http://127.0.0.1:8045/v1"
    assert saved["model"] == "gemini-3.8-flash"

    with pytest.raises(Fault) as err:
        work.provider_save(
            {
                "base_url": "http://remote.invalid/v1",
                "model": "m",
                "native_schema": True,
                "_host_nonce": "host-wb",
            }
        )
    assert err.value.code == "PROVIDER_CONFIG"

    captured_body: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(req.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '```json\n{"status":"ok","message":"本地服务连通"}\n```'}}]},
        )

    probe_res = asyncio.run(
        probe(
            "http://127.0.0.1:8045/v1",
            "gemini-3.8-flash",
            "sk-local-test",
            native_schema=True,
            transport=httpx.MockTransport(handler),
        )
    )
    assert probe_res["status"] == "ok"
    assert probe_res["result"]["message"] == "本地服务连通"
    assert captured_body["max_tokens"] == 1024

    client = CompatibleChatClient(
        "http://127.0.0.1:8045/v1",
        "gemini-3.8-flash",
        "sk-local-test",
        transport=httpx.MockTransport(handler),
    )
    try:
        out = client.complete([{"role": "user", "content": "hi"}])
        assert out["status"] == "ok"
    finally:
        client.close()

    with pytest.raises(ValueError):
        CompatibleChatClient("http://remote.invalid/v1", "gemini-3.8-flash")


def test_ch01_environment_role_git_capabilities_and_context(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")

    assert len(curr["roles"]) == 13
    assert all(r.get("icon") and r.get("accent") for r in curr["roles"])

    ch01 = next(c for c in curr["chapters"] if c["chapter_id"] == "ch01")
    prompt_labels = [p["label"] for p in ch01["ai_section"]["prompts"]]
    assert any("Git" in lbl for lbl in prompt_labels)

    spec_payload = {
        "summary": "已检查当前项目 git_status，并整理 Git 仓库初始化与命令步骤。",
        "knowledge_ids": ["ch01.4_2_and_1_6.git_archive"],
        "layout_notes": ["web-course 仓库下规划 docs/ 学习档案目录"],
        "visual_notes": [],
        "constraints": ["配置 user.name / user.email 与 .gitignore，不提交临时目录或凭据"],
    }
    model = FakeModel([spec_payload])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    res = service.start(
        project["project_id"],
        curr["installation_id"],
        "P01",
        "collaborate",
        "design",
        decisions={
            "preferred_role": "environment",
            "scene": "ai_section",
            "chapter_id": "ch01",
            "student_request": "请帮我配置 Git 环境并列出常用命令",
        },
    )
    assert res["status"] == "completed"
    assert res["role_id"] == "environment"

    sys_prompt = model.calls[0]["messages"][0]["content"]
    user_prompt = model.calls[0]["messages"][1]["content"]
    assert "git config" in sys_prompt
    assert ".gitignore" in sys_prompt
    assert "git_status" in user_prompt
    assert "fallback" in user_prompt


def test_independent_sandboxes_preview_isolation_and_close_project(desk):
    work, base_project, _ = desk

    # 1. 打开 P08 独立沙盒，再打开 P10 独立沙盒：目录、project_id、文件完全隔离不叠加
    sb8 = _call(work, "curriculum.open_sandbox", {"assignment_id": "P08", "reset": False})
    assert sb8["status"] == "created"
    p8 = sb8["project"]
    p8_paths = {f["path"] for f in p8["files"]}
    assert "reduced-motion.css" in p8_paths
    assert "bridge.js" not in p8_paths

    sb10 = _call(work, "curriculum.open_sandbox", {"assignment_id": "P10", "reset": False})
    assert sb10["status"] == "created"
    p10 = sb10["project"]
    assert p10["project_id"] != p8["project_id"]
    assert Path(p10["root"]) != Path(p8["root"])
    p10_paths = {f["path"] for f in p10["files"]}
    assert "bridge.js" in p10_paths
    assert "reduced-motion.css" not in p10_paths

    # 2. 再次打开 P08 不会覆盖已有改动；在 P08 添加额外文件后 reset=True 会清理残留并保留快照
    extra = _call(
        work,
        "file.save",
        {
            "project_id": p8["project_id"],
            "path": "extra.js",
            "text": "// extra",
            "base_hash": None,
            "expected_revision": p8["revision"],
            "operation_id": "op-extra-p08",
            "encoding": "utf-8",
        },
    )
    assert extra["revision"] != p8["revision"]

    reopened = _call(work, "curriculum.open_sandbox", {"assignment_id": "P08", "reset": False})
    assert reopened["status"] == "opened"
    assert any(f["path"] == "extra.js" for f in reopened["project"]["files"])

    reset_res = _call(work, "curriculum.open_sandbox", {"assignment_id": "P08", "reset": True})
    assert reset_res["status"] == "reset"
    reset_paths = {f["path"] for f in reset_res["project"]["files"]}
    assert "extra.js" not in reset_paths
    assert "reduced-motion.css" in reset_paths
    snaps = _call(work, "snapshot.list", {"project_id": p8["project_id"]})["snapshots"]
    assert any("重置章节项目沙盒" in s["label"] for s in snaps)

    # 3. 实时预览服务器按项目分端口同源隔离（避免 localStorage 跨项目串用）
    prev_base = _call(work, "preview.live", {"project_id": base_project["project_id"], "entry": "index.html"})
    prev_p8 = _call(work, "preview.live", {"project_id": p8["project_id"], "entry": "index.html"})
    prev_p10 = _call(work, "preview.live", {"project_id": p10["project_id"], "entry": "index.html"})
    assert len({prev_base["origin"], prev_p8["origin"], prev_p10["origin"]}) == 3

    # 4. 关闭项目清除当前激活工作区记录，且保留已登记项目列表
    closed = _call(work, "project.close", {})
    assert closed["closed"] is True
    ws = _call(work, "workspace.get", {})
    assert ws["workspace"] is None
    assert len(ws["projects"]) >= 3


def test_diagnose_and_design_skip_assignment_decisions_for_git_check(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")

    diag_payload = {
        "summary": "已检查 git_status：本地未初始化仓库或处于快照降级模式，可按提示检查 git config。",
        "findings": [],
        "suggestions": ["运行 git config --list 核对 user.name 与 user.email"],
    }
    model = FakeModel([diag_payload])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    # 在 P01 项目场景下提问 Git 配置（diagnose），不应被 P01 的配图路径决策题阻塞
    res = service.start(
        project["project_id"],
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={
            "preferred_role": "environment",
            "scene": "project",
            "chapter_id": "ch01",
            "student_request": "git配置好了吗",
        },
    )
    assert res["status"] == "completed"
    assert res["role_id"] == "environment"


def test_proposal_and_snapshot_diff_include_before_and_after(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")
    pid = project["project_id"]

    orig_html = work.read({"project_id": pid, "path": "index.html"})["text"]
    snap = work.snapshot(pid, "对比基线快照")

    # 修改文件并对比快照：返回 before（当前文件）、after（快照文件）与 unified diff
    work.save(
        {
            "project_id": pid,
            "path": "index.html",
            "text": "<!doctype html><html><body><h1>已修改标题</h1></body></html>\n",
            "base_hash": work.read({"project_id": pid, "path": "index.html"})["hash"],
            "expected_revision": work.files(pid)["revision"],
            "operation_id": "op-sbs-snap-diff",
        }
    )
    snap_diff = work.diff({"project_id": pid, "snapshot_id": snap["snapshot_id"]})
    html_item = next(f for f in snap_diff["files"] if f["path"] == "index.html")
    assert html_item["kind"] == "update"
    assert html_item["binary"] is False
    assert "已修改标题" in html_item["before"]
    assert html_item["after"] == orig_html
    assert "@@" in html_item["diff"]

    # AI 修改提案：同时验证 update 与 create 文件的 before / after
    proposal_payload = {
        "summary": "更新首页标题并新建说明页",
        "changes": [
            {
                "path": "index.html",
                "content": "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>新标题</title></head><body><h1>新标题</h1></body></html>\n",
                "rationale": "更新主标题",
            },
            {
                "path": "about.html",
                "content": "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>关于</title></head><body><p>简介</p></body></html>\n",
                "rationale": "新增关于页",
            },
        ],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([proposal_payload]), policy=None)
    work.task_service = service
    started = service.start(
        pid,
        curr["installation_id"],
        "P02",
        "collaborate",
        "generate",
        decisions={"preferred_role": "semantic", "scene": "ai_section", "chapter_id": "ch02"},
    )
    assert started["status"] == "waiting_apply"
    prop = service.proposal(started["run_id"])
    by_path = {d["path"]: d for d in prop["diff"]}

    assert by_path["index.html"]["kind"] == "update"
    assert "已修改标题" in by_path["index.html"]["before"]
    assert "新标题" in by_path["index.html"]["after"]
    assert "@@" in by_path["index.html"]["diff"]

    assert by_path["about.html"]["kind"] == "create"
    assert by_path["about.html"]["before"] == ""
    assert "关于" in by_path["about.html"]["after"]


def test_chat_always_carries_context_automatically_and_ui_removes_optional_toggle(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")
    pid = project["project_id"]

    turn1 = {
        "summary": "已确认项目尚未初始化 Git 仓库，建议先执行 git init。",
        "findings": [],
        "suggestions": ["git init"],
    }
    turn2 = {
        "summary": "结合上一轮建议，接下来可创建 .gitignore 并执行首次提交。",
        "findings": [],
        "suggestions": ["git add . && git commit -m 'init'"],
    }
    turn3 = {
        "summary": "新对话独立诊断完成。",
        "findings": [],
        "suggestions": [],
    }
    model = FakeModel([turn1, turn2, turn3])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    # 第 1 轮对话
    r1 = service.start(
        pid,
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={
            "preferred_role": "environment",
            "scene": "project",
            "chapter_id": "ch01",
            "student_request": "帮我看看当前 Git 状态",
        },
    )
    assert r1["status"] == "completed"

    # 第 2 轮对话：即使前端未手动传 conversation_context，后端也必须自动携带上一轮对话上下文
    r2 = service.start(
        pid,
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={
            "preferred_role": "environment",
            "scene": "project",
            "chapter_id": "ch01",
            "student_request": "那下一步我该执行什么命令？",
        },
    )
    assert r2["status"] == "completed"
    second_user_msg = model.calls[1]["messages"][1]["content"]
    assert "此前多轮对话上下文" in second_user_msg
    assert "帮我看看当前 Git 状态" in second_user_msg
    assert "git init" in second_user_msg

    # 点击「新对话」（fresh_conversation="1"）时清空历史上下文开启新会话
    r3 = service.start(
        pid,
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={
            "preferred_role": "environment",
            "scene": "project",
            "chapter_id": "ch01",
            "fresh_conversation": "1",
            "student_request": "重新开始检查页面结构",
        },
    )
    assert r3["status"] == "completed"
    third_user_msg = model.calls[2]["messages"][1]["content"]
    assert "帮我看看当前 Git 状态" not in third_user_msg

    # 静态校验前端源码：已移除「衔接上次…结果」可选开关，且具备左右栏红蓝 Diff 视图
    agent_tsx = (ROOT / "apps/desktop/src/agent.tsx").read_text(encoding="utf-8")
    main_tsx = (ROOT / "apps/desktop/src/main.tsx").read_text(encoding="utf-8")
    style_css = (ROOT / "apps/desktop/src/style.css").read_text(encoding="utf-8")
    assert "衔接上次" not in agent_tsx
    assert "continueContext" not in agent_tsx
    assert "sbs-diff-shell" in main_tsx
    assert "原代码" in main_tsx
    assert "--diff-del-bg" in style_css
    assert "--diff-add-bg" in style_css


def test_fallback_starters_pass_policy_and_policy_self_repair(desk, monkeypatch, tmp_path):
    work, project, _ = desk
    monkeypatch.setattr(curr_mod, "resolve_source_package", lambda: None)
    monkeypatch.setattr(curr_mod, "resolve_starters_root", lambda: None)

    fb_data = tmp_path / "data-fb-check"
    work_fb = Workspace(fb_data, "host-fb-check")
    try:
        work_fb.task_service = TaskService(work_fb)
        fb = curr_mod.ensure_builtin_curriculum(work_fb)
        inst_id = fb["installation_id"]
        for aid in ("P01", "P10", "P11"):
            assignment, starter_bytes = curr_mod._load_assignment_starter(work_fb, aid)
            pol = work_fb.task_service._resolve_policy(inst_id, aid)
            unprotected = {
                k: v
                for k, v in starter_bytes.items()
                if k not in (assignment.get("protected_files") or [])
            }
            verdict = pol.judge_change_set(unprotected)
            assert verdict.status == "pass", (aid, verdict.as_dict())
    finally:
        work_fb.close()

    # _inject_live_reload 自动挂载 style.css / bridge.js / app.js
    preview_root = tmp_path / "preview-inject"
    preview_root.mkdir()
    (preview_root / "style.css").write_text("body { color: #111; }\n", encoding="utf-8")
    (preview_root / "bridge.js").write_text("// bridge\n", encoding="utf-8")
    (preview_root / "app.js").write_text("// app\n", encoding="utf-8")
    raw_html = b"<!doctype html><html><head><title>t</title></head><body><h1>hi</h1></body></html>"
    injected = curr_mod._inject_live_reload(raw_html, project["project_id"], preview_root).decode("utf-8")
    assert '<link rel="stylesheet" href="style.css">' in injected
    assert '<script src="bridge.js"></script>' in injected
    assert '<script src="app.js"></script>' in injected
    assert 'data-fla-live="1"' in injected

    # 真实模型（无 .remaining 属性）触发 validate_policy 违规时，写入 feedback 并自修复至 waiting_apply
    curr = _call(work, "curriculum.bootstrap")

    class _RepairingClient:
        def __init__(self) -> None:
            self.calls: list[list[dict[str, str]]] = []

        def complete(self, messages, schema=None):
            self.calls.append(messages)
            if len(self.calls) == 1:
                return {
                    "summary": "第1次尝试使用了未开放的 display: grid",
                    "changes": [
                        {
                            "path": "style.css",
                            "content": "body { display: grid; color: #203f51; }\n",
                            "rationale": "排版",
                        }
                    ],
                    "handoff": None,
                }
            return {
                "summary": "第2次按反馈改用第3章允许的颜色与字号属性",
                "changes": [
                    {
                        "path": "style.css",
                        "content": "body { color: #203f51; font-size: 16px; }\n",
                        "rationale": "修正后符合第3章策略",
                    }
                ],
                "handoff": None,
            }

    repair_client = _RepairingClient()
    service = TaskService(work, model=repair_client, policy=None)
    work.task_service = service
    res = service.start(
        project["project_id"],
        curr["installation_id"],
        "P04",
        "collaborate",
        "generate",
        decisions={"preferred_role": "visual", "scene": "ai_section", "student_request": "美化页面"},
    )
    assert res["status"] == "waiting_apply"
    assert len(repair_client.calls) == 2
    assert "上一轮产物被系统拒绝的原因" in repair_client.calls[1][1]["content"]
    assert "CSS_VALUE_DENIED" in repair_client.calls[1][1]["content"]
    detail = service.run(res["run_id"])
    assert detail["state"]["repairs"] == 1


def test_chapter_role_gating_and_ch01_includes_global_tutor(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")

    chapters = {c["chapter_id"]: c for c in curr["chapters"]}
    assert chapters["ch01"]["lead_role"] == "environment"
    assert chapters["ch01"]["collaborators"] == ["tutor", "review", "asset"]

    lead_roles = {c["lead_role"] for c in curr["chapters"]}
    for c in curr["chapters"]:
        allowed = [c["lead_role"], *c["collaborators"]]
        allowed_set = set(allowed)
        assert {"tutor", "review", "asset"} <= allowed_set, (c["chapter_id"], allowed_set)
        assert curr_mod.allowed_roles_for_chapter(c["chapter_id"]) == tuple(allowed)
        for p in c["ai_section"]["prompts"]:
            assert p["role_id"] in allowed_set, (c["chapter_id"], p)
        for prompts in c["project_prompts"].values():
            for p in prompts:
                assert p["role_id"] in allowed_set, (c["chapter_id"], p)

    for cid in (f"ch{i:02d}" for i in range(1, 11)):
        collabs = set(chapters[cid]["collaborators"])
        assert {"tutor", "review", "asset"} <= collabs, (cid, collabs)
        assert collabs <= {"asset", "tutor", "review"}, (cid, collabs)
        assert not (collabs & lead_roles), (cid, collabs & lead_roles)

    badges = {r["id"]: r["badge"] for r in curr["roles"]}
    assert badges["tutor"] == "全项目可用"
    assert badges["review"] == "全项目可用"
    assert badges["asset"] == "全项目可用"

    # 1. 在 P01（ch01）强制传入跨章未开放主责角色 layout：TaskService 应自动约束回 environment
    diag_payload = {
        "summary": "已按第1章规范检查 index.html 结构与路径。",
        "findings": [],
        "suggestions": ["保持最小纯 HTML 骨架，不引入 CSS/JS"],
    }
    model = FakeModel([diag_payload])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    res = service.start(
        project["project_id"],
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={"preferred_role": "layout", "scene": "ai_section"},
    )
    assert res["status"] == "completed"
    assert res["role_id"] == "environment"
    assert res["role_title"] == "环境与版本辅助"
    assert service.status(res["run_id"])["role_id"] == "environment"
    assert "环境与版本辅助" in model.calls[0]["messages"][0]["content"]

    # 2. 在 P01（ch01）与 P04（ch03）使用全局角色 review 与 asset 执行只读诊断：均应真实保留对应角色
    review_model = FakeModel([diag_payload, diag_payload])
    review_service = TaskService(work, model=review_model, policy=None)
    work.task_service = review_service

    rev_res = review_service.start(
        project["project_id"],
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={"preferred_role": "review", "scene": "project", "student_request": "独立审查最小页面"},
    )
    assert rev_res["status"] == "completed"
    assert rev_res["role_id"] == "review"
    assert rev_res["role_title"] == "独立审查"
    assert "独立审查" in review_model.calls[0]["messages"][0]["content"]

    # 创建一张合法 PNG 素材文件用于验证上下文中 project_assets 注入
    img_path = Path(project["root"]) / "images" / "poem.png"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    img_path.write_bytes(b"\x89PNG\r\n\x1a\nexample")
    asset_res = review_service.start(
        project["project_id"],
        curr["installation_id"],
        "P04",
        "collaborate",
        "diagnose",
        decisions={"preferred_role": "asset", "scene": "project", "student_request": "核对项目配图"},
    )
    assert asset_res["status"] == "completed"
    assert asset_res["role_id"] == "asset"
    assert asset_res["role_title"] == "素材助手"
    assert "素材助手" in review_model.calls[1]["messages"][0]["content"]
    asset_detail = review_service.run(asset_res["run_id"])
    asset_paths = {a["path"] for a in asset_detail["state"]["context"]["project_assets"]}
    assert "images/poem.png" in asset_paths

    # 3. 若模型在 ch01 尝试 handoff 到未授权角色 layout，specialist 也应忽略转交并保持 environment
    patch_payload = {
        "summary": "更新第1章最小网页骨架",
        "changes": [
            {
                "path": "index.html",
                "content": "<!doctype html>\n<html lang=\"zh-CN\">\n<head><meta charset=\"utf-8\"><title>李白简介</title></head>\n<body><h1>李白简介</h1><p>唐代诗人。</p></body>\n</html>\n",
                "rationale": "符合第1章基础标签规范",
            }
        ],
        "handoff": {"role": "layout", "reason": "尝试转交未开放角色"},
    }
    handoff_model = FakeModel([patch_payload])
    handoff_service = TaskService(work, model=handoff_model, policy=None)
    work.task_service = handoff_service
    gen_res = handoff_service.start(
        project["project_id"],
        curr["installation_id"],
        "P01",
        "collaborate",
        "generate",
        decisions={"preferred_role": "layout", "scene": "ai_section"},
    )
    assert gen_res["status"] == "waiting_apply"
    assert gen_res["role_id"] == "environment"
    gen_detail = handoff_service.run(gen_res["run_id"])
    assert gen_detail["state"]["handoffs"] == 0
    assert gen_detail["state"]["handoff_log"] == []


def test_explain_diagnose_design_generate_have_real_differences_and_no_mode_ui(desk):
    work, project, _ = desk
    curr = _call(work, "curriculum.bootstrap")
    pid = project["project_id"]

    explain_payload = {
        "summary": "Git 是本地分布式版本控制工具，用来记录每次主动存档的代码快照。",
        "explanation": "编辑器 Ctrl+S 只会覆盖当前文件；Git 通过工作区 -> git add -> git commit 保存历史版本，方便随时对比与回退。",
        "key_points": ["Ctrl+S 覆盖当前文件", "git add 放入暂存区", "git commit 生成版本记录"],
        "example_code": "git status\ngit add .\ngit commit -m \"init\"",
        "next_steps": ["先在项目终端运行 git status 查看仓库状态"],
    }
    diag_payload = {
        "summary": "已完成第1章文件与环境体检。",
        "findings": [{"code": "EMPTY_BODY", "message": "缺少简介段落", "path": "index.html", "line": 8, "hint": "添加 p 标签"}],
        "suggestions": ["补充李白生平 p 段落"],
    }
    design_payload = {
        "summary": "第1章李白简介结构规划。",
        "knowledge_ids": ["ch01.p01_practice.minimal_page"],
        "layout_notes": ["使用 h1 主标题 + h2 子标题 + p 段落 + ul/li 作品列表"],
        "visual_notes": ["纯 HTML 结构，不引入 CSS/JS"],
        "constraints": ["仅使用第1章白名单基础标签"],
    }
    patch_payload = {
        "summary": "从独立审查卡片视角生成第2章语义骨架",
        "changes": [
            {
                "path": "index.html",
                "content": "<!doctype html>\n<html lang=\"zh-CN\">\n<head><meta charset=\"utf-8\"><title>李白代表作品</title></head>\n<body><main><h1>李白代表作品</h1><p>静夜思。</p></main></body>\n</html>\n",
                "rationale": "结合独立审查视角补充语义地标",
            }
        ],
        "handoff": None,
    }

    model = FakeModel([explain_payload, diag_payload, design_payload, patch_payload])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    # 1. 答疑导师（tutor + explain）在 P01 可直接运行：优先检索用户问题，不注入 starter file_excerpts，且使用 ExplainAnswer schema
    r_explain = service.start(
        pid,
        curr["installation_id"],
        "P01",
        "collaborate",
        "explain",
        decisions={
            "preferred_role": "tutor",
            "scene": "project",
            "chapter_id": "ch01",
            "student_request": "git是啥，我上课没听",
        },
    )
    assert r_explain["status"] == "completed"
    assert r_explain["role_id"] == "tutor"
    explain_detail = service.run(r_explain["run_id"])
    assert explain_detail["state"]["context"]["retrieval"]["terms"].startswith("git是啥")
    assert explain_detail["state"]["context"]["file_excerpts"] == {}
    assert explain_detail["state"]["output"]["output_type"] == "explain_answer"
    assert "学生本次请求/提问" in model.calls[0]["messages"][1]["content"]
    assert "explanation" in (model.calls[0]["schema"].get("properties") or {})

    # 2. 业务卡片诊断（environment + diagnose）：注入真实文件摘录 file_excerpts 并要求路径行号 schema
    r_diag = service.start(
        pid,
        curr["installation_id"],
        "P01",
        "collaborate",
        "diagnose",
        decisions={
            "preferred_role": "environment",
            "scene": "project",
            "chapter_id": "ch01",
            "student_request": "帮我检查 index.html 的问题",
        },
    )
    assert r_diag["status"] == "completed"
    diag_detail = service.run(r_diag["run_id"])
    assert "index.html" in diag_detail["state"]["context"]["file_excerpts"]
    assert diag_detail["state"]["output"]["output_type"] == "diagnostic_report"
    assert "findings" in (model.calls[1]["schema"].get("properties") or {})

    # 3. 业务卡片设计（environment + design）：输出 DesignSpec 蓝图，不修改文件
    r_design = service.start(
        pid,
        curr["installation_id"],
        "P01",
        "collaborate",
        "design",
        decisions={
            "preferred_role": "environment",
            "scene": "project",
            "chapter_id": "ch01",
            "student_request": "规划一下李白简介的网页结构",
        },
    )
    assert r_design["status"] == "completed"
    design_detail = service.run(r_design["run_id"])
    assert design_detail["state"]["output"]["output_type"] == "design_spec"
    assert "layout_notes" in (model.calls[2]["schema"].get("properties") or {})

    # 4. 在只读业务卡片（ch02 的 review）上选择「生成（generate）」：自动委派给本章主责 semantic 执行，保留视角并进入 waiting_apply
    r_gen = service.start(
        pid,
        curr["installation_id"],
        "P02",
        "collaborate",
        "generate",
        decisions={
            "preferred_role": "review",
            "scene": "ai_section",
            "chapter_id": "ch02",
            "student_request": "帮我按语义规范完善作品页结构",
        },
    )
    assert r_gen["status"] == "waiting_apply"
    assert r_gen["role_id"] == "semantic"
    assert "协作视角提示" in model.calls[3]["messages"][1]["content"]
    assert "changes" in (model.calls[3]["schema"].get("properties") or {})

    # 5. 前端静态校验：已去除模式选择；答疑卡片专职答疑，业务卡片仅展示 诊断 / 生成 / 设计 三个可选功能
    agent_tsx = (ROOT / "apps/desktop/src/agent.tsx").read_text(encoding="utf-8")
    assert "MODE_LABEL" not in agent_tsx
    assert 'aria-label="学习模式"' not in agent_tsx
    assert "card-intent-bar" in agent_tsx
    assert "CARD_INTENT_ORDER: AgentIntent[] = ['diagnose', 'design']" in agent_tsx


def test_live_starters_directory_auto_discovery_and_hot_reload(desk, monkeypatch, tmp_path):
    work, project, _ = desk

    # 1. 验证仓库根目录 courses/starters/P01..P13 全部存在，能自动发现合法起始文件、注入受保护模板并编译有效章节策略
    starters_dir = curr_mod.resolve_starters_root()
    assert starters_dir is not None and starters_dir == ROOT / "courses" / "starters"
    curr = _call(work, "curriculum.bootstrap")
    inst_id = curr["installation_id"]
    service = TaskService(work)
    work.task_service = service

    protected_contract = {
        "P08": ["reduced-motion.css"],
        "P10": ["bridge.js"],
        "P12": ["vendor/bootstrap/bootstrap.min.css"],
    }
    for idx in range(1, 14):
        aid = f"P{idx:02d}"
        assert (starters_dir / aid).is_dir(), aid
        assignment, starter_bytes = curr_mod._load_assignment_starter(work, aid)
        assert starter_bytes, aid
        for rel in starter_bytes:
            assert curr_mod.package_path(rel) == rel, (aid, rel)
            assert Path(rel).suffix.lower() in curr_mod.ALLOWED_EXT, (aid, rel)
        expected_protected = protected_contract.get(aid, [])
        protected = list(assignment.get("protected_files") or [])
        assert protected == sorted(protected), (aid, protected)
        assert set(protected) <= set(starter_bytes), (aid, protected)
        for prot_path in expected_protected:
            assert prot_path in protected, (aid, prot_path)
            assert prot_path in starter_bytes and starter_bytes[prot_path].strip(), (aid, prot_path)
        # 媒体素材与第三方压缩库必须只读保护，避免智能体改写二进制资源与压缩库源码
        expected_media = {
            rel for rel in starter_bytes
            if Path(rel).suffix.lower() in curr_mod.MEDIA_PROTECTED_EXT
            or ".min." in Path(rel).name.lower()
        }
        # 保护集必须恰好等于「契约集 + 媒体/压缩库集」，既不缺也不多
        assert set(protected) == set(expected_protected) | expected_media, (aid, protected)
        pol = service._resolve_policy(inst_id, aid)
        assert pol is not None and pol.hash, aid

    # 2. 模拟后期直接向 courses/starters/P01/ 放入新文件并修改页面，无需修改 JSON 或重装课程包即可热生效并通过合规策略裁决
    custom_starters = tmp_path / "custom-starters"
    p01_dir = custom_starters / "P01"
    (p01_dir / "docs").mkdir(parents=True)
    (p01_dir / "index.html").write_text(
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><title>热更新李白简介</title></head>"
        "<body><h1>李白简介（新版初始模板）</h1><p>已更新。</p></body></html>\n",
        encoding="utf-8",
    )
    (p01_dir / "docs" / "notes.md").write_text("# 项目一说明\n请按第 1 章规范编写页面。\n", encoding="utf-8")
    (p01_dir / ".hidden.txt").write_text("should be ignored", encoding="utf-8")
    (p01_dir / "ignore.exe").write_bytes(b"MZ")

    monkeypatch.setattr(curr_mod, "resolve_starters_root", lambda: custom_starters)
    refreshed = _call(work, "curriculum.bootstrap")
    p01_meta = next(a for a in refreshed["assignments"] if a["id"] == "P01")
    assert p01_meta["starter_files"] == ["docs/notes.md", "index.html"]

    _, hot_bytes = curr_mod._load_assignment_starter(work, "P01")
    assert set(hot_bytes) == {"docs/notes.md", "index.html"}
    hot_verdict = service._resolve_policy(inst_id, "P01").judge_change_set(hot_bytes)
    assert hot_verdict.status == "pass", hot_verdict.as_dict()

    opened = _call(work, "curriculum.open_sandbox", {"assignment_id": "P01"})
    sb_pid = opened["project"]["project_id"]
    paths = {f["path"] for f in opened["project"]["files"]}
    assert paths == {"docs/notes.md", "index.html"}
    assert "新版初始模板" in work.read({"project_id": sb_pid, "path": "index.html"})["text"]
    assert "项目一说明" in work.read({"project_id": sb_pid, "path": "docs/notes.md"})["text"]


def test_all_starter_projects_pass_their_chapter_policy(desk):
    work, _, _ = desk
    curr = _call(work, "curriculum.bootstrap")
    inst_id = curr["installation_id"]
    service = TaskService(work)
    work.task_service = service
    for idx in range(1, 14):
        aid = f"P{idx:02d}"
        assignment, starter_bytes = curr_mod._load_assignment_starter(work, aid)
        protected = set(assignment.get("protected_files") or ())
        policy = service._resolve_policy(inst_id, aid)
        assert policy is not None and policy.hash, aid
        for rel, content in sorted(starter_bytes.items()):
            if rel in protected:
                continue
            if Path(rel).suffix.lower() not in {".html", ".htm", ".css", ".js"}:
                continue
            assert content.strip(), (aid, rel)
            verdict = policy.judge_change_set({rel: content})
            assert verdict.status == "pass", (aid, rel, verdict.as_dict())

def test_custom_sandbox_root_setting_and_overlap_guard(desk, tmp_path):
    work, _, _ = desk
    custom_sb = tmp_path / "my-sandboxes"
    custom_sb.mkdir()

    # 1. 不允许把沙盒目录设到应用数据目录内
    nested = work.data_dir / "nested"
    nested.mkdir(parents=True, exist_ok=True)
    with pytest.raises(Fault) as exc_info:
        _call(work, "workspace.tools.save", {"sandbox_root": str(nested)})
    assert exc_info.value.code == "PATH_DENIED"

    # 2. 设置自定义沙盒根目录后，open_assignment_sandbox 必须在该目录下创建 P01..P13 沙盒
    saved = _call(work, "workspace.tools.save", {"sandbox_root": str(custom_sb)})
    assert saved["sandbox_root"] == str(custom_sb.resolve())
    assert saved["effective_sandbox_root"] == str(custom_sb.resolve())

    opened = _call(work, "curriculum.open_sandbox", {"assignment_id": "P01"})
    assert Path(opened["project"]["root"]).resolve() == (custom_sb / "P01").resolve()
    expected_p01 = set(curr_mod._scan_starter_dir(curr_mod.resolve_starters_root(), "P01"))
    assert "introduction-libai.html" in expected_p01
    assert (custom_sb / "P01" / "introduction-libai.html").is_file()
    assert expected_p01 <= {f["path"] for f in opened["project"]["files"]}
    for rel in expected_p01:
        assert (custom_sb / "P01" / rel).is_file(), rel


@pytest.mark.parametrize("intent", ["diagnose", "design", "generate"])
def test_ch02_out_of_scope_request_only_returns_a_learning_hint(desk, intent):
    work, _, _ = desk
    curr = _call(work, "curriculum.bootstrap")
    project = _call(work, "curriculum.open_sandbox", {"assignment_id": "P03"})["project"]
    pid = project["project_id"]
    _, _, files_before, rev_before = work.current(pid)
    model = FakeModel([])
    service = TaskService(work, model=model)
    work.task_service = service

    started = service.start(pid, curr["installation_id"], "P03", "collaborate", intent, {
        "preferred_role": "semantic",
        "scene": "project",
        "student_request": "帮我用 CSS 把标题居中并加交互脚本",
    })
    status = service.status(started["run_id"])
    assert status["status"] == "completed"
    assert status["role_id"] == "semantic"
    assert status["proposal_id"] is None
    assert status["change_plan"] is None
    assert status["result"]["diagnostic"] == {
        "chapter_boundary": True,
        "summary": "第 2 章练习 HTML 语义结构与表单，暂不编写 CSS 样式和 JavaScript 脚本。"
                   "可以先给一个必答控件加上 `required`，提交时观察浏览器的原生校验提示。",
    }
    assert not model.calls
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    _, _, files_after, rev_after = work.current(pid)
    assert (files_after, rev_after) == (files_before, rev_before)


def test_asset_assistant_reads_images_and_text_materials_without_code_nitpicking(desk):
    from app.runtime.service import _inspect_image_header

    work, _, _ = desk
    curr = _call(work, "curriculum.bootstrap")
    inst_id = curr["installation_id"]

    # 1. 打开 P03 沙盒：包含 images/logo.png、images/tableBg.jpg、调查问卷素材.txt、index.html
    opened = _call(work, "curriculum.open_sandbox", {"assignment_id": "P03"})
    p03_pid = opened["project"]["project_id"]

    explain_payload = {
        "summary": "P03 目录包含古诗词网站 Logo、表格背景图与调查问卷文本素材。",
        "explanation": "images/logo.png 为站点标识，images/tableBg.jpg 为表格背景纹理，调查问卷素材.txt 包含栏目与问卷题目。",
        "key_points": ["logo.png 尺寸为 89×60", "tableBg.jpg 为背景图", "调查问卷素材.txt 提供表单文案"],
        "example_code": '<img src="images/logo.png" alt="唐代诗人网站标志">',
        "next_steps": ["结合调查问卷素材.txt 编写 form/fieldset/legend 结构"],
    }
    model = FakeModel([explain_payload])
    service = TaskService(work, model=model, policy=None)
    work.task_service = service

    res = service.start(
        p03_pid,
        inst_id,
        "P03",
        "collaborate",
        "explain",
        decisions={
            "preferred_role": "asset",
            "scene": "project",
            "chapter_id": "ch02",
            "student_request": "看看我目录内的素材如何",
        },
    )
    assert res["status"] == "completed"
    assert res["role_id"] == "asset"
    assert res["role_title"] == "素材助手"

    detail = service.run(res["run_id"])
    ctx = detail["state"]["context"]
    assert detail["state"]["output"]["output_type"] == "explain_answer"

    # 验证 project_assets 解析了真实图片宽高、格式与 course_starter 归属
    assets_by_path = {item["path"]: item for item in ctx["project_assets"]}
    assert set(assets_by_path) >= {"images/logo.png", "images/tableBg.jpg", "调查问卷素材.txt"}
    logo = assets_by_path["images/logo.png"]
    assert logo["format"] == "PNG"
    assert logo["width"] == 89 and logo["height"] == 60
    assert logo["source"] == "course_starter"
    assert logo["license"] == "course_starter"
    assert logo["protected"] is True

    bg = assets_by_path["images/tableBg.jpg"]
    assert bg["format"] == "JPEG"
    assert bg["width"] > 0 and bg["height"] > 0
    assert bg["source"] == "course_starter"

    # 验证 .txt 文本素材进入 file_excerpts
    assert "调查问卷素材.txt" in ctx["file_excerpts"]
    assert "古诗词调查问卷" in ctx["file_excerpts"]["调查问卷素材.txt"]

    # 验证发送给模型的消息携带多模态图片块（且不落入 SQLite state["context"]）
    sent_user_content = model.calls[0]["messages"][1]["content"]
    assert isinstance(sent_user_content, list)
    image_urls = [
        part["image_url"]["url"]
        for part in sent_user_content
        if isinstance(part, dict) and part.get("type") == "image_url"
    ]
    assert len(image_urls) == 2
    assert any(url.startswith("data:image/png;base64,") for url in image_urls)
    assert any(url.startswith("data:image/jpeg;base64,") for url in image_urls)
    assert "data:image/" not in json.dumps(ctx, ensure_ascii=False)

    # 2. 验证真实扩展名与魔数不一致的图片可被准确检测（如 P06/images/libai1.jpg 实为 WEBP、P08/images/bjy.png 实为 JPEG）
    p06_webp = (ROOT / "courses" / "starters" / "P06" / "images" / "libai1.jpg").read_bytes()
    p06_info = _inspect_image_header(p06_webp, ".jpg")
    assert p06_info["format"] == "WEBP"
    assert p06_info["mime"] == "image/webp"
    assert p06_info["width"] > 0 and p06_info["height"] > 0
    assert p06_info.get("extension_mismatch") is True

    p08_jpeg = (ROOT / "courses" / "starters" / "P08" / "images" / "bjy.png").read_bytes()
    p08_info = _inspect_image_header(p08_jpeg, ".png")
    assert p08_info["format"] == "JPEG"
    assert p08_info["mime"] == "image/jpeg"
    assert p08_info["width"] > 0 and p08_info["height"] > 0
    assert p08_info.get("extension_mismatch") is True

    # 3. 确认素材助手已登记 explain_answer 输出能力且前端仍保留 CARD_INTENT_ORDER
    assert "explain_answer" in curr_mod.ROLE_MAP["asset"]["outputs"]
    agent_tsx = (ROOT / "apps/desktop/src/agent.tsx").read_text(encoding="utf-8")
    assert "CARD_INTENT_ORDER: AgentIntent[] = ['diagnose', 'design']" in agent_tsx




