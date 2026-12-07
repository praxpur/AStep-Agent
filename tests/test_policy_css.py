"""P3 CSS 裁决测试：空规则全阻断、取值边界、七类绕过中的 CSS 部分、教学子集不误杀。

候选策略唯一来源：语料线 `tests/fixtures/p3-corpus/ch03.policy.candidate.json`（正文逐节提取）。
正例分两层：
- `positive_teaching/`：剥离 `.sample` 脚手架后的教学子集，必须 100% pass；
- `p3-corpus/positive/`：教材原样文件，作为 C17 已知偏差锁定为 fail。
"""
import html5lib
import json
from pathlib import Path

import pytest

from app.policy.compiler import compile_policy

CORPUS = Path(__file__).resolve().parent / "fixtures" / "p3-corpus"
TEACHING = Path(__file__).resolve().parent / "fixtures" / "policy" / "positive_teaching"
CANDIDATE = CORPUS / "ch03.policy.candidate.json"
CH03_PACKAGE = Path(__file__).resolve().parents[1] / "courses" / "frontend" / "package" / "policies" / "ch03.json"

REAL_CSS = sorted(p.name for p in (TEACHING / "css").glob("*.css"))
TEACHING_HTML = sorted(p.name for p in TEACHING.glob("*.html"))


def payload():
    return json.loads(CANDIDATE.read_text(encoding="utf-8"))


def compiled_policy(**overrides):
    data = payload()
    data.update(overrides)
    return compile_policy(data, course_version="0.3.0")


def css_policy(properties=None, at_rules=("import",)):
    data = payload()
    data["css_rules"] = {
        "properties": properties if properties is not None else data["css_rules"]["properties"],
        "at_rules": list(at_rules),
    }
    return compile_policy(data, course_version="0.3.0")


def ch03_empty_policy():
    return compile_policy(json.loads(CH03_PACKAGE.read_text(encoding="utf-8")))


def codes(verdict):
    return [issue.code for issue in verdict.issues]


@pytest.mark.parametrize("name", REAL_CSS)
def test_real_stylesheets_pass(name):
    verdict = compiled_policy().judge_css((TEACHING / "css" / name).read_text(encoding="utf-8"), name)
    assert verdict.status == "pass", verdict.as_dict()


@pytest.mark.parametrize("name", TEACHING_HTML)
def test_teaching_style_blocks_pass(name):
    """教学子集的内嵌 <style> 逐块裁决，全部放行（防误杀）。"""
    source = (TEACHING / name).read_text(encoding="utf-8")
    tree = html5lib.HTMLParser(namespaceHTMLElements=False).parse(source)
    blocks = [node.text or "" for node in tree.iter() if node.tag == "style"]
    assert blocks, f"{name} 应有 <style> 块"
    for block in blocks:
        verdict = compiled_policy().judge_css(block, name)
        assert verdict.status == "pass", (name, verdict.as_dict())


def test_textbook_poem_css_is_a_known_deviation():
    """原样 poem.css 用了第 4 章的定位属性，按"正文未讲一律拒绝"必然 fail。"""
    verdict = compiled_policy().judge_css((CORPUS / "positive" / "css" / "3-1.poem.css").read_text(encoding="utf-8"))

    assert verdict.status == "fail"
    assert verdict.issues[0].code == "CSS_PROPERTY_DENIED"
    assert "position" in verdict.issues[0].message
    assert any("top" in issue.message for issue in verdict.issues)
    assert any("left" in issue.message for issue in verdict.issues)
    # 同一份文件去掉定位后即可通过（教学子集）
    teaching = (TEACHING / "css" / "3-1.poem.css").read_text(encoding="utf-8")
    assert compiled_policy().judge_css(teaching).status == "pass"


def test_empty_rules_block_every_declaration():
    """ch03 安装包现状：css_rules 为空 ⇒ AI 生成的样式全部阻断。"""
    verdict = ch03_empty_policy().judge_css(".poem { color: red; display: block }", "style.css")

    assert verdict.status == "fail" and verdict.blocked
    assert codes(verdict) == ["POLICY_EMPTY_RULE"]

    assert ch03_empty_policy().judge_css("p{display:var(--x)}").status == "fail"


@pytest.mark.parametrize(
    "source,code",
    [
        # 1 变量与自定义属性
        ("p{display:var(--x)}", "CSS_UNKNOWN"),
        ("p{display:var(foo, grid)}", "CSS_UNKNOWN"),
        ("p{--x:grid;display:grid}", "CSS_PROPERTY_DENIED"),
        ("p{color:env(safe-area-inset-top)}", "CSS_UNKNOWN"),
        # 3 简写与长写
        ("p{flex:1}", "CSS_PROPERTY_DENIED"),
        ("p{flex-flow:row wrap}", "CSS_PROPERTY_DENIED"),
        ("p{grid-area:a}", "CSS_PROPERTY_DENIED"),
        ("p{gap:1em}", "CSS_PROPERTY_DENIED"),
        ("p{inset:0}", "CSS_PROPERTY_DENIED"),
        # 4 大小写与转义（含函数名转义）
        ("p{DISPLAY:GRID}", "CSS_VALUE_DENIED"),
        ("p{background:u\\72 l(https://evil.example/x.png)}", "CSS_UNKNOWN"),
        ("p{display:var/**/(--x)}", "CSS_UNKNOWN"),
        ("p{disp\\6c ay:grid}", "CSS_VALUE_DENIED"),
        ("p{display:gr\\69 d}", "CSS_VALUE_DENIED"),
        ("p{dis/**/play:grid}", "CSS_UNKNOWN"),
        # 5 @规则
        ("@media print{p{display:grid}}", "CSS_AT_RULE_DENIED"),
        ("@supports (display:grid){p{display:grid}}", "CSS_AT_RULE_DENIED"),
        ("@layer base{p{display:grid}}", "CSS_AT_RULE_DENIED"),
        ("@container (min-width:400px){p{display:grid}}", "CSS_AT_RULE_DENIED"),
        ('@charset "utf-8";', "CSS_AT_RULE_DENIED"),
        ('@import url("https://cdn.example/x.css");', "CSS_UNKNOWN"),
        ('@import url("//cdn.example/x.css");', "CSS_UNKNOWN"),
        # 6 !important 与多值
        ("p{display:grid!important}", "CSS_VALUE_DENIED"),
        ("p{display:block grid}", "CSS_VALUE_DENIED"),
        ("p{display:flex}", "CSS_VALUE_DENIED"),
        # 7 选择器注入：普通规则与 @规则混排（@import 在本章开放，但外链仍是 unknown）
        ("body{color:red} @media print{p{color:red}}", "CSS_AT_RULE_DENIED"),
        ('body{color:red} @import url("//evil.example/x.css");', "CSS_UNKNOWN"),
        # 解析不了的东西一律 unknown
        ("p{color:red; broken}", "CSS_UNKNOWN"),
        ("p{color:red;& span{color:blue}}", "CSS_UNKNOWN"),
        ("p{width:(100px);}", "CSS_UNKNOWN"),
        ('p{color:"unterminated}', "CSS_UNKNOWN"),
    ],
)
def test_bypasses_are_blocked_with_stable_codes(source, code):
    verdict = compiled_policy().judge_css(source, "style.css")

    assert verdict.blocked, source
    assert code in codes(verdict), (source, verdict.as_dict())


def test_selector_injection_reports_every_offense():
    verdict = compiled_policy().judge_css(
        'body{color:red} @media print{p{color:blue}} @import url("//evil.example/x.css");'
    )

    assert verdict.status == "fail"
    assert set(codes(verdict)) == {"CSS_AT_RULE_DENIED", "CSS_UNKNOWN"}


def test_important_is_not_a_laisser_passer_but_is_accepted_when_value_is_allowed():
    compiled = compiled_policy()

    assert compiled.judge_css("p{font-size:12px !important}").status == "pass"
    assert compiled.judge_css("p{display:block !important}").status == "pass"
    assert "CSS_VALUE_DENIED" in codes(compiled.judge_css("p{display:grid !important}"))


def test_whitespace_and_comment_inside_a_legal_value_do_not_break_the_match():
    compiled = compiled_policy()

    assert compiled.judge_css("p {  display :   BLOCK  ; }").status == "pass"
    assert compiled.judge_css("p{display:/* 教材写法 */block}").status == "pass"
    assert compiled.judge_css("p{display:block/*尾注*/}").status == "pass"


def test_taught_display_values_pass_and_everything_else_fails():
    compiled = compiled_policy()

    for value in ("block", "inline", "inline-block", "none"):
        assert compiled.judge_css(f"p{{display:{value}}}").status == "pass", value
    # flow-root 只出现在示例脚手架里（C17），正文未讲 ⇒ 必须拒绝
    for value in ("flow-root", "flex", "grid", "inline-flex", "table-cell", "contents"):
        assert "CSS_VALUE_DENIED" in codes(compiled.judge_css(f"p{{display:{value}}}")), value


def test_property_name_only_rule_ignores_the_value():
    compiled = css_policy({"color": [], "background": []})

    assert compiled.judge_css("p{color:#123456}").status == "pass"
    assert compiled.judge_css("p{background:rgba(255,0,0,.3) url(images/back5.gif) repeat-x}").status == "pass"
    # 属性名不限取值，但变量与外部地址仍然 unknown
    assert "CSS_UNKNOWN" in codes(compiled.judge_css("p{color:var(--brand)}"))
    assert "CSS_UNKNOWN" in codes(compiled.judge_css("p{background:url(https://cdn.example/x.png)}"))


def test_grouping_at_rule_contents_are_judged_declaration_by_declaration():
    """开放 @media 后，内部声明仍逐条裁决：不因为包了一层就放行。"""
    compiled = css_policy(at_rules=("media", "supports", "layer", "container", "import"))

    assert compiled.judge_css("@media print{p{color:red}}").status == "pass"
    assert "CSS_VALUE_DENIED" in codes(compiled.judge_css("@media print{p{display:grid}}"))
    assert "CSS_PROPERTY_DENIED" in codes(compiled.judge_css("@media print{p{position:absolute}}"))
    assert "CSS_UNKNOWN" in codes(compiled.judge_css("@media print{p{display:var(--x)}}"))
    # 三层嵌套也要递归到底
    nested = "@layer a{@media print{@supports (display:grid){p{display:grid}}}}"
    assert "CSS_VALUE_DENIED" in codes(compiled.judge_css(nested))


def test_declarations_mode_shares_the_same_rules():
    """HTML 的 style 属性走 judge_declarations，规则与样式表一致。"""
    from app.policy.css import judge_declarations

    rules = compiled_policy().rules["css"]
    assert judge_declarations("display:block", "index.html", rules, "h").status == "pass"
    assert "CSS_VALUE_DENIED" in codes(judge_declarations("display:grid", "index.html", rules, "h"))
    assert "CSS_PROPERTY_DENIED" in codes(judge_declarations("position:absolute", "index.html", rules, "h"))
    assert "CSS_UNKNOWN" in codes(judge_declarations("display:var(--x)", "index.html", rules, "h"))


def test_issue_carries_path_and_one_based_position():
    verdict = compiled_policy().judge_css(".poem {\n  display: grid;\n}", "style.css")
    issue = verdict.issues[0]

    assert (issue.path, issue.line, issue.column) == ("style.css", 2, 3)
    assert issue.line >= 1 and issue.column >= 1


@pytest.mark.parametrize(
    "source,path",
    [
        ('@import "https://evil.com/a.css";', "style.css"),
        ('@import "//evil.com/a.css";', "style.css"),
        ('@import "../../secret.css";', "css/main.css"),
        ('@import "../secret.css";', "style.css"),
        ("@import;", "style.css"),
        ('@import "a.css" screen;', "style.css"),
        ('@import "a.css" layer(base);', "style.css"),
        ('p{background-image:url("../../secret.png")}', "css/main.css"),
        ('p{background-image:url("../secret.png")}', "style.css"),
        ('p{background-image:url("a/../../secret.png")}', "css/main.css"),
        ('p{background-image:url("%2e%2e/secret.png")}', "style.css"),
        ('p{background-image:url("images\\\\a.png")}', "style.css"),
    ],
)
def test_import_and_url_traversal_bypasses_are_blocked_with_css_unknown(source, path):
    verdict = compiled_policy().judge_css(source, path)

    assert verdict.blocked, (source, path)
    assert "CSS_UNKNOWN" in codes(verdict), (source, path, verdict.as_dict())


def test_root_anchored_blocks_absolute_css_url_while_allowing_valid_relative_paths():
    from app.policy.css import judge_css

    compiled = compiled_policy()
    rules = compiled.rules["css"]

    # root_anchored=True（以及 judge_change_set）拒绝根相对/绝对路径
    abs_verdict = judge_css('p{background-image:url("/abs/path.png")}', "style.css", rules, compiled.hash, root_anchored=True)
    assert abs_verdict.blocked
    assert "CSS_UNKNOWN" in codes(abs_verdict)

    patch_abs = compiled.judge_change_set({"css/main.css": b'p{background-image:url("/abs/path.png")}'})
    assert patch_abs.blocked
    assert "CSS_UNKNOWN" in codes(patch_abs)

    patch_import_abs = compiled.judge_change_set({"style.css": b'@import "/abs/a.css";'})
    assert patch_import_abs.blocked
    assert "CSS_UNKNOWN" in codes(patch_import_abs)

    # 项目内合法相对引用（含子目录回退到根目录 images/ 与同级 @import）均放行
    assert compiled.judge_css('p{background-image:url("../images/h2BG.png")}', "css/dufu-achievement.css").status == "pass"
    assert compiled.judge_change_set({"css/dufu-achievement.css": b'p{background-image:url("../images/h2BG.png")}'}).status == "pass"
    assert compiled.judge_css('@import "sub.css";', "style.css").status == "pass"
    assert compiled.judge_change_set({"style.css": b'@import "sub.css";'}).status == "pass"
    assert compiled.judge_css('p{background-image:url("#grad")}', "style.css").status == "pass"
