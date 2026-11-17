"""P3 CSS 裁决：tinycss2 解析成 token 流后逐条声明判定，禁止用正则替代解析。

判定顺序（任一环节阻断即不放行）：
1. `properties` 为空 ⇒ 全阻断（空规则不是"不限制"）。
2. 属性名不在白名单 ⇒ CSS_PROPERTY_DENIED（转义、大小写已在 tokenizer 归一）。
3. 值里出现 var()/env()/外部 url()/成组符号/未知 token ⇒ CSS_UNKNOWN。
4. 属性有取值集合时比对规范化后的值；集合为 None 表示只限属性名。
5. @规则不在白名单 ⇒ CSS_AT_RULE_DENIED；带块的 @规则内部逐条递归。

`!important` 只被解析器剥离，不构成放行理由：值仍要过第 3、4 步。
"""
from __future__ import annotations

from urllib.parse import unquote

import tinycss2

from . import FAIL, PASS, UNKNOWN, Issue, Verdict

MAX_SOURCE = 1_000_000

# 值里出现这些函数时，写入阶段无法确定最终取值。
_VARIABLE_FUNCTIONS = frozenset({"var", "env", "attr", "if", "random", "toggle"})
_KNOWN_TOKENS = frozenset(
    {"ident", "hash", "string", "url", "number", "percentage", "dimension", "function", "literal", "whitespace"}
)


class Unjudgeable(Exception):
    """值里出现无法在写入阶段判定或无法规范化的记法。"""


def _atoms_of_url(tokens) -> str:
    return "".join(token.value for token in tokens if token.type in {"string", "url"})


def _external_reason(value: str) -> str | None:
    """url() 指向外部或协议相对地址时给出理由；项目内相对地址返回 None。"""
    squeezed = "".join(ch for ch in value if ch not in " \t\r\n\f")
    for candidate in (squeezed, unquote(squeezed), unquote(unquote(squeezed))):
        lowered = candidate.lower()
        if lowered.startswith("//"):
            return "协议相对的外部地址在写入阶段未开放"
        head, sep, _ = lowered.partition(":")
        if sep and head and "/" not in head and all(ch.isalnum() or ch in "+-." for ch in head):
            return f"带协议 {head}: 的外部地址在写入阶段未开放"
    return None


def _unknown_reason(token) -> str | None:
    """返回该 token 无法判定的理由；可判定时返回 None。"""
    if token.type == "whitespace":
        return None
    if token.type == "function":
        name = token.name.lower()
        if name in _VARIABLE_FUNCTIONS:
            return f"值里出现 {name}()，写入阶段无法确定最终取值"
        if name in {"url", "src"}:
            reason = _external_reason(_atoms_of_url(token.arguments))
            if reason:
                return reason
        for argument in token.arguments:
            reason = _unknown_reason(argument)
            if reason:
                return reason
        return None
    if token.type == "url":
        return _external_reason(token.value)
    if token.type not in _KNOWN_TOKENS:
        return f"无法识别的记法 {token.type}，请改写为标准写法"
    return None


def _unknown_in(tokens) -> str | None:
    for token in tokens:
        reason = _unknown_reason(token)
        if reason:
            return reason
    return None


def _atom(token) -> str:
    kind = token.type
    if kind == "ident":
        return token.value.lower()
    if kind == "hash":
        return "#" + token.value.lower()
    if kind == "string":
        return f'"{token.value}"'
    if kind == "url":
        return f"url({token.value.strip()})"
    if kind == "number":
        return token.representation
    if kind == "percentage":
        return f"{token.representation}%"
    if kind == "dimension":
        return f"{token.representation}{token.lower_unit}"
    if kind == "function":
        name = token.name.lower()
        if name in _VARIABLE_FUNCTIONS:
            raise Unjudgeable(f"{name}() 的取值在写入阶段无法确定")
        return f"{name}({_canonical(token.arguments)})"
    if kind == "literal":
        return token.value
    raise Unjudgeable(f"无法规范化的记法 {kind}")


def _canonical(tokens) -> str:
    parts: list[str] = []
    pending_space = False
    for token in tokens:
        if token.type == "whitespace":
            pending_space = bool(parts)
            continue
        atom = _atom(token)
        if pending_space and parts and not parts[-1].endswith(",") and not atom.startswith((",", "/")):
            parts.append(" ")
        parts.append(atom)
        pending_space = False
    return "".join(parts)


def canonical_value(value) -> str:
    """把声明值（字符串或 token 列表）规范化成可比对的字符串。

    小写、去注释、压空白、解释 CSS 转义、逗号与斜杠两侧不留空格。
    """
    tokens = tinycss2.parse_component_value_list(value, skip_comments=True) if isinstance(value, str) else value
    return _canonical(tokens)


def _normalized_properties(raw) -> dict[str, frozenset[str] | None]:
    """把编译产物或原始 payload 统一成 {属性: frozenset|None}，空集合等价于"不限取值"。"""
    if not isinstance(raw, dict):
        return {}
    properties: dict[str, frozenset[str] | None] = {}
    for name, values in raw.items():
        key = str(name).strip().lower()
        if not key:
            continue
        if values is None:
            normalized: frozenset[str] | None = None
        elif isinstance(values, (frozenset, set)):
            normalized = frozenset(values) or None
        else:
            normalized = frozenset(canonical_value(value) for value in values) or None
        if key not in properties:
            properties[key] = normalized
            continue
        previous = properties[key]
        properties[key] = None if previous is None or normalized is None else previous | normalized
    return properties


class _Judge:
    def __init__(self, path: str, rules, policy_hash: str, line_offset: int = 0) -> None:
        self.path = path or ""
        self.policy_hash = policy_hash or ""
        self.properties = _normalized_properties((rules or {}).get("properties"))
        self.at_rules = frozenset(str(name).strip().lower().lstrip("@") for name in (rules or {}).get("at_rules") or ())
        self.failures: list[Issue] = []
        self.unknowns: list[Issue] = []
        self.offset = line_offset

    @property
    def empty(self) -> bool:
        return not self.properties

    def _issue(self, node, code: str, message: str) -> Issue:
        line = int(getattr(node, "source_line", 1) or 1) + (self.offset if getattr(node, "source_line", 1) else 0)
        column = int(getattr(node, "source_column", 1) or 1)
        return Issue(code, message, self.path, max(line, 1), max(column, 1))

    def fail(self, node, code: str, message: str) -> None:
        self.failures.append(self._issue(node, code, message))

    def unknown(self, node, code: str, message: str) -> None:
        self.unknowns.append(self._issue(node, code, message))

    def verdict(self, issues: list[Issue] | None = None) -> Verdict:
        extra = list(issues or ())
        if self.failures:
            status = FAIL
        elif self.unknowns:
            status = UNKNOWN
        else:
            status = PASS
        return Verdict(status, tuple(self.failures + self.unknowns + extra), self.policy_hash, "policy")

    def declarations(self, value) -> None:
        for declaration in tinycss2.parse_declaration_list(value, skip_comments=True, skip_whitespace=True):
            if declaration.type != "declaration":
                self.unknown(declaration, "CSS_UNKNOWN", "无法解析的声明；请改用 属性:取值 的标准写法")
                continue
            name = (declaration.lower_name or "").strip().lower()
            if name not in self.properties:
                self.fail(declaration, "CSS_PROPERTY_DENIED", f"当前章节未开放属性 {name or '（空）'}")
                continue
            reason = _unknown_in(declaration.value)
            if reason:
                self.unknown(declaration, "CSS_UNKNOWN", reason)
                continue
            allowed = self.properties[name]
            if allowed is None:
                continue
            try:
                canonical = canonical_value(declaration.value)
            except Unjudgeable as exc:
                self.unknown(declaration, "CSS_UNKNOWN", str(exc))
                continue
            if canonical not in allowed:
                self.fail(declaration, "CSS_VALUE_DENIED", f"属性 {name} 未开放取值 {canonical or '（空）'}")

    def rules(self, tokens) -> None:
        self._walk(tinycss2.parse_rule_list(tokens, skip_comments=True, skip_whitespace=True))

    def _walk(self, rules) -> None:
        for rule in rules:
            if rule.type == "qualified-rule":
                if not tinycss2.serialize(rule.prelude).strip():
                    self.unknown(rule, "CSS_UNKNOWN", "选择器为空，无法判定作用范围")
                    continue
                self.declarations(rule.content)
            elif rule.type == "at-rule":
                self._at_rule(rule)
            else:
                self.unknown(rule, "CSS_UNKNOWN", "无法解析的规则")

    def _at_rule(self, rule) -> None:
        name = (rule.at_keyword or "").strip().lower().lstrip("@")
        if name not in self.at_rules:
            self.fail(rule, "CSS_AT_RULE_DENIED", f"当前章节未开放 @{name or '（空）'}")
            return
        if rule.content is None:
            # 语句型 @规则（@import/@charset/...）：只看前导里的地址。
            reason = _unknown_in(rule.prelude)
            if reason:
                self.unknown(rule, "CSS_UNKNOWN", reason)
            return
        # 带块的 @规则：内部声明逐条递归裁决，不跳过。
        self.rules(rule.content)


def judge_css(source: str, path: str, rules: dict, policy_hash: str, *, line_offset: int = 0) -> Verdict:
    judge = _Judge(path, rules, policy_hash, line_offset)
    if judge.empty:
        return Verdict(
            FAIL,
            (Issue("POLICY_EMPTY_RULE", "当前章节未开放 CSS；策略为空即全部阻断", path or ""),),
            policy_hash or "",
            "policy",
        )
    if not isinstance(source, str) or len(source) > MAX_SOURCE:
        return Verdict(
            UNKNOWN,
            (Issue("CSS_UNKNOWN", "样式表不是可裁决的文本或超出长度限制", path or ""),),
            policy_hash or "",
            "policy",
        )
    judge._walk(tinycss2.parse_stylesheet(source, skip_comments=True, skip_whitespace=True))
    return judge.verdict()


def judge_declarations(source: str, path: str, rules: dict, policy_hash: str) -> Verdict:
    """裁决一段裸声明（HTML 的 style 属性）；与样式表共用同一套规则。"""
    judge = _Judge(path, rules, policy_hash)
    if judge.empty:
        return Verdict(
            FAIL,
            (Issue("POLICY_EMPTY_RULE", "当前章节未开放 CSS；策略为空即全部阻断", path or ""),),
            policy_hash or "",
            "policy",
        )
    if not isinstance(source, str):
        return Verdict(
            UNKNOWN, (Issue("CSS_UNKNOWN", "内联样式不是文本，无法裁决", path or ""),), policy_hash or "", "policy"
        )
    judge.declarations(source)
    return judge.verdict()
