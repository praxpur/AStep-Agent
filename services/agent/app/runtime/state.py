"""P3 运行状态机。

状态集合与迁移表来自 ``docs/ARCHITECTURE_AND_CONTRACTS.md``（归档原稿见 ``docs/archive/P3_CONTRACTS.md`` 第 4 节）。本模块只做纯逻辑，
不接触数据库；持久化由 service.py 负责。非法迁移一律抛 ``IllegalTransition``，
不允许静默回退或把非法状态写成普通 failed。
"""
from __future__ import annotations

from typing import Any, TypedDict

STATES: tuple[str, ...] = (
    "queued",
    "running",
    "waiting_student",
    "waiting_apply",
    "validating",
    "applying",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
)

TERMINAL: frozenset[str] = frozenset({"completed", "failed", "cancelled"})

# 可机读原因。前七个是契约第 4.1 节冻结的码；其余为内部实现细节，
# 不得与七个码混用（调用方按码分支）。
REASONS: frozenset[str] = frozenset(
    {
        "policy_denied",
        "provider_unavailable",
        "revision_conflict",
        "budget_exceeded",
        "schema_invalid",
        "scope_denied",
        "unknown_syntax",
        "cancelled_by_user",
        "interrupted",
        "internal_error",
        "verify_failed",
    }
)

# 十七个节点，顺序即契约顺序。graph.py 必须全部注册。
NODES: tuple[str, ...] = (
    "load_context",
    "classify_intent",
    "enforce_scope",
    "retrieve",
    "plan",
    "optional_student_choice",
    "specialist",
    "validate_schema",
    "validate_policy",
    "stage",
    "preview_test",
    "present_proposal",
    "await_apply",
    "transactional_apply",
    "verify",
    "record_evidence",
    "finish",
)

# 合法迁移。同一状态自迁移表示"只更新 step/预算"，不算状态变化。
TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"queued", "running", "failed", "cancelled", "interrupted"}),
    "running": frozenset(
        {
            "running",
            "waiting_student",
            "waiting_apply",
            "validating",
            "applying",
            "completed",
            "failed",
            "cancelled",
            "interrupted",
        }
    ),
    "waiting_student": frozenset(
        {"waiting_student", "running", "failed", "cancelled", "interrupted"}
    ),
    "waiting_apply": frozenset(
        {"waiting_apply", "applying", "running", "failed", "cancelled", "interrupted"}
    ),
    "validating": frozenset(
        {"validating", "running", "failed", "cancelled", "interrupted"}
    ),
    "applying": frozenset(
        {
            "applying",
            "running",
            "completed",
            "failed",
            "cancelled",
            "interrupted",
        }
    ),
    "interrupted": frozenset({"interrupted", "running", "failed", "cancelled"}),
    "completed": frozenset({"completed"}),
    "failed": frozenset({"failed"}),
    "cancelled": frozenset({"cancelled"}),
}


class IllegalTransition(RuntimeError):
    """状态机非法迁移。携带 from/to，便于测试与日志。"""

    def __init__(self, current: str, target: str):
        self.current, self.target = current, target
        super().__init__(f"非法状态迁移: {current} -> {target}")


class RunCancelled(Exception):
    """取消信号在节点内被观察到时抛出；已完成副作用不回滚。"""


class BudgetExceeded(Exception):
    """内部预算异常；service 会翻译成 failed + reason=budget_exceeded。"""

    def __init__(self, code: str = "BUDGET_EXCEEDED", message: str = "预算超限", details=None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def can_transition(current: str, target: str) -> bool:
    if current not in STATES or target not in STATES:
        return False
    return target in TRANSITIONS[current]


def assert_transition(current: str, target: str) -> str:
    """校验迁移；非法即抛错。返回 target 便于链式使用。"""
    if current not in STATES:
        raise IllegalTransition(current, target)
    if target not in STATES:
        raise IllegalTransition(current, target)
    if not can_transition(current, target):
        raise IllegalTransition(current, target)
    return target


class RunState(TypedDict, total=False):
    """图状态。所有字段可缺省；service 负责在执行前补齐。"""

    # 标识
    run_id: str
    project_id: str
    installation_id: str
    assignment_id: str
    mode: str
    intent: str
    decisions: dict[str, Any]

    # 编排
    status: str
    node: str
    step: str
    reason: str
    error: dict[str, Any] | None
    entry: str
    role_id: str

    # 策略与基线
    policy_snapshot: dict[str, Any]
    policy_hash: str
    course_version: str
    base_revision: str

    # 预算
    budget: dict[str, Any]
    repairs: int
    handoffs: int

    # 产物
    context: dict[str, Any]
    plan: dict[str, Any]
    draft: dict[str, Any] | None
    validated: dict[str, Any] | None
    verdict: dict[str, Any] | None
    changes_meta: dict[str, Any]
    preview: dict[str, Any]
    proposal_id: str | None
    diagnostic: dict[str, Any] | None
    result: dict[str, Any] | None
    output: dict[str, Any] | None
    confirm_token: str
    review_decisions: dict[str, str]

    # 等待/控制
    waiting_reason: dict[str, Any] | None
    repair_pending: bool
    feedback: list[dict[str, Any]]
    handoff_log: list[dict[str, Any]]
    applied: bool
    verified: bool
