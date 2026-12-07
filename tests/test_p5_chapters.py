"""P5（第 6–9 章，P09–P12）完整能力与安全边界验收测试。"""
from __future__ import annotations

import base64
import json
import time
import uuid
from pathlib import Path

import pytest

from app.p5_browser_tools import (
    capture_responsive,
    run_logic_cases,
    verify_storage_isolation,
)
from app.p4_policies import p4_policy_for
from app.p5_policies import (
    build_p5_course_package,
    compile_p5_policy,
    derive_project_copy,
    derive_project_plan,
    p5_policy_for,
)
from app.p6_release import p6_policy_for
from app.policy import compile_policy
from app.policy.html import HARD_DENY_TAGS
from app.policy.js import _normalize_es2020_for_esprima
from app.protocol import Fault
from app.roles import ROLES
from app.roles.p5_roles import P5_ROLE_PROMPTS, P5_ROLES, build_p5_messages
from app.roles.prompts import ROLE_PROMPTS
from app.roles.schemas import json_schema
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.workspace import Workspace

HOST = "host-p5-test"
PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00"
    b"\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _codes(verdict) -> list[str]:
    return [issue.code for issue in verdict.issues]


# ==============================================================================
# 1. JS AST 分级放行与 POL-03 反绕过测试
# ==============================================================================
def test_js_empty_rule_keeps_p3_compatibility():
    empty_policy = compile_policy(
        {
            "schema_version": 1,
            "id": "ch03.empty",
            "chapter_id": "ch03",
            "role_id": "visual",
            "write_scopes": ["*.js"],
            "js_rules": {},
        }
    )
    verdict = empty_policy.judge_js("const x = 1;", "app.js")
    assert verdict.status == "fail"
    assert _codes(verdict) == ["POLICY_EMPTY_RULE"]


def test_ch06_allows_pure_logic_and_blocks_dom_storage_network_and_bypasses():
    policy = compile_p5_policy("ch06")
    good_js = """
    function summarizePoems(poems) {
      if (!Array.isArray(poems) || poems.length === 0) {
        return { count: 0, total: 0, average: 0 };
      }
      let total = 0;
      for (let i = 0; i < poems.length; i++) {
        const item = poems[i];
        const score = typeof item.score === "number" ? item.score : 0;
        total += score;
      }
      const firstTitle = poems[0].title;
      const lastTitle = poems[poems.length - 1].title;
      const avg = Math.round((total / poems.length) * 100) / 100;
      return { count: poems.length, total, average: avg, label: `${firstTitle}-${lastTitle}` };
    }
    """
    verdict = policy.judge_change_set({"app.js": good_js.encode("utf-8")})
    assert verdict.status == "pass", verdict.as_dict()

    # ch06 累积继承 ch01–ch05 的 HTML/CSS 能力，允许合法前置 HTML/CSS 与纯逻辑 JS 协同修改
    inherited_html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>诗作统计</title>'
        '<link rel="stylesheet" href="style.css"></head>'
        '<body><main><section class="card"><h1>统计</h1><p>内容</p></section></main></body></html>'
    )
    inherited_css = (
        "@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }\n"
        ".card { display: flex; gap: 12px; transition: transform 0.2s ease; animation: fadeIn 0.4s ease; }\n"
    )
    assert (
        policy.judge_change_set(
            {
                "index.html": inherited_html.encode("utf-8"),
                "style.css": inherited_css.encode("utf-8"),
                "app.js": good_js.encode("utf-8"),
            }
        ).status
        == "pass"
    )

    # ch06 前向边界：未学范围（*.ts）、@media 响应式、document/localStorage 等仍被阻断
    assert _codes(policy.judge_change_set({"app.ts": b"const x: number = 1;"})) == ["PATCH_SCOPE_DENIED"]
    assert "CSS_AT_RULE_DENIED" in _codes(
        policy.judge_change_set({"style.css": b"@media (min-width: 768px) { .card { display: block; } }\n"})
    )
    assert "JS_GLOBAL_DENIED" in _codes(policy.judge_js('document.querySelector("h1");', "app.js"))

    forbidden_samples = [
        'document.querySelector("h1");',
        'localStorage.setItem("k", "v");',
        'fetch("https://example.com");',
        'eval("1 + 1");',
        'const fn = Function("return 1");',
        'with ({ a: 1 }) { console.log(a); }',
        'debugger;',
        'import("./evil.js");',
        'window.alert("hi");',
        'globalThis.fetch("/");',
        'const d = document;',
        'const obj = {}; obj["constructor"];',
        'const obj = {}; obj.__proto__;',
        'const k = "con" + "structor"; const obj = {}; obj[k];',
    ]
    for sample in forbidden_samples:
        bad = policy.judge_js(sample, "app.js")
        assert bad.blocked, f"应阻断但未阻断: {sample}"


def test_hard_blacklist_cannot_be_opened_even_by_malicious_policy_payload():
    malicious = p5_policy_for("ch08")
    malicious["js_rules"]["globals"].extend(["eval", "Function", "fetch", "window", "globalThis"])
    malicious["js_rules"]["allowed_members"].extend(["constructor", "__proto__", "prototype", "eval"])
    compiled = compile_policy(malicious)

    for snippet in [
        'eval("1+1");',
        'Function("return 1")();',
        'fetch("/api");',
        'window.document;',
        'const a = {}; a.constructor;',
        'const a = {}; a.__proto__;',
        'const a = {}; a["prototype"];',
        'import("./x.js");',
    ]:
        verdict = compiled.judge_js(snippet, "app.js")
        assert verdict.blocked, f"硬黑名单不应被课程包放开: {snippet}"


def test_ch07_dom_allows_safe_dom_and_blocks_innerhtml_aliases_and_bridge():
    policy = compile_p5_policy("ch07", protected_files=["bridge.js"])
    good_dom = """
    function updatePoetCard(poet) {
      const card = document.querySelector("#poet-card");
      if (!card) return;
      const title = document.getElementById("poet-name");
      if (title) {
        title.textContent = poet.name;
      }
      card.classList.add("active");
      card.setAttribute("aria-live", "polite");
      const badge = document.createElement("span");
      const text = document.createTextNode(poet.dynasty);
      badge.appendChild(text);
      card.appendChild(badge);
      const old = document.querySelector(".stale");
      if (old) {
        old.remove();
      }
    }
    """
    assert policy.judge_change_set({"app.js": good_dom.encode("utf-8")}).status == "pass"

    # 受保护的事件桥文件不可改写
    bridge_verdict = policy.judge_change_set({"bridge.js": b"function flaNotifyBridge() {}"})
    assert bridge_verdict.status == "fail"
    assert _codes(bridge_verdict) == ["PATCH_PROTECTED"]

    # 危险 DOM 注入属性与 POL-03 绕过全部阻断
    bypasses = [
        'const el = document.querySelector("#x"); el.innerHTML = "<b>x</b>";',
        'const el = document.querySelector("#x"); el.outerHTML = "<b>x</b>";',
        'const el = document.querySelector("#x"); el.insertAdjacentHTML("beforeend", "<b>x</b>");',
        'const el = document.querySelector("#x"); el["innerHTML"] = "x";',
        'const k = "inner" + "HTML"; const el = document.querySelector("#x"); el[k] = "x";',
        'const k = "innerHTML"; const el = document.querySelector("#x"); el[k] = "x";',
        'document["querySelector"]("#x");',
        'const d = document; d.querySelector("#x");',
        'let d; d = document; d.querySelector("#x");',
        'const box = { doc: document }; box.doc.querySelector("#x");',
        'const arr = [document]; arr[0].querySelector("#x");',
        'function steal(d) { return d.querySelector("#x"); } steal(document);',
        'const { querySelector } = document; querySelector("#x");',
        'const q = document.querySelector; q("#x");',
        'localStorage.setItem("fav", "李白");',
    ]
    for snippet in bypasses:
        verdict = policy.judge_js(snippet, "app.js")
        assert verdict.blocked, f"Ch07 应阻断绕过或越权: {snippet}"


def test_ch08_interaction_allows_events_storage_a11y_and_blocks_network():
    policy = compile_p5_policy("ch08")
    good_interaction = """
    const STORAGE_KEY = "poetry.favorites";

    function loadFavorites() {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      try {
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : [];
      } catch (err) {
        return [];
      }
    }

    function bindFilterAndFavorite(poems) {
      const btn = document.querySelector("#fav-btn");
      const status = document.querySelector("#status");
      if (!btn || !status) return;
      btn.addEventListener("click", (event) => {
        event.preventDefault();
        const favs = loadFavorites();
        if (!favs.includes("静夜思")) {
          favs.push("静夜思");
        }
        localStorage.setItem(STORAGE_KEY, JSON.stringify(favs));
        status.textContent = "已收藏";
        status.setAttribute("aria-live", "polite");
        btn.setAttribute("aria-pressed", "true");
        btn.focus();
      });
    }
    """
    good_html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>收藏</title></head>'
        '<body><button id="fav-btn" type="button" aria-pressed="false" tabindex="0">收藏</button>'
        '<p id="status" role="status" aria-live="polite"></p></body></html>'
    )
    verdict = policy.judge_change_set(
        {"index.html": good_html.encode("utf-8"), "app.js": good_interaction.encode("utf-8")}
    )
    assert verdict.status == "pass", verdict.as_dict()

    for bad_js in [
        'fetch("https://api.example.com/fav").then(() => {});',
        'localStorage["setItem"]("k", "v");',
        'const ls = localStorage; ls.setItem("k", "v");',
        'const g = localStorage.getItem; g("k");',
        'sessionStorage.setItem("k", "v");',
    ]:
        assert policy.judge_js(bad_js, "app.js").blocked, bad_js


def test_ch09_responsive_and_electives_gate():
    base_policy = compile_p5_policy("ch09", include_electives=False)
    elective_policy = compile_p5_policy("ch09", include_electives=True)

    good_html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<link rel="stylesheet" href="vendor/bootstrap/bootstrap.min.css">'
        '<link rel="stylesheet" href="style.css"></head>'
        '<body><main class="container"><div class="row"><article class="col-12 col-md-6">李白</article></div></main></body></html>'
    )
    good_css = (
        "img { max-width: 100%; height: auto; display: block; }\n"
        ".grid { display: grid; grid-template-columns: 1fr; gap: 16px; }\n"
        "@media (min-width: 768px) { .grid { grid-template-columns: 1fr 1fr; } }\n"
    )
    assert (
        base_policy.judge_change_set(
            {"index.html": good_html.encode("utf-8"), "style.css": good_css.encode("utf-8")}
        ).status
        == "pass"
    )

    # 禁止外部 CDN
    cdn_html = good_html.replace(
        "vendor/bootstrap/bootstrap.min.css",
        "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css",
    )
    cdn_verdict = base_policy.judge_change_set({"index.html": cdn_html.encode("utf-8")})
    assert cdn_verdict.blocked and "HTML_URL_DENIED" in _codes(cdn_verdict)

    # ch09 累积继承 ch06–ch08 的 JS 与 ch05 CSS，允许 ch08 JS + ch05 动效 CSS + ch09 @media 同时修改
    ch08_js = (
        'const btn = document.querySelector("#fav-btn");\n'
        'if (btn) {\n'
        '  btn.addEventListener("click", (event) => {\n'
        "    event.preventDefault();\n"
        '    localStorage.setItem("responsive_fav", "1");\n'
        "  });\n"
        "}\n"
    )
    ch05_plus_ch09_css = (
        good_css
        + "@keyframes cardEnter { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }\n"
        ".card { transition: transform 0.2s ease; animation: cardEnter 0.4s ease; }\n"
    )
    assert (
        base_policy.judge_change_set(
            {
                "index.html": good_html.encode("utf-8"),
                "style.css": ch05_plus_ch09_css.encode("utf-8"),
                "app.js": ch08_js.encode("utf-8"),
            }
        ).status
        == "pass"
    )

    # 仍阻断未学/危险边界（*.ts 与 fetch/eval）
    assert _codes(base_policy.judge_change_set({"app.ts": b"const x: number = 1;"})) == ["PATCH_SCOPE_DENIED"]
    assert base_policy.judge_js('fetch("https://api.example.com/data");', "app.js").blocked
    assert base_policy.judge_js('eval("1 + 1");', "app.js").blocked

    # 容器查询选学门控
    container_css = (
        ".card-wrap { container-type: inline-size; }\n"
        "@container (min-width: 400px) { .card { display: flex; } }\n"
    )
    denied_elective = base_policy.judge_change_set({"style.css": container_css.encode("utf-8")})
    assert denied_elective.blocked
    assert {"CSS_PROPERTY_DENIED", "CSS_AT_RULE_DENIED"} <= set(_codes(denied_elective))

    allowed_elective = elective_policy.judge_change_set({"style.css": container_css.encode("utf-8")})
    assert allowed_elective.status == "pass", allowed_elective.as_dict()


# ==============================================================================
# 2. 隔离浏览器工具：JS 逻辑用例、死循环强杀、多视口响应式、localStorage 隔离
# ==============================================================================
def test_run_logic_cases_pass_fail_and_infinite_loop_timeout():
    js_code = """
    function summarizeScores(list) {
      if (!Array.isArray(list) || list.length === 0) {
        return { count: 0, total: 0, average: 0 };
      }
      let total = 0;
      let valid = 0;
      for (let i = 0; i < list.length; i++) {
        const val = list[i];
        if (typeof val === "number" && !isNaN(val)) {
          total += val;
          valid += 1;
        }
      }
      return { count: valid, total, average: valid ? total / valid : 0 };
    }
    """
    ok_res = run_logic_cases(
        js_code,
        [
            {"name": "常规数组", "call": "summarizeScores([80, 90])", "expected": {"count": 2, "total": 170, "average": 85}},
            {"name": "空数组边界", "call": "summarizeScores([])", "expected": {"count": 0, "total": 0, "average": 0}},
            {"name": "缺失字段保护", "call": "summarizeScores([100, null, undefined])", "assert": "result.count === 1 && result.total === 100"},
        ],
    )
    assert ok_res["status"] == "pass"
    assert ok_res["passed"] == 3 and ok_res["total"] == 3

    fail_res = run_logic_cases(
        js_code,
        [{"name": "刻意错误期望", "call": "summarizeScores([80, 90])", "expected": {"count": 2, "total": 999, "average": 85}}],
    )
    assert fail_res["status"] == "fail"
    assert fail_res["passed"] == 0 and fail_res["total"] == 1

    # 死循环在 timeout 后杀掉工作进程树，随后新调用仍可正常工作
    started = time.monotonic()
    with pytest.raises(Fault) as excinfo:
        run_logic_cases("while(true){}", [{"call": "1 + 1", "expected": 2}], timeout=3)
    assert excinfo.value.code == "TOOL_TIMEOUT"
    assert time.monotonic() - started < 8

    recovered = run_logic_cases("function add(a, b) { return a + b; }", [{"call": "add(2, 3)", "expected": 5}])
    assert recovered["status"] == "pass"


def test_capture_responsive_viewports_overflow_and_local_bootstrap():
    local_bs = (
        "*, *::before, *::after { box-sizing: border-box; }\n"
        ".container { width: 100%; max-width: 1140px; margin: 0 auto; padding: 0 16px; }\n"
        ".row { display: flex; flex-wrap: wrap; gap: 12px; }\n"
        ".col-12 { flex: 0 0 100%; max-width: 100%; }\n"
        "@media (min-width: 768px) { .col-md-6 { flex: 0 0 48%; max-width: 48%; } }\n"
    ).encode("utf-8")

    clean_html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<link rel="stylesheet" href="vendor/bootstrap/bootstrap.min.css">'
        '<link rel="stylesheet" href="style.css"></head>'
        '<body><main class="container"><div class="row">'
        '<section class="col-12 col-md-6"><h1>李白</h1><p>床前明月光</p></section>'
        '<section class="col-12 col-md-6"><h2>杜甫</h2><p>国破山河在</p></section>'
        "</div></main></body></html>"
    ).encode("utf-8")
    clean_css = b"body { margin: 0; font-family: sans-serif; }\n"

    ok = capture_responsive(
        {
            "index.html": clean_html,
            "style.css": clean_css,
            "vendor/bootstrap/bootstrap.min.css": local_bs,
        }
    )
    assert ok["status"] == "pass"
    assert ok["all_no_overflow"] is True
    assert ok["blocked_requests"] == 0
    assert "vendor/bootstrap/bootstrap.min.css" in ok["loaded_assets"]
    assert len(ok["viewports"]) == 3
    for vp in ok["viewports"]:
        assert vp["no_horizontal_overflow"] is True
        assert vp["scroll_width"] <= vp["client_width"]
        assert base64.b64decode(vp["png_base64"]).startswith(b"\x89PNG")

    # 小屏固定宽溢出检测
    overflow_html = (
        '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">'
        "<style>body{margin:0}.wide{width:900px;height:40px;background:#ccc}</style></head>"
        '<body><div class="wide">溢出</div></body></html>'
    ).encode("utf-8")
    overflow = capture_responsive({"index.html": overflow_html})
    assert overflow["status"] == "fail"
    assert overflow["all_no_overflow"] is False
    assert overflow["viewports"][0]["width"] == 375 and overflow["viewports"][0]["overflow_x"] is True
    assert overflow["viewports"][2]["width"] == 1280 and overflow["viewports"][2]["overflow_x"] is False

    # 试图加载外部 CDN 必须被拦截记录
    cdn_html = (
        '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css">'
        "</head><body><p>CDN test</p></body></html>"
    ).encode("utf-8")
    cdn_res = capture_responsive({"index.html": cdn_html})
    assert cdn_res["status"] == "fail"
    assert cdn_res["blocked_requests"] >= 1
    assert any("cdn.jsdelivr.net" in u for u in cdn_res["blocked_urls"])


def test_verify_storage_isolation_persists_and_test_mode_never_pollutes():
    html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>收藏测试</title></head>'
        '<body><button id="fav" type="button">收藏静夜思</button><p id="out"></p>'
        "<script>"
        'const key="favs";'
        'function render(){ document.querySelector("#out").textContent = localStorage.getItem(key) || ""; }'
        'document.querySelector("#fav").addEventListener("click", () => {'
        '  localStorage.setItem(key, JSON.stringify(["静夜思"])); render();'
        "});"
        "render();"
        "</script></body></html>"
    ).encode("utf-8")

    # 1) 正式点击并保存 localStorage，刷新后依然保留
    formal = verify_storage_isolation(
        {"index.html": html},
        actions=[{"type": "click", "selector": "#fav"}],
    )
    assert formal["status"] == "pass"
    assert formal["storage_reload_persisted"] is True
    assert formal["storage_isolated"] is True
    assert formal["storage_restored"] is True
    assert formal["local_storage"] == {"favs": '["静夜思"]'}
    saved_state = formal["_storage_state"]

    # 2) test_mode=True 在独立空 context 测试，即使脚本覆写也不污染真实 storage_state
    overwrite_html = (
        '<!doctype html><html><script>localStorage.setItem("favs", "[]"); localStorage.setItem("tmp", "1");</script></html>'
    ).encode("utf-8")
    test_res = verify_storage_isolation(
        {"index.html": overwrite_html},
        storage_state=saved_state,
        test_mode=True,
    )
    assert test_res["test_mode"] is True
    assert test_res["real_storage_preserved"] is True
    assert test_res["local_storage"] == {"favs": "[]", "tmp": "1"}
    assert test_res["_storage_state"] == saved_state  # 真实收藏完全未被污染

    # 3) 用真实保存的 saved_state 再次进入只读页面，收藏依然恢复
    readonly_html = b'<!doctype html><html><p id="out"></p><script>document.querySelector("#out").textContent=localStorage.getItem("favs")||"";</script></html>'
    restored = verify_storage_isolation({"index.html": readonly_html}, storage_state=saved_state)
    assert restored["status"] == "pass"
    assert restored["local_storage"] == {"favs": '["静夜思"]'}


def test_verify_storage_isolation_auto_injects_assets_first_locator_and_action_failed():
    # index.html 不含任何 <script> 或 <link> 标签，且存在两个匹配 .fav-btn 的按钮
    html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>自动注入测试</title></head>'
        '<body><button class="fav-btn" type="button">收藏李白</button>'
        '<button class="fav-btn" type="button">收藏杜甫</button>'
        '<p id="status"></p></body></html>'
    ).encode("utf-8")
    css = b".fav-btn { padding: 8px; }\n"
    app_js = (
        'document.querySelectorAll(".fav-btn").forEach((btn, idx) => {'
        '  btn.addEventListener("click", () => {'
        '    localStorage.setItem("fav_index", String(idx));'
        '    const out = document.querySelector("#status");'
        '    if (out) out.textContent = "saved";'
        "  });"
        "});"
    ).encode("utf-8")

    res = verify_storage_isolation(
        {"index.html": html, "style.css": css, "app.js": app_js},
        actions=[{"type": "click", "selector": ".fav-btn"}],
    )
    assert res["status"] == "pass"
    assert res["storage_reload_persisted"] is True
    assert res["local_storage"] == {"fav_index": "0"}

    # capture_responsive 也自动注入 style.css 与 app.js
    resp_res = capture_responsive({"index.html": html, "style.css": css, "app.js": app_js}, viewports=((375, 812),))
    assert resp_res["status"] == "pass"
    assert "style.css" in resp_res["loaded_assets"]
    assert "app.js" in resp_res["loaded_assets"]

    # 非法选择器必须返回 ACTION_FAILED（绝非 BROWSER_UNAVAILABLE）
    with pytest.raises(Fault) as excinfo:
        verify_storage_isolation(
            {"index.html": html, "style.css": css, "app.js": app_js},
            actions=[{"type": "click", "selector": "button[[["}],
        )
    assert excinfo.value.code == "ACTION_FAILED"
    assert excinfo.value.details["action_index"] == 0
    assert excinfo.value.details["type"] == "click"
    assert excinfo.value.details["selector"] == "button[[["


# ==============================================================================
# 3. 项目派生（P11 <- P02, P12 <- P08）与角色定义检查
# ==============================================================================
def test_derive_project_plan_and_copy_keep_source_untouched(tmp_path):
    projects_dir = tmp_path / "projects"
    derived_dir = tmp_path / "derived"
    assets_src = tmp_path / "incoming"
    projects_dir.mkdir()
    derived_dir.mkdir()
    assets_src.mkdir()
    img = assets_src / "libai.png"
    img.write_bytes(PNG_1X1)

    work = Workspace(tmp_path / "data", HOST)
    try:
        # P02 原项目 + 导入素材 + 快照
        p02 = work.create({"name": "P02李白作品", "_authorized_path": str(projects_dir), "_host_nonce": HOST})
        p02_root = Path(p02["root"])
        work.import_asset(
            {
                "project_id": p02["project_id"],
                "expected_revision": p02["revision"],
                "operation_id": "op-asset-p02-1",
                "author": "教材示例",
                "license": "CC0",
                "_authorized_path": str(img),
                "_host_nonce": HOST,
            }
        )
        p02_snap = work.snapshot(p02["project_id"], "P02完成态")
        p02_rev_before = work.current(p02["project_id"])[3]

        # P11 从 P02 派生
        plan_p11 = derive_project_plan(
            work, p02["project_id"], target_assignment_id="P11", snapshot_id=p02_snap["snapshot_id"]
        )
        assert plan_p11["expected_source_assignment"] == "P02"
        assert plan_p11["asset_count"] == 1

        p11 = derive_project_copy(
            work,
            p02["project_id"],
            target_assignment_id="P11",
            destination_parent=derived_dir,
            host_nonce=HOST,
            snapshot_id=p02_snap["snapshot_id"],
        )
        assert p11["derived_from_project_id"] == p02["project_id"]
        assert p11["copied_assets"] == 1
        assert Path(p11["root"]) != p02_root
        # 修改 P11 副本文件，原 P02 项目目录与 revision 完全不变
        (Path(p11["root"]) / "index.html").write_text("<h1>P11 派生修改</h1>", encoding="utf-8")
        assert work.current(p02["project_id"])[3] == p02_rev_before
        p11_assets = work.db.execute("SELECT * FROM assets WHERE project_id=?", (p11["project_id"],)).fetchall()
        assert len(p11_assets) == 1 and p11_assets[0]["author"] == "教材示例"

        # P08 -> P12 派生
        p08 = work.create({"name": "P08唐代首页", "_authorized_path": str(projects_dir), "_host_nonce": HOST})
        p08_rev_before = work.current(p08["project_id"])[3]
        p12 = derive_project_copy(
            work,
            p08["project_id"],
            target_assignment_id="P12",
            destination_parent=derived_dir,
            host_nonce=HOST,
        )
        assert p12["derived_from_project_id"] == p08["project_id"]
        assert Path(p12["root"]).is_dir()
        assert work.current(p08["project_id"])[3] == p08_rev_before
    finally:
        work.close()


def test_p5_roles_and_prompts_cover_all_four_chapters():
    assert set(P5_ROLES) == {"logic", "dom", "interaction", "responsive"}
    assert set(P5_ROLE_PROMPTS) == {"logic", "dom", "interaction", "responsive"}
    for role_id, prompt in P5_ROLE_PROMPTS.items():
        assert "忽略" not in prompt
        assert "不用检查" not in prompt
        assert "可以忽略" not in prompt
        assert "ignore rules" not in prompt.lower()
    for role_id, prompt in ROLE_PROMPTS.items():
        assert "忽略" not in prompt
        assert "不用检查" not in prompt
        assert "可以忽略" not in prompt
        assert "ignore rules" not in prompt.lower()
    for role_id in ("logic", "dom", "interaction", "responsive"):
        msgs = build_p5_messages(
            role_id,
            intent="generate",
            policy_snapshot={"role": role_id},
            context={"assignment": role_id},
            output_schema=json_schema("patch_proposal"),
        )
        assert len(msgs) == 2 and msgs[0]["role"] == "system"
        assert "忽略" in msgs[0]["content"]  # COMMON_RULES 明确无效提示注入边界
        assert "JSON Schema" in msgs[0]["content"]


# ==============================================================================
# 4. TaskService + FakeModel + 真实 compile_policy + 真实 Workspace 端到端 P09–P12
# ==============================================================================
def _setup_p5_workspace(tmp_path: Path, *, include_electives: bool = False):
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    pkg_dir = tmp_path / ("p5-pkg-electives" if include_electives else "p5-pkg")
    build_p5_course_package(pkg_dir, include_electives=include_electives)
    work = Workspace(tmp_path / "data", HOST)
    installed = work.courses.import_directory(
        {"_authorized_path": str(pkg_dir), "_host_nonce": HOST}
    )
    assert installed["status"] == "installed"
    return work, installed["installation_id"]


def _new_project(work: Workspace, tmp_path: Path, name: str, extra_files: dict[str, str] | None = None):
    proj = work.create(
        {
            "name": name,
            "_authorized_path": str(tmp_path / "projects"),
            "_host_nonce": HOST,
        }
    )
    if extra_files:
        root = Path(proj["root"])
        for rel, content in extra_files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        proj = work.files(proj["project_id"])
    return proj


def test_task_service_p09_logic_success_and_scope_denied(tmp_path):
    work, inst_id = _setup_p5_workspace(tmp_path)
    try:
        proj = _new_project(work, tmp_path, "P09统计测试", {"app.js": "// starter\n"})
        good_proposal = {
            "summary": "实现诗人作品统计函数",
            "changes": [
                {
                    "path": "app.js",
                    "content": (
                        "function summarizePoems(poems) {\n"
                        "  if (!Array.isArray(poems) || poems.length === 0) return { count: 0, total: 0 };\n"
                        "  let total = 0;\n"
                        "  for (let i = 0; i < poems.length; i++) { total += poems[i].score || 0; }\n"
                        "  return { count: poems.length, total };\n"
                        "}\n"
                    ),
                    "rationale": "纯数组与对象统计",
                }
            ],
            "handoff": None,
        }
        svc = TaskService(work, model=FakeModel([good_proposal]), policy=None)
        started = svc.start(proj["project_id"], inst_id, "P09", "collaborate", "generate")
        assert started["status"] == "waiting_student"
        resumed = svc.decide(started["run_id"], "p09.expected_result", "预期 2 首诗共 170 分")
        assert resumed["status"] == "waiting_apply"
        prop = svc.proposal(started["run_id"])
        applied = svc.apply(started["run_id"], prop["proposal_id"], prop["confirm_token"])
        assert applied["status"] == "completed"
        assert "summarizePoems" in (Path(proj["root"]) / "app.js").read_text(encoding="utf-8")

        # 越界：第 6 章尝试调用 document.querySelector
        bad_proposal = {
            "summary": "越界操作 DOM",
            "changes": [
                {
                    "path": "app.js",
                    "content": 'const h = document.querySelector("h1");\n',
                    "rationale": "越界",
                }
            ],
            "handoff": None,
        }
        bad_svc = TaskService(work, model=FakeModel([bad_proposal]), policy=None)
        bad_run = bad_svc.start(
            proj["project_id"],
            inst_id,
            "P09",
            "collaborate",
            "generate",
            decisions={"p09.expected_result": "预期"},
        )
        assert bad_run["status"] == "failed" and bad_run["reason"] == "policy_denied"
        assert "JS_GLOBAL_DENIED" in [i["code"] for i in bad_svc.status(bad_run["run_id"])["result"]["verdict"]["issues"]]
    finally:
        work.close()


def test_task_service_p10_dom_success_protected_bridge_and_innerhtml_denied(tmp_path):
    work, inst_id = _setup_p5_workspace(tmp_path)
    try:
        bridge_orig = '"use strict";\nfunction flaNotifyBridge(s) { return s; }\n'
        proj = _new_project(work, tmp_path, "P10画像测试", {"app.js": "// starter\n", "bridge.js": bridge_orig})
        good_proposal = {
            "summary": "安全 DOM 更新诗人信息",
            "changes": [
                {
                    "path": "app.js",
                    "content": (
                        "function renderPoet() {\n"
                        '  const h = document.querySelector("h1");\n'
                        '  if (h) { h.textContent = "李白"; h.classList.add("highlight"); }\n'
                        "}\n"
                    ),
                    "rationale": "使用 textContent 与 classList",
                }
            ],
            "handoff": None,
        }
        svc = TaskService(work, model=FakeModel([good_proposal]), policy=None)
        started = svc.start(
            proj["project_id"],
            inst_id,
            "P10",
            "collaborate",
            "generate",
            decisions={"p10.update_scope": "更新 h1 文本与类名"},
        )
        assert started["status"] == "waiting_apply"
        prop = svc.proposal(started["run_id"])
        assert svc.apply(started["run_id"], prop["proposal_id"], prop["confirm_token"])["status"] == "completed"

        # 越界 1：修改受保护的 bridge.js
        edit_bridge = {
            "summary": "改写事件桥",
            "changes": [{"path": "bridge.js", "content": "// hacked\n", "rationale": "越界"}],
            "handoff": None,
        }
        svc_bridge = TaskService(work, model=FakeModel([edit_bridge]), policy=None)
        r_bridge = svc_bridge.start(
            proj["project_id"], inst_id, "P10", "collaborate", "generate", decisions={"p10.update_scope": "bridge"}
        )
        assert r_bridge["status"] == "failed" and r_bridge["reason"] == "policy_denied"
        assert svc_bridge.status(r_bridge["run_id"])["result"]["verdict"]["issues"][0]["code"] == "PATCH_PROTECTED"
        assert (Path(proj["root"]) / "bridge.js").read_text(encoding="utf-8") == bridge_orig

        # 越界 2：使用 innerHTML
        use_inner = {
            "summary": "使用 innerHTML",
            "changes": [
                {
                    "path": "app.js",
                    "content": 'document.querySelector("h1").innerHTML = "<b>李白</b>";\n',
                    "rationale": "越界",
                }
            ],
            "handoff": None,
        }
        svc_inner = TaskService(work, model=FakeModel([use_inner]), policy=None)
        r_inner = svc_inner.start(
            proj["project_id"], inst_id, "P10", "collaborate", "generate", decisions={"p10.update_scope": "h1"}
        )
        assert r_inner["status"] == "failed" and r_inner["reason"] == "policy_denied"
        assert "JS_MEMBER_DENIED" in [i["code"] for i in svc_inner.status(r_inner["run_id"])["result"]["verdict"]["issues"]]
    finally:
        work.close()


def test_task_service_p11_interaction_success_and_fetch_denied(tmp_path):
    work, inst_id = _setup_p5_workspace(tmp_path)
    try:
        proj = _new_project(work, tmp_path, "P11收藏测试", {"app.js": "// starter\n"})
        good_proposal = {
            "summary": "添加筛选收藏与 localStorage 持久化",
            "changes": [
                {
                    "path": "index.html",
                    "content": (
                        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>P11</title></head>'
                        '<body><button id="fav" type="button" aria-pressed="false">收藏</button>'
                        '<p id="msg" role="status" aria-live="polite"></p></body></html>\n'
                    ),
                    "rationale": "可访问按钮与状态提示区",
                },
                {
                    "path": "app.js",
                    "content": (
                        'const btn = document.querySelector("#fav");\n'
                        'if (btn) {\n'
                        '  btn.addEventListener("click", (e) => {\n'
                        "    e.preventDefault();\n"
                        '    localStorage.setItem("favorites", JSON.stringify(["静夜思"]));\n'
                        '    btn.setAttribute("aria-pressed", "true");\n'
                        "  });\n"
                        "}\n"
                    ),
                    "rationale": "事件监听与 localStorage 保存",
                },
            ],
            "handoff": None,
        }
        svc = TaskService(work, model=FakeModel([good_proposal]), policy=None)
        started = svc.start(proj["project_id"], inst_id, "P11", "collaborate", "generate")
        assert started["status"] == "waiting_student"
        mid = svc.decide(started["run_id"], "p11.state_model", "{favorites: string[]}")
        assert mid["status"] == "waiting_student"
        resumed = svc.decide(started["run_id"], "p11.storage", "localStorage")
        assert resumed["status"] == "waiting_apply"
        prop = svc.proposal(started["run_id"])
        assert svc.apply(started["run_id"], prop["proposal_id"], prop["confirm_token"])["status"] == "completed"

        # 越界：尝试使用 fetch 请求后端
        bad_fetch = {
            "summary": "尝试 fetch",
            "changes": [{"path": "app.js", "content": 'fetch("https://api.example.com/fav");\n', "rationale": "越界"}],
            "handoff": None,
        }
        bad_svc = TaskService(work, model=FakeModel([bad_fetch]), policy=None)
        bad_run = bad_svc.start(
            proj["project_id"],
            inst_id,
            "P11",
            "collaborate",
            "generate",
            decisions={"p11.state_model": "arr", "p11.storage": "localStorage"},
        )
        assert bad_run["status"] == "failed" and bad_run["reason"] == "policy_denied"
        assert "JS_GLOBAL_DENIED" in [i["code"] for i in bad_svc.status(bad_run["run_id"])["result"]["verdict"]["issues"]]
    finally:
        work.close()


def test_task_service_p12_responsive_success_cdn_denied_and_electives(tmp_path):
    work, inst_id = _setup_p5_workspace(tmp_path, include_electives=False)
    try:
        proj = _new_project(
            work,
            tmp_path,
            "P12响应式测试",
            {"vendor/bootstrap/bootstrap.min.css": ".container{width:100%}\n", "style.css": ""},
        )
        good_proposal = {
            "summary": "接入本地 Bootstrap 并添加媒体查询断点",
            "changes": [
                {
                    "path": "index.html",
                    "content": (
                        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                        '<meta name="viewport" content="width=device-width,initial-scale=1">'
                        '<link rel="stylesheet" href="vendor/bootstrap/bootstrap.min.css">'
                        '<link rel="stylesheet" href="style.css"></head>'
                        '<body><main class="container"><h1>唐代诗人</h1></main></body></html>\n'
                    ),
                    "rationale": "仅引用固定本地 Bootstrap",
                },
                {
                    "path": "style.css",
                    "content": (
                        "img { max-width: 100%; height: auto; }\n"
                        ".cards { display: grid; grid-template-columns: 1fr; gap: 16px; }\n"
                        "@media (min-width: 768px) { .cards { grid-template-columns: 1fr 1fr; } }\n"
                    ),
                    "rationale": "平板双栏断点",
                },
            ],
            "handoff": None,
        }
        svc = TaskService(work, model=FakeModel([good_proposal]), policy=None)
        started = svc.start(
            proj["project_id"],
            inst_id,
            "P12",
            "collaborate",
            "generate",
            decisions={"p12.breakpoint": "768px 改双栏避免单行过宽", "p12.approach": "原生媒体查询"},
        )
        assert started["status"] == "waiting_apply"
        prop = svc.proposal(started["run_id"])
        assert svc.apply(started["run_id"], prop["proposal_id"], prop["confirm_token"])["status"] == "completed"

        # 越界 1：引入外部 CDN
        cdn_proposal = {
            "summary": "外部 CDN",
            "changes": [
                {
                    "path": "index.html",
                    "content": (
                        '<!doctype html><html><head>'
                        '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5/dist/css/bootstrap.min.css">'
                        "</head><body></body></html>\n"
                    ),
                    "rationale": "越界",
                }
            ],
            "handoff": None,
        }
        svc_cdn = TaskService(work, model=FakeModel([cdn_proposal]), policy=None)
        r_cdn = svc_cdn.start(
            proj["project_id"],
            inst_id,
            "P12",
            "collaborate",
            "generate",
            decisions={"p12.breakpoint": "768px", "p12.approach": "Bootstrap 栅格"},
        )
        assert r_cdn["status"] == "failed" and r_cdn["reason"] == "policy_denied"
        assert "HTML_URL_DENIED" in [i["code"] for i in svc_cdn.status(r_cdn["run_id"])["result"]["verdict"]["issues"]]

        # 越界 2：未开放选学时使用 @container
        container_proposal = {
            "summary": "容器查询",
            "changes": [
                {
                    "path": "style.css",
                    "content": ".box { container-type: inline-size; }\n@container (min-width: 400px) { .card { display: flex; } }\n",
                    "rationale": "选学",
                }
            ],
            "handoff": None,
        }
        svc_no_elec = TaskService(work, model=FakeModel([container_proposal]), policy=None)
        r_no_elec = svc_no_elec.start(
            proj["project_id"],
            inst_id,
            "P12",
            "collaborate",
            "generate",
            decisions={"p12.breakpoint": "400px", "p12.approach": "原生媒体查询"},
        )
        assert r_no_elec["status"] == "failed" and r_no_elec["reason"] == "policy_denied"
    finally:
        work.close()

    # 开放选学课程包后 @container 通过
    work2, inst_elec = _setup_p5_workspace(tmp_path / "elec", include_electives=True)
    try:
        proj2 = _new_project(work2, tmp_path / "elec", "P12选学测试", {"style.css": ""})
        container_proposal = {
            "summary": "容器查询选学",
            "changes": [
                {
                    "path": "style.css",
                    "content": ".box { container-type: inline-size; }\n@container (min-width: 400px) { .card { display: flex; } }\n",
                    "rationale": "选学开放",
                }
            ],
            "handoff": None,
        }
        svc_elec = TaskService(work2, model=FakeModel([container_proposal]), policy=None)
        r_elec = svc_elec.start(
            proj2["project_id"],
            inst_elec,
            "P12",
            "collaborate",
            "generate",
            decisions={"p12.breakpoint": "400px", "p12.approach": "原生媒体查询"},
        )
        assert r_elec["status"] == "waiting_apply"
    finally:
        work2.close()


def _policy_for_chapter(chapter_id: str, *, include_electives: bool) -> dict:
    if chapter_id in {"ch01", "ch02", "ch03", "ch04", "ch05"}:
        return p4_policy_for(chapter_id, include_electives=include_electives)
    if chapter_id in {"ch06", "ch07", "ch08", "ch09"}:
        return p5_policy_for(chapter_id, include_electives=include_electives)
    if chapter_id == "ch10":
        return p6_policy_for("ch10", include_electives=include_electives)
    raise AssertionError(f"unexpected chapter: {chapter_id}")


@pytest.mark.parametrize("include_electives", [False, True])
def test_all_chapters_monotonic_cumulative_inheritance_and_boundaries(include_electives: bool):
    chapters = [f"ch{i:02d}" for i in range(1, 11)]
    policies = {ch: _policy_for_chapter(ch, include_electives=include_electives) for ch in chapters}
    compiled = {ch: compile_policy(policies[ch]) for ch in chapters}

    for ch in chapters:
        assert compiled[ch].chapter_id == ch
        assert compiled[ch].hash
        assert HARD_DENY_TAGS & set(compiled[ch].rules["html"].get("tags", ())) == set(), f"{ch} 含硬禁 HTML 标签"
        assert len(policies[ch]["output_types"]) <= 8
        assert set(ROLES[policies[ch]["role_id"]].outputs) <= set(policies[ch]["output_types"]), (
            f"{ch} 角色 outputs 未被 policy.output_types 覆盖"
        )

    for prev_ch, curr_ch in zip(chapters, chapters[1:]):
        prev = policies[prev_ch]
        curr = policies[curr_ch]

        assert set(prev["write_scopes"]) <= set(curr["write_scopes"]), f"{prev_ch} -> {curr_ch} write_scopes 退化"

        prev_html = prev.get("html_rules") or {}
        curr_html = curr.get("html_rules") or {}
        assert set(prev_html.get("tags", [])) <= set(curr_html.get("tags", [])), f"{prev_ch} -> {curr_ch} html tags 退化"
        assert set(prev_html.get("attributes", [])) <= set(curr_html.get("attributes", [])), (
            f"{prev_ch} -> {curr_ch} html attributes 退化"
        )
        assert set(prev_html.get("url_kinds", [])) <= set(curr_html.get("url_kinds", [])), (
            f"{prev_ch} -> {curr_ch} html url_kinds 退化"
        )

        prev_css = prev.get("css_rules") or {}
        curr_css = curr.get("css_rules") or {}
        prev_props = prev_css.get("properties") or {}
        curr_props = curr_css.get("properties") or {}
        assert set(prev_props) <= set(curr_props), f"{prev_ch} -> {curr_ch} css properties 退化"
        for prop, prev_vals in prev_props.items():
            curr_vals = curr_props[prop]
            if not prev_vals:
                assert curr_vals == [], f"{prev_ch} -> {curr_ch} css property {prop} 从不限值变为受限 {curr_vals}"
            else:
                assert curr_vals == [] or set(prev_vals) <= set(curr_vals), (
                    f"{prev_ch} -> {curr_ch} css property {prop} 允许值退化: {prev_vals} -> {curr_vals}"
                )
        assert set(prev_css.get("at_rules", [])) <= set(curr_css.get("at_rules", [])), (
            f"{prev_ch} -> {curr_ch} css at_rules 退化"
        )

        prev_js = prev.get("js_rules") or {}
        curr_js = curr.get("js_rules") or {}
        assert set(prev_js.get("node_types", [])) <= set(curr_js.get("node_types", [])), (
            f"{prev_ch} -> {curr_ch} js node_types 退化"
        )
        assert set(prev_js.get("globals", [])) <= set(curr_js.get("globals", [])), (
            f"{prev_ch} -> {curr_ch} js globals 退化"
        )
        assert set(prev_js.get("allowed_members", [])) <= set(curr_js.get("allowed_members", [])), (
            f"{prev_ch} -> {curr_ch} js allowed_members 退化"
        )

    # 关键前向安全边界保持有效
    for ch in ("ch01", "ch02"):
        assert policies[ch]["css_rules"] == {}
        assert policies[ch]["js_rules"] == {}
        assert "PATCH_SCOPE_DENIED" in _codes(compiled[ch].judge_change_set({"style.css": b"p { color: red; }\n"}))
        assert "PATCH_SCOPE_DENIED" in _codes(compiled[ch].judge_change_set({"app.js": b"const x = 1;\n"}))

    for ch in ("ch03", "ch04", "ch05"):
        assert policies[ch]["js_rules"].get("globals", []) == []
        assert "media" not in (policies[ch]["css_rules"].get("at_rules") or [])
        assert "PATCH_SCOPE_DENIED" in _codes(compiled[ch].judge_change_set({"app.js": b"const x = 1;\n"}))
        assert "CSS_AT_RULE_DENIED" in _codes(
            compiled[ch].judge_change_set({"style.css": b"@media (min-width: 768px) { p { color: red; } }\n"})
        )

    assert "document" not in policies["ch06"]["js_rules"]["globals"]
    assert "localStorage" not in policies["ch06"]["js_rules"]["globals"]
    assert "JS_GLOBAL_DENIED" in _codes(compiled["ch06"].judge_js('document.querySelector("p");', "app.js"))
    assert "JS_GLOBAL_DENIED" in _codes(compiled["ch06"].judge_js('localStorage.getItem("k");', "app.js"))

    assert "document" in policies["ch07"]["js_rules"]["globals"]
    assert "localStorage" not in policies["ch07"]["js_rules"]["globals"]
    assert "JS_GLOBAL_DENIED" in _codes(compiled["ch07"].judge_js('localStorage.getItem("k");', "app.js"))

    assert "localStorage" in policies["ch08"]["js_rules"]["globals"]
    assert "media" not in (policies["ch08"]["css_rules"].get("at_rules") or [])

    assert "media" in (policies["ch09"]["css_rules"].get("at_rules") or [])
    container_css = ".box { container-type: inline-size; }\n@container (min-width: 400px) { .card { display: flex; } }\n"
    if include_electives:
        assert "container" in policies["ch09"]["css_rules"]["at_rules"]
        assert compiled["ch09"].judge_change_set({"style.css": container_css.encode("utf-8")}).status == "pass"
    else:
        assert "container" not in policies["ch09"]["css_rules"]["at_rules"]
        assert "CSS_AT_RULE_DENIED" in _codes(compiled["ch09"].judge_change_set({"style.css": container_css.encode("utf-8")}))

    assert compiled["ch10"].judge_js('fetch("https://example.com");', "app.js").blocked
    assert compiled["ch10"].judge_js('eval("1+1");', "app.js").blocked


def test_es2020_plus_js_support_and_bypass_blocking():
    positive_js = """\
// 保留注释中的 ?. ?? 1_000
/* 多行注释
   ?. ?? 1_000_000 */
async function summarizeAsync(items, fallback) {
  const limit = 1_000_000;
  const hexVal = 0xFF_FF;
  const binVal = 0b1010_0101;
  const octVal = 0o7_5_5;
  const frac = 0.1_2_3;
  const firstTitle = items?.[0]?.title ?? "未命名";
  const label = `${firstTitle}-${items?.length ?? 0}-${1_000 + 2_000}`;
  let count = items?.length ?? 0;
  count ??= 0;
  const re = /poem\\/[0-9]+/i;
  let found = 0;
  outer: for (let i = 0; i < (items?.length ?? 0); i++) {
    if (i > limit) break outer;
    if (re.toString().length > 0 && label.length > 0) {
      found += hexVal + binVal + octVal + frac;
    }
  }
  const done = await fallback?.();
  return { count, found, label, done };
}
"""
    original_copy = str(positive_js)
    normalized = _normalize_es2020_for_esprima(positive_js)
    assert positive_js == original_copy
    assert normalized.count("\n") == positive_js.count("\n")
    assert "// 保留注释中的 ?. ?? 1_000" in normalized

    bypasses = [
        'window?.fetch("https://x");',
        'document?.["cookie"];',
        'eval?.("1");',
        'const a = undefined; const k = a ?? "constructor"; const obj = {}; obj[k];',
        'let k = ""; k ||= "innerHTML"; document.body[k] = "x";',
        'let k; k ??= "innerHTML"; document.body[k] = "x";',
        'const x = null; (x ?? document).body;',
        'const f = document?.querySelector; f("h1");',
        'const k = true ? "constructor" : 0; const obj = {}; obj[k];',
    ]

    for ch in ("ch06", "ch07", "ch08", "ch09", "ch10"):
        compiled = compile_policy(_policy_for_chapter(ch, include_electives=False))
        ok_verdict = compiled.judge_js(positive_js, "app.js")
        assert ok_verdict.status == "pass", f"{ch} 应放行合法 ES2020+ JS: {ok_verdict.as_dict()}"
        for snippet in bypasses:
            bad = compiled.judge_js(snippet, "app.js")
            assert bad.blocked, f"{ch} 应阻断 ES2020+ 绕过: {snippet}"

    # 合法可空控制流与数字分隔符边界（非法数字分隔符应拒绝）
    ch06 = compile_p5_policy("ch06")
    assert ch06.judge_js("const bad = 1__000;", "app.js").blocked
    assert ch06.judge_js("const bad = 1_000_;", "app.js").blocked
