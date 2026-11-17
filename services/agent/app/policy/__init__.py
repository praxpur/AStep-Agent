"""P3 策略契约。本文件是**冻结接口**：只可追加导出，不可修改既有签名与语义。

实现分别位于同包模块：
- compiler.py  compile_policy() 把课程包 Policy 条目编译成 CompiledPolicy
- html.py      judge_html()
- css.py       judge_css()
- js.py        judge_js()
- patch.py     judge_change_set()（写范围/受保护文件/逐文件语法裁决）

安全语义（不可放宽）：
1. 空规则不是"不限制"，而是"不允许任何内容"。ch03.css_rules 目前为空即全部阻断。
2. 无法判定一律 unknown，且 unknown 在应用层等价于阻断；不得因"看起来没问题"放行。
3. 课程包 JSON 中的 review_state、tool_ids 不能提高权限；权限只来自编译后的 rules、
   write_scopes、protected_files 以及应用硬边界。
4. 不得用正则替代语法解析；不得因模型自报通过而跳过裁决。

CompiledRules 结构（编译产物的唯一合法形状）::

    {
      "html": {"tags": frozenset[str], "attributes": frozenset[str],
               "url_kinds": frozenset[str]},          # {"relative","fragment"}
      "css":  {"properties": dict[str, frozenset[str] | None],
               "at_rules": frozenset[str]},           # value None = 仅限属性名，值不限
      "js":   {"node_types": frozenset[str], "globals": frozenset[str],
               "member_access": str,                  # "deny" | "listed"
               "allowed_members": frozenset[str]}
    }

属性名/标签名/属性名一律小写 ASCII；at-rule 名不含 "@"。
"""
from __future__ import annotations
import hashlib, json
from dataclasses import dataclass
from typing import Any, Mapping

POLICY_SCHEMA = 1
PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"


@dataclass(frozen=True, slots=True)
class Issue:
    """单条裁决结果。line/column 为 1 基；无法定位时保持 1 且不猜测。"""

    code: str
    message: str
    path: str = ""
    line: int = 1
    column: int = 1

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "path": self.path,
            "line": self.line,
            "column": self.column,
        }


@dataclass(frozen=True, slots=True)
class Verdict:
    """status: pass 全部通过 / fail 存在确定违规 / unknown 无法判定（同样阻断）。"""

    status: str
    issues: tuple[Issue, ...] = ()
    policy_hash: str = ""
    scope: str = "policy"

    @property
    def blocked(self) -> bool:
        return self.status != PASS

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "issues": [issue.as_dict() for issue in self.issues],
            "policy_hash": self.policy_hash,
            "scope": self.scope,
        }


def combine(verdicts, policy_hash: str = "", scope: str = "policy") -> Verdict:
    """聚合多条裁决：fail 优先于 unknown，二者均优先于 pass。"""
    verdicts = list(verdicts)
    issues = tuple(issue for verdict in verdicts for issue in verdict.issues)
    if any(verdict.status == FAIL for verdict in verdicts):
        status = FAIL
    elif any(verdict.status == UNKNOWN for verdict in verdicts):
        status = UNKNOWN
    else:
        status = PASS
    return Verdict(status, issues, policy_hash or (verdicts[0].policy_hash if verdicts else ""), scope)


def canonical_hash(payload: Mapping[str, Any]) -> str:
    """策略指纹：键排序、无空格、UTF-8。任何规则或范围变化都必须改变此值。"""
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class CompiledPolicy:
    """编译后的不可变策略。构造只允许走 compile_policy()。"""

    policy_id: str
    chapter_id: str
    role_id: str
    course_version: str
    hash: str
    rules: Mapping[str, Any]
    write_scopes: tuple[str, ...] = ()
    protected_files: frozenset[str] = frozenset()
    limits: Mapping[str, int] = None  # {"model_calls": 12, "tool_calls": 30}

    def judge_html(self, source: str, path: str = "") -> Verdict:
        from .html import judge_html
        # 内联 style 与 <style> 必须按本文策略的 css 段裁决：显式传参，
        # 不依赖任何按 policy_hash 的全局登记表（并发/恢复时会串策略）。
        return judge_html(source, path, self.rules["html"], self.hash, css_rules=self.rules["css"])

    def judge_css(self, source: str, path: str = "") -> Verdict:
        from .css import judge_css
        return judge_css(source, path, self.rules["css"], self.hash)

    def judge_js(self, source: str, path: str = "") -> Verdict:
        from .js import judge_js
        return judge_js(source, path, self.rules["js"], self.hash)

    def judge_change_set(self, changes: Mapping[str, bytes | None]) -> Verdict:
        """对一组待应用文件做完整裁决（写范围 + 受保护文件 + 逐文件语法）。"""
        from .patch import judge_change_set
        return judge_change_set(changes, self)

    def judge_paths(self, paths) -> Verdict:
        """只做写范围与受保护文件判定，不读内容。propose 阶段可用。"""
        from .patch import judge_paths
        return judge_paths(paths, self)

    def snapshot(self) -> dict:
        """存入 run 表的不可变策略快照。恢复时必须与此 hash 比对。"""
        return {
            "schema": POLICY_SCHEMA,
            "policy_id": self.policy_id,
            "chapter_id": self.chapter_id,
            "role_id": self.role_id,
            "course_version": self.course_version,
            "policy_hash": self.hash,
            "rules": {
                section: {
                    key: sorted(value) if isinstance(value, frozenset) else
                    ({k: (sorted(v) if v is not None else None) for k, v in value.items()}
                     if isinstance(value, dict) else value)
                    for key, value in self.rules[section].items()
                }
                for section in self.rules
            },
            "write_scopes": list(self.write_scopes),
            "protected_files": sorted(self.protected_files),
            "limits": dict(self.limits or {}),
        }


def compile_policy(
    policy: Mapping[str, Any],
    *,
    course_version: str = "",
    protected_files=("",),
) -> CompiledPolicy:
    """把课程包 Policy 条目编译成可执行策略。

    输入必须已通过 course_schema.Policy 校验；本函数仍再次做类型与范围检查，
    因为数据库中的 payload 不能视为可信。
    """
    from .compiler import compile_policy as _compile
    return _compile(policy, course_version=course_version, protected_files=protected_files)
