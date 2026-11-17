"""P3 HTML 裁决：html5lib 建树后按标签/属性/URL 白名单判定。

- 标签、属性名一律按小写比对；带命名空间的标签（SVG/MathML）不在 HTML 子集内，直接拒绝。
- `href`/`src` 只允许 `url_kinds` 声明的相对资源与片段：编码后的协议、协议相对、绝对路径、
  `..`、反斜杠、盘符全部拒绝。
- 内联 `style` 属性与 `<style>` 内容都交给 css 层裁决（不重复实现样式规则）。
- `<script>` 一律拒绝：第 3 章不教 JS。
- `<link rel=stylesheet>` 指向项目内相对样式表时给出提示性 issue（状态仍 pass）。
"""
from __future__ import annotations

from urllib.parse import unquote

import html5lib

from . import FAIL, PASS, UNKNOWN, Issue, Verdict
from .css import judge_css, judge_declarations

MAX_SOURCE = 1_000_000
# 这些标签不受课程包影响，任何章节都不开放。
HARD_DENY_TAGS = frozenset({"script", "iframe", "object", "embed", "applet", "base", "frame", "frameset"})


def _squeeze(value: str) -> str:
    """浏览器会忽略地址里的空白与控制字符，判定前先抹掉，避免 "java\\tscript:" 绕过。"""
    return "".join(char for char in value if char not in " \t\r\n\f" and ord(char) >= 32)


def _url_reason(value: str, url_kinds: frozenset[str]) -> str | None:
    """返回不允许的理由；允许时返回 None。"""
    squeezed = _squeeze(value)
    for candidate in (squeezed, unquote(squeezed), unquote(unquote(squeezed))):
        if not candidate:
            return "地址为空"
        if "\\" in candidate:
            return "地址不得包含反斜杠"
        if candidate.startswith("#"):
            if "fragment" not in url_kinds:
                return "当前章节未开放片段链接"
            continue
        if candidate.startswith("//"):
            return "协议相对地址在写入阶段未开放"
        if candidate.startswith("/"):
            return "不允许绝对路径"
        head, sep, _ = candidate.partition(":")
        if sep and head and "/" not in head and all(char.isalnum() or char in "+-." for char in head):
            return f"带协议 {head}: 的外部地址在写入阶段未开放"
        if ".." in [part for part in candidate.split("/") if part]:
            return "不允许上级目录"
        if "relative" not in url_kinds:
            return "当前章节未开放相对资源"
    return None


class _Judge:
    def __init__(self, path: str, rules: dict, policy_hash: str, source: str, css_rules: dict | None = None) -> None:
        self.path = path or ""
        self.policy_hash = policy_hash or ""
        self.tags = frozenset(rules.get("tags") or ())
        self.attributes = frozenset(rules.get("attributes") or ())
        self.url_kinds = frozenset(rules.get("url_kinds") or ())
        # 契约由调用方显式传入 css 段（CompiledPolicy.judge_html / patch 都会传）；
        # 传空就按空规则处理（空规则 = 全阻断，绝不"看起来没问题"放行）。
        # 未显式传入 css 段时按空规则处理（fail-closed），不回退任何全局登记表：
        # 全局登记表会在并发与策略恢复时串策略，宁可阻断也不可放行。
        self.css_rules = css_rules if css_rules is not None else {}
        self.source = source
        self.cursor = 0
        self.failures: list[Issue] = []
        self.unknowns: list[Issue] = []
        self.notices: list[Issue] = []

    @property
    def empty(self) -> bool:
        return not self.tags

    def fail(self, code: str, message: str, line: int = 1, column: int = 1) -> None:
        self.failures.append(Issue(code, message, self.path, max(line, 1), max(column, 1)))

    def unknown(self, code: str, message: str, line: int = 1) -> None:
        self.unknowns.append(Issue(code, message, self.path, max(line, 1), 1))

    def notice(self, code: str, message: str, line: int = 1) -> None:
        self.notices.append(Issue(code, message, self.path, max(line, 1), 1))

    def absorb(self, verdict: Verdict) -> None:
        """把 css 层的裁决并入；提示性 issue 不改变状态。"""
        if verdict.status == FAIL:
            self.failures.extend(verdict.issues)
        elif verdict.status == UNKNOWN:
            self.unknowns.extend(verdict.issues)
        else:
            self.notices.extend(verdict.issues)

    def line_of(self, text: str) -> int:
        """按原文精确查找定位（找不到就返回 1，不猜测）。"""
        if not text:
            return 1
        index = self.source.find(text, self.cursor)
        if index < 0:
            index = self.source.find(text)
        if index < 0:
            return 1
        self.cursor = index + len(text)
        return self.source.count("\n", 0, index) + 1

    def verdict(self) -> Verdict:
        if self.failures:
            status = FAIL
        elif self.unknowns:
            status = UNKNOWN
        else:
            status = PASS
        return Verdict(status, tuple(self.failures + self.unknowns + self.notices), self.policy_hash, "policy")

    def element(self, node) -> None:
        raw = node.tag
        if "{" in raw or "}" in raw or ":" in raw:
            self.fail("HTML_TAG_DENIED", f"命名空间标签 {raw} 不在当前章节的 HTML 子集内")
            return
        tag = raw.lower()
        if tag in HARD_DENY_TAGS:
            self.fail("HTML_TAG_DENIED", f"标签 <{tag}> 永不开放")
            return
        if tag not in self.tags:
            self.fail("HTML_TAG_DENIED", f"当前章节未开放标签 <{tag}>")
            return

        url_rejected = False
        for name, value in node.attrib.items():
            if "{" in name or "}" in name or ":" in name:
                self.fail("HTML_ATTRIBUTE_DENIED", f"命名空间属性 {name} 不在当前章节的 HTML 子集内")
                continue
            key = name.lower()
            if key not in self.attributes:
                self.fail("HTML_ATTRIBUTE_DENIED", f"当前章节未开放属性 {key}")
                continue
            if key in {"href", "src"}:
                reason = _url_reason(value, self.url_kinds)
                if reason:
                    url_rejected = True
                    self.fail("HTML_URL_DENIED", reason)
            elif key == "style":
                self.absorb(judge_declarations(value, self.path, self.css_rules, self.policy_hash))

        if tag == "style":
            text = node.text or ""
            offset = self.line_of(text) - 1
            if text.strip():
                self.absorb(judge_css(text, self.path, self.css_rules, self.policy_hash, line_offset=offset))
        elif tag == "link":
            rel = (node.attrib.get("rel") or "").strip().lower()
            if "stylesheet" in rel.split() and not url_rejected:
                self.notice(
                    "HTML_EXTERNAL_SHEET",
                    "引用了项目内样式表；本裁决只覆盖当前文件内容，样式表需单独裁决",
                    self.line_of(node.attrib.get("href", "")),
                )


def judge_html(source: str, path: str, rules: dict, policy_hash: str, *, css_rules: dict | None = None) -> Verdict:
    judge = _Judge(path, rules, policy_hash, source if isinstance(source, str) else "", css_rules)
    if judge.empty:
        return Verdict(
            FAIL,
            (Issue("POLICY_EMPTY_RULE", "当前章节未开放 HTML；策略为空即全部阻断", path or ""),),
            policy_hash or "",
            "policy",
        )
    if not isinstance(source, str) or len(source) > MAX_SOURCE:
        return Verdict(
            UNKNOWN,
            (Issue("HTML_UNKNOWN", "文档不是可裁决的文本或超出长度限制", path or ""),),
            policy_hash or "",
            "policy",
        )
    tree = html5lib.HTMLParser(namespaceHTMLElements=False).parse(source)
    for node in tree.iter():
        if not isinstance(node.tag, str):
            continue
        judge.element(node)
    return judge.verdict()
