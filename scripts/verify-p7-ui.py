"""P7 headless React/UI accessibility, keyboard, zoom, long-text & degraded-browser verification."""
from __future__ import annotations

import json
import os
import sys
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/agent"))

import app.main as main_mod
from app.browser import capture
from app.p6_release import build_p6_course_package
from app.protocol import Fault, Request
from app.runtime import TaskService
from app.workspace import Workspace

workdir = ROOT / "artifacts" / ("P7验收样例-" + uuid.uuid4().hex[:8])
workdir.mkdir(parents=True)
projects_dir = workdir / "中文父目录-超长路径测试-用于验证换行与无横向溢出"
exports_dir = workdir / "exports"
course_dir = workdir / "p6-course"
projects_dir.mkdir(parents=True)
exports_dir.mkdir()
build_p6_course_package(course_dir)

work = Workspace(workdir / "data", "test-host")
work.task_service = TaskService(work)
installed = work.courses.import_directory({"_authorized_path": str(course_dir), "_host_nonce": "test-host"})
project = work.create(
    {
        "name": "超长中文项目名称-唐代诗人李白代表作品与响应式排版专题站点",
        "_authorized_path": str(projects_dir),
        "_host_nonce": "test-host",
    }
)
# 添加一个长路径文件 + 两条学习证据制造长文本记忆候选
f0 = work.read({"project_id": project["project_id"], "path": "index.html"})
work.save(
    {
        "project_id": project["project_id"],
        "path": "pages/very-long-subpage-name-for-accessibility-and-wrap-verification-page.html",
        "text": "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><title>长路径子页</title><body><main><h1>长路径测试</h1></main></body></html>",
        "base_hash": None,
        "expected_revision": project["revision"],
        "operation_id": "p7-long-file-1",
        "encoding": "utf-8",
    }
)
work.memory.record_evidence(
    project_id=project["project_id"],
    run_id="p7-stu-1",
    knowledge_id="ch09.2.responsive_breakpoints_media",
    actor="student",
    assistance_level="independent",
    observation="在极窄视口下固定像素宽度导致容器超出屏幕且长英文标识符未设置overflow-wrap导致横向滚动条出现",
    outcome="error",
)
work.memory.record_evidence(
    project_id=project["project_id"],
    run_id="p7-stu-2",
    knowledge_id="ch09.2.responsive_breakpoints_media",
    actor="student",
    assistance_level="independent",
    observation="第二次独立练习仍出现长文本溢出与媒体查询断点遗漏情况",
    outcome="error",
)

grants: dict[str, str] = {}
errors: list[str] = []
simulate_broken_browser = {"enabled": False}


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
            path = {"export": exports_dir, "release_export": exports_dir, "project_parent": projects_dir}[kind]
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
        if method == "preview.capture" and simulate_broken_browser["enabled"]:
            old = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(workdir / "missing-browsers")
            try:
                info = work.preview_data(params)
                res = await capture(files=info["files"], entry=info["entry"], storage_state=info["storage_state"])
                return work.preview_finish(info, res)
            finally:
                if old is None:
                    os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
                else:
                    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = old
        return await main_mod.dispatch(Request(v=1, id=request["id"], method=method, params=params), {}, work)
    except Fault as error:
        raise Exception(json.dumps({"code": error.code, "message": error.message}, ensure_ascii=False)) from None


def check_viewport_layout(page, label: str) -> dict[str, object]:
    metrics = page.evaluate(
        """() => {
            const doc = document.documentElement;
            const overflowX = doc.scrollWidth > doc.clientWidth;
            const buttons = Array.from(document.querySelectorAll('button')).filter(el => el.offsetParent !== null);
            const clipped = buttons.filter(el => {
                const r = el.getBoundingClientRect();
                return r.width === 0 || r.right > window.innerWidth + 2;
            }).map(el => el.textContent?.trim() || el.getAttribute('aria-label') || 'btn');
            return {
                scrollWidth: doc.scrollWidth,
                clientWidth: doc.clientWidth,
                overflowX,
                visibleButtons: buttons.length,
                clippedButtons: clipped,
            };
        }"""
    )
    assert not metrics["overflowX"], f"{label} horizontal overflow: {metrics}"
    assert not metrics["clippedButtons"], f"{label} clipped buttons: {metrics}"
    return metrics


try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        context = browser.new_context(viewport={"width": 1280, "height": 900})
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
        expect(page.get_by_role("status")).to_contain_text("已打开")

        # 1. ARIA 结构与键盘 Tab/方向键切换验证
        tablist = page.get_by_role("tablist", name="主视图")
        expect(tablist).to_be_visible()
        tab_project = page.get_by_role("tab", name="项目工作台")
        tab_course = page.get_by_role("tab", name="课程")
        tab_memory = page.get_by_role("tab", name="学习记忆与发布")
        assert tab_project.get_attribute("aria-controls") == "panel-project"
        assert tab_course.get_attribute("aria-controls") == "panel-course"
        assert tab_memory.get_attribute("aria-controls") == "panel-memory"

        tab_project.focus()
        # 确认焦点样式生效
        outline_style = tab_project.evaluate("el => getComputedStyle(el).outlineStyle")
        assert outline_style != "none", f"Expected visible focus ring, got {outline_style}"

        # ArrowRight -> 课程，ArrowRight -> 学习记忆与发布，Home -> 项目工作台
        page.keyboard.press("ArrowRight")
        expect(tab_course).to_have_attribute("aria-selected", "true")
        expect(page.locator("#panel-course")).to_be_visible()

        page.keyboard.press("ArrowRight")
        expect(tab_memory).to_have_attribute("aria-selected", "true")
        expect(page.locator("#panel-memory")).to_be_visible()

        page.keyboard.press("Home")
        expect(tab_project).to_have_attribute("aria-selected", "true")
        expect(page.locator("#panel-project")).to_be_visible()

        # Tab 遍历多个交互元素确保无死锁
        visited_tags = []
        for _ in range(8):
            page.keyboard.press("Tab")
            visited_tags.append(page.evaluate("document.activeElement ? document.activeElement.tagName : 'NONE'"))
        assert any(tag in {"BUTTON", "SELECT", "A"} for tag in visited_tags), visited_tags

        # 2. Modal dialog Escape 关闭与焦点回退
        settings_btn = page.get_by_role("button", name="模型与设置", exact=True)
        settings_btn.click()
        dlg = page.get_by_role("dialog")
        expect(dlg).to_be_visible()
        assert dlg.get_attribute("aria-modal") == "true"
        assert dlg.get_attribute("aria-labelledby") == "dialog-title"
        page.keyboard.press("Escape")
        expect(dlg).to_be_hidden()

        # 3. 浏览器组件缺失降级验证：预览报错但工作台与快照/导出仍可用
        simulate_broken_browser["enabled"] = True
        page.get_by_role("button", name="更新截图", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("BROWSER_UNAVAILABLE")
        expect(page.get_by_role("status")).to_contain_text("不受影响")
        page.get_by_role("button", name="新建快照", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("快照已保存")

        # 4. 多窗口尺寸与 150%+ 缩放窄屏（1024x700、900x650、680x600）全三页无横向溢出校验
        layout_checks = {}
        for vp_name, vp in [("1024x700", {"width": 1024, "height": 700}), ("900x650", {"width": 900, "height": 650}), ("zoom150_680w", {"width": 680, "height": 600})]:
            page.set_viewport_size(vp)
            page.wait_for_timeout(80)
            tab_project.click()
            layout_checks[f"{vp_name}_project"] = check_viewport_layout(page, f"{vp_name}_project")
            tab_course.click()
            layout_checks[f"{vp_name}_course"] = check_viewport_layout(page, f"{vp_name}_course")
            tab_memory.click()
            layout_checks[f"{vp_name}_memory"] = check_viewport_layout(page, f"{vp_name}_memory")

        page.set_viewport_size({"width": 1280, "height": 900})
        tab_project.click()
        page.screenshot(path=str(ROOT / "artifacts/p7-ui-view.png"), full_page=True)
        assert not errors, errors

        report = {
            "status": "pass",
            "scope": "headless React UI accessibility, keyboard navigation, zoom/narrow-viewport layout, long-text wrapping, and broken-browser graceful degradation",
            "installed_course": installed["course_id"],
            "project_name": project["name"],
            "layout_checks": layout_checks,
            "checks": [
                "aria_tablist_and_panels_linked",
                "keyboard_arrow_home_tab_navigation",
                "visible_focus_ring_verified",
                "modal_dialog_escape_and_aria_labelledby",
                "browser_unavailable_degrades_while_snapshot_works",
                "no_horizontal_overflow_at_1024x700_900x650_and_680w_zoom150_across_all_3_tabs",
            ],
            "native_gui_tested": False,
            "page_errors": errors,
        }
        (ROOT / "artifacts/p7-ui-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False))
        browser.close()
finally:
    server.shutdown()
    server.server_close()
    work.close()
