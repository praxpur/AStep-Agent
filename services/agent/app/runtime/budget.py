"""单 run 预算：模型调用、工具调用、自修复轮次、总步数、墙钟超时。

契约第 4.2 节：默认 12 次模型调用 / 30 次工具调用 / 2 轮自修复。
课程包只能把上限调低，不能调高。超限抛 ``BudgetExceeded``，由 service 翻译成
``failed + reason=budget_exceeded``，已产出的诊断/草稿保留在 result 中。
"""
from __future__ import annotations

import time
from typing import Any

from .state import BudgetExceeded

DEFAULT_MODEL_CALLS = 12
DEFAULT_TOOL_CALLS = 30
DEFAULT_REPAIRS = 2
DEFAULT_STEPS = 64
DEFAULT_TIMEOUT_SECONDS = 900.0
HARD_MODEL_CALLS = 12
HARD_TOOL_CALLS = 30


def _bounded(value: Any, default: int, hard: int | None = None) -> int:
    if type(value) is not int or value < 0:
        return default
    if hard is not None:
        return min(value, hard)
    return value


class Budget:
    """可变预算计数器。所有 spend 方法在调用前检查并抛 BudgetExceeded。"""

    def __init__(
        self,
        *,
        model_calls: int = DEFAULT_MODEL_CALLS,
        tool_calls: int = DEFAULT_TOOL_CALLS,
        repair_limit: int = DEFAULT_REPAIRS,
        step_limit: int = DEFAULT_STEPS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        started_at: float | None = None,
    ):
        self.model_limit = max(0, min(int(model_calls), HARD_MODEL_CALLS))
        self.tool_limit = max(0, min(int(tool_calls), HARD_TOOL_CALLS))
        self.repair_limit = max(0, int(repair_limit))
        self.step_limit = max(1, int(step_limit))
        self.timeout_seconds = float(timeout_seconds)
        self.started_at = float(started_at if started_at is not None else time.time())
        self.active_elapsed = 0.0
        self.model_calls = 0
        self.tool_calls = 0
        self.repairs = 0
        self.steps = 0

    # ------------------------------------------------------------------ 构造
    @classmethod
    def from_limits(cls, limits: dict[str, Any] | None, **overrides: Any) -> "Budget":
        limits = limits or {}
        kwargs = {
            "model_calls": _bounded(limits.get("model_calls"), DEFAULT_MODEL_CALLS, HARD_MODEL_CALLS),
            "tool_calls": _bounded(limits.get("tool_calls"), DEFAULT_TOOL_CALLS, HARD_TOOL_CALLS),
            "repair_limit": _bounded(limits.get("repairs"), DEFAULT_REPAIRS),
            "step_limit": _bounded(limits.get("steps"), DEFAULT_STEPS),
        }
        kwargs.update(overrides)
        return cls(**kwargs)

    @classmethod
    def from_snapshot(cls, snapshot: dict[str, Any] | None) -> "Budget":
        snapshot = snapshot or {}
        used = snapshot.get("used") or {}
        budget = cls(
            model_calls=snapshot.get("model_limit", DEFAULT_MODEL_CALLS),
            tool_calls=snapshot.get("tool_limit", DEFAULT_TOOL_CALLS),
            repair_limit=snapshot.get("repair_limit", DEFAULT_REPAIRS),
            step_limit=snapshot.get("step_limit", DEFAULT_STEPS),
            timeout_seconds=snapshot.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
        )
        budget.active_elapsed = float(snapshot.get("active_elapsed") or 0.0)
        budget.model_calls = _bounded(used.get("model_calls"), 0)
        budget.tool_calls = _bounded(used.get("tool_calls"), 0)
        budget.repairs = _bounded(used.get("repairs"), 0)
        budget.steps = _bounded(used.get("steps"), 0)
        return budget

    # ------------------------------------------------------------------ 查询
    def remaining_model_calls(self) -> int:
        return max(0, self.model_limit - self.model_calls)

    def remaining_tool_calls(self) -> int:
        return max(0, self.tool_limit - self.tool_calls)

    def elapsed(self) -> float:
        return max(0.0, self.active_elapsed + time.time() - self.started_at)

    def pause(self) -> None:
        """进入等待学生/等待应用时冻结计时，避免把学生思考时间算进超时。"""
        now = time.time()
        self.active_elapsed += max(0.0, now - self.started_at)
        self.started_at = now

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_limit": self.model_limit,
            "tool_limit": self.tool_limit,
            "repair_limit": self.repair_limit,
            "step_limit": self.step_limit,
            "timeout_seconds": self.timeout_seconds,
            "started_at": self.started_at,
            "active_elapsed": round(self.active_elapsed, 3),
            "used": {
                "model_calls": self.model_calls,
                "tool_calls": self.tool_calls,
                "repairs": self.repairs,
                "steps": self.steps,
            },
            "elapsed_seconds": round(self.elapsed(), 3),
        }

    # ------------------------------------------------------------------ 消费
    def _timeout(self) -> None:
        if self.elapsed() > self.timeout_seconds:
            raise BudgetExceeded(
                "BUDGET_EXCEEDED",
                f"运行超时（>{int(self.timeout_seconds)}秒），已停止并保留当前结果",
                {"elapsed_seconds": round(self.elapsed(), 3)},
            )

    def check(self) -> None:
        self._timeout()

    def spend_model(self) -> None:
        self._timeout()
        if self.model_calls >= self.model_limit:
            raise BudgetExceeded(
                "BUDGET_EXCEEDED",
                f"模型调用超过上限（{self.model_limit} 次）",
                {"limit": self.model_limit, "used": self.model_calls},
            )
        self.model_calls += 1

    def spend_tool(self) -> None:
        self._timeout()
        if self.tool_calls >= self.tool_limit:
            raise BudgetExceeded(
                "BUDGET_EXCEEDED",
                f"工具调用超过上限（{self.tool_limit} 次）",
                {"limit": self.tool_limit, "used": self.tool_calls},
            )
        self.tool_calls += 1

    def spend_repair(self) -> int:
        if self.repairs >= self.repair_limit:
            raise BudgetExceeded(
                "STEP_LIMIT",
                f"自修复超过上限（{self.repair_limit} 轮）",
                {"limit": self.repair_limit, "used": self.repairs},
            )
        self.repairs += 1
        return self.repairs

    def spend_step(self) -> None:
        self._timeout()
        if self.steps >= self.step_limit:
            raise BudgetExceeded(
                "STEP_LIMIT",
                f"总步数超过上限（{self.step_limit} 步）",
                {"limit": self.step_limit, "used": self.steps},
            )
        self.steps += 1
