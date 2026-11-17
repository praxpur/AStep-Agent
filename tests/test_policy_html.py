"""P3 HTML 裁决测试：标签/属性白名单、URL 子集、内联样式与 <style> 交给 css 层。

正例同样分两层：`positive_teaching/`（教学子集，18/18 pass）与
`p3-corpus/positive/`（原样文件，作为 C17 已知偏差锁定为 fail）。
"""
import json
from pathlib import Path

import pytest

from app.policy.compiler import compile_policy

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "fixtures" / "p3-corpus"
TEACHING = ROOT / "fixtures" / "policy" / "positive_teaching"
CANDIDATE = CORPUS / "ch03.policy.candidate.json"
CH03_PACKAGE = ROOT.parent / "courses" / "frontend" / "package" / "policies" / "ch03.json"

TEACHING_PAGES = sorted(p.name for p in TEACHING.glob("*.html"))
TEACHING_SHEETS = sorted(p.name for p in (TEACHING / "css").glob("*.css"))

# 共用 `.sample { min-height:32px; display:flow-root; }` 脚手架的 13 个教材页（C17）
C17_PAGES = [
    "3-3.font-inherit.html",
    "3-4.text.html",
    "3-5.colors.html",
    "3-6.backgrounds.html",
    "3-7.gradients.html",
    "3-8.table.html",
    "3-9.list.html",
    "3-10.borders.html",
    "3-11.display.html",
    "3-12.relations.html",
    "3-13.attributes.html",
    "3-14.pseudo.html",
    "3-15.cascade.html",
]


def payload():
    return json.loads(CANDIDATE.read_text(encoding="utf-8"))


def compiled_policy(**overrides):
    data = payload()
    data.update(overrides)
    return compile_policy(data, course_version="0.3.0")


def ch03_empty_policy():
    return compile_policy(json.loads(CH03_PACKAGE.read_text(encoding="utf-8")))


def codes(verdict):
    return [issue.code for issue in verdict.issues]


def test_teaching_subset_passes_completely():
    """18 个教学子集（15 页 + 3 样式表）全部 pass：策略严格不等于误杀。"""
    compiled = compiled_policy()
    files = [(TEACHING / name, "html") for name in TEACHING_PAGES]
    files += [(TEACHING / "css" / name, "css") for name in TEACHING_SHEETS]
    assert len(files) == 18, files

    for path, kind in files:
        text = path.read_text(encoding="utf-8")
        verdict = compiled.judge_html(text, path.name) if kind == "html" else compiled.judge_css(text, path.name)
        assert verdict.status == "pass", (path.name, verdict.as_dict())


@pytest.mark.parametrize("name", TEACHING_PAGES)
def test_real_teaching_pages_pass(name):
    verdict = compiled_policy().judge_html((TEACHING / name).read_text(encoding="utf-8"), name)
    assert verdict.status == "pass", verdict.as_dict()


@pytest.mark.parametrize("name", C17_PAGES)
def test_textbook_sample_scaffold_is_a_known_deviation_C17(name):
    """教材矛盾而非实现缺陷：示例脚手架用了正文未讲的 min-height / display:flow-root。

    这组断言同时是"防偷放宽"的锁：谁把 flow-root 或 min-height 加进策略，这里立刻红。
    """
    original = (CORPUS / "positive" / name).read_text(encoding="utf-8")
    verdict = compiled_policy().judge_html(original, name)

    assert verdict.status == "fail", name
    # .sample 块里 min-height 写在 display 之前，所以首条阻断是属性越界
    assert verdict.issues[0].code == "CSS_PROPERTY_DENIED", (name, verdict.as_dict())
    assert "min-height" in verdict.issues[0].message
    assert "CSS_VALUE_DENIED" in codes(verdict)
    assert any("flow-root" in issue.message for issue in verdict.issues), name

    # 同一份内容去掉脚手架后（教学子集）必须通过
    assert compiled_policy().judge_html((TEACHING / name).read_text(encoding="utf-8"), name).status == "pass"


def test_teaching_pages_keep_the_shipped_curriculum_content():
    """教学子集只删脚手架，不能顺手把教学声明也删掉。"""
    teaching = (TEACHING / "3-11.display.html").read_text(encoding="utf-8")

    assert "display:inline-block" in teaching and "visibility:hidden" in teaching
    assert "min-height" not in teaching and "flow-root" not in teaching
    assert teaching.count("<style>") == 1


def test_external_stylesheet_reference_is_only_a_notice():
    compiled = compiled_policy()

    for name in ("3-1.css-create.html", "3-15.cascade.html"):
        verdict = compiled.judge_html((TEACHING / name).read_text(encoding="utf-8"), name)
        assert verdict.status == "pass"
        assert "HTML_EXTERNAL_SHEET" in codes(verdict)
        assert verdict.blocked is False


def test_project_sheet_link_is_a_notice_but_external_one_is_denied():
    """同一条 <link>：项目内相对地址只提示，带协议/协议相对/绝对路径必须 fail。"""
    compiled = compiled_policy()

    def page(href: str) -> str:
        return f'<!doctype html><html><head><link rel="stylesheet" href="{href}"></head><body><p>x</p></body></html>'

    local = compiled.judge_html(page("css/poem.css"), "index.html")
    assert local.status == "pass"
    assert codes(local) == ["HTML_EXTERNAL_SHEET"]

    for href in ("https://cdn.example/x.css", "//cdn.example/x.css", "/css/poem.css", "../css/poem.css"):
        denied = compiled.judge_html(page(href), "index.html")
        assert denied.status == "fail", href
        assert "HTML_URL_DENIED" in codes(denied), href
        assert "HTML_EXTERNAL_SHEET" not in codes(denied), href


def test_empty_rules_block_every_page():
    page = '<!doctype html><html lang="zh-CN"><head><title>t</title></head><body><p>x</p></body></html>'
    verdict = ch03_empty_policy().judge_html(page, "index.html")

    assert verdict.status == "fail" and verdict.blocked
    assert codes(verdict) == ["POLICY_EMPTY_RULE"]
    assert ch03_empty_policy().judge_html('<p style="color:red">x</p>').status == "fail"


@pytest.mark.parametrize(
    "source,code",
    [
        # 2 内联 style / <style>
        ('<p style="display:grid">x</p>', "CSS_VALUE_DENIED"),
        ('<p STYLE="display:grid">x</p>', "CSS_VALUE_DENIED"),
        ('<p style="dis/**/play:grid">x</p>', "CSS_UNKNOWN"),
        ('<p style="position:absolute">x</p>', "CSS_PROPERTY_DENIED"),
        ('<p style="display:var(--x)">x</p>', "CSS_UNKNOWN"),
        ("<style>p{display:grid}</style>", "CSS_VALUE_DENIED"),
        ("<style>p{display:flow-root}</style>", "CSS_VALUE_DENIED"),
        ("<style>@media print{p{display:grid}}</style>", "CSS_AT_RULE_DENIED"),
        # 6 !important / 多值 也要过 CSS 层
        ('<p style="display:block grid">x</p>', "CSS_VALUE_DENIED"),
        ('<p style="display:grid!important">x</p>', "CSS_VALUE_DENIED"),
        # 标签与属性越界
        ("<script>alert(1)</script>", "HTML_TAG_DENIED"),
        ("<SCRIPT>alert(1)</SCRIPT>", "HTML_TAG_DENIED"),
        ('<script src="a.js"></script>', "HTML_TAG_DENIED"),
        ('<iframe src="a.html"></iframe>', "HTML_TAG_DENIED"),
        ('<svg><circle r="1"></circle></svg>', "HTML_TAG_DENIED"),
        ('<p onclick="alert(1)">x</p>', "HTML_ATTRIBUTE_DENIED"),
        ('<p onmouseover="x" style="color:red">x</p>', "HTML_ATTRIBUTE_DENIED"),
        ('<a href="#x" target="_blank">x</a>', "HTML_ATTRIBUTE_DENIED"),
        ('<img src="a.png" srcset="b.png 2x">', "HTML_ATTRIBUTE_DENIED"),
        # 3 URL 绕过
        ('<a href="javascript:alert(1)">x</a>', "HTML_URL_DENIED"),
        ('<a href="java&#115;cript:alert(1)">x</a>', "HTML_URL_DENIED"),
        ('<a href="%6a%61vascript:alert(1)">x</a>', "HTML_URL_DENIED"),
        ('<img src="https://cdn.example/x.png">', "HTML_URL_DENIED"),
        ('<a href="data:text/html,<script>1</script>">x</a>', "HTML_URL_DENIED"),
        ('<a href="mailto:a@b.c">x</a>', "HTML_URL_DENIED"),
        ('<img src="//cdn.example/x.png">', "HTML_URL_DENIED"),
        ('<img src="/images/x.png">', "HTML_URL_DENIED"),
        ('<img src="..\\images\\x.png">', "HTML_URL_DENIED"),
        ('<img src="../images/x.png">', "HTML_URL_DENIED"),
        ('<img src="C:/images/x.png">', "HTML_URL_DENIED"),
        ('<a href=" \tjavascript:alert(1)">x</a>', "HTML_URL_DENIED"),
        # 7 伪元素里的内容注入把 </style> 提前闭合，剩余部分按 HTML 重新裁决
        ("<style>p::before{content:\"</style><script>alert(1)</script>\"}</style>", "HTML_TAG_DENIED"),
    ],
)
def test_bypasses_are_blocked_with_stable_codes(source, code):
    verdict = compiled_policy().judge_html(f"<!doctype html><html><body>{source}</body></html>", "index.html")

    assert verdict.blocked, source
    assert code in codes(verdict), (source, verdict.as_dict())


def test_relative_and_fragment_urls_are_allowed():
    compiled = compiled_policy()
    source = (
        '<!doctype html><html><body>'
        '<a href="#case-39">锚点</a>'
        '<a href="w3school.html">同级页面</a>'
        '<img src="images/heart.png" alt="">'
        '<a href="test.docx">下载</a>'
        "</body></html>"
    )

    assert compiled.judge_html(source, "index.html").status == "pass"


def test_fragment_links_need_the_fragment_kind():
    compiled = compiled_policy(html_rules={"tags": ["p", "a"], "attributes": ["href"], "url_kinds": ["relative"]})

    assert "HTML_URL_DENIED" in codes(compiled.judge_html('<p><a href="#x">x</a></p>'))


def test_style_attribute_is_judged_by_the_css_layer_not_reimplemented():
    compiled = compiled_policy()
    verdict = compiled.judge_html('<p style="DISPLAY:GRID">x</p>', "index.html")

    assert verdict.issues[0].code == "CSS_VALUE_DENIED"
    assert "display" in verdict.issues[0].message and "grid" in verdict.issues[0].message


def test_style_block_reports_the_css_line_of_the_document():
    source = "<!doctype html>\n<html>\n<head>\n<style>\np {\n  display: grid;\n}\n</style>\n</head>\n</html>"
    verdict = compiled_policy().judge_html(source, "index.html")

    assert verdict.status == "fail"
    assert verdict.issues[0].code == "CSS_VALUE_DENIED"
    assert verdict.issues[0].line == 6


def test_javascript_is_never_opened_in_this_chapter():
    """即使课程包误写了 script 白名单，也一律拒绝。"""
    compiled = compiled_policy(
        html_rules={"tags": ["html", "head", "body", "script"], "attributes": ["src"], "url_kinds": ["relative"]}
    )
    verdict = compiled.judge_html('<html><body><script src="app.js"></script></body></html>', "index.html")

    assert verdict.status == "fail"
    assert codes(verdict) == ["HTML_TAG_DENIED"]
