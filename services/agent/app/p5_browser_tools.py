"""P5 隔离浏览器工具：逻辑用例执行、多视口响应式检查、localStorage 隔离验证。

安全边界（WEB-01 / WEB-02 / WEB-03）：
- 绝不使用 Node 执行任意生成 JS；所有 JS 与页面一律在 ``WindowsJob`` 包裹的独立
  Playwright Chromium 子进程中运行。
- 只从临时回环 ``127.0.0.1`` 服务提供内存文件，强制 ``connect-src 'none'`` 与
  ``--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1``，拦截一切外部请求。
- 超时后关闭 ``WindowsJob`` 强杀整个工作进程树（含 driver 与 Chromium 渲染进程），
  并抛出 ``Fault("TOOL_TIMEOUT", ...)``。
"""
from __future__ import annotations

import base64
import copy
import json
import mimetypes
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from .browser import ensure_browser_ready, inject_project_assets
from .protocol import Fault
from .winjob import WindowsJob

MAX_JS_SOURCE = 128_000
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
CSP_HEADER = (
    "default-src 'self' data: blob:; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "connect-src 'none'; "
    "frame-src 'none'; "
    "object-src 'none'; "
    "worker-src 'none'; "
    "form-action 'none'; "
    "base-uri 'none'"
)
CHROMIUM_ARGS = [
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-quic",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
]


class _ActionError(Exception):
    """隔离浏览器页面交互失败（非 Playwright/Chromium 启动损坏）。"""

    def __init__(self, message: str, details: dict[str, Any], code: str = "ACTION_FAILED") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


def _json_equal(actual: Any, expected: Any) -> bool:
    """严格 JSON 值相等：区分 bool 与 int，浮点允许极小误差。"""
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(float(actual) - float(expected)) <= 1e-9
    if isinstance(expected, list) and isinstance(actual, list):
        return len(actual) == len(expected) and all(_json_equal(a, e) for a, e in zip(actual, expected))
    if isinstance(expected, dict) and isinstance(actual, dict):
        return set(actual) == set(expected) and all(_json_equal(actual[k], expected[k]) for k in expected)
    return actual == expected


def _run_worker(payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    if timeout <= 0 or timeout > 120:
        raise Fault("INVALID_PARAMS", "timeout 必须在 0 到 120 秒之间")
    env = os.environ.copy()
    agent_root = str(Path(__file__).resolve().parents[1])
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{agent_root}{os.pathsep}{existing_pp}" if existing_pp else agent_root

    command = (
        [sys.executable, "--p5-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-m", "app.p5_browser_tools", "--worker"]
    )
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    job: WindowsJob | None = None
    try:
        job = WindowsJob(proc.pid)
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        out, _ = proc.communicate(encoded, timeout=timeout)
    except subprocess.TimeoutExpired:
        if job:
            job.close()
            job = None
        proc.kill()
        proc.wait()
        raise Fault("TOOL_TIMEOUT", "隔离浏览器工具超时，已关闭整个工作进程树") from None
    finally:
        if job:
            job.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    if proc.returncode:
        raise Fault(
            "BROWSER_UNAVAILABLE",
            "内置浏览器工作进程异常退出，逻辑/多视口/存储验证暂不可用；本地文件编辑、快照恢复、课程阅读与静态导出不受影响。",
            {"browsers_path": payload.get("browsers"), "non_browser_features_available": True},
        )
    if len(out) > MAX_OUTPUT_BYTES:
        raise Fault("SIZE_LIMIT", "浏览器工具返回结果超过限制")
    try:
        result = json.loads(out.decode("utf-8"))
    except ValueError:
        raise Fault(
            "BROWSER_UNAVAILABLE",
            "内置浏览器组件返回异常输出，可能已损坏；非浏览器功能仍可正常使用。",
            {"browsers_path": payload.get("browsers"), "non_browser_features_available": True},
        ) from None
    if "error" in result:
        raise Fault(
            result.get("error_code", "BROWSER_UNAVAILABLE"),
            result["error"],
            result.get("details") or {"browsers_path": payload.get("browsers"), "non_browser_features_available": True},
        )
    return result


def run_logic_cases(js_source: str, cases: list[dict[str, Any]], *, timeout: int = 8) -> dict[str, Any]:
    """在隔离 Chromium 页面执行第 6 章纯逻辑 JS 并运行用例。"""
    if not isinstance(js_source, str):
        raise Fault("INVALID_PARAMS", "js_source 必须是字符串")
    if len(js_source.encode("utf-8")) > MAX_JS_SOURCE:
        raise Fault("SIZE_LIMIT", "JS 代码超过 128KiB 限制")
    if not isinstance(cases, list) or len(cases) > 100:
        raise Fault("INVALID_PARAMS", "cases 必须是长度不超过 100 的列表")

    html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>逻辑用例沙箱</title></head>'
        '<body><script src="student.js"></script></body></html>'
    )
    files = {
        "index.html": base64.b64encode(html.encode("utf-8")).decode("ascii"),
        "student.js": base64.b64encode(js_source.encode("utf-8")).decode("ascii"),
    }
    browsers_dir = ensure_browser_ready()
    payload = {
        "task": "logic_cases",
        "files": files,
        "entry": "index.html",
        "cases": cases,
        "timeout_ms": max(int(timeout * 1000) + 5000, 15000),
        "browsers": str(browsers_dir),
    }
    raw = _run_worker(payload, timeout=float(timeout))
    results: list[dict[str, Any]] = []
    passed = 0
    for idx, item in enumerate(raw.get("raw_results", [])):
        case = cases[idx] if idx < len(cases) else {}
        case_ok = bool(item.get("ok"))
        actual = item.get("actual")
        error = item.get("error")
        if case_ok and "expected" in case:
            case_ok = _json_equal(actual, case["expected"])
            if not case_ok and error is None:
                error = "actual_mismatch"
        if raw.get("page_errors"):
            case_ok = False
        if case_ok:
            passed += 1
        results.append(
            {
                "index": idx,
                "name": case.get("name") or f"case-{idx + 1}",
                "passed": case_ok,
                "actual": actual,
                "expected": case.get("expected"),
                "error": error,
            }
        )
    total = len(cases)
    status = "pass" if (not raw.get("page_errors") and passed == total) else "fail"
    return {
        "status": status,
        "passed": passed,
        "total": total,
        "results": results,
        "page_errors": raw.get("page_errors", []),
        "logs": raw.get("logs", []),
        "blocked_requests": raw.get("blocked_requests", 0),
        "csp_violations": raw.get("csp_violations", 0),
        "origin": "ephemeral-loopback",
    }


def capture_responsive(
    files: dict[str, bytes],
    *,
    entry: str = "index.html",
    viewports: tuple[tuple[int, int], ...] = ((375, 812), (768, 1024), (1280, 800)),
    timeout: int = 15,
) -> dict[str, Any]:
    """在隔离 Chromium 中按多档视口截图并检测水平溢出与外部请求拦截。"""
    if not isinstance(files, dict) or not files:
        raise Fault("INVALID_PARAMS", "files 必须是非空字典")
    if sum(len(data) for data in files.values()) > MAX_TOTAL_BYTES:
        raise Fault("SIZE_LIMIT", "预览文件总大小超过 32MiB 限制")
    if entry not in files:
        raise Fault("FILE_NOT_FOUND", f"入口文件 {entry} 不存在")
    vp_list = [[int(w), int(h)] for w, h in viewports]
    if not vp_list or any(w <= 0 or h <= 0 for w, h in vp_list):
        raise Fault("INVALID_PARAMS", "视口尺寸必须是正整数")

    browsers_dir = ensure_browser_ready()
    payload = {
        "task": "responsive",
        "files": {name: base64.b64encode(data).decode("ascii") for name, data in files.items()},
        "entry": entry,
        "viewports": vp_list,
        "timeout_ms": max(int(timeout * 1000) + 5000, 15000),
        "browsers": str(browsers_dir),
    }
    return _run_worker(payload, timeout=float(timeout))


def verify_storage_isolation(
    files: dict[str, bytes],
    *,
    entry: str = "index.html",
    storage_state: dict[str, Any] | None = None,
    test_mode: bool = False,
    timeout: int = 12,
    actions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """验证第 8 章 localStorage 持久化、刷新保留与 test_mode 零污染隔离。"""
    if not isinstance(files, dict) or not files:
        raise Fault("INVALID_PARAMS", "files 必须是非空字典")
    if sum(len(data) for data in files.values()) > MAX_TOTAL_BYTES:
        raise Fault("SIZE_LIMIT", "预览文件总大小超过 32MiB 限制")
    if entry not in files:
        raise Fault("FILE_NOT_FOUND", f"入口文件 {entry} 不存在")

    browsers_dir = ensure_browser_ready()
    preserved_input_state = copy.deepcopy(storage_state) if storage_state else {}
    payload = {
        "task": "storage_isolation",
        "files": {name: base64.b64encode(data).decode("ascii") for name, data in files.items()},
        "entry": entry,
        "storage_state": {} if test_mode else copy.deepcopy(preserved_input_state),
        "test_mode": bool(test_mode),
        "actions": list(actions or ()),
        "timeout_ms": max(int(timeout * 1000) + 5000, 15000),
        "browsers": str(browsers_dir),
    }
    result = _run_worker(payload, timeout=float(timeout))
    if test_mode:
        # test_mode=True 绝不覆盖或污染真实项目 storage_state；原样保留传入的真实状态。
        result["_storage_state"] = preserved_input_state
        result["real_storage_preserved"] = True
    return result


# ============================================================================== 隔离工作进程
def _start_local_server(files: dict[str, bytes], entry: str):
    def resource(raw_path: str) -> str | None:
        name = unquote(urlsplit(raw_path).path).lstrip("/")
        if not name:
            name = entry
        if "\\" in name or ":" in name or any(p in {".", "..", ""} for p in name.split("/")):
            return None
        return name if name in files else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            name = resource(self.path)
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or name is None:
                self.send_error(404)
                return
            suffix = Path(name).suffix.lower()
            mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
            charset = "; charset=utf-8" if suffix in {".html", ".htm", ".css", ".js", ".json", ".txt"} else ""
            data = inject_project_assets(files[name], name, files) if suffix in {".html", ".htm"} else files[name]
            self.send_response(200)
            self.send_header("Content-Type", mime + charset)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", CSP_HEADER)
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, resource


def _attach_isolation(context, origin: str, port: int, resource_fn, blocked: list[str], loaded: set[str], seen_blocked: set[int] | None = None):
    def route(item):
        url = urlsplit(item.request.url)
        if (
            url.scheme == "http"
            and url.netloc == f"127.0.0.1:{port}"
            and item.request.method == "GET"
        ):
            name = resource_fn(item.request.url)
            if name is not None:
                loaded.add(name)
                item.continue_()
                return
        if seen_blocked is None or id(item.request) not in seen_blocked:
            if seen_blocked is not None:
                seen_blocked.add(id(item.request))
            blocked.append(item.request.url)
        item.abort()

    context.route("**/*", route)
    context.route_web_socket("**/*", lambda ws: ws.close())


def _wire_page(page, csp: list[str], page_errors: list[str], logs: list[str], timeout_ms: int, blocked: list[str] | None = None, seen_blocked: set[int] | None = None):
    page.set_default_timeout(timeout_ms)
    page.on("dialog", lambda dialog: dialog.dismiss())
    page.on("popup", lambda popup: popup.close())
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    def on_request_failed(req):
        if blocked is not None and (seen_blocked is None or id(req) not in seen_blocked):
            if seen_blocked is not None:
                seen_blocked.add(id(req))
            blocked.append(req.url)

    page.on("requestfailed", on_request_failed)

    def on_console(message):
        text = message.text
        if "content security policy" in text.lower():
            csp.append(text)
        elif message.type in {"log", "info", "warn", "error"}:
            logs.append(text)

    page.on("console", on_console)


def _worker_logic_cases(pw, request, server, origin, resource_fn) -> dict[str, Any]:
    timeout_ms = int(request.get("timeout_ms", 15000))
    browser = pw.chromium.launch(headless=True, channel="chromium", args=CHROMIUM_ARGS)
    blocked: list[str] = []
    seen_blocked: set[int] = set()
    csp: list[str] = []
    page_errors: list[str] = []
    logs: list[str] = []
    loaded: set[str] = set()
    try:
        context = browser.new_context(
            viewport={"width": 800, "height": 600},
            service_workers="block",
            accept_downloads=False,
            permissions=[],
        )
        _attach_isolation(context, origin, server.server_port, resource_fn, blocked, loaded, seen_blocked)
        page = context.new_page()
        _wire_page(page, csp, page_errors, logs, timeout_ms, blocked, seen_blocked)
        page.goto(origin + "/" + quote(request["entry"], safe="/"), wait_until="load", timeout=timeout_ms)

        raw_results = []
        for case in request.get("cases", []):
            setup = case.get("setup") or ""
            call_expr = case.get("call") or case.get("expression") or ""
            assert_expr = case.get("assert") or case.get("check") or ""
            try:
                outcome = page.evaluate(
                    """(spec) => {
                        if (spec.setup) {
                            (0, eval)(spec.setup);
                        }
                        let actual = undefined;
                        if (spec.call) {
                            actual = (0, eval)(spec.call);
                        }
                        if (spec.assert_expr) {
                            const fn = new Function("result", "res", "return Boolean(" + spec.assert_expr + ");");
                            const ok = fn(actual, actual);
                            return { ok, actual: actual === undefined ? null : actual, error: ok ? null : "assertion_failed" };
                        }
                        return { ok: true, actual: actual === undefined ? null : actual, error: null };
                    }""",
                    {"setup": setup, "call": call_expr, "assert_expr": assert_expr},
                )
                raw_results.append(outcome)
            except Exception as exc:
                raw_results.append({"ok": False, "actual": None, "error": str(exc)})
        context.close()
        return {
            "raw_results": raw_results,
            "page_errors": page_errors,
            "logs": logs[:50],
            "blocked_requests": len(blocked),
            "csp_violations": len(csp),
        }
    finally:
        browser.close()


def _worker_responsive(pw, request, server, origin, resource_fn) -> dict[str, Any]:
    timeout_ms = int(request.get("timeout_ms", 15000))
    browser = pw.chromium.launch(headless=True, channel="chromium", args=CHROMIUM_ARGS)
    blocked: list[str] = []
    seen_blocked: set[int] = set()
    csp: list[str] = []
    page_errors: list[str] = []
    logs: list[str] = []
    loaded: set[str] = set()
    vp_results: list[dict[str, Any]] = []
    try:
        for w, h in request["viewports"]:
            context = browser.new_context(
                viewport={"width": int(w), "height": int(h)},
                device_scale_factor=1,
                service_workers="block",
                accept_downloads=False,
                permissions=[],
            )
            _attach_isolation(context, origin, server.server_port, resource_fn, blocked, loaded, seen_blocked)
            page = context.new_page()
            _wire_page(page, csp, page_errors, logs, timeout_ms, blocked, seen_blocked)
            page.goto(origin + "/" + quote(request["entry"], safe="/"), wait_until="load", timeout=timeout_ms)
            page.wait_for_timeout(80)
            metrics = page.evaluate(
                """() => {
                    const doc = document.documentElement;
                    const body = document.body;
                    const scrollWidth = Math.max(doc ? doc.scrollWidth : 0, body ? body.scrollWidth : 0);
                    const clientWidth = doc ? doc.clientWidth : window.innerWidth;
                    return {
                        scrollWidth,
                        clientWidth,
                        innerWidth: window.innerWidth,
                        overflowX: scrollWidth > clientWidth
                    };
                }"""
            )
            png = page.screenshot(type="png", timeout=timeout_ms)
            vp_results.append(
                {
                    "width": int(w),
                    "height": int(h),
                    "scroll_width": int(metrics["scrollWidth"]),
                    "client_width": int(metrics["clientWidth"]),
                    "overflow_x": bool(metrics["overflowX"]),
                    "no_horizontal_overflow": not bool(metrics["overflowX"]),
                    "png_base64": base64.b64encode(png).decode("ascii"),
                }
            )
            context.close()
        all_no_overflow = all(vp["no_horizontal_overflow"] for vp in vp_results)
        status = "pass" if (all_no_overflow and not blocked and not csp) else "fail"
        return {
            "status": status,
            "viewports": vp_results,
            "all_no_overflow": all_no_overflow,
            "blocked_requests": len(blocked),
            "blocked_urls": blocked[:20],
            "csp_violations": len(csp),
            "loaded_assets": sorted(loaded),
            "page_errors": page_errors,
            "browser_version": browser.version,
            "origin": "ephemeral-loopback",
        }
    finally:
        browser.close()


def _extract_local_storage(state: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in state.get("origins") or ():
        for entry in item.get("localStorage") or ():
            out[str(entry.get("name", ""))] = str(entry.get("value", ""))
    return out


def _apply_actions(page, actions: list[dict[str, Any]]) -> None:
    from playwright.sync_api import TimeoutError as BrowserTimeout

    for idx, action in enumerate(actions):
        kind = action.get("type")
        selector = action.get("selector", "")
        try:
            if kind == "click" and selector:
                page.locator(selector).first.click()
            elif kind == "fill" and selector:
                page.locator(selector).first.fill(str(action.get("value", "")))
            elif kind == "select" and selector:
                page.locator(selector).first.select_option(str(action.get("value", "")))
            elif kind == "press" and selector:
                page.locator(selector).first.press(str(action.get("key", "Enter")))
            elif kind == "wait":
                page.wait_for_timeout(int(action.get("ms", 50)))
        except BrowserTimeout:
            raise
        except Exception as exc:
            raise _ActionError(
                f"页面交互失败: {kind} {selector}",
                {
                    "action_index": idx,
                    "type": kind,
                    "selector": selector,
                    "reason": str(exc)[:300],
                },
            ) from exc


def _worker_storage_isolation(pw, request, server, origin, resource_fn) -> dict[str, Any]:
    timeout_ms = int(request.get("timeout_ms", 15000))
    browser = pw.chromium.launch(headless=True, channel="chromium", args=CHROMIUM_ARGS)
    blocked: list[str] = []
    seen_blocked: set[int] = set()
    csp: list[str] = []
    page_errors: list[str] = []
    logs: list[str] = []
    loaded: set[str] = set()
    try:
        state_in = copy.deepcopy(request.get("storage_state") or {})
        if state_in:
            for item in state_in.get("origins", []):
                item["origin"] = origin
        context = browser.new_context(
            viewport={"width": 960, "height": 640},
            device_scale_factor=1,
            service_workers="block",
            accept_downloads=False,
            permissions=[],
            storage_state=state_in or None,
        )
        _attach_isolation(context, origin, server.server_port, resource_fn, blocked, loaded, seen_blocked)
        page = context.new_page()
        _wire_page(page, csp, page_errors, logs, timeout_ms, blocked, seen_blocked)
        page.goto(origin + "/" + quote(request["entry"], safe="/"), wait_until="load", timeout=timeout_ms)
        page.wait_for_timeout(60)
        _apply_actions(page, request.get("actions") or [])
        page.wait_for_timeout(60)

        state = context.storage_state()
        page.reload(wait_until="load", timeout=timeout_ms)
        page.wait_for_timeout(60)
        reloaded = context.storage_state()

        restored_ctx = browser.new_context(storage_state=state, service_workers="block")
        storage_restored = restored_ctx.storage_state()["origins"] == state["origins"]
        restored_ctx.close()

        isolated_ctx = browser.new_context(service_workers="block")
        storage_isolated = not isolated_ctx.storage_state()["origins"]
        isolated_ctx.close()

        for item in state.get("origins", []):
            item["origin"] = "http://project.invalid"
        if len(json.dumps(state)) > 256000:
            raise ValueError("storage_limit")

        reload_persisted = (
            len(reloaded.get("origins", [])) == len(state.get("origins", []))
            and all(
                a.get("localStorage") == b.get("localStorage")
                for a, b in zip(reloaded.get("origins", []), state.get("origins", []))
            )
        )
        local_kv = _extract_local_storage(state)
        context.close()
        return {
            "status": "pass" if (not page_errors and storage_isolated and storage_restored and reload_persisted) else "fail",
            "test_mode": bool(request.get("test_mode")),
            "polluted_real_storage": False,
            "local_storage": local_kv,
            "storage_isolated": storage_isolated,
            "storage_restored": storage_restored,
            "storage_reload_persisted": reload_persisted,
            "storage_origins": len(state.get("origins", [])),
            "blocked_requests": len(blocked),
            "csp_violations": len(csp),
            "page_errors": page_errors,
            "origin": "ephemeral-loopback",
            "_storage_state": state,
        }
    finally:
        browser.close()


def worker_main() -> None:
    request = json.loads(sys.stdin.buffer.read(48 * 1024 * 1024))
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = request["browsers"]
    files = {name: base64.b64decode(value, validate=True) for name, value in request["files"].items()}
    server, resource_fn = _start_local_server(files, request["entry"])
    origin = f"http://127.0.0.1:{server.server_port}"
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            task = request["task"]
            if task == "logic_cases":
                result = _worker_logic_cases(pw, request, server, origin, resource_fn)
            elif task == "responsive":
                result = _worker_responsive(pw, request, server, origin, resource_fn)
            elif task == "storage_isolation":
                result = _worker_storage_isolation(pw, request, server, origin, resource_fn)
            else:
                result = {"error_code": "INVALID_PARAMS", "error": f"未知浏览器任务: {task}"}
        sys.stdout.write(json.dumps(result, ensure_ascii=False))
    except _ActionError as exc:
        sys.stdout.write(
            json.dumps(
                {
                    "error_code": exc.code,
                    "error": exc.message,
                    "details": exc.details,
                },
                ensure_ascii=False,
            )
        )
    except Exception as exc:
        from playwright.sync_api import TimeoutError as BrowserTimeout

        timed_out = isinstance(exc, BrowserTimeout)
        sys.stdout.write(
            json.dumps(
                {
                    "error_code": "TOOL_TIMEOUT" if timed_out else "BROWSER_UNAVAILABLE",
                    "error": (
                        "浏览器页面超时，已关闭工作进程树"
                        if timed_out
                        else "内置浏览器组件启动失败或已损坏，逻辑/多视口/存储验证暂不可用；本地编辑、快照、课程阅读与静态导出仍可使用。"
                    ),
                    "details": {
                        "browsers_path": str(request.get("browsers", "")),
                        "non_browser_features_available": True,
                    },
                },
                ensure_ascii=False,
            )
        )
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    if "--worker" in sys.argv:
        worker_main()
