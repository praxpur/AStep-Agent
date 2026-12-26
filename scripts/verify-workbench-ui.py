"""Headless E2E verification for the 3-pane IDE Workbench UI (`apps/desktop/dist`)."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT.parent / "monitor" / "reports" / "desktop-runs"
if not (ROOT.parent / "monitor" / "server.py").is_file():
    REPORTS = ROOT / "artifacts" / "reports"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".tools" / "browsers"))
sys.path.insert(0, str(ROOT / "services" / "agent"))

import httpx
from playwright.sync_api import expect, sync_playwright

import app.main as main_mod
from app.protocol import Fault, Request
from app.runtime import TaskService
from app.runtime.model import CompatibleChatClient, FakeModel
from app.workspace import Workspace


def _validate_provider_url_like_rust(base_url: str) -> None:
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    is_loopback = host in {"127.0.0.1", "localhost", "::1"}
    scheme_ok = parsed.scheme == "https" or (parsed.scheme == "http" and is_loopback)
    if (
        not scheme_ok
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or len(base_url) > 2000
    ):
        raise Exception("PROVIDER_CONFIG")


def check_viewport_layout(page, label: str) -> dict[str, object]:
    metrics = page.evaluate(
        """() => {
            const doc = document.documentElement;
            const overflowX = doc.scrollWidth > doc.clientWidth;
            const buttons = Array.from(document.querySelectorAll('button')).filter(el => el.offsetParent !== null);
            const clipped = buttons.filter(el => {
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.right > window.innerWidth + 2 || r.left < -1) return true;
                let cur = el.parentElement;
                while (cur && cur !== document.documentElement) {
                    const cs = getComputedStyle(cur);
                    if (cs.overflowX === 'hidden' || cs.overflowX === 'clip') {
                        const pr = cur.getBoundingClientRect();
                        if (r.right > pr.right + 2 || r.left < pr.left - 2) return true;
                    }
                    cur = cur.parentElement;
                }
                return false;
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


class SteppedStream(FakeModel):
    """Let UI assertions release each real SSE frame without an external provider."""

    def __init__(self, reply, cuts):
        super().__init__()
        raw = json.dumps(reply, ensure_ascii=False)
        bounds = [0] + [raw.index(marker) + len(marker) for marker in cuts] + [len(raw)]
        assert bounds == sorted(bounds)
        self.gates = [threading.Event() for _ in cuts]
        self.parts = [raw[a:b] for a, b in zip(bounds, bounds[1:])]

    def complete(self, messages, schema=None, cancel_event=None, on_progress=None):
        parts, gates = self.parts, self.gates

        class Stream(httpx.SyncByteStream):
            def __iter__(self):
                for i, text in enumerate(parts):
                    delta = {"content": text, "reasoning_content": "PRIVATE_THOUGHT"}
                    yield ("data: " + json.dumps({"choices": [{"delta": delta}]}) + "\n\n").encode()
                    if i < len(gates):
                        assert gates[i].wait(20)
                        time.sleep(0.12)  # Cross the model's coalescing interval.
                yield b"data: [DONE]\n\n"

        def respond(request):
            assert json.loads(request.content)["stream"]
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Stream())

        client = CompatibleChatClient("https://test.invalid", "offline", transport=httpx.MockTransport(respond))
        try:
            return client.complete(messages, schema, cancel_event, on_progress)
        finally:
            client.close()

    def release(self):
        for gate in self.gates:
            gate.set()


def check_agent_answers(page, work: Workspace, screenshots: Path) -> None:
    """Drive real task dispatch, validation, polling and production UI with fixed model replies."""
    screenshots.mkdir(parents=True, exist_ok=True)
    page.set_viewport_size({"width": 1500, "height": 1140})
    page.get_by_label("切换项目").select_option("P06")
    page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
        configurable: true, value: {writeText: async text => {window.copiedExample = text}}
    })""")
    panel = page.locator(".response-scroll")
    answer = panel.locator(".answer-card")
    example = ".card {\n  display: flex;\n  min-height: 160px;\n  justify-content: center;\n  align-items: center;\n}"
    long_code = "\n".join(f"  const value{i} = {i};" for i in range(15))
    blocks = {
        "html": '<button type="button">确定</button>',
        "ts": "const count: number = 1;",
        "json": '{"count": 1}',
        "bash": "git status",
        "powershell": 'Write-Output "Hello"',
        "unknown": "x" * 100,
    }
    replies = [
        {
            "summary": "把卡片设为 Flex 容器，让按钮沿两个轴居中。",
            "example_language": "css", "example_code": example,
            "explanation": "### 两个方向怎么控制？\n\n- `justify-content` 控制主轴，默认是水平方向。\n- `align-items` 控制交叉轴，默认是垂直方向。",
            "key_points": ["卡片和按钮等高时，看不出垂直居中的效果。"],
            "next_steps": ["把 `align-items` 设为 `flex-start`，看按钮是否上移。"],
        },
        {
            "summary": "默认用 `const`，需要重新赋值时用 `let`。",
            "explanation": (
                "| 关键字 | 声明时必须赋值 | 允许重新赋值 |\n"
                "| --- | --- | --- |\n| `const` | 是 | 否 |\n| `let` | 否 | 是 |\n\n"
                "### 以购物车为例\n\n商品单价固定，数量可以变化。\n\n"
                "```js\nconst price = 18;\nlet count = 2;\ncount += 1;\n\nconsole.log(price * count); // 54\n```\n\n"
                "> `const` 限制的是变量重新赋值。用它声明一个对象，仍可以修改对象的属性。"
            ),
            "next_steps": ["将 `count` 的声明改用 `const`，运行时哪一行会报错？"],
        },
        {
            "summary": "比较 **两种写法**",
            "example_code": "git status",
            "explanation": (
                "> 两者都能声明变量。\n\n| 关键字 | 可重新赋值 |\n| --- | --- |\n| const | 否 |\n| let | 是 |\n\n"
                "1. *常量*\n   - 可读\n\n<img src=x onerror=alert(1)>\n\n"
                "[链接](https://example.invalid) ![插图](https://example.invalid/test.png)\n\n"
                f"~~~js\n{long_code}\n~~~\n\n"
                + "\n\n".join(f"~~~{lang}\n{code}\n~~~" for lang, code in blocks.items())
            ),
        },
        {
            "summary": "标题和正文都继承了 `body` 的深蓝色。",
            "findings": [
                {"code": "INHERITED_COLOR", "message": "样式表里没有给 `h1` 单独指定颜色。",
                 "path": "styles.css", "line": 100, "evidence": "color: #173d4c;",
                 "hint": "给一级标题单独设置颜色，保留正文原有的深蓝色。\n\n~~~css\nh1 {\n  color: #3159ce;\n}\n~~~"},
                {"code": "UNKNOWN", "message": "若样式未生效，请检查是否有其他规则覆盖它。",
                 "path": "styles.css", "line": 88, "evidence": "not-in-project"},
            ],
            "suggestions": ["保存后看预览，确认只有标题变成了亮蓝色。"],
        },
    ]

    def ask(role, question):
        page.locator(".role-strip").first.get_by_role("button", name=role).click()
        prompt = page.get_by_label("向当前智能体角色提问或下达任务")
        prompt.fill(question)
        prompt.press("Enter")
        expect(answer).to_be_visible(timeout=20000)

    def new_chat():
        page.get_by_role("button", name="新对话", exact=True).click()
        expect(answer).to_have_count(0)

    def capture(name):
        # Keep natural sidebar width. Crop only the unused space below the answer.
        top = panel.bounding_box()
        last = panel.locator(".answer-log").bounding_box()
        assert top and last and top["y"] + top["height"] >= last["y"] + last["height"] - 1
        page.screenshot(path=str(screenshots / name), clip={
            "x": top["x"] - 8, "y": top["y"] - 3, "width": top["width"] + 16,
            "height": last["y"] + last["height"] - top["y"] + 9,
        })

    def frame(index):
        box = panel.bounding_box()
        page.screenshot(path=str(screenshots / f"stream-{index}.png"), clip={
            "x": box["x"] - 8, "y": box["y"] - 3, "width": box["width"] + 16, "height": 598,
        })

    work.background_task_dispatch = True
    stream = SteppedStream(replies[0], ["Flex 容器", "display: flex;", "align-items: center;",
                                         "默认是水平方向。", "垂直居中的效果。"])
    work.task_service.model = stream
    try:
        ask("答疑导师", "怎么让按钮在卡片里水平、垂直都居中？")
        expect(answer.locator(".stream-label")).to_have_text("生成中")
        expect(answer.locator(".answer-lead")).to_have_text("把卡片设为 Flex 容器")
        expect(answer.locator(".answer-code")).to_have_count(0)
        frame(0)
        stream.gates[0].set()
        expect(answer.locator(".syntax-property").first).to_be_visible()
        expect(answer.locator(".code-copy")).to_be_disabled()
        frame(1)
        stream.gates[1].set()
        expect(answer).to_contain_text("align-items: center;")
        frame(2)
        stream.gates[2].set()
        expect(answer).to_contain_text("默认是水平方向。")
        frame(3)
        stream.gates[3].set()
        expect(answer.locator(".answer-tip")).to_be_visible()
        expect(answer).not_to_contain_text("PRIVATE_THOUGHT")
        expect(answer).not_to_contain_text("example_code")
        frame(4)
        stream.gates[4].set()
        expect(answer.locator(".code-copy")).to_be_enabled()
        expect(answer.locator(".stream-label")).to_have_count(0)
        frame(5)
    finally:
        stream.release()
        work.background_task_dispatch = False
    expect(answer.locator("h3")).to_have_text("两个方向怎么控制？")
    expect(answer.locator("ul li")).to_have_count(2)
    code = answer.locator(".answer-code")
    expect(code.locator(".syntax-property").first).to_be_visible()
    expect(code.locator("code")).to_have_text(example)
    expect(panel.locator(".trace-bar")).to_be_hidden()
    coach = panel.locator(".lp-coach")
    expect(coach).to_contain_text("本地助教")
    coach.locator("summary").click()
    coach.get_by_role("button", name="练一题").click()
    expect(coach.locator(".lp-options")).to_be_visible()
    coach.locator("summary").click()
    panel.evaluate("(node) => {node.scrollTop = 0}")
    capture("answer-light.png")
    page.screenshot(path=str(screenshots / "answer-workbench.png"), scale="css")
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    capture("answer-dark.png")
    panel.locator(".answer-log summary").click()
    expect(panel.locator(".budget-strip")).to_be_visible()
    new_chat()

    # Scroll away while the model runs, resume following, and cancel a pending stream.
    page.set_viewport_size({"width": 1200, "height": 700})
    reply = {"summary": "逐步讲解", "explanation": "第一段\n\n" + "更多内容。\n\n" * 25 + "中间段\n\n倒数第二段\n\n结尾\n\n取消后不可见"}
    stream = SteppedStream(reply, ["中间段", "倒数第二段", "结尾"])
    work.background_task_dispatch = True
    work.task_service.model = stream
    try:
        ask("答疑导师", "解释一次长回答。")
        expect(answer).to_contain_text("中间段")
        panel.evaluate("el => {el.scrollTop = 0}")
        resume = page.get_by_role("button", name="回到最新内容")
        expect(resume).to_be_visible()
        stream.gates[0].set()
        expect(answer).to_contain_text("倒数第二段")
        assert panel.evaluate("el => el.scrollTop") == 0
        resume.click()
        stream.gates[1].set()
        expect(answer).to_contain_text("结尾")
        assert panel.evaluate("el => el.scrollHeight - el.scrollTop - el.clientHeight < 3")
        page.locator(".resp-status-bar").get_by_role("button", name="取消", exact=True).click()
        expect(page.locator(".resp-status-bar")).to_contain_text("已取消")
        expect(answer).to_have_count(0)
    finally:
        stream.release()
        work.background_task_dispatch = False
    new_chat()
    page.set_viewport_size({"width": 1500, "height": 1140})
    work.task_service.model = FakeModel(replies[1:3])

    ask("答疑导师", "let 和 const 应该怎么选？")
    expect(answer.locator("table td")).to_have_count(6)
    expect(answer.locator(".syntax-comment")).to_be_visible()
    code.get_by_role("button", name="显示行号").click()
    capture("answer-markdown.png")
    new_chat()

    ask("答疑导师", "演示变量的写法。")
    expect(answer.locator("blockquote")).to_have_count(1)
    expect(answer.locator("ol ul")).to_have_count(1)
    expect(answer.locator("table td")).to_have_count(4)
    expect(answer.locator("img, a, script, iframe")).to_have_count(0)
    expect(answer).to_contain_text("<img src=x onerror=alert(1)>")
    expect(answer.get_by_role("button", name="打开终端实操")).to_be_visible()
    expect(answer.locator(".code-language")).to_have_text(
        ["Shell", "JavaScript", "HTML", "TypeScript", "JSON", "Shell", "PowerShell", "文本"])
    for block in answer.locator(".answer-code").all()[:-1]:
        expect(block.locator('[class^="syntax-"]').first).to_be_attached()
    snippet = answer.locator(".answer-code").nth(1)
    expect(snippet.locator(".code-line")).to_have_count(8)
    snippet.get_by_role("button", name="显示行号").click()
    expect(snippet.locator("pre")).to_have_attribute("data-numbers", "true")
    snippet.get_by_role("button", name="复制", exact=True).click()
    expect(snippet).to_contain_text("已复制")
    assert page.evaluate("window.copiedExample") == long_code
    snippet.locator(".code-fold").click()
    assert snippet.locator("code").text_content() == long_code
    snippet.locator(".code-fold").click()
    expect(snippet.locator(".code-line")).to_have_count(8)
    splitter = page.locator(".pane-resizer-right")
    for _ in range(9):
        splitter.press("ArrowRight")
    expect(splitter).to_have_attribute("aria-valuenow", "280")
    plain = answer.locator(".answer-code").last
    plain.get_by_role("button", name="自动换行").click()
    assert plain.locator("pre").evaluate("el => el.scrollWidth > el.clientWidth")
    assert panel.evaluate("el => el.scrollWidth <= el.clientWidth")
    page.evaluate("() => { navigator.clipboard.writeText = async () => {throw Error('unavailable')} }")
    snippet.get_by_role("button", name="复制", exact=True).click()
    expect(snippet.locator("textarea")).to_have_value(long_code)
    assert snippet.locator("textarea").evaluate("el => el.selectionEnd - el.selectionStart === el.value.length")
    splitter.dblclick()
    expect(splitter).to_have_attribute("aria-valuenow", "416")
    new_chat()

    work.background_task_dispatch = True
    stream = SteppedStream(replies[3], ["给一级标题单独设置颜色"])
    work.task_service.model = stream
    try:
        ask("独立审查", "帮我检查 styles.css，为什么标题和正文颜色一样？")
        expect(answer).to_contain_text("给一级标题单独设置颜色")
        expect(answer.locator(".source-link, .answer-evidence")).to_have_count(0)
        expect(answer).not_to_contain_text("styles.css:100")
        stream.gates[0].set()
        expect(answer.locator(".stream-label")).to_have_count(0)
    finally:
        stream.release()
        work.background_task_dispatch = False
    expect(answer.locator(".answer-evidence")).to_have_count(1)
    source = answer.get_by_role("button", name="定位源码 styles.css:3")
    expect(source).to_be_enabled()
    expect(answer.locator(".source-link")).to_have_count(1)
    expect(answer.locator(".answer-evidence .syntax-property")).to_be_visible()
    expect(answer).to_contain_text("位置待核对")
    expect(answer).not_to_contain_text("not-in-project")
    expect(answer).not_to_contain_text(":88")
    capture("answer-diagnosis.png")
    views = page.get_by_role("group", name="代码与预览视图")
    views.get_by_role("button", name="全屏预览").click()
    source.hover()
    page.screenshot(path=str(screenshots / "source-preview.png"), scale="css")
    source.click()
    lines = page.locator(".code-column .monaco-editor .view-lines")
    expect(page.locator(".file-title-group strong")).to_have_text("styles.css")
    expect(lines.locator(".source-target-text").first).to_be_in_viewport(ratio=0.95)
    expect(page.locator(".code-column .monaco-editor:focus-within")).to_have_count(1)
    expect(page.get_by_role("status")).to_contain_text("已定位 styles.css:3")
    page.screenshot(path=str(screenshots / "source-jump.png"), scale="css")

    # In-memory edits can move or invalidate an old location. Never reload over them.
    page.keyboard.press("Control+Home")
    page.keyboard.insert_text("/* 本地草稿 */\n")
    expect(lines.locator(".source-target-text")).to_have_count(0)
    source.hover()
    page.screenshot(path=str(screenshots / "source-draft.png"), scale="css")
    source.click()
    expect(page.get_by_role("status")).to_contain_text("已定位 styles.css:4")
    expect(lines).to_contain_text("本地草稿")
    expect(lines.locator(".source-target-text").first).to_be_in_viewport(ratio=0.95)
    expect(page.locator(".code-column .monaco-editor:focus-within")).to_have_count(1)
    page.screenshot(path=str(screenshots / "source-moved.png"), scale="css")
    page.keyboard.press("Control+End")
    page.keyboard.insert_text("p { color: #173d4c; }")
    source.click()
    expect(page.get_by_role("status")).to_contain_text("出现多次")
    expect(lines.locator(".source-target-text")).to_have_count(0)
    lines.click()
    page.keyboard.press("Control+a")
    page.keyboard.insert_text("body { margin: 0; }")
    source.click()
    expect(page.get_by_role("status")).to_contain_text("已发生变化")
    expect(page.locator("#save-file")).to_be_enabled()
    page.locator('.tree-row[title="index.html"]').click()
    expect(page.locator(".file-title-group strong")).to_have_text("index.html")
    page.locator('.tree-row[title="styles.css"]').click()
    expect(lines).to_contain_text("margin:")
    expect(page.locator("#save-file")).to_be_enabled()
    page.locator('.tree-row[title="index.html"]').click()
    expect(page.locator(".file-title-group strong")).to_have_text("index.html")
    new_chat()
    page.emulate_media(color_scheme="light")
    page.evaluate("delete navigator.clipboard")
    page.set_viewport_size({"width": 1200, "height": 700})
    recent_projects = page.get_by_label("切换最近项目")
    previous_project = recent_projects.input_value()
    page.get_by_label("切换项目").select_option("P03")
    page.get_by_role("button", name="P03沙盒", exact=True).click()
    expect(recent_projects.locator("option:checked")).to_contain_text("P03 ·")
    p03_id = recent_projects.input_value()
    assert p03_id != previous_project
    _, _, before, revision = work.current(p03_id)
    work.task_service.model = FakeModel([])
    ask("语义结构", "帮我用 CSS 把标题居中并加交互脚本")
    expect(answer).to_have_attribute("aria-label", "章节学习提示")
    expect(answer).to_contain_text("CSS 样式和 JavaScript 脚本")
    expect(answer).to_contain_text("required")
    expect(answer.locator(".answer-findings, .change-plan, .source-link")).to_have_count(0)
    expect(panel.get_by_text("待确认修改提案", exact=False)).to_have_count(0)
    assert not work.task_service.model.calls
    assert work.current(p03_id)[2:] == (before, revision)
    assert work.db.execute(
        "SELECT COUNT(*) FROM proposals JOIN runs USING (run_id) WHERE project_id=?", (p03_id,)
    ).fetchone()[0] == 0
    new_chat()

    work.task_service.model = FakeModel([{
        "summary": "先看&amp;#x20;**标题**与普通&#32;段落，保留示例 `&#x20;`。",
        "findings": [
            {"code": "HEADING", "message": "一级标题", "path": "index.html", "evidence": "<h1>项目三 古诗词"},
            {"code": "PLACEHOLDER", "message": "模板段落", "path": "index.html", "evidence": "项目三不存在"},
            {"code": "TEMPLATE", "message": "起始说明", "path": "index.html", "evidence": "本文件为起始模板"},
        ],
    }])
    ask("独立审查", "检查 index.html 的标题和占位段落")
    lead = answer.locator(".answer-lead")
    expect(lead).to_have_text("先看 标题与普通 段落，保留示例 &#x20;。")
    expect(lead.locator("code")).to_have_text("&#x20;")
    expect(answer.locator(".answer-evidence")).to_have_count(2)
    expect(answer.locator(".answer-evidence pre code").nth(0)).to_be_visible()
    expect(answer.locator(".answer-evidence pre code").nth(1)).to_have_text("本文件为起始模板")
    expect(answer.locator(".answer-evidence pre code").nth(1)).to_be_visible()
    expect(answer).to_contain_text("位置待核对")
    new_chat()
    recent_projects.select_option(previous_project)
    expect(page.locator(".root-chip")).not_to_contain_text("P03")
    page.get_by_label("切换项目").select_option("P01")
    page.locator(".role-strip").first.get_by_role("button", name="环境助手").click()


def main() -> None:
    dist_dir = Path(os.environ.get("FLA_UI_DIST", ROOT / "apps" / "desktop" / "dist"))
    artifacts_dir = Path(os.environ.get("FLA_UI_ARTIFACTS", ROOT / "artifacts"))
    if not (dist_dir / "index.html").is_file():
        raise FileNotFoundError(f"Frontend dist not found at {dist_dir}; run `npm.cmd run build` first.")

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(dist_dir), **kwargs)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    with tempfile.TemporaryDirectory(prefix="fla-workbench-ui-") as tmp:
        base = Path(tmp)
        data_dir = base / "data"
        projects_dir = base / "中文工作区"
        existing_proj_dir = base / "已存在本地项目"
        exports_dir = base / "导出目录"
        projects_dir.mkdir(parents=True)
        existing_proj_dir.mkdir(parents=True)
        exports_dir.mkdir(parents=True)

        (existing_proj_dir / "index.html").write_text(
            "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><title>现有项目</title>"
            "<link rel=\"stylesheet\" href=\"styles.css\"></head>\n"
            "<body><main><h1>已有项目初始标题</h1><p>用于测试打开目录与实时预览。</p></main>"
            "<script src=\"main.js\"></script></body></html>\n",
            encoding="utf-8",
        )
        (existing_proj_dir / "styles.css").write_text(
            "body {\n  font-family: 'Microsoft YaHei', sans-serif;\n  color: #173d4c;\n  margin: 24px;\n}\n",
            encoding="utf-8",
        )
        (existing_proj_dir / "main.js").write_text("// existing project script\n", encoding="utf-8")

        host_nonce = "workbench-ui-nonce"
        state: dict[str, object] = {
            "work": Workspace(data_dir, host_nonce),
            "secret": "",
            "maximized": False,
            "theme_actions": [],
            "bootstrap": None,
            "ipc_calls": [],
        }
        state["work"].task_service = TaskService(state["work"])
        grants: dict[str, str] = {}
        page_errors: list[str] = []

        async def bridge(source, command, args=None):
            args = args or {}
            work: Workspace = state["work"]  # type: ignore[assignment]
            try:
                if command.startswith("plugin:event|"):
                    return 1
                state["ipc_calls"].append(command)  # type: ignore[union-attr]
                if command == "select_path":
                    kind = args["kind"]
                    if kind == "sandbox_root":
                        custom_sb = base / "自定义沙盒目录"
                        custom_sb.mkdir(parents=True, exist_ok=True)
                        return {"token": "", "display_path": str(custom_sb)}
                    if kind == "custom_editor":
                        return {"token": "", "display_path": r"C:\Windows\System32\notepad.exe"}
                    if kind == "custom_browser":
                        return {"token": "", "display_path": r"C:\Program Files\Edge\msedge.exe"}
                    path_map = {
                        "project_parent": projects_dir,
                        "project_open": existing_proj_dir,
                        "project_derive": projects_dir,
                        "export": exports_dir,
                        "release_export": exports_dir,
                    }
                    if kind not in path_map:
                        raise Exception("PATH_KIND_DENIED")
                    token = str(uuid.uuid4())
                    grants[token] = str(path_map[kind])
                    return {"token": token, "display_path": str(path_map[kind])}

                if command == "window_control":
                    action = args.get("action", "")
                    if action == "is_maximized":
                        return bool(state["maximized"])
                    if action == "toggle_maximize":
                        state["maximized"] = not bool(state["maximized"])
                        return bool(state["maximized"])
                    if action in {"theme_light", "theme_dark", "theme_system"}:
                        state["theme_actions"].append(action)  # type: ignore[union-attr]
                        return True
                    if action in {"drag", "minimize", "close"}:
                        return True
                    raise Exception("INVALID_WINDOW_ACTION")

                if command == "provider_save_config":
                    cfg = args["config"]
                    base_url = cfg["base_url"]
                    model = cfg["model"]
                    native_schema = bool(cfg["native_schema"])
                    _validate_provider_url_like_rust(base_url)
                    if not model or len(model) > 256:
                        raise Exception("PROVIDER_CONFIG")
                    secret = args.get("secret")
                    clear_secret = bool(args.get("clearSecret", False))
                    if clear_secret:
                        state["secret"] = ""
                    elif secret:
                        state["secret"] = secret
                    present = bool(state["secret"])
                    params = {
                        "base_url": base_url,
                        "model": model,
                        "native_schema": native_schema,
                        "secret_reference": "windows-credential:primary" if present else "not_configured",
                        "_host_nonce": host_nonce,
                    }
                    res = await main_mod.dispatch(
                        Request(v=1, id=uuid.uuid4().hex, method="provider.config.save", params=params),
                        {},
                        work,
                    )
                    res["secret_configured"] = present
                    return res

                if command == "agent_restart":
                    work.close()
                    new_work = Workspace(data_dir, host_nonce)
                    new_work.task_service = TaskService(new_work)
                    state["work"] = new_work
                    grants.clear()
                    return {"restarted": True}

                if command == "task_start":
                    cfg = args["config"]
                    secret = str(state["secret"])
                    if not secret:
                        raise Exception("PROVIDER_NOT_CONFIGURED")
                    params = {
                        "project_id": cfg["project_id"],
                        "installation_id": cfg["installation_id"],
                        "assignment_id": cfg["assignment_id"],
                        "mode": cfg["mode"],
                        "intent": cfg["intent"],
                        "decisions": cfg.get("decisions") or {},
                        **({"source_run_id": cfg["source_run_id"]} if cfg.get("source_run_id") else {}),
                        "_host_nonce": host_nonce,
                        "_api_key": secret,
                    }
                    if isinstance(work.task_service.model, FakeModel):
                        params.pop("_api_key")
                    return await main_mod.dispatch(
                        Request(v=1, id=uuid.uuid4().hex, method="task.start", params=params),
                        {},
                        work,
                    )

                if command != "agent_request":
                    raise AssertionError(f"Unsupported Tauri command: {command}")

                request = args["request"]
                method = request["method"]
                if method in {"provider.config.save", "system.shutdown"}:
                    raise Exception("METHOD_DENIED")
                params = dict(request["params"])
                if any(str(k).startswith("_") for k in params):
                    raise Exception("RESERVED_PARAMS")
                if "location_token" in params:
                    token = params.pop("location_token")
                    params["_authorized_path"] = grants.pop(token)
                    params["_host_nonce"] = host_nonce
                if method == "provider.probe":
                    params = {"_host_nonce": host_nonce, "_api_key": str(state["secret"])}

                result = await main_mod.dispatch(
                    Request(v=1, id=request["id"], method=method, params=params),
                    {},
                    work,
                )
                if method == "provider.get":
                    result["secret_configured"] = bool(state["secret"])
                if method == "curriculum.bootstrap":
                    state["bootstrap"] = {
                        "chapters": len(result.get("chapters", [])),
                        "assignments": len(result.get("assignments", [])),
                        "roles": len(result.get("roles", [])),
                    }
                return result
            except Fault as error:
                raise Exception(json.dumps({"code": error.code, "message": error.message}, ensure_ascii=False)) from None

        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, channel="chromium")
                context = browser.new_context(viewport={"width": 1200, "height": 700}, device_scale_factor=2)
                page = context.new_page()
                page.set_default_timeout(15000)
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on("dialog", lambda dialog: dialog.accept())
                page.expose_binding("testIpc", bridge)
                page.add_init_script(
                    "window.__TAURI_INTERNALS__={"
                    "invoke:(command,args)=>window.testIpc(command,args),"
                    "transformCallback:()=>1,"
                    "unregisterCallback:()=>{}"
                    "};"
                    "window.__TAURI_EVENT_PLUGIN_INTERNALS__={unregisterListener:()=>{}};"
                )

                page.goto(f"http://127.0.0.1:{server.server_port}")

                # a) Topbar renders, curriculum.bootstrap loads 10 chapters / 13 assignments / 13 roles, theme switch works
                expect(page.locator("header.topbar .brand")).to_have_attribute("title", "分阶约束·渐进引导：多智能体协同的前端开发智能助学环境")
                expect(page.locator("header.topbar .logo")).to_have_attribute("aria-label", "分阶约束·渐进引导：多智能体协同的前端开发智能助学环境")
                expect(page.locator(".connection.ok")).to_have_text("已连接", timeout=15000)
                expect(page.get_by_role("status")).to_contain_text("13 位专业角色", timeout=20000)

                bootstrap = state["bootstrap"]
                assert bootstrap == {"chapters": 10, "assignments": 13, "roles": 13}, bootstrap
                assert page.locator('select[aria-label="切换项目"] option').count() == 13

                page.get_by_role("button", name="模型与系统设置", exact=True).click()
                set_theme_dlg = page.get_by_role("dialog")
                set_theme_dlg.get_by_role("button", name="外观与主题", exact=True).click()
                theme_group = set_theme_dlg.get_by_role("group", name="界面主题模式")
                theme_group.get_by_role("button", name="暗色模式", exact=True).click()
                expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                theme_group.get_by_role("button", name="亮色模式", exact=True).click()
                expect(page.locator("html")).to_have_attribute("data-theme", "light")
                theme_group.get_by_role("button", name="跟随系统", exact=True).click()
                expect(theme_group.get_by_role("button", name="跟随系统", exact=True)).to_have_class("active")
                set_theme_dlg.get_by_role("button", name="关闭设置", exact=True).click()

                # b) Create & open project via ProjectExplorer, edit index.html in Monaco + Ctrl+S, live preview & viewports
                explorer = page.locator("aside.explorer-pane")
                proj_select = explorer.locator('select[aria-label="切换最近项目"]')
                explorer.get_by_role("button", name="＋新建").click()
                dlg = page.get_by_role("dialog")
                expect(dlg).to_be_visible()
                dlg.locator("label", has_text="项目名称").locator("input").fill("工作台验证站点")
                dlg.get_by_role("button", name="选择目录").click()
                dlg.get_by_role("button", name="创建项目").click()
                expect(proj_select.locator("option:checked")).to_have_text("工作台验证站点")
                expect(explorer.locator(".root-chip")).to_contain_text("工作台验证站点")

                # Close project then open existing local directory via ProjectExplorer
                explorer.get_by_role("button", name="关闭", exact=True).click()
                expect(proj_select).to_have_value("")
                expect(explorer.locator(".root-chip")).to_have_count(0)
                explorer.get_by_role("button", name="打开", exact=True).click()
                expect(proj_select.locator("option:checked")).to_have_text("已存在本地项目")
                expect(explorer.locator(".root-chip")).to_contain_text("已存在本地项目")
                expect(page.locator(".file-title-group strong")).to_have_text("index.html")
                # Switch to Source Control (版本管理) view and back to Explorer (文件资源管理器)
                explorer.get_by_role("button", name="源代码管理（版本管理）").click()
                expect(explorer.get_by_label("源代码管理视图")).to_be_visible()
                explorer.get_by_role("button", name="文件资源管理器").click()
                expect(explorer.get_by_role("tree", name="项目目录树")).to_be_visible()

                # Edit index.html in Monaco and save via Ctrl+S
                page.locator(".code-column .monaco-editor .view-lines").click()
                page.keyboard.press("Control+a")
                page.keyboard.press("Backspace")
                edited_html = (
                    '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                    '<title>工作台E2E</title><link rel="stylesheet" href="styles.css"></head>'
                    '<body><main><h1>实时预览已同步</h1><p>Monaco保存验证</p></main>'
                    '<script src="main.js"></script></body></html>'
                )
                page.keyboard.insert_text(edited_html)
                expect(page.locator("#save-file")).to_be_enabled()
                page.keyboard.press("Control+s")
                expect(page.get_by_role("status")).to_contain_text("已保存并创建安全快照")
                expect(page.locator("#save-file")).to_be_disabled()

                # Switch to split view (`代码+预览`) and verify live preview iframe renders edited HTML & viewport buttons work
                page.get_by_role("group", name="代码与预览视图").get_by_role("button", name="代码+预览", exact=True).click()
                expect(page.locator(".live-dot.on")).to_be_visible()
                iframe_loc = page.locator('iframe[title="实时本地预览"]')
                expect(iframe_loc).to_be_visible()
                src_attr = iframe_loc.get_attribute("src") or ""
                assert src_attr.startswith("http://127.0.0.1:") and "/index.html" in src_attr, src_attr
                expect(page.frame_locator('iframe[title="实时本地预览"]').locator("h1")).to_have_text("实时预览已同步")

                vp_group = page.get_by_role("group", name="视口宽度")
                for vp_label in ("1280", "768", "375"):
                    vp_group.get_by_role("button", name=vp_label, exact=True).click()
                    style_val = iframe_loc.get_attribute("style") or ""
                    assert f"width: {vp_label}px" in style_val, (vp_label, style_val)
                vp_group.get_by_role("button", name="自适应", exact=True).click()
                assert "width: 100%" in (iframe_loc.get_attribute("style") or "")

                # c) Open built-in terminal (`终端`), run `pwd`, test multi-tab PowerShell + CMD, close terminal
                page.get_by_role("button", name="显示下终端栏", exact=True).click()
                term = page.get_by_role("region", name="项目内置终端")
                expect(term).to_be_visible()
                term_input = term.locator('input[aria-label="终端命令输入"]')
                term_input.fill("pwd")
                term_input.press("Enter")
                expect(term.locator(".terminal-entry")).to_contain_text("exit 0")
                expect(term.locator(".terminal-stdout")).to_contain_text("已存在本地项目")
                term.get_by_label("选择终端类型").select_option("cmd")
                term.get_by_role("button", name="＋新建终端", exact=True).click()
                expect(term.get_by_role("tab")).to_have_count(2)
                term.get_by_role("button", name="关闭 CMD 1", exact=True).click()
                expect(term.get_by_role("tab")).to_have_count(1)
                page.get_by_role("button", name="隐藏下终端栏", exact=True).click()
                expect(term).to_be_hidden()

                # d) Open `13角色图谱` modal, verify 13 cards & category filters (13 / 10 / 3), Escape to close
                page.get_by_role("button", name="13角色图谱", exact=True).click()
                roles_dlg = page.get_by_role("dialog")
                expect(roles_dlg).to_be_visible()
                expect(roles_dlg.locator("#dialog-title")).to_contain_text("13 位专业智能体角色图谱")
                expect(roles_dlg.locator(".role-map-card")).to_have_count(13)
                roles_dlg.get_by_role("button", name="1–10章主责 (10)", exact=True).click()
                expect(roles_dlg.locator(".role-map-card")).to_have_count(10)
                roles_dlg.get_by_role("button", name="跨章协同 (3)", exact=True).click()
                expect(roles_dlg.locator(".role-map-card")).to_have_count(3)
                roles_dlg.get_by_role("button", name="全部角色 (13)", exact=True).click()
                expect(roles_dlg.locator(".role-map-card")).to_have_count(13)
                page.keyboard.press("Escape")
                expect(roles_dlg).to_be_hidden()

                # e) Verify Ctrl+S created safety snapshot + external-conflict two-column red/blue DiffViewer (.sbs-diff-shell)
                work: Workspace = state["work"]  # type: ignore[assignment]
                active_pid = work.setting("workspace")["project_id"]
                snaps = work.dispatch("snapshot.list", {"project_id": active_pid})["snapshots"]
                assert any("保存文件前" in s["label"] for s in snaps), snaps

                page.locator(".code-column .monaco-editor .view-lines").click()
                page.keyboard.press("Control+a")
                page.keyboard.press("Backspace")
                draft_html = (
                    '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                    '<title>工作台E2E</title><link rel="stylesheet" href="styles.css"></head>'
                    '<body><main><h1>本地草稿Diff标题</h1><p>新增一行用于Diff</p></main>'
                    '<script src="main.js"></script></body></html>'
                )
                page.keyboard.insert_text(draft_html)
                expect(page.locator("#save-file")).to_be_enabled()

                disk_html = (
                    '<!doctype html>\n<html lang="zh-CN">\n<head><meta charset="utf-8">\n'
                    '<title>工作台E2E</title>\n<link rel="stylesheet" href="styles.css">\n</head>\n'
                    '<body><main>\n<h1>静夜思</h1>\n<p>唐 · 李白</p>\n'
                    '<p>床前明月光，疑是地上霜。</p>\n<p>举头望明月，低头思故乡。</p>\n</main></body></html>\n'
                )
                (existing_proj_dir / "index.html").write_text(disk_html, encoding="utf-8")
                page.evaluate("window.dispatchEvent(new Event('focus'))")
                conflict_bar = page.locator(".conflict-bar")
                expect(conflict_bar).to_be_visible()
                conflict_bar.get_by_role("button", name="对比差异", exact=True).click()

                diff_panel = page.locator(".inline-diff-panel")
                expect(diff_panel).to_be_visible()
                expect(diff_panel).to_contain_text("文件冲突对比")
                sbs = diff_panel.locator(".sbs-diff-shell")
                expect(sbs).to_be_visible()
                expect(sbs).to_contain_text("原代码（磁盘文件）")
                expect(sbs).to_contain_text("Diff 差异（当前草稿）")
                expect(sbs.locator(".diff-stat-pill.diff-del")).to_be_visible()
                expect(sbs.locator(".diff-stat-pill.diff-add")).to_be_visible()
                expect(sbs.locator(".sbs-diff-monaco .monaco-diff-editor")).to_be_visible()
                diff_panel.get_by_role("button", name="保留草稿并返回编辑器", exact=True).click()
                expect(diff_panel).to_be_hidden()
                conflict_bar.get_by_role("button", name="放弃草稿重载", exact=True).click()
                expect(conflict_bar).to_be_hidden()
                expect(page.locator("#save-file")).to_be_disabled()

                # f) AgentPanel tabs + Ch10 release.check + memory candidate/toggle check
                work.memory.record_evidence(
                    project_id=active_pid,
                    run_id="wb-stu-1",
                    knowledge_id="ch03.3.typography_color",
                    actor="student",
                    assistance_level="independent",
                    observation="首次独立练习缺少对比度检查",
                    outcome="error",
                )
                work.memory.record_evidence(
                    project_id=active_pid,
                    run_id="wb-stu-2",
                    knowledge_id="ch03.3.typography_color",
                    actor="student",
                    assistance_level="independent",
                    observation="第二次独立练习仍需注意标题字号层级",
                    outcome="error",
                )

                agent_tabs = page.get_by_role("tablist", name="智能体工作区页签")
                for tname in ("角色协同", "记录与画像"):
                    expect(agent_tabs.get_by_role("tab", name=tname)).to_be_visible()
                agent_tabs.get_by_role("tab", name="记录与画像").click()

                sub_tabs = page.get_by_role("tablist", name="记录与发布子视图")
                sub_tabs.get_by_role("tab", name="全站发布").click()
                page.get_by_role("button", name="运行全站发布检查", exact=True).click()
                expect(page.get_by_role("status")).to_contain_text("第 10 章全站检查通过")
                expect(page.locator(".records-pane .agent-card")).to_contain_text("全站状态：通过 · 链接 pass · 敏感 pass")

                sub_tabs.get_by_role("tab", name="学习画像").click()
                mem_toggle = page.locator('.mem-toolbar input[type="checkbox"]')
                expect(mem_toggle).to_be_checked()
                mem_toggle.uncheck()
                expect(page.get_by_role("status")).to_contain_text("已关闭跨任务学习画像")
                mem_toggle.check()
                expect(page.get_by_role("status")).to_contain_text("已开启跨任务学习画像")
                page.locator(".tiny-tabs").get_by_role("button", name="提示(").click()
                expect(page.locator(".mem-item").first).to_contain_text("待确认")
                page.locator(".mem-item").first.get_by_role("button", name="确认", exact=True).click()
                expect(page.get_by_role("status")).to_contain_text("已确认学习提示")
                expect(page.locator(".mem-item").first).to_contain_text("已确认")
                page.get_by_label("切换项目").select_option("P09")
                agent_tabs.get_by_role("tab", name="记录与画像").click()
                sub_tabs.get_by_role("tab", name="学习画像").click()
                profile = page.locator(".lp-profile")
                expect(profile).to_contain_text("数组与对象")
                expect(profile.locator(".lp-row")).to_have_count(4)
                profile.get_by_role("button", name="练一题").click()
                profile.get_by_role("button", name="NaN", exact=True).click()
                profile.get_by_role("button", name="提交作答").click()
                expect(profile.locator(".lp-row").first).to_contain_text("独立达成")
                profile.locator(".lp-row").nth(1).click()
                expect(profile.get_by_label("JavaScript 函数")).to_be_visible()
                profile.get_by_role("button", name="查看提示").click()
                expect(profile.locator(".lp-feedback")).to_contain_text("从 0 开始")
                profile.get_by_label("JavaScript 函数").fill(
                    "function sumWords(rows) {\n  let total = 0;\n  for (let i = 0; i < rows.length; i++) {\n"
                    "    total += rows[i].words || 0;\n  }\n  return total;\n}"
                )
                profile.get_by_role("button", name="提交作答").click()
                expect(profile.locator(".lp-feedback")).to_contain_text("4/4", timeout=20000)
                expect(profile.locator(".lp-row").nth(1)).to_contain_text("提示后达成", timeout=20000)
                assert profile.evaluate("(node) => node.scrollWidth <= node.clientWidth + 1")
                profile.locator(".lp-row").nth(1).click()
                expect(profile.locator(".lp-exercise")).to_have_count(0)
                profile.evaluate("(node) => {node.scrollTop = 0}")
                (artifacts_dir / "screenshots").mkdir(parents=True, exist_ok=True)
                page.locator(".records-pane").screenshot(path=str(artifacts_dir / "screenshots" / "learning-profile.png"))
                page.get_by_label("切换项目").select_option("P01")

                # Switch back to 角色协同 for card/intent & layout checks
                agent_tabs.get_by_role("tab", name="角色协同").click()
                assert page.locator('select[aria-label="学习模式"]').count() == 0
                role_strip = page.locator(".role-strip").first
                expect(role_strip.get_by_role("button", name="答疑导师")).to_be_visible()
                intent_bar = page.locator(".card-intent-bar")
                assert intent_bar.get_by_role("button", name="生成", exact=True).count() == 0
                for fn_name in ("诊断", "设计"):
                    btn = intent_bar.get_by_role("button", name=fn_name, exact=True)
                    expect(btn).to_be_visible()
                    expect(btn).to_be_enabled()
                assert intent_bar.get_by_role("button", name="答疑", exact=True).count() == 0
                intent_bar.get_by_role("button", name="诊断", exact=True).click()
                expect(intent_bar.get_by_role("button", name="诊断", exact=True)).to_have_attribute("aria-pressed", "true")
                role_strip.get_by_role("button", name="答疑导师").click()
                expect(page.locator(".role-card")).to_contain_text("专职功能：全项目教学答疑")
                assert page.locator(".card-intent-bar").count() == 0
                role_strip.get_by_role("button", name="环境助手").click()

                # g) Model & Tools Settings -> loopback HTTP save without leaking secret to SQLite
                secret_token = "sk-workbench-loopback-secret-never-leak"
                page.locator("header.topbar nav").get_by_role("button", name="模型与系统设置", exact=True).click()
                set_dlg = page.get_by_role("dialog")
                expect(set_dlg).to_be_visible()
                set_dlg.locator('input[aria-label="API地址"]').fill("http://127.0.0.1:8045/v1")
                set_dlg.locator('input[aria-label="模型ID"]').fill("local-loopback-model")
                set_dlg.locator('input[aria-label="API密钥"]').fill(secret_token)
                set_dlg.get_by_role("button", name="保存模型设置", exact=True).click()
                expect(page.get_by_role("status")).to_contain_text("已保存并启用 local-loopback-model")
                set_dlg.get_by_role("button", name="自定义编辑器与预览浏览器").click()
                expect(set_dlg.locator('input[aria-label="沙盒存放目录"]')).to_be_visible()
                set_dlg.locator(".modal-field", has_text="内置项目沙盒存放目录").get_by_role("button", name="选择目录").click()
                set_dlg.get_by_role("button", name="保存工具设置", exact=True).click()
                expect(page.get_by_role("status")).to_contain_text("沙盒目录设置已保存")
                set_dlg.get_by_role("button", name="关闭设置", exact=True).click()
                expect(set_dlg).to_be_hidden()

                dump_text = "\n".join(work.db.iterdump())
                assert secret_token not in dump_text, "Secret leaked to SQLite!"
                prov = work.provider_get()
                assert prov["base_url"] == "http://127.0.0.1:8045/v1", prov
                assert prov["model"] == "local-loopback-model", prov

                check_agent_answers(page, work, artifacts_dir / "screenshots")

                # h) Ask for a plan, opt in to generation, then reject all / accept a subset.
                review_html = disk_html.replace("静夜思", "样式审阅").replace("styles.css", "review.css")
                review_css = "h1 { color: #173d4c; }\n"
                plan = {"summary": "建议修改标题并替换样式表", "change_plan": {
                    "kind": "code", "instructions": "修改标题，并将样式引用替换成新建的 review.css。",
                }}
                proposed = {"summary": "调整标题和样式表", "changes": [
                    {"path": "index.html", "content": review_html},
                    {"path": "review.css", "content": review_css},
                ]}
                work.task_service.model = FakeModel([plan, proposed, plan, proposed])
                views = page.get_by_role("group", name="代码与预览视图")
                views.get_by_role("button", name="全屏预览").click()
                page.get_by_label("切换项目").select_option("P04")
                intent_bar.get_by_role("button", name="设计", exact=True).click()
                index_path = existing_proj_dir / "index.html"
                original = index_path.read_bytes()
                followup = page.get_by_label("继续追问或切换智能体角色")
                def resolve_decisions(next_step):
                    for _ in range(4):
                        decide = page.get_by_role("button", name="提交决定并继续执行")
                        expect(next_step.or_(decide)).to_be_visible(timeout=20000)
                        if next_step.is_visible():
                            return
                        decision_input = page.get_by_label("学生决定输入")
                        if decision_input.is_visible():
                            decision_input.fill("明确区分标题和正文")
                        else:
                            page.locator('input[name="student-decision"]').first.check()
                        heading = page.get_by_role("heading", name=re.compile("需要你的决定"))
                        previous_prompt = heading.inner_text()
                        decide.click()
                        expect(page.get_by_role("heading", name=previous_prompt, exact=True)).to_be_hidden(timeout=20000)
                    expect(next_step).to_be_visible()

                for reject_all in (True, False):
                    generate = page.get_by_role("button", name="按此方案生成代码", exact=True)
                    if reject_all:
                        expect(generate).to_have_count(0)
                        prompt = page.get_by_label("向当前智能体角色提问或下达任务")
                        prompt.fill("如何调整标题并替换样式表？")
                        prompt.press("Enter")
                    else:
                        followup.fill("再给出修改标题和样式表的方案。")
                        followup.press("Enter")

                    resolve_decisions(generate)
                    expect(generate).to_be_enabled()
                    assert index_path.read_bytes() == original
                    assert not (existing_proj_dir / "review.css").exists()
                    generate.click()
                    proposal = page.get_by_text("待确认修改提案（2 个文件）")
                    resolve_decisions(proposal)
                    expect(proposal).to_be_visible()
                    page.get_by_role("button", name="审阅 Diff", exact=True).click()
                    review_panel = page.get_by_role("region", name="逐项审阅代码改动")
                    expect(review_panel).to_be_visible()
                    groups = review_panel.get_by_role("group")
                    expect(groups).to_have_count(2)
                    linked = groups.filter(has_text="review.css")
                    independent = groups.filter(has_text="样式审阅").filter(has_not_text="review.css")
                    expect(linked).to_have_count(1)
                    expect(independent).to_have_count(1)
                    submit = review_panel.locator(".proposal-review-submit button")
                    expect(submit).to_be_disabled()
                    linked.get_by_role("button", name="✕ 拒绝", exact=True).click()
                    expect(submit).to_be_disabled()
                    independent.get_by_role("button", name="✕ 拒绝" if reject_all else "✓ 接受", exact=True).click()
                    expect(submit).to_be_enabled()
                    submit.click()
                    expect(review_panel).to_be_hidden()
                    expected = original if reject_all else original.replace(
                        "静夜思".encode(), "样式审阅".encode()
                    )
                    assert index_path.read_bytes() == expected
                    assert not (existing_proj_dir / "review.css").exists()
                expect(page.locator(".code-column .monaco-editor")).to_be_visible()
                views.get_by_role("button", name="代码+预览").click()
                heading = page.frame_locator('iframe[title="实时本地预览"]').locator("h1")
                expect(heading).to_have_text("样式审阅")

                # i) Zero horizontal overflow at 1200x700 and 900x600, zero pageerrors
                layout_checks = {}
                for vp_name, vp in [("1200x700", {"width": 1200, "height": 700}), ("900x600", {"width": 900, "height": 600})]:
                    page.set_viewport_size(vp)
                    page.wait_for_timeout(120)
                    layout_checks[vp_name] = check_viewport_layout(page, vp_name)

                page.set_viewport_size({"width": 1200, "height": 700})
                page.wait_for_timeout(120)
                shot_path = artifacts_dir / "screenshots" / "workbench-ui-view.png"
                shot_path.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(shot_path), full_page=True, scale="css")

                assert not page_errors, f"Uncaught page errors: {page_errors}"

                report = {
                    "status": "pass",
                    "scope": "3-pane IDE Workbench headless E2E verification",
                    "bootstrap": bootstrap,
                    "live_preview_url": src_attr,
                    "theme_actions": state["theme_actions"],
                    "layout_checks": layout_checks,
                    "checks": [
                        "topbar_and_curriculum_bootstrap_10ch_13proj_13roles",
                        "theme_switch_system_light_dark",
                        "explorer_create_close_open_and_monaco_ctrl_s_live_preview_viewports",
                        "builtin_terminal_pwd_and_close",
                        "role_atlas_filter_13_10_3_escape_close",
                        "safety_snapshot_and_external_conflict_sbs_red_blue_diff_viewer",
                        "agent_panel_tabs_ch10_release_check_and_memory_toggle_confirm",
                        "learning_profile_p09_choice_hint_code_local_coach",
                        "loopback_http_provider_save_secret_isolated_from_sqlite",
                        "rich_answers_highlighting_copy_narrow_sidebar_and_verified_evidence",
                        "sse_partial_reading_autoscroll_pause_resume_cancel",
                        "source_jump_from_preview_and_draft_relocation",
                        "read_only_plan_then_generate_and_review_all_reject_or_partial_apply",
                        "zero_horizontal_overflow_1200x700_and_900x600_zero_pageerrors",
                    ],
                    "native_gui_tested": False,
                    "page_errors": page_errors,
                }
                report_dir = artifacts_dir / "reports" if os.environ.get("FLA_UI_ARTIFACTS") else REPORTS
                report_path = report_dir / "workbench-ui-report.json"
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                print(json.dumps(report, ensure_ascii=False))
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            state["work"].close()  # type: ignore[union-attr]


if __name__ == "__main__":
    main()
