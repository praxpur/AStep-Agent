"""P3 编译层测试：不可信 payload 的类型/范围检查、归一化、hash 稳定性。

候选策略只有一份来源：语料线的 `tests/fixtures/p3-corpus/ch03.policy.candidate.json`（逐节取自第 3 章正文）。
本文件不复制它，避免两份候选漂移。
"""
import json
from pathlib import Path

import pytest

from app.policy import CompiledPolicy
from app.policy.compiler import compile_policy
from app.protocol import Fault

CORPUS = Path(__file__).resolve().parent / "fixtures" / "p3-corpus"
CANDIDATE = CORPUS / "ch03.policy.candidate.json"
CH03_PACKAGE = Path(__file__).resolve().parents[1] / "courses" / "frontend" / "package" / "policies" / "ch03.json"


def candidate_payload():
    return json.loads(CANDIDATE.read_text(encoding="utf-8"))


def compile_with(**overrides):
    payload = candidate_payload()
    payload.update(overrides)
    return compile_policy(payload, course_version="0.3.0")


def test_candidate_policy_compiles_into_frozen_shape():
    compiled = compile_with()

    assert isinstance(compiled, CompiledPolicy)
    assert len(compiled.hash) == 64 and compiled.hash == compiled.hash.lower()
    assert compiled.chapter_id == "ch03" and compiled.course_version == "0.3.0"
    assert compiled.limits == {"model_calls": 12, "tool_calls": 30}
    assert compiled.write_scopes == ("index.html", "*.html", "*.css")

    html, css, js = compiled.rules["html"], compiled.rules["css"], compiled.rules["js"]
    assert html["tags"] >= {"html", "body", "style", "table", "tbody"}
    assert html["url_kinds"] == frozenset({"relative", "fragment"})
    assert css["at_rules"] == frozenset({"import"})
    assert js == {
        "node_types": frozenset(),
        "globals": frozenset(),
        "member_access": "deny",
        "allowed_members": frozenset(),
    }


def test_candidate_keeps_display_strict_and_has_no_flow_root():
    """C17：示例脚手架用到 flow-root/min-height，正文没讲，策略就不放开。"""
    properties = compile_with().rules["css"]["properties"]

    assert properties["display"] == frozenset({"none", "block", "inline", "inline-block"})
    assert properties["visibility"] == frozenset({"hidden"})
    for banned in ("min-height", "max-height", "overflow", "outline", "outline-offset", "-moz-border-radius", "position"):
        assert banned not in properties, banned
    # 空列表进 None：这些属性只限名不限值
    for name_only in ("color", "font-size", "width", "background", "content"):
        assert properties[name_only] is None, name_only


def test_candidate_comes_from_the_corpus_with_73_properties():
    properties = candidate_payload()["css_rules"]["properties"]

    assert len(properties) == 73
    assert len(compile_with().rules["css"]["properties"]) == len(properties)


def test_snapshot_is_serialisable_and_carries_hash():
    compiled = compile_with()
    snapshot = compiled.snapshot()

    assert snapshot["schema"] == 1
    assert snapshot["policy_hash"] == compiled.hash
    assert snapshot["rules"]["css"]["properties"]["display"] == sorted(compiled.rules["css"]["properties"]["display"])
    assert snapshot["rules"]["html"]["tags"] == sorted(compiled.rules["html"]["tags"])
    assert snapshot["write_scopes"] == list(compiled.write_scopes)
    assert json.dumps(snapshot, ensure_ascii=False)  # 必须能进 run 表的 policy_snapshot


def test_installed_ch03_package_keeps_empty_rules_empty():
    """ch03 当前安装包就是空规则；编译不得填充任何默认属性。"""
    payload = json.loads(CH03_PACKAGE.read_text(encoding="utf-8"))
    compiled = compile_policy(payload)

    assert compiled.rules["css"] == {"properties": {}, "at_rules": frozenset()}
    assert compiled.rules["html"]["tags"] == frozenset()
    assert compiled.rules["js"]["node_types"] == frozenset()
    assert compiled.write_scopes == ("index.html", "*.html", "*.css")
    assert compiled.protected_files == frozenset()


def test_names_are_lowercased_and_at_rules_lose_the_at_sign():
    compiled = compile_with(
        html_rules={"tags": ["P", " Br "], "attributes": ["STYLE"], "url_kinds": ["Fragment"]},
        css_rules={"properties": {"DISPLAY": ["BLOCK"], "Color": []}, "at_rules": ["@Media"]},
    )

    assert compiled.rules["html"]["tags"] == frozenset({"p", "br"})
    assert compiled.rules["html"]["attributes"] == frozenset({"style"})
    assert compiled.rules["css"]["at_rules"] == frozenset({"media"})
    assert set(compiled.rules["css"]["properties"]) == {"display", "color"}


def test_empty_value_list_means_unrestricted_and_is_never_an_empty_frozenset():
    compiled = compile_with(css_rules={"properties": {"color": [], "display": ["BLOCK"]}, "at_rules": []})
    properties = compiled.rules["css"]["properties"]

    assert properties["color"] is None
    assert properties["display"] == frozenset({"block"})
    assert all(value is None or value for value in properties.values())


def test_css_values_are_canonicalised_before_comparison():
    compiled = compile_with(css_rules={"properties": {"display": ["  Inline-Block ", "NONE"], "width": []}})
    assert compiled.rules["css"]["properties"]["display"] == frozenset({"inline-block", "none"})

    assert compiled.judge_css("p{display:  INLINE-BLOCK  }").status == "pass"
    assert compiled.judge_css("p{display:grid}").status == "fail"


def test_write_scopes_are_posix_relative_globs():
    compiled = compile_with(write_scopes=["  ./index.html ", "css//poem.css", "*.css", "./index.html"])

    assert compiled.write_scopes == ("index.html", "css/poem.css", "*.css")
    assert "\\" not in "".join(compiled.write_scopes)


def test_duplicate_property_keys_merge_conservatively():
    compiled = compile_with(css_rules={"properties": {"display": ["block"], "Display": ["none"]}, "at_rules": []})
    assert compiled.rules["css"]["properties"]["display"] == frozenset({"block", "none"})

    widened = compile_with(css_rules={"properties": {"display": ["block"], "DISPLAY": []}, "at_rules": []})
    assert widened.rules["css"]["properties"]["display"] is None


@pytest.mark.parametrize(
    "name,overrides",
    [
        ("缺 id", {"id": None}),
        ("id 大写", {"id": "Ch03.Policy"}),
        ("章节号非法", {"chapter_id": "ch11"}),
        ("角色不在表内", {"role_id": "hacker"}),
        ("tags 不是数组", {"html_rules": {"tags": "p"}}),
        ("写入范围含上级目录", {"write_scopes": ["../index.html"]}),
        ("写入范围含反斜杠", {"write_scopes": ["css\\poem.css"]}),
        ("写入范围是绝对路径", {"write_scopes": ["/etc/passwd"]}),
        ("写入范围含盘符", {"write_scopes": ["C:/x.css"]}),
        ("写入范围为空串", {"write_scopes": [""]}),
        ("url_kinds 越界", {"html_rules": {"tags": ["p"], "url_kinds": ["absolute"]}}),
        ("属性取值不是数组", {"css_rules": {"properties": {"display": "block"}}}),
        ("预算不是整数", {"model_call_limit": "12"}),
        ("预算为布尔", {"model_call_limit": True}),
        ("外部网络被打开", {"external_network": True}),
        ("依赖变更被打开", {"dependency_changes": True}),
        ("schema 版本不认识", {"schema_version": 2}),
        ("member_access 越界", {"js_rules": {"member_access": "all"}}),
    ],
)
def test_untrusted_payload_is_rejected(name, overrides):
    with pytest.raises(Fault) as excinfo:
        compile_with(**overrides)

    assert excinfo.value.code == "POLICY_NOT_COMPILED", name


def test_missing_whole_payload_is_rejected():
    with pytest.raises(Fault) as excinfo:
        compile_policy(None)
    assert excinfo.value.code == "POLICY_NOT_COMPILED"


def test_limits_are_clamped_into_range():
    assert compile_with(model_call_limit=99, tool_call_limit=99).limits == {"model_calls": 12, "tool_calls": 30}
    assert compile_with(model_call_limit=-5, tool_call_limit=-1).limits == {"model_calls": 0, "tool_calls": 0}
    assert compile_with(model_call_limit=3, tool_call_limit=7).limits == {"model_calls": 3, "tool_calls": 7}

    payload = candidate_payload()
    payload.pop("model_call_limit")
    payload.pop("tool_call_limit")
    assert compile_policy(payload).limits == {"model_calls": 12, "tool_calls": 30}


def test_protected_files_are_normalised_and_default_placeholder_is_ignored():
    assert compile_policy(candidate_payload(), protected_files=("",)).protected_files == frozenset()
    assert compile_policy(candidate_payload(), protected_files=["index.html", "./style.css"]).protected_files == frozenset(
        {"index.html", "style.css"}
    )
    with pytest.raises(Fault) as excinfo:
        compile_policy(candidate_payload(), protected_files=["../escape.html"])
    assert excinfo.value.code == "POLICY_NOT_COMPILED"


def test_hash_covers_rules_scopes_protected_and_course_version():
    base = compile_with()
    assert base.hash == compile_with().hash

    assert base.hash != compile_with(css_rules={"properties": {"color": []}, "at_rules": []}).hash
    assert base.hash != compile_with(write_scopes=["index.html"]).hash
    assert base.hash != compile_with(chapter_id="ch04").hash
    assert base.hash != compile_policy(candidate_payload(), course_version="0.4.0").hash
    assert base.hash != compile_policy(candidate_payload(), course_version="0.3.0", protected_files=["index.html"]).hash


def test_compiled_policy_is_immutable():
    compiled = compile_with()
    with pytest.raises(Exception):
        compiled.hash = "0" * 64
