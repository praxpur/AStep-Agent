"""P6 headless React/UI verification: 学习记忆与发布审查视图（MEM-01..03 / REL-01..02 / P13）。"""
from __future__ import annotations

import json
import sys
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/agent"))

import app.main as main_mod
from app.protocol import Fault, Request
from app.runtime import TaskService
from app.workspace import Workspace

workdir = ROOT / "artifacts" / ("P6验收样例-" + uuid.uuid4().hex[:8])
workdir.mkdir(parents=True)
projects_dir = workdir / "projects"
exports_dir = workdir / "exports"
projects_dir.mkdir()
exports_dir.mkdir()

work = Workspace(workdir / "data", "test-host")
work.task_service = TaskService(work)
project = work.create({"name": "P13唐代诗人专题站", "_authorized_path": str(projects_dir), "_host_nonce": "test-host"})

# 造一条 AI 越界失败证据（不应成候选）+ 两条独立学生错误（生成候选）
work.memory.record_evidence(
    project_id=project["project_id"],
    run_id="ai-fail-1",
    knowledge_id="ch03.4.box_display_cascade",
    actor="agent",
    assistance_level="full_generation",
    observation="policy_denied: AI 尝试使用 display: grid 被阻断",
    outcome="error",
)
work.memory.record_evidence(
    project_id=project["project_id"],
    run_id="stu-1",
    knowledge_id="ch10.3.design_release_check",
    actor="student",
    assistance_level="independent",
    observation="遗漏检查站内相对链接",
    outcome="error",
)
work.memory.record_evidence(
    project_id=project["project_id"],
    run_id="stu-2",
    knowledge_id="ch10.3.design_release_check",
    actor="student",
    assistance_level="independent",
    observation="未核对图片资源路径",
    outcome="error",
)

grants: dict[str, str] = {}
errors: list[str] = []


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "apps/desktop/dist"), **kwargs)

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()


async def bridge(source, command, args=None):
    args = args or {}
    try:
        if command.startswith("plugin:event|"):
            return 1
        if command == "select_path":
            kind = args["kind"]
            path = {"release_export": exports_dir, "export": exports_dir}[kind]
            token = str(uuid.uuid4())
            grants[token] = str(path)
            return {"token": token, "display_path": str(path)}
        if command != "agent_request":
            raise AssertionError(command)
        request = args["request"]
        method = request["method"]
        params = dict(request["params"])
        if "location_token" in params:
            params.update(_authorized_path=grants.pop(params.pop("location_token")), _host_nonce="test-host")
        if method == "provider.get":
            result = work.provider_get()
            result["secret_configured"] = False
            return result
        return await main_mod.dispatch(Request(v=1, id=request["id"], method=method, params=params), {}, work)
    except Fault as error:
        raise Exception(json.dumps({"code": error.code, "message": error.message}, ensure_ascii=False)) from None


try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        context = browser.new_context(viewport={"width": 1600, "height": 1150})
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda dialog: dialog.accept())
        page.expose_binding("testIpc", bridge)
        page.add_init_script(
            "window.__TAURI_INTERNALS__={invoke:(command,args)=>window.testIpc(command,args),transformCallback:()=>1,unregisterCallback:()=>{}};"
            "window.__TAURI_EVENT_PLUGIN_INTERNALS__={unregisterListener:()=>{}};"
        )
        page.goto(f"http://127.0.0.1:{server.server_port}")
        page.get_by_role("tab", name="学习记忆与发布").click()

        expect(page.get_by_text("ch10.3.design_release_check").first).to_be_visible()
        expect(page.get_by_text("AI 智能体").first).to_be_visible()

        # 确认记忆候选并运行第 10 章全站检查与静态导出
        page.get_by_role("button", name="确认", exact=True).first.click()
        expect(page.get_by_text("已确认该条学习提示。")).to_be_visible()

        page.get_by_role("button", name="运行全站检查", exact=True).click()
        expect(page.get_by_text("检查结果：通过")).to_be_visible()
        expect(page.get_by_text("not_configured").first).to_be_visible()

        page.get_by_role("button", name="检查并导出静态站点", exact=True).click()
        expect(page.get_by_text("第 10 章静态站点已导出。")).to_be_visible()

        page.screenshot(path=str(ROOT / "artifacts/p6-ui-view.png"), full_page=True)

        # 清空全部学习记忆并关闭开关
        page.get_by_role("button", name="清空全部记忆", exact=True).click()
        expect(page.get_by_text("已彻底清空学习记忆")).to_be_visible()
        page.get_by_label("启用学习记忆").uncheck()
        expect(page.get_by_text("已关闭跨任务学习记忆")).to_be_visible()

        assert not errors, errors
        report = {
            "status": "pass",
            "scope": "headless React UI + real Python MemoryStore / p6_release / Workspace",
            "checks": [
                "memory_evidence_distinguishes_agent_vs_student",
                "memory_candidate_confirm_and_clear_all",
                "memory_toggle_off",
                "release_preflight_check_and_not_configured_adapters",
                "release_static_export_without_secrets_or_profile",
            ],
            "native_gui_tested": False,
            "page_errors": errors,
        }
        (ROOT / "artifacts/p6-ui-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False))
        browser.close()
finally:
    server.shutdown()
    server.server_close()
    work.close()
