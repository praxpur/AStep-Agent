"""P3 写入裁决测试：写范围、受保护文件、删除、逐文件分派、语料反例集。"""
import json
from pathlib import Path

import pytest

from app.policy.compiler import compile_policy

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "fixtures" / "p3-corpus"
TEACHING = ROOT / "fixtures" / "policy" / "positive_teaching"
CANDIDATE = CORPUS / "ch03.policy.candidate.json"
CH03_PACKAGE = ROOT.parent / "courses" / "frontend" / "package" / "policies" / "ch03.json"

GOOD_HTML = '<!doctype html><html lang="zh-CN"><body><p style="color:red">h</p></body></html>'
GOOD_CSS = "p { color: #220000; display: block }"

# 语料线 12 个反例：期望状态 + 必须出现的错误码（首条码见 docs/archive/P3_CH03_CORPUS.md §6）
CORPUS_NEGATIVES = {
    "n01.display-flex.html": ("fail", {"CSS_VALUE_DENIED"}),
    "n02.display-grid.css": ("fail", {"CSS_VALUE_DENIED"}),
    "n03.display-var.css": ("fail", {"CSS_PROPERTY_DENIED", "CSS_UNKNOWN"}),
    "n04.escaped-property.css": ("fail", {"CSS_VALUE_DENIED", "CSS_UNKNOWN"}),
    "n05.at-media.css": ("fail", {"CSS_AT_RULE_DENIED"}),
    "n06.import-remote.css": ("unknown", {"CSS_UNKNOWN"}),
    "n07.position.css": ("fail", {"CSS_PROPERTY_DENIED"}),
    "n08.flex-shorthand.css": ("fail", {"CSS_PROPERTY_DENIED"}),
    "n09.float-animation.css": ("fail", {"CSS_PROPERTY_DENIED"}),
    "n10.font-face.css": ("fail", {"CSS_AT_RULE_DENIED"}),
    "n11.script-inline.html": ("fail", {"HTML_TAG_DENIED", "CSS_VALUE_DENIED"}),
    "n12.forbidden-tags.html": ("fail", {"HTML_TAG_DENIED"}),
}


def payload():
    return json.loads(CANDIDATE.read_text(encoding="utf-8"))


def compiled_policy(protected=()):
    return compile_policy(payload(), course_version="0.3.0", protected_files=protected)


def codes(verdict):
    return [issue.code for issue in verdict.issues]


@pytest.mark.parametrize("name", sorted(CORPUS_NEGATIVES))
def test_corpus_negatives_are_blocked(name):
    status, required = CORPUS_NEGATIVES[name]
    source = (CORPUS / "negative" / name).read_bytes()

    verdict = compiled_policy().judge_change_set({name: source})

    assert verdict.status == status, (name, verdict.as_dict())
    assert verdict.blocked is True
    assert required <= set(codes(verdict)), (name, verdict.as_dict())


def test_corpus_unknown_case_stays_unknown_not_fail():
    """n06 是"无法判定"，必须保持 unknown：不能把它降级成 fail，也不能放行。"""
    verdict = compiled_policy().judge_change_set(
        {"n06.import-remote.css": (CORPUS / "negative" / "n06.import-remote.css").read_bytes()}
    )

    assert verdict.status == "unknown"
    assert codes(verdict) == ["CSS_UNKNOWN"]
    assert verdict.blocked is True


def test_paths_inside_the_scope_pass_without_reading_content():
    verdict = compiled_policy().judge_paths(["index.html", "css/poem.css", "poem-list.css"])

    assert verdict.status == "pass"
    assert verdict.scope == "patch"
    assert verdict.issues == ()


def test_scope_is_matched_case_insensitively_like_windows():
    compiled = compiled_policy()

    assert compiled.judge_paths(["INDEX.HTML"]).status == "pass"
    assert compiled.judge_paths(["Index.Css"]).status == "pass"


@pytest.mark.parametrize(
    "path",
    [
        "../index.html",
        "css/../../index.html",
        "/etc/passwd",
        "\\\\server\\share\\index.html",
        "C:/proj/index.html",
        "index.html::$DATA",
        "css\\poem.css",
        "",
        "   ",
        "app.js",
        "assets/logo.png",
        "css/style.scss",
    ],
)
def test_paths_outside_the_write_scope_are_denied(path):
    verdict = compiled_policy().judge_paths([path])

    assert verdict.status == "fail"
    assert codes(verdict) == ["PATCH_SCOPE_DENIED"], verdict.as_dict()


def test_scope_denial_has_one_stable_code_per_path():
    verdict = compiled_policy().judge_paths(["../a.css", "app.js"])

    assert codes(verdict) == ["PATCH_SCOPE_DENIED", "PATCH_SCOPE_DENIED"]


def test_protected_files_are_reported_separately():
    compiled = compiled_policy(protected=["index.html"])
    verdict = compiled.judge_change_set({"index.html": GOOD_HTML.encode()})

    assert verdict.status == "fail"
    assert codes(verdict) == ["PATCH_PROTECTED"]


def test_protected_delete_is_also_denied():
    compiled = compiled_policy(protected=["index.html"])

    assert codes(compiled.judge_change_set({"index.html": None})) == ["PATCH_PROTECTED"]
    assert compiled.judge_paths(["index.html"]).issues[0].code == "PATCH_PROTECTED"


def test_agent_cannot_delete_or_blank_files_inside_scope():
    compiled = compiled_policy()
    assert codes(compiled.judge_change_set({"index.html": None, "css/old.css": b"  \n"})) == ["PATCH_DESTRUCTIVE_DENIED"] * 2

    denied = compiled.judge_change_set({"../index.html": None})
    assert denied.status == "fail" and codes(denied) == ["PATCH_SCOPE_DENIED"]


def test_full_change_set_passes_when_content_is_inside_the_policy():
    compiled = compiled_policy()
    verdict = compiled.judge_change_set(
        {
            "index.html": (TEACHING / "3-11.display.html").read_bytes(),
            "css/poem.css": (TEACHING / "css" / "3-1.poem.css").read_bytes(),
        }
    )

    assert verdict.status == "pass", verdict.as_dict()
    assert verdict.policy_hash == compiled.hash


def test_each_file_is_dispatched_by_suffix():
    data = payload()
    data["write_scopes"] = ["index.html", "*.css", "*.js"]
    compiled = compile_policy(data)
    verdict = compiled.judge_change_set(
        {
            "index.html": '<p style="display:grid">x</p>'.encode(),
            "css/app.css": "p{display:grid}".encode(),
            "app.js": b"var a = 1;",
        }
    )

    assert verdict.status == "fail"
    assert codes(verdict) == ["CSS_VALUE_DENIED", "CSS_VALUE_DENIED", "POLICY_EMPTY_RULE"]
    assert {issue.path for issue in verdict.issues} == {"index.html", "css/app.css", "app.js"}


def test_file_without_a_language_judge_is_only_range_checked():
    data = payload()
    data["write_scopes"] = ["index.html", "assets/*"]
    compiled = compile_policy(data)

    assert compiled.judge_change_set({"assets/logo.png": b"\x89PNG\r\n\x1a\n"}).issues == ()
    assert compiled.judge_change_set({"assets/logo.svg": b"<svg/>"}).issues == ()


def test_mixed_change_set_keeps_scope_protected_and_syntax_offenses_together():
    compiled = compiled_policy(protected=["index.html"])
    verdict = compiled.judge_change_set(
        {
            "index.html": b"<p>x</p>",
            "../escape.css": b"p{color:red}",
            "css/app.css": b"@media print{p{color:red}}",
            "css/ok.css": GOOD_CSS.encode(),
            "css/gone.css": None,
        }
    )

    assert verdict.status == "fail"
    assert codes(verdict) == ["PATCH_PROTECTED", "PATCH_SCOPE_DENIED", "PATCH_DESTRUCTIVE_DENIED", "CSS_AT_RULE_DENIED"]
    assert verdict.scope == "patch"


def test_duplicate_case_variants_of_one_file_are_rejected():
    """Windows 下 index.html 与 INDEX.HTML 是同一个文件，不能一次写两份。"""
    verdict = compiled_policy().judge_change_set({"index.html": b"<p>a</p>", "INDEX.html": b"<p>b</p>"})

    assert verdict.status == "fail"
    assert codes(verdict) == ["PATCH_SCOPE_DENIED"]
    assert "重复" in verdict.issues[0].message


def test_empty_write_scope_denies_everything():
    data = payload()
    data["write_scopes"] = []
    compiled = compile_policy(data)

    assert codes(compiled.judge_change_set({"index.html": None})) == ["PATCH_SCOPE_DENIED"]


def test_unknown_syntax_blocks_the_whole_change_set():
    verdict = compiled_policy().judge_change_set({"css/app.css": b"p{display:var(--x)}"})

    assert verdict.status == "unknown" and verdict.blocked is True
    assert codes(verdict) == ["CSS_UNKNOWN"]


def test_installed_empty_policy_blocks_every_file_of_the_change_set():
    compiled = compile_policy(json.loads(CH03_PACKAGE.read_text(encoding="utf-8")))
    verdict = compiled.judge_change_set(
        {
            "index.html": GOOD_HTML.encode(),
            "style.css": GOOD_CSS.encode(),
            "app.js": b"var a = 1;",
            "css/old.css": None,
        }
    )

    assert verdict.status == "fail"
    # ch03 的写范围不含 .js，所以 JS 连范围都过不了；html/css 则因空规则阻断。
    assert codes(verdict) == ["PATCH_SCOPE_DENIED", "PATCH_DESTRUCTIVE_DENIED", "POLICY_EMPTY_RULE", "POLICY_EMPTY_RULE"]


def test_unsupported_change_set_type_is_a_programming_error():
    with pytest.raises(TypeError):
        compiled_policy().judge_change_set(["index.html"])
