"""P3 写入裁决：写范围、受保护文件，以及逐文件语法分派。

`judge_paths` 只看路径（propose 阶段用）；`judge_change_set` 在路径判定之后按后缀
把内容交给对应语言的白名单裁决。智能体提案不得删除或清空文件。
"""
from __future__ import annotations

import fnmatch
import posixpath
from typing import Mapping

from ..paths import is_reference_answer
from . import FAIL, PASS, Issue, Verdict, combine
from .css import judge_css
from .html import judge_html
from .js import judge_js

_JUDGES = {".html": judge_html, ".htm": judge_html, ".css": judge_css, ".js": judge_js}


def normalize_path(value) -> tuple[str | None, str]:
    """返回 (规范化的 posix 相对路径, 拒绝理由)。"""
    if not isinstance(value, str):
        return None, "路径必须是字符串"
    text = value.strip()
    if not text:
        return None, "路径为空"
    if "\\" in text:
        return None, "路径不得包含反斜杠"
    if ":" in text:
        return None, "路径不得包含盘符、协议或 NTFS 备用数据流"
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return None, "路径含控制字符"
    if text.startswith("//"):
        return None, "UNC 路径不开放"
    if text.startswith("/"):
        return None, "不允许绝对路径"
    parts: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            return None, "不允许上级目录"
        if part != part.rstrip(" ."):
            return None, "路径片段不得以空格或点结尾"
        parts.append(part)
    if not parts:
        return None, "路径为空"
    return "/".join(parts), ""


class _PatchJudge:
    def __init__(self, compiled) -> None:
        self.compiled = compiled
        self.policy_hash = compiled.hash or ""
        self.scopes = tuple(compiled.write_scopes or ())
        self.protected = {path.casefold() for path in (compiled.protected_files or ())}
        self.failures: list[Issue] = []

    def fail(self, path: str, code: str, message: str) -> None:
        self.failures.append(Issue(code, message, path))

    def in_scope(self, normalized: str) -> bool:
        folded = normalized.casefold()
        # fnmatch 语义，按 Windows 大小写不敏感处理。
        return any(fnmatch.fnmatchcase(folded, scope.casefold()) for scope in self.scopes)

    def check_path(self, raw) -> str | None:
        """判定路径本身；通过时返回规范化路径，否则记一条 issue 并返回 None。"""
        normalized, reason = normalize_path(raw)
        label = raw if isinstance(raw, str) else repr(raw)
        if normalized is None:
            self.fail(label, "PATCH_SCOPE_DENIED", reason)
            return None
        if is_reference_answer(normalized):
            self.fail(normalized, "PATCH_PROTECTED", "智能体不能修改项目内的参考答案")
            return None
        if normalized.casefold() in self.protected:
            self.fail(normalized, "PATCH_PROTECTED", f"{normalized} 是受保护文件，不允许改写")
            return normalized
        if not self.scopes:
            self.fail(normalized, "PATCH_SCOPE_DENIED", "当前章节没有开放任何写入范围")
            return None
        if not self.in_scope(normalized):
            self.fail(normalized, "PATCH_SCOPE_DENIED", f"{normalized} 不在写入范围 {list(self.scopes)} 内")
            return None
        return normalized

    def verdict(self, extra: tuple[Verdict, ...] = ()) -> Verdict:
        own = Verdict(FAIL if self.failures else PASS, tuple(self.failures), self.policy_hash, "patch")
        return combine((own, *extra), self.policy_hash, "patch") if extra else own


def judge_paths(paths, compiled) -> Verdict:
    judge = _PatchJudge(compiled)
    if isinstance(paths, (str, bytes)):
        paths = (paths,)
    for path in paths:
        judge.check_path(path)
    return judge.verdict()


def judge_change_set(changes: Mapping[str, bytes | None], compiled) -> Verdict:
    if not isinstance(changes, Mapping):
        raise TypeError("changes 必须是 {路径: 新内容或 None} 映射")
    judge = _PatchJudge(compiled)
    verdicts: list[Verdict] = []
    seen: dict[str, str] = {}
    for raw, content in changes.items():
        normalized = judge.check_path(raw)
        if normalized is None:
            continue
        folded = normalized.casefold()
        if folded in seen:
            judge.fail(normalized, "PATCH_SCOPE_DENIED", f"同一文件被重复写入：{seen[folded]} 与 {normalized}")
            continue
        seen[folded] = normalized
        if content is not None and not isinstance(content, (bytes, bytearray, str)):
            raise TypeError(f"{normalized} 的内容必须是 bytes 或 None")
        text = content.decode("utf-8", "replace") if isinstance(content, (bytes, bytearray)) else content
        if text is None or not text.removeprefix("\ufeff").strip():
            if folded not in judge.protected:
                judge.fail(normalized, "PATCH_DESTRUCTIVE_DENIED", "智能体不能删除或清空文件。若无法完成请求，请返回空变更和说明。")
            continue
        judge_language = _JUDGES.get(posixpath.splitext(folded)[1])
        if judge_language is None:
            continue
        # 内联 style 与 <style> 属于 HTML 文件内的 CSS，必须按同一份 css 段裁决；
        # 不能依赖任何按 policy_hash 的全局登记表（并发与恢复时会串策略）。
        extra = (
            {"css_rules": compiled.rules["css"]}
            if judge_language is judge_html
            else ({"root_anchored": True} if judge_language is judge_css else {})
        )
        verdicts.append(
            judge_language(
                text,
                normalized,
                compiled.rules[_section(judge_language)],
                judge.policy_hash,
                **extra,
            )
        )
    return judge.verdict(tuple(verdicts))


def _section(judge_language) -> str:
    return {judge_html: "html", judge_css: "css", judge_js: "js"}[judge_language]
