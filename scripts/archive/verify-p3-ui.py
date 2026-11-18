"""P3 headless React/UI verification: course import, P04 student choices + apply,
policy_denied UI feedback, and P05 read-only selector/cascade diagnosis.

Real Python Workspace, CourseStore, compile_policy, Staging, and TaskService run
against the built React bundle (`apps/desktop/dist`). Only the LLM endpoint and
Rust native chooser/credential vault are test doubles.
"""
from __future__ import annotations

import importlib.util
import json
import re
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
from app.runtime.model import FakeModel
from app.workspace import Workspace

workdir = ROOT / "artifacts" / ("P3验收样例-" + uuid.uuid4().hex[:8])
workdir.mkdir(parents=True)
projects_dir = workdir / "projects"
projects_dir.mkdir()
trial_course = workdir / "p3-trial-course"

spec = importlib.util.spec_from_file_location("p3_course_fixture", ROOT / "scripts/create-p3-course-fixture.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.build_p3_trial_course(trial_course)

work = Workspace(workdir / "data", "test-host")
scripted_model = FakeModel(
    [
        {
            "summary": "为杜甫成就页面配置字体与配色",
            "changes": [
                {
                    "path": "styles.css",
                    "content": "body { font-size: 16px; color: #203f51; background-color: #f3f6f8; }\nh1 { font-size: 28px; color: #126778; }\n",
                    "rationale": "符合第3章字体与颜色规则",
                }
            ],
            "handoff": None,
        },
        {
            "summary": "使用 grid 布局",
            "changes": [
                {
                    "path": "styles.css",
                    "content": "body { display: grid; }\n",
                    "rationale": "越界测试",
                }
            ],
            "handoff": None,
        },
        {
            "summary": "检测到选择器样式定义可优化（只读诊断）",
            "findings": [
                {
                    "code": "CASCADE_ORDER",
                    "message": "第2行 h1 规则需注意与类选择器的权重关系",
                    "path": "styles.css",
                    "line": 2,
                    "hint": "检查选择器优先级与书写顺序",
                }
            ],
            "suggestions": ["先整理基础选择器，再叠加伪类样式"],
        },
    ]
)
work.task_service = TaskService(work, model=scripted_model)
work.provider_save(
    {
        "base_url": "https://example.test/v1",
        "model": "p3-offline-fixture",
        "native_schema": True,
        "secret_reference": "windows-credential:primary",
        "_host_nonce": "test-host",
    }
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
            path = {
                "project_parent": projects_dir,
                "course_package": trial_course,
            }[kind]
            token = str(uuid.uuid4())
            grants[token] = str(path)
            return {"token": token, "display_path": str(path)}
        if command == "task_start":
            cfg = args["config"]
            return await main_mod.dispatch(
                Request(
                    v=1,
                    id=uuid.uuid4().hex,
                    method="task.start",
                    params={
                        "project_id": cfg["project_id"],
                        "installation_id": cfg["installation_id"],
                        "assignment_id": cfg["assignment_id"],
                        "mode": cfg["mode"],
                        "intent": cfg["intent"],
                        "decisions": cfg.get("decisions") or {},
                        "_host_nonce": "test-host",
                    },
                ),
                {},
                work,
            )
        if command != "agent_request":
            raise AssertionError(command)
        request = args["request"]
        method = request["method"]
        params = dict(request["params"])
        if "location_token" in params:
            params.update(_authorized_path=grants.pop(params.pop("location_token")), _host_nonce="test-host")
        if method == "provider.get":
            result = work.provider_get()
            result["secret_configured"] = True
            return result
        return await main_mod.dispatch(Request(v=1, id=request["id"], method=method, params=params), {}, work)
    except Fault as error:
        raise Exception(json.dumps({"code": error.code, "message": error.message}, ensure_ascii=False)) from None


try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        context = browser.new_context(viewport={"width": 1600, "height": 1200})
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
        expect(page.get_by_role("status")).to_contain_text("选择已有项目")

        # 1. 在课程标签页导入 P3 试行课程包
        page.get_by_role("tab", name="课程").click()
        page.get_by_role("button", name="导入课程包", exact=True).click()
        expect(page.get_by_text("Web前端第3章 P3 试行课程包").first).to_be_visible()

        # 2. 切回项目工作台并创建项目
        page.get_by_role("tab", name="项目工作台").click()
        page.get_by_role("button", name="新建项目", exact=True).click()
        page.get_by_label("项目名称").fill("P3验收项目")
        page.get_by_role("button", name="选择目录", exact=True).click()
        page.get_by_role("button", name="创建项目", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("已打开 P3验收项目")
        project = work.list_projects()[0]
        project_root = Path(project["root"])

        # 3. 选择 P04 并启动生成任务 -> 回答两道学生选择 -> 确认应用 diff
        expect(page.get_by_label("选择课程作业")).to_have_value("P04")
        page.get_by_label("任务补充说明").fill("设置杜甫成就页字体与配色")
        page.get_by_role("button", name="启动智能体任务", exact=True).click()

        expect(page.get_by_text("需要你的选择：")).to_be_visible()
        page.get_by_label("学生决定输入").fill("标题28px正文16px")
        page.get_by_role("button", name="提交决定并继续", exact=True).click()

        expect(page.get_by_text("选择页面配色方案")).to_be_visible()
        page.get_by_role("button", name="提交决定并继续", exact=True).click()

        expect(page.get_by_text("待确认修改提案")).to_be_visible()
        expect(page.locator(".proposal-diff")).to_contain_text("font-size: 28px")
        page.get_by_role("button", name="确认应用提案", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("已确认并原子应用提案")
        css_on_disk = (project_root / "styles.css").read_text(encoding="utf-8")
        assert "font-size: 28px" in css_on_disk, css_on_disk

        # 4. 越界任务（display: grid）-> 界面阻断，磁盘文件不被修改
        page.get_by_label("任务补充说明").fill("请用 display: grid 排版")
        page.get_by_role("button", name="启动智能体任务", exact=True).click()
        expect(page.get_by_text("需要你的选择：")).to_be_visible()
        page.get_by_label("学生决定输入").fill("尝试越界")
        page.get_by_role("button", name="提交决定并继续", exact=True).click()
        page.get_by_role("button", name="提交决定并继续", exact=True).click()
        expect(page.locator(".error-card")).to_contain_text("POLICY_DENIED")
        expect(page.locator(".error-card")).to_contain_text("CSS_VALUE_DENIED")
        assert (project_root / "styles.css").read_text(encoding="utf-8") == css_on_disk

        # 5. P05 只读诊断
        page.get_by_label("选择课程作业").select_option("P05")
        page.get_by_label("任务意图").select_option("diagnose")
        page.get_by_role("button", name="启动智能体任务", exact=True).click()
        expect(page.get_by_text("需要你的选择：")).to_be_visible()
        page.get_by_label("学生决定输入").fill("类选择器优先于标签选择器")
        page.get_by_role("button", name="提交决定并继续", exact=True).click()
        expect(page.get_by_text("只读诊断报告")).to_be_visible()
        expect(page.locator(".agent-detail")).to_contain_text("CASCADE_ORDER")
        assert (project_root / "styles.css").read_text(encoding="utf-8") == css_on_disk

        page.screenshot(path=str(ROOT / "artifacts/p3-ui-view.png"), full_page=True)
        assert not errors, errors

        report = {
            "status": "pass",
            "scope": "headless React/Monaco UI + real Python Workspace/CourseStore/compile_policy/TaskService; FakeModel scripted responses; Rust bridge mocked",
            "checks": [
                "course_import_p3_trial_ui",
                "p04_student_choices_and_proposal_diff",
                "p04_atomic_apply_updates_disk_and_evidence",
                "policy_denied_blocks_display_grid_without_disk_write",
                "p05_readonly_diagnose_shows_findings_without_disk_write",
            ],
            "project": str(project_root),
            "native_gui_tested": False,
            "real_api_verified": False,
            "page_errors": errors,
        }
        (ROOT / "artifacts/p3-ui-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False))
        browser.close()
finally:
    server.shutdown()
    server.server_close()
    work.close()
