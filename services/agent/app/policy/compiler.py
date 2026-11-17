"""策略编译：把课程包 Policy 条目编译成不可变 CompiledPolicy。

数据库里的 payload 一律视为不可信，这里重做类型与范围检查；任何不合规都抛
`Fault("POLICY_NOT_COMPILED")`，绝不"尽量解析"。安全默认：
- 空 `css_rules.properties` 保持 `{}`（全阻断语义由裁决层实现），不填默认属性；
- 空取值列表表示"该属性不限取值"，编译成 `None` 而不是空 frozenset（空集合会变成全拒）；
- `write_scopes` 只接受 posix 相对 glob。
"""
from __future__ import annotations

import re
from typing import Any, Mapping

from ..protocol import Fault
from . import POLICY_SCHEMA, CompiledPolicy, canonical_hash
from .css import Unjudgeable, canonical_value

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_.-]{1,95}$")
_CHAPTER = re.compile(r"^ch(?:0[1-9]|10)$")
_ROLES = frozenset(
    {
        "environment", "semantic", "visual", "layout", "motion", "logic", "dom",
        "interaction", "responsive", "release", "asset", "review", "tutor",
    }
)
_URL_KINDS = frozenset({"relative", "fragment"})
_MEMBER_ACCESS = frozenset({"deny", "listed"})
_MODEL_CALLS_MAX = 12
_TOOL_CALLS_MAX = 30


def _fault(message: str, **details: Any) -> None:
    raise Fault("POLICY_NOT_COMPILED", message, details)


def _mapping(value, field: str, *, allow_missing: bool = False) -> Mapping[str, Any]:
    if value is None and allow_missing:
        return {}
    if not isinstance(value, Mapping):
        _fault(f"字段 {field} 必须是对象", field=field)
    return value


def _identifier(payload: Mapping[str, Any], field: str, pattern: re.Pattern[str]) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not pattern.fullmatch(value):
        _fault(f"字段 {field} 缺失或格式非法", field=field)
    return value


def _names(value, field: str, *, strip_at: bool = False, lowercase: bool = True) -> frozenset[str]:
    """标签/属性/取值名的白名单归一：去空白、可选小写、禁止空串；at-rule 名不带 "@"。"""
    if value is None:
        return frozenset()
    if not isinstance(value, (list, tuple)):
        _fault(f"字段 {field} 必须是数组", field=field)
    names: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            _fault(f"字段 {field} 的元素必须是字符串", field=field)
        name = item.strip()
        if lowercase:
            name = name.lower()
        if strip_at:
            name = name.lstrip("@")
        if not name:
            _fault(f"字段 {field} 不允许空字符串", field=field)
        names.add(name)
    return frozenset(names)


def _scope(value, field: str) -> str:
    """归一为 posix 相对 glob；拒绝绝对路径、反斜杠、盘符、上级目录。"""
    if not isinstance(value, str):
        _fault(f"字段 {field} 必须是字符串", field=field)
    text = value.strip()
    if not text:
        _fault(f"字段 {field} 不允许空值", field=field)
    if "\\" in text:
        _fault(f"字段 {field} 不允许反斜杠", field=field)
    if ":" in text:
        _fault(f"字段 {field} 不允许盘符或数据流", field=field)
    if text.startswith(("/", "~")):
        _fault(f"字段 {field} 必须是项目内相对路径", field=field)
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        _fault(f"字段 {field} 含控制字符", field=field)
    parts: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            _fault(f"字段 {field} 不允许上级目录", field=field)
        if part != part.rstrip(" ."):
            _fault(f"字段 {field} 的路径片段不得以空格或点结尾", field=field)
        parts.append(part)
    if not parts:
        _fault(f"字段 {field} 不允许空值", field=field)
    return "/".join(parts)


def _scopes(value, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        _fault(f"字段 {field} 必须是数组", field=field)
    return tuple(dict.fromkeys(_scope(item, field) for item in value))


def _protected(value) -> frozenset[str]:
    """受保护文件；空串（契约里的默认占位）直接忽略，非法路径才报错。"""
    if value is None:
        return frozenset()
    if isinstance(value, str):
        value = (value,)
    try:
        items = list(value)
    except TypeError:
        _fault("protected_files 必须是字符串集合")
    out: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            _fault("protected_files 的元素必须是字符串")
        if not item.strip():
            continue
        out.add(_scope(item, "protected_files"))
    return frozenset(out)


def _limit(payload: Mapping[str, Any], field: str, maximum: int, default: int) -> int:
    value = payload.get(field, default)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        _fault(f"字段 {field} 必须是整数", field=field)
    return max(0, min(maximum, value))


def _property_values(value, field: str) -> frozenset[str] | None:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        _fault(f"字段 {field} 必须是字符串数组", field=field)
    canonical: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            _fault(f"字段 {field} 的元素必须是字符串", field=field)
        try:
            canonical.add(canonical_value(item))
        except Unjudgeable:
            _fault(f"字段 {field} 的取值无法解析：{item}", field=field)
    # 空列表表示"该属性不限取值"；空 frozenset 会变成全拒，必须用 None。
    return frozenset(canonical) or None


def _properties(value, field: str) -> dict[str, frozenset[str] | None]:
    raw = _mapping(value, field, allow_missing=True)
    properties: dict[str, frozenset[str] | None] = {}
    for name, values in raw.items():
        if not isinstance(name, str) or not name.strip():
            _fault(f"字段 {field} 的属性名非法", field=field)
        key = name.strip().lower()
        normalized = _property_values(values, f"{field}.{key}")
        if key not in properties:
            properties[key] = normalized
            continue
        previous = properties[key]
        properties[key] = None if previous is None or normalized is None else previous | normalized
    return properties


def _rules(payload: Mapping[str, Any]) -> dict[str, Any]:
    html_in = _mapping(payload.get("html_rules"), "html_rules", allow_missing=True)
    css_in = _mapping(payload.get("css_rules"), "css_rules", allow_missing=True)
    js_in = _mapping(payload.get("js_rules"), "js_rules", allow_missing=True)

    url_kinds = _names(html_in.get("url_kinds"), "html_rules.url_kinds")
    if not url_kinds <= _URL_KINDS:
        _fault("html_rules.url_kinds 只允许 relative/fragment", field="html_rules.url_kinds")

    member_access = js_in.get("member_access", "deny")
    if member_access not in _MEMBER_ACCESS:
        _fault("js_rules.member_access 只允许 deny/listed", field="js_rules.member_access")

    return {
        "html": {
            "tags": _names(html_in.get("tags"), "html_rules.tags"),
            "attributes": _names(html_in.get("attributes"), "html_rules.attributes"),
            "url_kinds": url_kinds,
        },
        "css": {
            # 空对象必须保持 {}，全阻断语义由 css.judge_css 实现。
            "properties": _properties(css_in.get("properties"), "css_rules.properties"),
            "at_rules": _names(css_in.get("at_rules"), "css_rules.at_rules", strip_at=True),
        },
        "js": {
            "node_types": _names(js_in.get("node_types"), "js_rules.node_types", lowercase=False),
            "globals": _names(js_in.get("globals"), "js_rules.globals", lowercase=False),
            "member_access": member_access,
            "allowed_members": _names(js_in.get("allowed_members"), "js_rules.allowed_members", lowercase=False),
        },
    }


def _hashable(rules: Mapping[str, Any]) -> dict[str, Any]:
    def freeze(value):
        if isinstance(value, frozenset):
            return sorted(value)
        if isinstance(value, Mapping):
            return {key: freeze(item) for key, item in value.items()}
        return value

    return {section: freeze(section_rules) for section, section_rules in rules.items()}


def compile_policy(
    policy: Mapping[str, Any],
    *,
    course_version: str = "",
    protected_files=(),
) -> CompiledPolicy:
    if not isinstance(policy, Mapping):
        dump = getattr(policy, "model_dump", None)
        if not callable(dump):
            _fault("策略 payload 必须是对象")
        policy = dump()

    schema_version = policy.get("schema_version", POLICY_SCHEMA)
    if schema_version != POLICY_SCHEMA:
        _fault("策略 schema_version 不受支持", schema_version=schema_version)
    if not isinstance(course_version, str):
        _fault("course_version 必须是字符串")
    if policy.get("external_network", False) is not False:
        _fault("external_network 只能为 false")
    if policy.get("dependency_changes", False) is not False:
        _fault("dependency_changes 只能为 false")

    policy_id = _identifier(policy, "id", _IDENTIFIER)
    chapter_id = _identifier(policy, "chapter_id", _CHAPTER)
    role_id = _identifier(policy, "role_id", _IDENTIFIER)
    if role_id not in _ROLES:
        _fault("字段 role_id 不在角色表内", field="role_id")

    rules = _rules(policy)
    write_scopes = _scopes(policy.get("write_scopes"), "write_scopes")
    protected = _protected(protected_files)
    limits = {
        "model_calls": _limit(policy, "model_call_limit", _MODEL_CALLS_MAX, _MODEL_CALLS_MAX),
        "tool_calls": _limit(policy, "tool_call_limit", _TOOL_CALLS_MAX, _TOOL_CALLS_MAX),
    }

    digest = canonical_hash(
        {
            "schema": POLICY_SCHEMA,
            "policy_id": policy_id,
            "chapter_id": chapter_id,
            "role_id": role_id,
            "course_version": course_version,
            "rules": _hashable(rules),
            "write_scopes": list(write_scopes),
            "protected_files": sorted(protected),
            "limits": limits,
        }
    )
    return CompiledPolicy(
        policy_id=policy_id,
        chapter_id=chapter_id,
        role_id=role_id,
        course_version=course_version,
        hash=digest,
        rules=rules,
        write_scopes=write_scopes,
        protected_files=protected,
        limits=limits,
    )

