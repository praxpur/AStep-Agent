"""P3 编排内核：TaskService。

公开方法严格按 ``docs/ARCHITECTURE_AND_CONTRACTS.md``（归档原稿见 ``docs/archive/P3_CONTRACTS.md`` 第 4 节）：
``start / status / cancel / decide / proposal / apply / runs / run``。

设计要点：
- 图只负责路由；所有状态变化经 ``_persist`` 走合法迁移表。
- 每个节点入口检查取消事件与预算，模型输出永远不能跳过 ``validate_*``。
- 提案只进 staging；写入只经 ``apply.perform_apply`` → ``Workspace.mutate``。
- 构造时调用 ``checkpoint.recover``，不复用未提交操作。
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager
import difflib
import json
import re
import struct
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..assessment import activity_for_intent, topic_for
try:
    from .. import classroom_process
except ImportError:
    classroom_process = None
from ..curriculum import allowed_roles_for_chapter
from ..git_assist import git_status_summary
from ..paths import MEDIA_EXT, inside, is_reference_answer, sensitive_kinds
from ..policy import PASS, Verdict
from ..protocol import Fault
from ..roles import ROLES, get_role, output_for_intent, role_for, schema_model
from ..roles.prompts import build_messages
from ..roles.schemas import json_schema
from ..workspace import digest
from .apply import (
    ApplyDenied,
    confirm_token_for,
    existing_result,
    perform_apply,
    verify_token,
)
from .budget import Budget
from .checkpoint import recover as recover_runs
from .graph import build_graph
from .model import ModelCancelledError, ModelClient, ModelOutputError, ProviderError
from .review import build_review
from .staging import Staging
from .streaming import reading_preview
from .state import (
    TERMINAL,
    BudgetExceeded,
    RunCancelled,
    RunState,
    assert_transition,
)

INTENTS = frozenset({"generate", "diagnose", "design", "explain"})
MODES = frozenset({"demonstrate", "collaborate", "review"})
MAX_DECISIONS = 50
FAULT_REASONS = {
    "REVISION_CONFLICT": "revision_conflict",
    "IDEMPOTENCY_CONFLICT": "revision_conflict",
    "RECOVERY_REQUIRED": "interrupted",
    "PATH_DENIED": "scope_denied",
    "PROJECT_NOT_FOUND": "scope_denied",
    "PROJECT_UNAVAILABLE": "scope_denied",
    "POLICY_NOT_COMPILED": "policy_denied",
    "POLICY_EMPTY_RULE": "policy_denied",
    "SIZE_LIMIT": "budget_exceeded",
    "ENCODING_UNSUPPORTED": "unknown_syntax",
}


def _chapter_boundary_summary(state: RunState) -> str:
    """直接回应第 2 章明确要求编写的 CSS / JS，含义不明确的请求交给角色判断。"""
    snapshot = state.get("policy_snapshot") or {}
    request = (state.get("decisions") or {}).get("student_request") or ""
    if snapshot.get("chapter_id") != "ch02" or re.search(
        r"不用|不要|无需|别|怎么|如何|为什么|检查|诊断|讲解|解释|[?？]", request,
    ):
        return ""
    rules = snapshot.get("rules") or {}
    blocked = []
    if not rules.get("css", {}).get("properties") and re.search(
        r"(?:用|使用)\s*CSS\s*(?:把|给|让|设置|编写)|(?:添加|加上|编写|新建)\s*CSS",
        request, re.IGNORECASE,
    ):
        blocked.append("CSS 样式")
    if not rules.get("js", {}).get("node_types") and re.search(
        r"(?:添加|加上?|编写|新建|写)\s*(?:一个\s*)?(?:交互脚本|JavaScript|JS\b)",
        request, re.IGNORECASE,
    ):
        blocked.append("JavaScript 脚本")
    if not blocked:
        return ""

    assignment = state.get("assignment_id")
    if assignment == "P03" and "JavaScript 脚本" in blocked:
        practice = "可以先给一个必答控件加上 `required`，提交时观察浏览器的原生校验提示。"
    elif "CSS 样式" in blocked:
        practice = "可以先用 `<h1>` 标记页面主标题。"
    else:
        practice = "可以先用页内锚点，让读者点击导航链接跳到对应章节。"
    return f"第 2 章练习 HTML 语义结构与表单，暂不编写 {'和 '.join(blocked)}。{practice}"


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_jsonable(item) for item in value)
    return str(value)


_IMAGE_MAGIC_EXT_FORMAT = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".gif": "GIF",
    ".webp": "WEBP",
    ".ico": "ICO",
}


def _inspect_image_header(data: bytes, ext: str = "") -> dict[str, Any]:
    """根据魔数（而非扩展名）解析图片真实编码格式、MIME 与像素宽高。"""
    fmt = ""
    mime = ""
    width: int | None = None
    height: int | None = None

    if data[:8] == b"\x89PNG\r\n\x1a\n":
        fmt, mime = "PNG", "image/png"
        if len(data) >= 24 and data[12:16] == b"IHDR":
            width, height = struct.unpack(">II", data[16:24])
    elif data[:6] in (b"GIF87a", b"GIF89a"):
        fmt, mime = "GIF", "image/gif"
        if len(data) >= 10:
            width, height = struct.unpack("<HH", data[6:10])
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        fmt, mime = "WEBP", "image/webp"
        chunk_id = data[12:16]
        if chunk_id == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
            raw_w, raw_h = struct.unpack("<HH", data[26:30])
            width, height = raw_w & 0x3FFF, raw_h & 0x3FFF
        elif chunk_id == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
            b0, b1, b2, b3 = data[21:25]
            width = 1 + (((b1 & 0x3F) << 8) | b0)
            height = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
        elif chunk_id == b"VP8X" and len(data) >= 30:
            width = 1 + int.from_bytes(data[24:27], "little")
            height = 1 + int.from_bytes(data[27:30], "little")
    elif len(data) >= 6 and data[:4] == b"\x00\x00\x01\x00":
        fmt, mime = "ICO", "image/x-icon"
        if len(data) >= 22:
            width = data[6] or 256
            height = data[7] or 256
    elif len(data) >= 4 and data[:2] == b"\xff\xd8":
        fmt, mime = "JPEG", "image/jpeg"
        pos = 2
        n = len(data)
        while pos + 3 < n:
            if data[pos] != 0xFF:
                pos += 1
                continue
            while pos < n and data[pos] == 0xFF:
                pos += 1
            if pos >= n:
                break
            marker = data[pos]
            pos += 1
            if marker in (0x00, 0x01) or 0xD0 <= marker <= 0xD8:
                continue
            if marker in (0xD9, 0xDA):
                break
            if pos + 2 > n:
                break
            seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
            if seg_len < 2 or pos + seg_len > n:
                break
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC) and seg_len >= 7:
                height, width = struct.unpack(">HH", data[pos + 3 : pos + 7])
                break
            pos += seg_len

    info: dict[str, Any] = {}
    if fmt:
        info["format"] = fmt
        info["mime"] = mime
    if width is not None and height is not None and 1 <= width <= 65535 and 1 <= height <= 65535:
        info["width"] = width
        info["height"] = height
    expected = _IMAGE_MAGIC_EXT_FORMAT.get(ext.lower())
    if expected and fmt and fmt != expected:
        info["extension_mismatch"] = True
    return info


class PatchApplyError(Exception):
    """增量替换或截断防护校验失败，用于驱动模型自修复。"""

    def __init__(self, errors: list[dict[str, str]]):
        self.errors = errors
        message = errors[0]["msg"] if errors else "补丁应用失败"
        super().__init__(message)


class TaskService:
    """单进程同步编排。线程安全边界：cancel 可从任意线程置位事件。"""

    def __init__(self, work, *, model: ModelClient | None = None, policy=None):
        self.work = work
        self.model = model
        self.policy = policy
        self.staging = Staging(work)
        self._cancels: dict[str, threading.Event] = {}
        self._budgets: dict[str, Budget] = {}
        self._policies: dict[tuple[str, str], Any] = {}
        self._policy_errors: dict[tuple[str, str], dict[str, Any]] = {}
        self.graph = build_graph(self)
        self._async_graph = None
        self._active_task: asyncio.Task | None = None
        self._active_run_id: str | None = None
        self._stream_progress: dict[str, dict[str, Any]] = {}
        self.recovered = recover_runs(self)

    # ================================================================== 公开 API
    def start(
        self,
        project_id: str,
        installation_id: str,
        assignment_id: str,
        mode: str,
        intent: str,
        decisions: dict[str, Any] = {},
        *, background: bool = False, source_run_id: str | None = None,
    ) -> dict[str, Any]:
        if background:
            self.require_background_slot()
        project_id = self._text(project_id, "project_id", 128)
        installation_id = self._text(installation_id, "installation_id", 128, allow_empty=True)
        assignment_id = self._text(assignment_id, "assignment_id", 128, allow_empty=True)
        if mode not in MODES:
            raise Fault("INVALID_PARAMS", "mode 必须是 demonstrate/collaborate/review")
        if intent not in INTENTS:
            raise Fault("INVALID_PARAMS", "intent 必须是 generate/diagnose/design/explain")
        decisions = self._decisions(decisions)

        _, root, manifest, revision = self.work.current(project_id)
        policy = self.policy or self._resolve_policy(installation_id, assignment_id)
        policy_hash = getattr(policy, "hash", "") if policy is not None else ""
        if source_run_id is not None:
            if intent != 'generate':
                raise Fault('INVALID_PARAMS', '修改方案只用于后续的生成请求')
            source, instructions = self.approved_plan(project_id, source_run_id, 'code', revision)
            if (installation_id, assignment_id, policy_hash) != (source['installation_id'], source['assignment_id'], source['policy_hash']):
                raise Fault('PLAN_REQUIRED', '课程项目或章节策略已变更，请重新查看修改方案')
            original_request = self._state_from_row(source)['decisions']['student_request']
            decisions.update(student_request=original_request, approved_plan=instructions, source_run_id=source_run_id)
        course_version = getattr(policy, "course_version", "") if policy is not None else ""
        budget = Budget.from_limits(getattr(policy, "limits", None) if policy is not None else None)
        run_id = uuid.uuid4().hex
        now = time.time()
        self._insert_run(
            run_id=run_id,
            project_id=project_id,
            installation_id=installation_id,
            assignment_id=assignment_id,
            mode=mode,
            intent=intent,
            policy=policy,
            policy_hash=policy_hash,
            course_version=course_version,
            base_revision=revision,
            budget=budget,
            now=now,
        )
        self._budgets[run_id] = budget
        self._cancels[run_id] = threading.Event()
        preferred_role = decisions.get("preferred_role")
        default_role = getattr(policy, "role_id", "visual") if policy is not None else "visual"
        chapter_id = (getattr(policy, "chapter_id", "") or "") if policy is not None else ""
        if chapter_id:
            allowed_roles = self._allowed_roles(chapter_id)
            initial_role = (
                preferred_role
                if isinstance(preferred_role, str) and preferred_role in ROLES and preferred_role in allowed_roles
                else default_role
            )
        else:
            initial_role = preferred_role if isinstance(preferred_role, str) and preferred_role in ROLES else default_role
        state: RunState = {
            "run_id": run_id,
            "project_id": project_id,
            "installation_id": installation_id,
            "assignment_id": assignment_id,
            "mode": mode,
            "intent": intent,
            "decisions": decisions,
            "status": "queued",
            "node": "queued",
            "step": "queued",
            "entry": "load_context",
            "role_id": initial_role,
            "policy_snapshot": policy.snapshot() if policy is not None else {},
            "policy_hash": policy_hash,
            "course_version": course_version,
            "base_revision": revision,
            "budget": budget.as_dict(),
            "repairs": 0,
            "handoffs": 0,
            "context": {
                "project_files": sorted(rel for rel in manifest if not is_reference_answer(rel)),
                "project_root": str(root),
                "mode": mode,
                "decisions": decisions,
                "assignment": self._assignment_context(installation_id, assignment_id),
            },
            "plan": {},
            "draft": None,
            "validated": None,
            "verdict": None,
            "changes_meta": {},
            "preview": {},
            "proposal_id": None,
            "diagnostic": None,
            "result": None,
            "waiting_reason": None,
            "repair_pending": False,
            "feedback": [],
            "handoff_log": [],
            "applied": False,
            "verified": False,
        }
        self._persist(state, "queued")
        memory = getattr(self.work, "memory", None)
        if memory is not None:
            memory.record_activity(project_id, assignment_id, activity_for_intent(intent),
                                   source_ref=run_id, run_id=run_id,
                                   metadata={"phase": "requested", "model_id": getattr(self.model, "model", ""),
                                             "role_id": initial_role, "base_revision": revision})
        if policy is None:
            error = self._policy_errors.get((installation_id, assignment_id)) or {
                "code": "POLICY_NOT_CONFIGURED",
                "message": "没有可用的编译策略",
            }
            self._fail(
                state,
                "policy_denied",
                error.get("message") or "策略不可用，已停止本次运行",
                {
                    "installation_id": installation_id,
                    "assignment_id": assignment_id,
                    "policy_error": error,
                    "code": error.get("code", "POLICY_NOT_COMPILED"),
                },
            )
            return self._start_result(run_id)

        state["status"] = "running"
        self._persist(state, "load_context")
        self._launch(state, background=background)
        return self._start_result(run_id)

    def approved_plan(self, project_id: str, source_run_id: str, kind: str, revision: str):
        source = self._run_row(self._text(source_run_id, 'source_run_id', 128))
        previous = self._state_from_row(source)
        plan = (previous.get('diagnostic') or {}).get('change_plan') or {}
        if (
            source['status'] != 'completed' or source['project_id'] != project_id
            or source['intent'] not in ('diagnose', 'design') or plan.get('kind') != kind
            or not str(plan.get('instructions', '')).strip()
            or not str((previous.get('decisions') or {}).get('student_request', '')).strip()
            or (kind == 'image' and previous.get('role_id') != 'asset')
        ):
            raise Fault('PLAN_REQUIRED', '请先提问，查看本项目返回的修改方案后再请求生成')
        if source['base_revision'] != revision:
            raise Fault('REVISION_CONFLICT', '项目文件已变更，请重新提问获取修改方案')
        return source, plan['instructions'].strip()

    def status(self, run_id: str) -> dict[str, Any]:
        row = self._run_row(run_id)
        state = self._state_from_row(row)
        role_id, role_title = self._role_meta(state)
        return {
            "run_id": row["run_id"],
            "project_id": row["project_id"],
            "installation_id": row["installation_id"],
            "assignment_id": row["assignment_id"],
            "intent": row["intent"],
            "status": row["status"],
            "step": row["step"],
            "node": state.get("node") or row["step"],
            "reason": row["reason"],
            "error_code": row["error_code"],
            "policy_hash": row["policy_hash"],
            "base_revision": row["base_revision"],
            "budget": json.loads(row["budget"]) if row["budget"] else {},
            "waiting": state.get("waiting_reason"),
            "error": state.get("error"),
            "proposal_id": state.get("proposal_id"),
            "role_id": role_id,
            "role_title": role_title,
            "handoff_log": list(state.get("handoff_log") or []),
            "repairs": state.get("repairs", 0),
            "handoffs": state.get("handoffs", 0),
            "stream_progress": self._stream_progress.get(run_id) if row["status"] in ("running", "validating") else None,
            "change_plan": (state.get('diagnostic') or {}).get('change_plan') if (
                row['status'] == 'completed' and str((state.get('decisions') or {}).get('student_request', '')).strip()
            ) else None,
            "result": state.get("output"),
            "finished_at": row["finished_at"],
        }

    def cancel(self, run_id: str) -> dict[str, Any]:
        row = self._run_row(run_id)
        if row["status"] in TERMINAL:
            self._stream_progress.pop(run_id, None)
            return {"run_id": run_id, "cancelled": False, "status": row["status"]}
        event = self._cancels.setdefault(run_id, threading.Event())
        event.set()
        self._stream_progress.pop(run_id, None)
        state = self._state_from_row(row)
        state["status"] = "cancelled"
        state["reason"] = "cancelled_by_user"
        state["waiting_reason"] = None
        state["error"] = {"code": "CANCELLED", "message": "用户取消了本次运行"}
        self._persist(state, state.get("step") or row["step"])
        self.staging.discard_for_run(run_id)
        self._event(state, "run.cancelled", {"late_results": "discarded"})
        try:
            self.work.emit(row["project_id"], "run.cancelled", {"run_id": run_id})
        except Exception:
            pass
        if self._active_run_id == run_id:
            model = self.model
            if model is not None and hasattr(model, "close"):
                try:
                    model.close()
                except Exception:
                    pass
            task = self._active_task
            if task is not None and not task.done():
                task.cancel()
            self._active_task = None
            self._active_run_id = None
        return {"run_id": run_id, "cancelled": True, "status": "cancelled"}

    def decide(self, run_id: str, decision_id: str, value: Any, *, background: bool = False) -> dict[str, Any]:
        if background:
            self.require_background_slot()
        row = self._run_row(run_id)
        if row["status"] != "waiting_student":
            raise Fault("INVALID_STATE", "只有等待学生选择时才能提交决定")
        event = self._cancels.get(run_id)
        if event is not None and event.is_set():
            raise Fault("CANCELLED", "运行已取消，不能继续")
        decision_id = self._text(decision_id, "decision_id", 96)
        value = self._decision_value(value)
        state = self._state_from_row(row)
        required = (state.get("context") or {}).get("assignment", {}).get("required_decisions", [])
        ids = [item.get("id") for item in required if isinstance(item, dict)]
        if decision_id not in ids:
            raise Fault("INVALID_PARAMS", "决定不属于当前作业要求")
        decisions = dict(state.get("decisions") or {})
        decisions[decision_id] = value
        state["decisions"] = decisions
        context = dict(state.get("context") or {})
        context["decisions"] = decisions
        state["context"] = context
        state["waiting_reason"] = None
        state["entry"] = "optional_student_choice"
        state["status"] = "running"
        self._persist(state, "optional_student_choice")
        self._launch(state, background=background)
        return self._run_summary(run_id)

    def proposal(self, run_id: str) -> dict[str, Any]:
        row = self._run_row(run_id)
        state = self._state_from_row(row)
        proposal_id = state.get("proposal_id")
        if not proposal_id:
            raise Fault("PROPOSAL_NOT_READY", "当前运行还没有可查看的提案")
        proposal = self.staging.get(proposal_id)
        if proposal.discarded_at is not None:
            raise Fault("PROPOSAL_DISCARDED", "提案已随运行取消作废，审计记录仍保留")
        diff = self._diff_project(row["project_id"], proposal.changes)
        review = build_review(self.work, row['project_id'], proposal, self._policy_for(state)).public() if row['status'] == 'waiting_apply' else []
        return {
            "proposal_id": proposal.proposal_id,
            "run_id": row["run_id"],
            "base_revision": proposal.base_revision,
            "policy_hash": proposal.policy_hash,
            "verdict": dict(proposal.verdict),
            "changes": [
                {
                    "path": path,
                    "kind": "delete" if data is None else "write",
                    "bytes": 0 if data is None else len(data),
                }
                for path, data in sorted(proposal.changes.items())
            ],
            "diff": diff,
            "review": review,
            "applied": proposal.applied_at is not None,
            "applied_revision": proposal.applied_revision,
            "discarded_at": proposal.discarded_at,
            "confirm_token": confirm_token_for(
                self.work, row["run_id"], proposal.proposal_id, proposal.base_revision
            ),
        }

    def apply(self, run_id: str, proposal_id: str, confirm_token: str, review_decisions: dict[str, str] | None = None) -> dict[str, Any]:
        row = self._run_row(run_id)
        proposal_id = self._text(proposal_id, "proposal_id", 128)
        proposal = self.staging.get(proposal_id)
        if proposal.run_id != run_id:
            raise Fault("INVALID_PARAMS", "提案不属于当前运行")
        if proposal.discarded_at is not None:
            raise Fault("PROPOSAL_DISCARDED", "提案已随运行取消作废，不能应用")

        # 已应用的重复调用：直接返回既有结果，不产生第二次副作用。
        if proposal.applied_at is not None:
            result = existing_result(self, proposal)
            if result is not None:
                return self._apply_result(result, "applied", idempotent=True)
        if row["status"] == "completed":
            result = existing_result(self, proposal)
            if result is not None:
                return self._apply_result(result, "applied", idempotent=True)

        if row["status"] not in {"waiting_apply"}:
            raise Fault("INVALID_STATE", f"当前状态 {row['status']} 不能应用提案")
        verify_token(self.work, run_id, proposal.proposal_id, proposal.base_revision, confirm_token)

        state = self._state_from_row(row)
        if review_decisions is not None:
            policy = self._policy_for(state)
            review = build_review(self.work, row['project_id'], proposal, policy)
            selected = review.select(review_decisions)
            verdict = policy.judge_change_set(selected)
            self._event(state, 'review.submitted', {
                'proposal_id': proposal_id, 'units': review.public(),
                'decisions': review_decisions, 'verdict': verdict.status,
            })
            if verdict.blocked:
                raise Fault('REVIEW_VALIDATION_FAILED', '所选改动组合未通过章节校验，请调整审阅决定', {'verdict': verdict.as_dict()})
            state['review_decisions'] = review_decisions
        state["entry"] = "transactional_apply"
        state["confirm_token"] = confirm_token
        state["proposal_id"] = proposal.proposal_id
        state["applied"] = False
        state["verified"] = False
        self._invoke(state)
        return self._run_summary(run_id)

    def runs(self, project_id: str | None = None) -> dict[str, Any]:
        if project_id is None:
            rows = self.work.db.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT 100"
            ).fetchall()
        else:
            project_id = self._text(project_id, "project_id", 128)
            rows = self.work.db.execute(
                "SELECT * FROM runs WHERE project_id=? ORDER BY created_at DESC LIMIT 100",
                (project_id,),
            ).fetchall()
        return {"runs": [self._row_public(row) for row in rows]}

    def run(self, run_id: str) -> dict[str, Any]:
        row = self._run_row(run_id)
        events = self.work.db.execute(
            "SELECT node,kind,data,created_at FROM run_events WHERE run_id=? ORDER BY seq",
            (run_id,),
        ).fetchall()
        record = self._row_public(row)
        record["state"] = self._state_from_row(row)
        record["events"] = [
            {
                "node": item["node"],
                "kind": item["kind"],
                "data": json.loads(item["data"]) if item["data"] else {},
                "created_at": item["created_at"],
            }
            for item in events
        ]
        return record

    # ================================================================== 节点
    def load_context(self, state: RunState) -> RunState:  # 1
        self._tick(state, "load_context")
        _, root, manifest, revision = self.work.current(state["project_id"])
        if not state.get("base_revision"):
            state["base_revision"] = revision
        context = dict(state.get("context") or {})
        assignment_ctx = self._assignment_context(
            state.get("installation_id", ""), state.get("assignment_id", "")
        )
        experiment = self.work.setting("classroom_experiment") or {}
        if (experiment.get("stage") == "started" and experiment.get("project_id") == state["project_id"]
                and state.get("assignment_id") == experiment.get("assignment_id")):
            try:
                from ..classroom_bank import DEFAULT, spec
                from ..classroom_quick import assist_form
            except ImportError:
                pass
            else:
                # Keep each chapter policy and omit sandbox-specific decision prompts.
                form = assist_form(experiment)
                task_set = experiment.get("task_set", DEFAULT)
                task = spec(task_set, form, experiment.get("task_revision", 1))
                assignment_ctx["title"] = f"{form} {task['title']}页面调试"
                assignment_ctx["required_decisions"] = []
                assignment_ctx["starter_files"] = sorted(manifest)
                assignment_ctx["prerequisites"] = []
                context["classroom_task"] = {
                    "checks": list(task["checks"]),
                    "sample": task["sample"],
                    "preview_injects_assets": bool(getattr(self.work, "background_task_dispatch", False)),
                }
        context["project_files"] = sorted(rel for rel in manifest if not is_reference_answer(rel))
        context["project_assets"] = self._collect_project_assets(
            state["project_id"], root, manifest, assignment=assignment_ctx
        )
        context["project_root"] = str(root)
        context["current_revision"] = revision
        context["assignment"] = assignment_ctx
        try:
            context["git_status"] = git_status_summary(root)
        except Exception:
            context["git_status"] = {
                "git_available": False,
                "is_repo": False,
                "fallback": "local_snapshots",
            }
        tools = self._policy_tools(state)
        decisions = state.get("decisions") if isinstance(state.get("decisions"), dict) else {}
        student_req = str(decisions.get("student_request") or "").strip()
        role_is_asset = (
            state.get("role_id") == "asset"
            or decisions.get("preferred_role") == "asset"
        )
        need_excerpts = (
            state.get("intent") != "explain"
            or role_is_asset
            or any(
                kw in student_req.lower()
                for kw in (
                    ".html", ".htm", ".css", ".js", ".txt", ".md",
                    "index", "style", "app.js", "代码", "报错", "错误", "行",
                    "素材", "图片", "配图", "图像", "目录", "问卷",
                )
            )
        )
        if (tools is None or "read_project" in tools) and need_excerpts:
            excerpts = self._read_excerpts(
                root,
                manifest,
                student_req,
                prefer_page=state.get("intent") == "generate",
                prefer_materials=role_is_asset,
            )
            context["file_excerpts"] = excerpts
            context["truncated_files"] = self._collect_truncated_files(root, manifest, excerpts)
        else:
            context["file_excerpts"] = {}
            context["truncated_files"] = []
        # 画像仅供本地教学组件使用，不读取学生提示到模型上下文。
        context.pop("memory_hints", None)
        decisions = state.get("decisions") if isinstance(state.get("decisions"), dict) else {}
        explicit_ctx = decisions.get("conversation_context")
        if isinstance(explicit_ctx, str) and explicit_ctx.strip():
            context["conversation_context"] = explicit_ctx.strip()[:3000]
        elif decisions.get("fresh_conversation") != "1":
            auto_ctx = self._recent_conversation_context(state["project_id"], state["run_id"])
            if auto_ctx:
                context["conversation_context"] = auto_ctx
        state["context"] = context
        self._persist(state)
        self._event(state, "context.loaded", {"files": len(manifest), "revision": revision})
        if getattr(self.work, "background_task_dispatch", False):
            record = self.work.setting("classroom_experiment") or {}
            if (classroom_process is not None and classroom_process.enabled(record) and record.get("stage") == "started"
                    and state["project_id"] == record.get("project_id")
                    and state.get("assignment_id") == record.get("assignment_id")):
                classroom_process.server_event(self.work, record, state["project_id"], "ai_context", {
                    "run_id": state["run_id"], "revision": revision,
                    "manifest": classroom_process.manifest_refs(self.work, root, manifest),
                })
        return state

    def classify_intent(self, state: RunState) -> RunState:  # 2
        self._tick(state, "classify_intent")
        if state.get("intent") not in INTENTS:
            self._fail(state, "unknown_syntax", "无法识别的意图，已停止在分类节点")
            return state
        state["status"] = "running"
        self._persist(state)
        self._event(state, "intent.classified", {"intent": state["intent"], "mode": state["mode"]})
        return state

    def enforce_scope(self, state: RunState) -> RunState:  # 3
        self._tick(state, "enforce_scope")
        policy = self._policy_for(state)
        scopes = tuple(getattr(policy, "write_scopes", ()) or ())
        protected = frozenset(getattr(policy, "protected_files", frozenset()) or frozenset())
        tools = self._policy_tools(state)
        if state.get("intent") == "generate" and not scopes:
            self._fail(state, "scope_denied", "策略没有开放任何写入范围，不能生成提案")
            return state
        if state.get("intent") == "generate" and tools is not None and (
            "propose_patch" not in tools or "validate_patch" not in tools
        ):
            self._fail(
                state,
                "scope_denied",
                "策略工具白名单未开放提案生成或校验工具，不能生成提案",
                {"code": "TOOL_DENIED", "tool_ids": sorted(tools)},
            )
            return state
        context = dict(state.get("context") or {})
        boundary_summary = _chapter_boundary_summary(state)
        if boundary_summary:
            context["chapter_boundary_summary"] = boundary_summary
        context["scope"] = {
            "write_scopes": list(scopes),
            "protected_files": sorted(protected),
            **({"tool_ids": sorted(tools)} if tools is not None else {}),
        }
        state["context"] = context
        state["status"] = "running"
        self._persist(state)
        self._event(state, "scope.enforced", {"write_scopes": list(scopes), "protected": len(protected)})
        return state

    def retrieve(self, state: RunState) -> RunState:  # 4
        self._tick(state, "retrieve")
        self._budget(state).spend_tool()
        installation = state.get("installation_id") or ""
        assignment = (state.get("context") or {}).get("assignment", {}) or {}
        context = dict(state.get("context") or {})
        tools = self._policy_tools(state)

        # 查询词优先结合学生请求与作业先修/策略 knowledge_ids；检索结果只做上下文，
        # 绝不影响 policy 裁决或写入范围。
        decisions = state.get("decisions") if isinstance(state.get("decisions"), dict) else {}
        student_req = str(decisions.get("student_request") or "").strip()
        derived: list[str] = []
        if student_req:
            derived.append(student_req[:140])
        if state.get("intent") != "explain" or not student_req:
            for item in list(assignment.get("prerequisites") or []) + self._policy_knowledge_ids(
                installation, state.get("assignment_id", "")
            ):
                text = str(item).strip()
                if text and text not in derived:
                    derived.append(text)
        if not derived:
            derived = [str(assignment.get("title") or ""), str(state.get("intent") or "")]
        query_text = " ".join(item for item in derived if item)[:200]

        retrieval: dict[str, Any] = {
            "source": "course_index",
            "terms": query_text,
            "indexed": False,
            "notice": "",
            "count": 0,
        }
        knowledge: list[dict[str, Any]] = []
        if tools is not None and "retrieve_course" not in tools:
            retrieval["notice"] = "tool_not_permitted"
        elif not installation:
            retrieval["notice"] = "no_course_installation"
        elif not query_text:
            retrieval["notice"] = "no_query_terms"
        else:
            course_row = self.work.db.execute(
                "SELECT course_id,course_version FROM courses WHERE installation_id=?",
                (installation,),
            ).fetchone()
            if not course_row:
                retrieval["notice"] = "course_not_installed"
            else:
                try:
                    result = self.work.courses.index.query(
                        {
                            "course_id": course_row["course_id"],
                            "course_version": course_row["course_version"],
                            "query": query_text,
                            "limit": 5,
                        }
                    )
                except Fault as exc:
                    retrieval["notice"] = exc.code
                except Exception:
                    retrieval["notice"] = "index_unavailable"
                else:
                    retrieval["indexed"] = bool(result.get("indexed"))
                    retrieval["notice"] = str(result.get("notice") or "")
                    items = result.get("results") or []
                    retrieval["count"] = len(items)
                    for item in items[:5]:
                        knowledge.append(
                            {
                                "chunk_id": item.get("chunk_id", ""),
                                "knowledge_id": item.get("knowledge_id", ""),
                                "title": str(item.get("title", ""))[:200],
                                "snippet": str(item.get("snippet", ""))[:400],
                                "score": item.get("score"),
                            }
                        )
        context["knowledge"] = knowledge
        context["retrieval"] = retrieval
        state["context"] = context
        state["status"] = "running"
        self._persist(state)
        self._event(
            state,
            "retrieval.completed",
            {"items": len(knowledge), "source": retrieval["source"], "notice": retrieval["notice"]},
        )
        return state

    def plan(self, state: RunState) -> RunState:  # 5
        self._tick(state, "plan")
        budget = self._budget(state)
        output = output_for_intent(state["intent"])
        state["plan"] = {
            "intent": state["intent"],
            "output": output,
            "repair_limit": budget.repair_limit,
            "handoff_limit": 2,
            "target_files": list((state.get("context") or {}).get("project_files", []))[:30],
        }
        state["status"] = "running"
        self._persist(state)
        self._event(state, "plan.created", {"output": output})
        return state

    def optional_student_choice(self, state: RunState) -> RunState:  # 6
        self._tick(state, "optional_student_choice")
        context = state.get("context") or {}
        assignment = context.get("assignment", {})
        required = assignment.get("required_decisions", []) if isinstance(assignment, dict) else []
        decisions = state.get("decisions") or {}
        intent = state.get("intent")
        skip_choice = (
            context.get("chapter_boundary_summary")
            or decisions.get("scene") == "ai_section"
            or intent in {"diagnose", "design", "explain"}
        )
        missing = [] if skip_choice else [item for item in required if item.get("id") not in decisions]
        if missing:
            state["status"] = "waiting_student"
            state["waiting_reason"] = {
                "kind": "student_choice",
                "decision": missing[0],
                "remaining": [item.get("id") for item in missing],
            }
            self._persist(state)
            self._event(state, "student.waiting", {"decision": missing[0].get("id")})
            return state
        state["waiting_reason"] = None
        state["status"] = "running"
        self._persist(state)
        return state

    def specialist(self, state: RunState) -> RunState:
        steps = self._specialist_steps(state)
        try:
            request = next(steps)
            while True:
                request = steps.send(self._complete_model(state["run_id"], *request))
        except StopIteration as result:
            return result.value
        finally:
            steps.close()

    async def specialist_async(self, state: RunState) -> RunState:
        steps = self._specialist_steps(state)
        try:
            request = next(steps)
            while True:
                result = await asyncio.to_thread(self._complete_model, state["run_id"], *request)
                request = steps.send(result)
        except StopIteration as result:
            return result.value
        finally:
            steps.close()

    def _complete_model(self, run_id: str, model, messages, schema, output: str):
        cancel_event = self._cancels.get(run_id)

        def on_progress(chars: int, prefix: str = "") -> None:
            if cancel_event is not None and cancel_event.is_set():
                return
            answer = reading_preview(prefix, output, getattr(model, "api_key", ""))
            if cancel_event is None or not cancel_event.is_set():
                self._stream_progress[run_id] = {"chars": int(chars), "answer": answer}

        # Start a fresh preview for every repair or handoff. Keep it while validating
        # and let _handle_invocation discard it at the end of this run.
        self._stream_progress[run_id] = {"chars": 0, "answer": {}}
        try:
            try:
                return model.complete(
                    messages,
                    schema=schema,
                    cancel_event=cancel_event,
                    on_progress=on_progress,
                )
            except TypeError as exc:
                msg = str(exc)
                if "unexpected keyword argument" not in msg and "positional argument" not in msg:
                    raise
                return model.complete(messages, schema=schema)
        except ModelOutputError as exc:
            self._stream_progress.pop(run_id, None)
            return {"__invalid_output__": str(exc)}

    def _specialist_steps(self, state: RunState):  # 7
        self._tick(state, "specialist")
        boundary_summary = (state.get("context") or {}).get("chapter_boundary_summary")
        if boundary_summary:
            draft = {"summary": boundary_summary, "chapter_boundary": True}
            if state["intent"] == "generate":
                draft["changes"] = []
            elif state["intent"] == "explain":
                draft["explanation"] = boundary_summary
            state["draft"] = draft
            self._persist(state)
            self._event(state, "specialist.drafted", {"role": state["role_id"], "keys": sorted(draft)})
            return state
        if self.model is None:
            raise ProviderError("provider_unavailable", "未配置模型客户端，不能生成内容")
        output = output_for_intent(state["intent"])
        policy_snapshot = state.get("policy_snapshot") or {}
        chapter_id = policy_snapshot.get("chapter_id", "") or ""
        allowed_roles = self._allowed_roles(chapter_id)
        policy_role = policy_snapshot.get("role_id", "")
        role_id = self._resolve_role(
            state.get("role_id") or "visual",
            output=output,
            allowed_roles=allowed_roles,
            policy_role=policy_role,
            intent=state["intent"],
        )
        preferred_role = (state.get("decisions") or {}).get("preferred_role") if isinstance(state.get("decisions"), dict) else None
        context = dict(state.get("context") or {})
        if (
            isinstance(preferred_role, str)
            and preferred_role in ROLES
            and preferred_role != role_id
            and preferred_role in allowed_roles
        ):
            context["requested_role_note"] = (
                f"协作视角提示：学生从「{get_role(preferred_role).title}」卡片发起了「{state['intent']}」请求，"
                f"由「{get_role(role_id).title}」在当前章节策略范围内执行，请兼顾原卡片关注视角。"
            )
            state["context"] = context
        state["role_id"] = role_id
        state["repair_pending"] = False
        budget = self._budget(state)
        handoffs = int(state.get("handoffs", 0))
        raw: dict[str, Any] = {}
        for _ in range(4):
            self._guard(state["run_id"])
            budget.spend_model()
            vision_attachments = self._collect_vision_attachments(state, role_id)
            messages = build_messages(
                role_id,
                intent=state["intent"],
                policy_snapshot=state.get("policy_snapshot") or {},
                context=state.get("context") or {},
                feedback=state.get("feedback") or [],
                api_key=getattr(self.model, "api_key", ""),
                image_attachments=vision_attachments,
            )
            raw = yield self.model, messages, json_schema(output), output
            self._guard(state["run_id"])
            state["draft"] = raw
            self._persist(state)
            handoff = raw.get("handoff") if isinstance(raw, dict) else None
            if (
                isinstance(handoff, dict)
                and handoff.get("role") in ROLES
                and handoffs < 2
            ):
                target = self._resolve_role(
                    handoff["role"],
                    output=output,
                    allowed_roles=allowed_roles,
                    policy_role=policy_role,
                    intent=state["intent"],
                )
                if target != role_id:
                    handoffs += 1
                    reason = str(handoff.get("reason", ""))[:300]
                    log = list(state.get("handoff_log") or [])
                    log.append({"from": role_id, "to": target, "reason": reason})
                    state["handoff_log"] = log
                    state["handoffs"] = handoffs
                    ctx = dict(state.get("context") or {})
                    notes = list(ctx.get("handoff_notes") or [])
                    notes.append(
                        {
                            "from": role_id,
                            "to": target,
                            "reason": reason,
                            "summary": str(raw.get("summary", ""))[:400],
                        }
                    )
                    ctx["handoff_notes"] = notes
                    state["context"] = ctx
                    state["role_id"] = target
                    role_id = target
                    self._event(state, "role.handoff", {"to": target, "count": handoffs})
                    continue
            if isinstance(handoff, dict):
                # 超过转交上限或目标角色未获本章授权：忽略转交字段，仍按原权限继续。
                raw = dict(raw)
                raw["handoff"] = None
                state["draft"] = raw
            break
        state["draft"] = raw
        state["status"] = "running"
        self._persist(state)
        self._event(state, "specialist.drafted", {"role": role_id, "keys": sorted(raw)})
        return state

    def validate_schema(self, state: RunState) -> RunState:  # 8
        self._tick(state, "validate_schema")
        state["status"] = "validating"
        self._persist(state)
        output = output_for_intent(state["intent"])
        model_cls = schema_model(output)
        try:
            validated = model_cls.model_validate(state.get("draft") or {})
        except ValidationError as exc:
            errors = [
                {
                    "loc": ".".join(str(part) for part in item.get("loc", ())),
                    "type": item.get("type", ""),
                    "msg": item.get("msg", ""),
                }
                for item in exc.errors(include_input=False, include_url=False)[:10]
            ]
            repairs = int(state.get("repairs", 0))
            budget = self._budget(state)
            if repairs >= budget.repair_limit:
                self._fail(
                    state,
                    "schema_invalid",
                    f"模型输出未通过 schema，且已用尽 {budget.repair_limit} 轮自修复",
                    {"errors": errors, "draft": state.get("draft")},
                )
                return state
            repairs += 1
            state["repairs"] = repairs
            budget.repairs = repairs
            state["feedback"] = errors
            state["repair_pending"] = True
            state["status"] = "running"
            self._persist(state)
            self._event(state, "schema.rejected", {"round": repairs, "errors": errors})
            return state
        if validated.chapter_boundary:
            state["validated"] = {"summary": validated.summary, "chapter_boundary": True}
            if output == "patch_proposal":
                state["validated"]["changes"] = []
        else:
            state["validated"] = validated.model_dump(exclude={"chapter_boundary"})
        state["repair_pending"] = False
        state["feedback"] = []
        state["status"] = "running"
        self._persist(state)
        self._event(state, "schema.validated", {"type": output})
        return state

    def validate_policy(self, state: RunState) -> RunState:  # 9
        self._tick(state, "validate_policy")
        state["repair_pending"] = False
        output = output_for_intent(state["intent"])
        policy = self._policy_for(state)
        if output == "patch_proposal" and state["validated"]["changes"] == []:
            state["diagnostic"] = {"summary": state["validated"]["summary"]}
            if state["validated"].get("chapter_boundary"):
                state["diagnostic"]["chapter_boundary"] = True
            state["verdict"] = Verdict(PASS, (), getattr(policy, "hash", "")).as_dict()
        elif output == "patch_proposal":
            try:
                changes = self._changes_from_validated(state)
            except PatchApplyError as exc:
                repairs = int(state.get("repairs", 0))
                budget = self._budget(state)
                can_repair = (
                    self.model is not None
                    and (not hasattr(self.model, "remaining") or getattr(self.model, "remaining", 0) > 0)
                    and repairs < budget.repair_limit
                )
                if can_repair:
                    errors = list(exc.errors[:10])
                    repairs += 1
                    state["repairs"] = repairs
                    budget.repairs = repairs
                    state["feedback"] = errors
                    state["repair_pending"] = True
                    state["status"] = "running"
                    self._persist(state)
                    self._event(
                        state,
                        "policy.rejected",
                        {
                            "round": repairs,
                            "issues": errors,
                            "paths": [err.get("path", "") for err in errors if err.get("path")],
                        },
                    )
                    return state
                self._fail(
                    state,
                    "policy_denied",
                    exc.errors[0]["msg"] if exc.errors else "补丁应用失败",
                    {"errors": exc.errors},
                )
                return state
            except (KeyError, TypeError, UnicodeEncodeError):
                self._fail(state, "schema_invalid", "提案内容无法编码为 UTF-8，已阻断")
                return state
            verdict = policy.judge_change_set(changes)
            state["verdict"] = verdict.as_dict()
            state["changes_meta"] = {
                path: 0 if data is None else len(data) for path, data in sorted(changes.items())
            }
            if verdict.blocked:
                repairs = int(state.get("repairs", 0))
                budget = self._budget(state)
                can_repair = (
                    self.model is not None
                    and not hasattr(self.model, "remaining")
                    and repairs < budget.repair_limit
                )
                if can_repair:
                    errors = [issue.as_dict() for issue in verdict.issues[:10]]
                    repairs += 1
                    state["repairs"] = repairs
                    budget.repairs = repairs
                    state["feedback"] = errors
                    state["repair_pending"] = True
                    state["status"] = "running"
                    self._persist(state)
                    self._event(
                        state,
                        "policy.rejected",
                        {"round": repairs, "issues": errors, "paths": sorted(changes)},
                    )
                    return state
                self._fail(
                    state,
                    "policy_denied",
                    "策略裁决未通过，未进入暂存区，也未写入任何文件",
                    {"verdict": verdict.as_dict(), "paths": sorted(changes)},
                )
                return state
        else:
            state["verdict"] = Verdict(PASS, (), getattr(policy, "hash", "")).as_dict()
            if output in {"diagnostic_report", "design_spec", "explain_answer"}:
                diagnostic = state.get("validated")
                if output == "diagnostic_report" and not diagnostic.get("chapter_boundary"):
                    diagnostic = self._anchor_findings(diagnostic, (state.get("context") or {}).get("file_excerpts", {}))
                state["diagnostic"] = diagnostic
        state["feedback"] = []
        state["status"] = "running"
        self._persist(state)
        self._event(state, "policy.validated", {"status": (state.get("verdict") or {}).get("status")})
        return state

    def stage(self, state: RunState) -> RunState:  # 10
        self._tick(state, "stage")
        _, _, _, revision = self.work.current(state["project_id"])
        if revision != state.get("base_revision"):
            self._fail(
                state,
                "revision_conflict",
                "生成期间项目文件发生变化，提案未暂存，未覆盖任何文件",
                {"base_revision": state.get("base_revision"), "current_revision": revision},
            )
            return state
        try:
            changes = self._changes_from_validated(state)
        except PatchApplyError as exc:
            self._fail(
                state,
                "policy_denied",
                exc.errors[0]["msg"] if exc.errors else "补丁应用失败",
                {"errors": exc.errors},
            )
            return state
        proposal = self.staging.create(
            run_id=state["run_id"],
            base_revision=state["base_revision"],
            changes=changes,
            verdict=state.get("verdict") or {},
            policy_hash=state.get("policy_hash", ""),
        )
        state["proposal_id"] = proposal.proposal_id
        state["output"] = {
            "proposal_id": proposal.proposal_id,
            "paths": sorted(changes),
            "base_revision": proposal.base_revision,
            "policy_hash": proposal.policy_hash,
            "verdict": proposal.verdict,
        }
        state["status"] = "running"
        self._persist(state)
        self._event(state, "proposal.staged", {"proposal_id": proposal.proposal_id, "paths": sorted(changes)})
        return state

    def preview_test(self, state: RunState) -> RunState:  # 11
        self._tick(state, "preview_test")
        self._budget(state).spend_tool()
        tools = self._policy_tools(state)
        if tools is not None and "validate_patch" not in tools:
            self._fail(
                state,
                "scope_denied",
                "策略工具白名单未开放 validate_patch，已阻断进入应用流程",
                {"code": "TOOL_DENIED", "tool_ids": sorted(tools)},
            )
            return state
        proposal = self.staging.get(state["proposal_id"])
        policy = self._policy_for(state)
        # 预览节点只做策略复核：语法/标签/CSS/JS 都由同一份编译策略裁决，
        # 不再使用 P0 探针白名单。浏览器截图在 UI 流程中执行，此处不依赖 Chromium。
        verdict = policy.judge_change_set(proposal.changes)
        preview = {
            "source": "policy_change_set",
            "status": verdict.status,
            "verdict": verdict.as_dict(),
            "checked": sorted(proposal.changes),
        }
        state["preview"] = preview
        if verdict.blocked:
            self._fail(
                state,
                "policy_denied",
                "写入前策略复核未通过，未写入任何文件",
                {"verdict": verdict.as_dict(), "paths": sorted(proposal.changes)},
            )
            return state
        state["status"] = "running"
        self._persist(state)
        self._event(
            state,
            "policy.rechecked",
            {"checked": preview["checked"], "policy_hash": state.get("policy_hash")},
        )
        return state

    def present_proposal(self, state: RunState) -> RunState:  # 12
        self._tick(state, "present_proposal")
        proposal = self.staging.get(state["proposal_id"])
        diff = self._diff_project(state["project_id"], proposal.changes)
        output = dict(state.get("output") or {})
        output["diff"] = diff
        output["confirm_token"] = confirm_token_for(
            self.work, state["run_id"], proposal.proposal_id, proposal.base_revision
        )
        state["output"] = output
        state["status"] = "running"
        self._persist(state)
        self._event(state, "proposal.presented", {"proposal_id": proposal.proposal_id, "files": len(diff)})
        memory = getattr(self.work, "memory", None)
        if memory is not None:
            memory.record_activity(state["project_id"], state.get("assignment_id", ""), "ai_proposal",
                                   source_ref=state["run_id"], run_id=state["run_id"],
                                   metadata={"files": len(diff)})
        return state

    def await_apply(self, state: RunState) -> RunState:  # 13
        self._tick(state, "await_apply")
        state["waiting_reason"] = {
            "kind": "apply_confirmation",
            "proposal_id": state.get("proposal_id"),
            "base_revision": state.get("base_revision"),
            "policy_hash": state.get("policy_hash"),
        }
        state["status"] = "waiting_apply"
        self._persist(state)
        self._event(state, "apply.waiting", {"proposal_id": state.get("proposal_id")})
        return state

    def transactional_apply(self, state: RunState) -> RunState:  # 14
        self._tick(state, "transactional_apply")
        self._budget(state).spend_tool()
        state["status"] = "applying"
        self._persist(state)
        try:
            result = perform_apply(self, state)
        except ApplyDenied as exc:
            self._fail(state, exc.reason, exc.message, exc.details)
            return state
        output = dict(state.get("output") or {})
        output.update(result)
        state["output"] = output
        state["applied"] = True
        self._persist(state)
        self._event(
            state,
            "apply.committed",
            {"revision": result.get("revision"), "operation_id": result.get("operation_id")},
        )
        return state

    def verify(self, state: RunState) -> RunState:  # 15
        self._tick(state, "verify")
        self._budget(state).spend_tool()
        state["status"] = "running"
        self._persist(state)
        proposal = self.staging.get(state["proposal_id"])
        listing = self.work.files(state["project_id"])
        actual = {item["path"]: item["hash"] for item in listing["files"]}
        expected_hashes = (state.get('output') or {}).get('file_hashes')
        if expected_hashes is None:
            expected_hashes = {path: digest(data) if data is not None else None for path, data in proposal.changes.items()}
        for path, expected_hash in expected_hashes.items():
            if expected_hash is None:
                if path in actual:
                    self._fail(state, "verify_failed", f"删除后文件仍存在: {path}", {"path": path})
                    return state
            elif actual.get(path) != expected_hash:
                self._fail(state, "verify_failed", f"写入后文件 hash 不一致: {path}", {"path": path})
                return state
        expected_revision = (state.get("output") or {}).get("revision")
        if expected_revision and listing["revision"] != expected_revision:
            self._fail(
                state,
                "revision_conflict",
                "写入后 revision 与操作结果不一致，可能发生外部修改",
                {"expected": expected_revision, "actual": listing["revision"]},
            )
            return state
        state["verified"] = True
        self._persist(state)
        self._event(state, "apply.verified", {"revision": listing["revision"]})
        return state

    def record_evidence(self, state: RunState) -> RunState:  # 16
        self._tick(state, "record_evidence")
        output = dict(state.get("output") or {})
        evidence = {
            "run_id": state["run_id"],
            "policy_hash": state.get("policy_hash"),
            "base_revision": state.get("base_revision"),
            "verdict": state.get("verdict"),
            "paths": output.get("paths", []),
            "revision": output.get("revision"),
            "diagnostic": state.get("diagnostic"),
            "budget": self._budget(state).as_dict(),
            "checks": ["schema", "policy"],
        }
        if (state.get("preview") or {}).get("status") == "pass":
            evidence["checks"].append("policy_recheck")
        if state.get("applied"):
            evidence["checks"].extend(["apply", "verify"])
        output["evidence"] = evidence
        output["output_type"] = output_for_intent(state["intent"])
        if state.get("preview"):
            output["preview"] = state.get("preview")
        if state.get("diagnostic") is not None:
            output["diagnostic"] = state["diagnostic"]
        state["output"] = output
        memory = getattr(self.work, "memory", None)
        if memory is not None:
            k_ids = self._policy_knowledge_ids(
                state.get("installation_id", ""), state.get("assignment_id", "")
            )
            assignment = state.get("assignment_id", "")
            prereqs = ((state.get("context") or {}).get("assignment") or {}).get("prerequisites", [])
            target_k = topic_for(assignment, k_ids, prereqs)
            is_gen = state.get("intent") == "generate"
            is_explain = state.get("intent") == "explain"
            wrote_code = is_gen and bool(output.get('paths'))
            try:
                memory.record_evidence(
                    project_id=state["project_id"],
                    run_id=state["run_id"],
                    knowledge_id=target_k,
                    assignment_id=assignment,
                    actor="agent",
                    assistance_level="full_generation" if is_gen else "hint",
                    observation=(
                        "AI 生成提案已核验并写入项目"
                        if wrote_code
                        else "学生审阅后保留全部原代码" if is_gen and state.get('review_decisions')
                        else ("完成答疑导师解答" if is_explain else f"完成 {state.get('intent')} 诊断/设计输出")
                    ),
                    outcome="success" if wrote_code else "observed",
                )
                review_decisions = state.get("review_decisions")
                if is_gen and isinstance(review_decisions, dict) and review_decisions:
                    accepted = sum(value == "accept" for value in review_decisions.values())
                    rejected = sum(value == "reject" for value in review_decisions.values())
                    memory.record_activity(
                        state["project_id"], assignment, "ai_review", source_ref=state["run_id"],
                        run_id=state["run_id"], metadata={
                            "accepted_units": accepted, "rejected_units": rejected,
                            "changed_files": len(output.get("paths", [])), "applied": wrote_code,
                            "decisions": review_decisions, "proposal_id": state.get("proposal_id"),
                            "ai_inserted_chars": output.get("ai_inserted_chars", 0),
                        },
                    )
            except Exception:
                pass
        state["status"] = "running"
        self._persist(state)
        self._event(state, "evidence.recorded", evidence)
        try:
            self.work.emit(
                state["project_id"],
                "run.evidence",
                {
                    "run_id": state["run_id"],
                    "status": state["status"],
                    "policy_hash": state.get("policy_hash"),
                    "paths": output.get("paths", []),
                },
            )
        except Exception:
            pass
        return state

    def finish(self, state: RunState) -> RunState:  # 17
        self._tick(state, "finish")
        state["result"] = dict(state.get("output") or {})
        state["waiting_reason"] = None
        state["status"] = "completed"
        self._persist(state)
        self._event(state, "run.completed", {"paths": (state.get("result") or {}).get("paths", [])})
        try:
            self.work.emit(
                state["project_id"],
                "run.completed",
                {
                    "run_id": state["run_id"],
                    "revision": (state.get("result") or {}).get("revision"),
                    "proposal_id": state.get("proposal_id"),
                },
            )
        except Exception:
            pass
        return state

    # ================================================================== 执行与持久化
    def require_background_slot(self) -> None:
        if self._active_task is not None and not self._active_task.done():
            raise Fault("BUSY", "已有智能体任务正在运行，请等待模型请求结束")

    def _launch(self, state: RunState, *, background: bool) -> None:
        if not background:
            self._invoke(state)
            return
        if self._async_graph is None:
            self._async_graph = build_graph(self, asynchronous=True)
        self._active_run_id = state["run_id"]
        self._active_task = asyncio.create_task(self._invoke_async(state))

    async def _invoke_async(self, state: RunState) -> None:
        run_id = state["run_id"]
        try:
            with self._handle_invocation(state):
                await self._async_graph.ainvoke(state, {"recursion_limit": 200})
        except asyncio.CancelledError:
            self._cancel_state(state)
        finally:
            self._stream_progress.pop(run_id, None)
            if self._active_run_id == run_id:
                self._active_run_id = None
                self._active_task = None

    def _invoke(self, state: RunState) -> None:
        with self._handle_invocation(state):
            self.graph.invoke(state, {"recursion_limit": 200})

    async def drain(self) -> None:
        if self._active_task is not None:
            await self._active_task

    @contextmanager
    def _handle_invocation(self, state: RunState):
        run_id = state["run_id"]
        try:
            yield
        except (RunCancelled, ModelCancelledError):
            self._cancel_state(state)
        except BudgetExceeded as exc:
            self._fail(state, "budget_exceeded", exc.message, exc.details)
        except ProviderError as exc:
            event = self._cancels.get(run_id)
            if event is not None and event.is_set():
                self._cancel_state(state)
            else:
                self._fail(
                    state,
                    "provider_unavailable",
                    exc.message,
                    {"code": exc.code, "retryable": exc.retryable, **exc.details},
                )
        except ApplyDenied as exc:
            self._fail(state, exc.reason, exc.message, exc.details)
        except Fault as exc:
            self._fail(state, self._map_fault(exc.code), exc.message, {"code": exc.code, **exc.details})
        except Exception:
            event = self._cancels.get(run_id)
            if event is not None and event.is_set():
                self._cancel_state(state)
            else:
                self._fail(state, "internal_error", "编排内部异常，已停止；未写入新文件")
        finally:
            self._stream_progress.pop(run_id, None)
            event = self._cancels.get(run_id)
            if event is not None and event.is_set():
                self._cancel_state(self._state_from_row(self._run_row(run_id)))
            self._budgets.pop(run_id, None)
            self._cancels.pop(run_id, None)

    def _cancel_state(self, state: RunState) -> None:
        row = self._run_row(state["run_id"])
        if row["status"] == "cancelled":
            return
        if row["status"] in TERMINAL:
            return
        latest = self._state_from_row(row)
        latest["status"] = "cancelled"
        latest["reason"] = "cancelled_by_user"
        latest["waiting_reason"] = None
        self._persist(latest, latest.get("step") or row["step"])
        self.staging.discard_for_run(state["run_id"])
        self._event(latest, "run.cancelled", {"late_results": "discarded"})

    def _fail(
        self,
        state: RunState,
        reason: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        try:
            row = self._run_row(state["run_id"])
        except Fault:
            return
        if row["status"] in TERMINAL:
            return
        # 图节点拿到的是 LangGraph 的副本；内存 state 可能比数据库旧。
        # 以最近一次 _tick 持久化的状态为准，只补节点内尚未落库的新产物。
        latest = self._state_from_row(row)
        for key in (
            "draft",
            "validated",
            "verdict",
            "changes_meta",
            "preview",
            "diagnostic",
            "proposal_id",
            "applied",
            "verified",
        ):
            if state.get(key) not in (None, {}, []) and latest.get(key) in (None, {}, []):
                latest[key] = state[key]
        latest["repairs"] = max(int(latest.get("repairs") or 0), int(state.get("repairs") or 0))
        latest["handoffs"] = max(int(latest.get("handoffs") or 0), int(state.get("handoffs") or 0))

        payload = dict(details or {})
        errors = {
            "code": payload.get("code") or reason.upper(),
            "reason": reason,
            "message": message,
            "details": payload,
        }
        latest["status"] = "failed"
        latest["reason"] = reason
        latest["error"] = errors
        output = dict(latest.get("output") or {})
        output.update(_jsonable(payload))
        output["message"] = message
        output["reason"] = reason
        output.setdefault("draft", latest.get("draft"))
        output.setdefault("verdict", latest.get("verdict"))
        output["paths"] = sorted((latest.get("changes_meta") or {}).keys())
        output["budget"] = self._budget(latest).as_dict()
        latest["output"] = output
        self._persist(latest, row["step"] or latest.get("step") or "failed")
        self._event(latest, "run.failed", {"reason": reason, "message": message})
        memory = getattr(self.work, "memory", None)
        if memory is not None:
            k_ids = self._policy_knowledge_ids(
                latest.get("installation_id", ""), latest.get("assignment_id", "")
            )
            assignment = latest.get("assignment_id", "")
            prereqs = ((latest.get("context") or {}).get("assignment") or {}).get("prerequisites", [])
            target_k = topic_for(assignment, k_ids, prereqs)
            actor = "environment" if reason in {"provider_unavailable", "revision_conflict"} else "agent"
            try:
                memory.record_evidence(
                    project_id=latest["project_id"],
                    run_id=latest["run_id"],
                    knowledge_id=target_k,
                    actor=actor,
                    assignment_id=assignment,
                    assistance_level="full_generation" if latest.get("intent") == "generate" else "hint",
                    observation=f"{reason}: {message}",
                    outcome="error",
                )
            except Exception:
                pass
        try:
            self.work.emit(
                latest["project_id"],
                "run.failed",
                {"run_id": latest["run_id"], "reason": reason},
            )
        except Exception:
            pass

    def _tick(self, state: RunState, node: str) -> None:
        self._guard(state["run_id"])
        state["node"] = node
        state["step"] = node
        self._budget(state).spend_step()
        self._persist(state, node)
        self._event(state, "node.start", {})

    def _guard(self, run_id: str) -> None:
        event = self._cancels.get(run_id)
        if event is not None and event.is_set():
            raise RunCancelled()
        try:
            row = self._run_row(run_id)
        except Fault:
            raise RunCancelled() from None
        if row["status"] == "cancelled":
            raise RunCancelled()

    def _budget(self, state: RunState) -> Budget:
        run_id = state["run_id"]
        budget = self._budgets.get(run_id)
        if budget is None:
            snapshot = state.get("budget")
            if not isinstance(snapshot, dict) or not snapshot:
                row = self._run_row(run_id)
                snapshot = json.loads(row["budget"]) if row["budget"] else {}
            budget = Budget.from_snapshot(snapshot)
            self._budgets[run_id] = budget
        return budget

    def _policy_for(self, state: RunState):
        if self.policy is not None:
            return self.policy
        policy = self._resolve_policy(
            state.get("installation_id", ""), state.get("assignment_id", "")
        )
        if policy is None:
            error = self._policy_errors.get(
                (state.get("installation_id", ""), state.get("assignment_id", ""))
            ) or {"code": "POLICY_NOT_COMPILED", "message": "运行没有可用的编译策略"}
            raise Fault(
                "POLICY_NOT_COMPILED",
                error.get("message", "运行没有可用的编译策略"),
                {"policy_error": error},
            )
        return policy

    def _persist(self, state: RunState, node: str | None = None) -> None:
        run_id = state.get("run_id")
        if not run_id:
            return
        row = self.work.db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise Fault("RUN_NOT_FOUND", "运行记录不存在")
        target = state.get("status") or row["status"]
        assert_transition(row["status"], target)
        if target in TERMINAL or target in {"waiting_student", "waiting_apply"} or state.get("repair_pending"):
            self._stream_progress.pop(run_id, None)
        if node:
            state["step"] = node
            state["node"] = node
        budget_obj = self._budget(state)
        if target in {"waiting_student", "waiting_apply"} and row["status"] != target:
            budget_obj.pause()
        budget = budget_obj.as_dict()
        state["budget"] = budget
        result = {
            "state": _jsonable(state),
            "output": _jsonable(state.get("output")),
        }
        now = time.time()
        error = state.get("error") or {}
        error_code = error.get("code") if isinstance(error, dict) else None
        if not error_code and target in {"failed", "cancelled", "interrupted"} and state.get("reason"):
            error_code = str(state["reason"]).upper()
        finished_at = row["finished_at"]
        if target in TERMINAL and finished_at is None:
            finished_at = now
        self.work.db.execute(
            "UPDATE runs SET status=?,step=?,reason=?,base_revision=?,budget=?,result=?,updated_at=?,"
            "intent=?,error_code=?,finished_at=? WHERE run_id=?",
            (
                target,
                state.get("step") or row["step"],
                state.get("reason"),
                state.get("base_revision", row["base_revision"]),
                json.dumps(budget, ensure_ascii=False),
                json.dumps(result, ensure_ascii=False),
                now,
                state.get("intent") or row["intent"] or "",
                error_code,
                finished_at,
                run_id,
            ),
        )
        self.work.db.commit()

    def _event(self, state: RunState, kind: str, data: dict[str, Any]) -> None:
        try:
            self.work.db.execute(
                "INSERT INTO run_events(run_id,node,kind,data,created_at) VALUES(?,?,?,?,?)",
                (
                    state["run_id"],
                    state.get("step") or "",
                    kind,
                    json.dumps(_jsonable(data), ensure_ascii=False),
                    time.time(),
                ),
            )
            self.work.db.commit()
        except Exception:
            pass

    def _insert_run(self, **kw) -> None:
        policy = kw["policy"]
        now = kw["now"]
        snapshot = policy.snapshot() if policy is not None else {}
        self.work.db.execute(
            "INSERT INTO runs(run_id,project_id,installation_id,assignment_id,mode,status,step,reason,"
            "policy_snapshot,policy_hash,course_version,base_revision,budget,result,created_at,updated_at,"
            "intent,error_code,finished_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                kw["run_id"],
                kw["project_id"],
                kw["installation_id"],
                kw["assignment_id"],
                kw["mode"],
                "queued",
                "queued",
                None,
                json.dumps(_jsonable(snapshot), ensure_ascii=False),
                kw["policy_hash"],
                kw["course_version"],
                kw["base_revision"],
                json.dumps(kw["budget"].as_dict(), ensure_ascii=False),
                "{}",
                now,
                now,
                kw.get("intent", ""),
                None,
                None,
            ),
        )
        self.work.db.commit()

    # ================================================================== 恢复
    def _recover_set(
        self,
        run_id: str,
        status: str,
        reason: str | None,
        step: str,
        output: dict[str, Any] | None = None,
    ) -> None:
        row = self._run_row(run_id)
        if row["status"] in TERMINAL and row["status"] != status:
            return
        assert_transition(row["status"], status)
        state = self._state_from_row(row)
        state["status"] = status
        state["reason"] = reason
        state["step"] = step
        state["node"] = step
        state["waiting_reason"] = None
        if output is not None:
            merged = dict(state.get("output") or {})
            merged.update(output)
            state["output"] = merged
        self._persist(state, step)
        self._event(state, "run.recovered", {"status": status, "reason": reason})

    # ================================================================== 读取辅助
    def _run_row(self, run_id: str):
        if not isinstance(run_id, str) or not run_id:
            raise Fault("INVALID_PARAMS", "run_id 必须是文本")
        row = self.work.db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise Fault("RUN_NOT_FOUND", "运行记录不存在")
        return row

    def _state_from_row(self, row) -> RunState:
        try:
            stored = json.loads(row["result"]) if row["result"] else {}
        except (TypeError, ValueError):
            stored = {}
        state = dict(stored.get("state") or {})
        state["run_id"] = row["run_id"]
        state["project_id"] = row["project_id"]
        state["installation_id"] = row["installation_id"]
        state["assignment_id"] = row["assignment_id"]
        state["mode"] = row["mode"]
        state["intent"] = row["intent"] or state.get("intent", "")
        state["status"] = row["status"]
        state["step"] = row["step"]
        state["node"] = state.get("node") or row["step"]
        state["reason"] = row["reason"]
        state["policy_hash"] = row["policy_hash"]
        state["base_revision"] = row["base_revision"]
        state["course_version"] = row["course_version"]
        state["policy_snapshot"] = state.get("policy_snapshot") or (
            json.loads(row["policy_snapshot"]) if row["policy_snapshot"] else {}
        )
        state["output"] = stored.get("output")
        if not state.get("decisions"):
            state["decisions"] = {}
        if not state.get("context"):
            state["context"] = {}
        return state  # type: ignore[return-value]

    def _allowed_roles(self, chapter_id: str) -> tuple[str, ...]:
        """返回指定章节允许调度的角色 ID 元组。"""
        return allowed_roles_for_chapter(chapter_id)

    @staticmethod
    def _resolve_role(
        candidate: Any,
        *,
        output: str,
        allowed_roles: tuple[str, ...],
        policy_role: Any,
        intent: str,
    ) -> str:
        """在章节允许角色集与产物类型约束下解析角色，越界时回退到策略或章节允许角色。"""
        if (
            isinstance(candidate, str)
            and candidate in ROLES
            and candidate in allowed_roles
            and output in get_role(candidate).outputs
        ):
            return candidate
        if (
            isinstance(policy_role, str)
            and policy_role in ROLES
            and policy_role in allowed_roles
            and output in get_role(policy_role).outputs
        ):
            return policy_role
        for role_id in allowed_roles:
            if role_id in ROLES and output in get_role(role_id).outputs:
                return role_id
        if isinstance(policy_role, str) and policy_role in ROLES and policy_role in allowed_roles:
            return policy_role
        for role_id in allowed_roles:
            if role_id in ROLES:
                return role_id
        return role_for(intent, candidate if isinstance(candidate, str) else "").id

    @staticmethod
    def _role_meta(state: dict[str, Any]) -> tuple[str, str]:
        role_id = state.get("role_id") or (state.get("policy_snapshot") or {}).get("role_id") or "visual"
        if not isinstance(role_id, str) or role_id not in ROLES:
            role_id = "visual"
        return role_id, get_role(role_id).title

    def _row_public(self, row) -> dict[str, Any]:
        try:
            result = json.loads(row["result"]) if row["result"] else {}
        except (TypeError, ValueError):
            result = {}
        inner_state = result.get("state") if isinstance(result.get("state"), dict) else {}
        if not inner_state.get("policy_snapshot") and row["policy_snapshot"]:
            try:
                inner_state = {**inner_state, "policy_snapshot": json.loads(row["policy_snapshot"])}
            except (TypeError, ValueError):
                pass
        role_id, role_title = self._role_meta(inner_state)
        return {
            "run_id": row["run_id"],
            "project_id": row["project_id"],
            "installation_id": row["installation_id"],
            "assignment_id": row["assignment_id"],
            "mode": row["mode"],
            "intent": row["intent"],
            "status": row["status"],
            "step": row["step"],
            "reason": row["reason"],
            "error_code": row["error_code"],
            "policy_hash": row["policy_hash"],
            "course_version": row["course_version"],
            "base_revision": row["base_revision"],
            "role_id": role_id,
            "role_title": role_title,
            "handoff_log": list(inner_state.get("handoff_log") or []),
            "budget": json.loads(row["budget"]) if row["budget"] else {},
            "output": result.get("output"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "finished_at": row["finished_at"],
        }

    def _run_summary(self, run_id: str) -> dict[str, Any]:
        row = self._run_row(run_id)
        state = self._state_from_row(row)
        output = state.get("output") or {}
        role_id, role_title = self._role_meta(state)
        return {
            "run_id": run_id,
            "status": row["status"],
            "step": row["step"],
            "reason": row["reason"],
            "proposal_id": state.get("proposal_id"),
            "role_id": role_id,
            "role_title": role_title,
            "handoff_log": list(state.get("handoff_log") or []),
            "revision": output.get("revision"),
            "operation_id": output.get("operation_id"),
            "idempotent": bool(output.get("idempotent")),
            "paths": output.get("paths", []),
            "verified": bool(state.get("verified")),
            "error": state.get("error"),
            "budget": json.loads(row["budget"]) if row["budget"] else {},
        }

    def _start_result(self, run_id: str) -> dict[str, Any]:
        row = self._run_row(run_id)
        state = self._state_from_row(row)
        role_id, role_title = self._role_meta(state)
        return {
            "run_id": run_id,
            "status": row["status"],
            "policy_hash": row["policy_hash"],
            "step": row["step"],
            "reason": row["reason"],
            "proposal_id": state.get("proposal_id"),
            "role_id": role_id,
            "role_title": role_title,
            "handoff_log": list(state.get("handoff_log") or []),
            "budget": json.loads(row["budget"]) if row["budget"] else {},
        }

    def _apply_result(self, result: dict[str, Any], status: str, *, idempotent: bool) -> dict[str, Any]:
        return {
            "status": status,
            "revision": result.get("revision"),
            "operation_id": result.get("operation_id"),
            "proposal_id": result.get("proposal_id"),
            "paths": result.get("paths", []),
            "idempotent": bool(result.get("idempotent", idempotent)),
        }

    # ================================================================== 杂项
    def _changes_from_validated(self, state: RunState) -> dict[str, bytes | None]:
        validated = state.get("validated") or {}
        if not isinstance(validated, dict):
            raise KeyError("validated")
        context = state.get("context") if isinstance(state.get("context"), dict) else {}
        truncated_files = set(context.get("truncated_files") or ())
        raw_changes = validated.get("changes", [])
        root: Path | None = None
        manifest: dict[str, str] = {}
        if any(isinstance(item, dict) and (item.get("edits") or item.get("content") is not None)
               for item in raw_changes):
            _, root, manifest, _ = self.work.current(state["project_id"])
        changes: dict[str, bytes | None] = {}
        for idx, item in enumerate(raw_changes):
            path = item["path"]
            content = item.get("content")
            edits = item.get("edits")
            if content is not None:
                if "…（已截断）" in content:
                    raise PatchApplyError(
                        [
                            {
                                "loc": f"changes.{idx}.content",
                                "path": path,
                                "type": "TRUNCATION_MARKER_FORBIDDEN",
                                "msg": f"文件 {path} 的 content 包含截断标记“…（已截断）”，禁止提交不完整内容，请改用 edits 局部替换",
                            }
                        ]
                    )
                if path in truncated_files:
                    raise PatchApplyError(
                        [
                            {
                                "loc": f"changes.{idx}.content",
                                "path": path,
                                "type": "TRUNCATED_FILE_REQUIRES_EDITS",
                                "msg": f"文件 {path} 在上下文中被截断，禁止使用 content 整文件覆盖；请改用 edits 列表进行局部精确替换",
                            }
                        ]
                    )
                data = content.encode("utf-8")
                if root is not None and path in manifest:
                    # Keep uniform line endings for whole-file model suggestions.
                    # Otherwise an LF suggestion on a CRLF file makes unchanged
                    # lines appear in the review and risks mixed endings on partial apply.
                    original = inside(root, path).read_bytes()
                    crlf = original.count(b"\r\n")
                    lf = original.count(b"\n")
                    if crlf and lf == crlf:
                        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                    elif lf and not crlf:
                        data = data.replace(b"\r\n", b"\n")
                changes[path] = data
            elif edits:
                assert root is not None
                if path in changes and changes[path] is not None:
                    text = changes[path].decode("utf-8")
                else:
                    try:
                        target = inside(root, path)
                    except Fault as exc:
                        raise PatchApplyError(
                            [
                                {
                                    "loc": f"changes.{idx}.path",
                                    "path": path,
                                    "type": exc.code,
                                    "msg": exc.message,
                                }
                            ]
                        ) from None
                    if not target.is_file():
                        raise PatchApplyError(
                            [
                                {
                                    "loc": f"changes.{idx}.edits",
                                    "path": path,
                                    "type": "EDIT_TARGET_MISSING",
                                    "msg": f"文件 {path} 不存在，无法应用 edits 局部替换；新建文件请使用 content",
                                }
                            ]
                        )
                    try:
                        text = target.read_bytes().decode("utf-8-sig")
                    except (OSError, UnicodeDecodeError) as exc:
                        raise PatchApplyError(
                            [
                                {
                                    "loc": f"changes.{idx}.edits",
                                    "path": path,
                                    "type": "EDIT_READ_FAILED",
                                    "msg": f"无法读取现有文件 {path}：{exc}",
                                }
                            ]
                        ) from None
                text = self._apply_patch_edits(path, idx, text, edits)
                changes[path] = text.encode("utf-8")
            else:
                changes[path] = None
        if not changes:
            raise KeyError("changes")
        return changes

    @staticmethod
    def _apply_patch_edits(
        path: str, change_idx: int, text: str, edits: list[dict[str, Any]]
    ) -> str:
        for edit_idx, edit in enumerate(edits):
            search = edit.get("search", "")
            replace = edit.get("replace", "")
            if "…（已截断）" in replace:
                raise PatchApplyError(
                    [
                        {
                            "loc": f"changes.{change_idx}.edits.{edit_idx}.replace",
                            "path": path,
                            "type": "TRUNCATION_MARKER_FORBIDDEN",
                            "msg": f"文件 {path} 第 {edit_idx + 1} 条 edit 的 replace 包含截断标记“…（已截断）”，请提供完整替换文本",
                        }
                    ]
                )
            count = text.count(search)
            if count == 1:
                text = text.replace(search, replace, 1)
                continue
            if count > 1:
                raise PatchApplyError(
                    [
                        {
                            "loc": f"changes.{change_idx}.edits.{edit_idx}.search",
                            "path": path,
                            "type": "EDIT_AMBIGUOUS",
                            "msg": f"文件 {path} 第 {edit_idx + 1} 条 edit 的 search 匹配到 {count} 处，请扩大 search 上下文使其在文件中唯一",
                        }
                    ]
                )
            norm_search = search.replace("\r\n", "\n")
            norm_replace = replace.replace("\r\n", "\n")
            pattern = re.compile(r"\r?\n".join(re.escape(part) for part in norm_search.split("\n")))
            matches = list(pattern.finditer(text))
            if len(matches) == 1:
                match = matches[0]
                matched_slice = match.group(0)
                if "\r\n" in matched_slice or ("\n" not in matched_slice and "\r\n" in text):
                    line_sep = "\r\n"
                else:
                    line_sep = "\n"
                adapted_replace = norm_replace.replace("\n", line_sep)
                text = text[:match.start()] + adapted_replace + text[match.end():]
                continue
            if len(matches) > 1:
                raise PatchApplyError(
                    [
                        {
                            "loc": f"changes.{change_idx}.edits.{edit_idx}.search",
                            "path": path,
                            "type": "EDIT_AMBIGUOUS",
                            "msg": f"文件 {path} 第 {edit_idx + 1} 条 edit 的 search 匹配到 {len(matches)} 处，请扩大 search 上下文使其在文件中唯一",
                        }
                    ]
                )
            raise PatchApplyError(
                [
                    {
                        "loc": f"changes.{change_idx}.edits.{edit_idx}.search",
                        "path": path,
                        "type": "EDIT_NOT_FOUND",
                        "msg": f"文件 {path} 第 {edit_idx + 1} 条 edit 未找到匹配的 search 片段，请逐字核对源码（不要包含行号前缀）",
                    }
                ]
            )
        return text

    def _diff_project(self, project_id: str, changes: dict[str, bytes | None]) -> list[dict[str, Any]]:
        try:
            _, root, manifest, _ = self.work.current(project_id)
        except Fault:
            return []
        result = []
        for path, data in sorted(changes.items()):
            if path in manifest:
                try:
                    old_bytes = (root / path).read_bytes()
                    old = old_bytes.decode("utf-8", errors="replace")
                except OSError:
                    old = ""
            else:
                old = ""
            new = "" if data is None else data.decode("utf-8", errors="replace")
            if data is None:
                kind = "delete"
            elif path not in manifest:
                kind = "create"
            else:
                kind = "update"
            diff = "".join(
                difflib.unified_diff(
                    old.splitlines(True),
                    new.splitlines(True),
                    fromfile=f"当前/{path}",
                    tofile=f"提案/{path}",
                )
            )
            result.append(
                {
                    "path": path,
                    "kind": kind,
                    "before": old[:128000],
                    "after": new[:128000],
                    "diff": diff[:128000],
                }
            )
        return result

    def _recent_conversation_context(self, project_id: str, exclude_run_id: str) -> str:
        try:
            rows = self.work.db.execute(
                "SELECT * FROM runs WHERE project_id=? AND run_id!=? ORDER BY created_at DESC LIMIT 6",
                (project_id, exclude_run_id),
            ).fetchall()
        except Exception:
            return ""
        if not rows:
            return ""
        lines: list[str] = []
        for row in reversed(rows):
            pub = self._row_public(row)
            try:
                stored = json.loads(row["result"]) if row["result"] else {}
            except (TypeError, ValueError):
                stored = {}
            inner = stored.get("state") if isinstance(stored.get("state"), dict) else {}
            decs = inner.get("decisions") if isinstance(inner.get("decisions"), dict) else {}
            # Start a new history window without dropping its opening turn.
            if decs.get("fresh_conversation") == "1":
                lines.clear()
            idx = len(lines) + 1
            req = str(decs.get("student_request") or "").strip()
            output = stored.get("output") if isinstance(stored.get("output"), dict) else {}
            diag = output.get("diagnostic") if isinstance(output.get("diagnostic"), dict) else {}
            validated = inner.get("validated") if isinstance(inner.get("validated"), dict) else {}
            err = inner.get("error") if isinstance(inner.get("error"), dict) else {}
            ans = (
                str(diag.get("summary") or "").strip()
                or str(validated.get("summary") or "").strip()
                or str(err.get("message") or "").strip()
            )
            if not ans:
                paths = output.get("paths")
                if isinstance(paths, list) and paths:
                    ans = f"已修改文件：{', '.join(str(p) for p in paths[:6])}"
                else:
                    ans = str(pub.get("status") or "")
            q_part = f"问：{req[:180]}" if req else "问：（项目任务）"
            lines.append(f"第{idx}轮[{pub['role_title']}] {q_part} => 答：{ans[:240]}")
        return "\n".join(lines)[:2800]

    def _assignment_context(self, installation_id: str, assignment_id: str) -> dict[str, Any]:
        if not installation_id or not assignment_id:
            return {}
        try:
            row = self.work.db.execute(
                "SELECT data FROM course_assignments WHERE installation_id=? AND id=?",
                (installation_id, assignment_id),
            ).fetchone()
        except Exception:
            return {}
        if not row:
            return {}
        try:
            data = json.loads(row["data"])
        except (TypeError, ValueError):
            return {}
        raw_starter = data.get("starter_files")
        if isinstance(raw_starter, dict):
            starter_files = set(str(k) for k in raw_starter.keys() if k)
        elif isinstance(raw_starter, list):
            starter_files = set(str(k) for k in raw_starter if k)
        else:
            starter_files = set()
        if assignment_id:
            try:
                from ..curriculum import _scan_starter_dir, resolve_starters_root

                live_starter = _scan_starter_dir(resolve_starters_root(), assignment_id)
                if live_starter:
                    starter_files.update(live_starter.keys())
            except Exception:
                pass
        return {
            "id": data.get("id", ""),
            "title": data.get("title", ""),
            "required_decisions": list(data.get("required_decisions") or []),
            "allowed_outputs": list(data.get("allowed_outputs") or []),
            "protected_files": list(data.get("protected_files") or []),
            "starter_files": sorted(starter_files),
            "prerequisites": list(data.get("prerequisites") or []),
            "policy_ids": list(data.get("policy_ids") or []),
        }

    def _policy_knowledge_ids(self, installation_id: str, assignment_id: str) -> list[str]:
        """读取当前绑定策略的 knowledge_ids，仅用于检索查询词，不参与权限。"""
        if not installation_id or not assignment_id:
            return []
        try:
            assignment_row = self.work.db.execute(
                "SELECT data FROM course_assignments WHERE installation_id=? AND id=?",
                (installation_id, assignment_id),
            ).fetchone()
            if not assignment_row:
                return []
            assignment = json.loads(assignment_row["data"])
            policy_ids = assignment.get("policy_ids") or []
            if not policy_ids:
                return []
            policy_row = self.work.db.execute(
                "SELECT data FROM course_policies WHERE installation_id=? AND id=?",
                (installation_id, policy_ids[0]),
            ).fetchone()
            if not policy_row:
                return []
            raw = json.loads(policy_row["data"])
            return [item for item in (raw.get("knowledge_ids") or []) if isinstance(item, str) and item]
        except Exception:
            return []

    def _policy_tools(self, state: RunState) -> frozenset[str] | None:
        """读取节点级 tool_ids 准入集合；注入测试策略无该属性时返回 None。"""
        if self.policy is not None:
            tools = getattr(self.policy, "tool_ids", None)
            if tools is None:
                return None
            return frozenset(item for item in tools if isinstance(item, str) and item)
        installation_id = state.get("installation_id", "")
        assignment_id = state.get("assignment_id", "")
        if not installation_id or not assignment_id:
            return None
        try:
            assignment_row = self.work.db.execute(
                "SELECT data FROM course_assignments WHERE installation_id=? AND id=?",
                (installation_id, assignment_id),
            ).fetchone()
            if not assignment_row:
                return None
            policy_ids = (json.loads(assignment_row["data"]).get("policy_ids") or [])
            if not policy_ids:
                return None
            policy_row = self.work.db.execute(
                "SELECT data FROM course_policies WHERE installation_id=? AND id=?",
                (installation_id, policy_ids[0]),
            ).fetchone()
            if not policy_row:
                return None
            raw = json.loads(policy_row["data"])
            if "tool_ids" not in raw or raw["tool_ids"] is None:
                return None
            return frozenset(item for item in raw["tool_ids"] if isinstance(item, str) and item)
        except Exception:
            return None

    @staticmethod
    def _anchor_findings(diagnostic: dict, excerpts: dict[str, str]) -> dict:
        findings = []
        for finding in diagnostic.get("findings", []):
            snippet = finding.get("evidence", "").strip()
            path = finding.get("path", "")
            source_lines = excerpts.get(path, "").splitlines()
            matches = [line for line, text in enumerate(source_lines, 1) if len(snippet) >= 5 and snippet in text]
            if not matches:
                decoded = re.sub(r"(?i)&(?:amp;)*#(?:x0*20|0*32);", " ", snippet).strip()
                if decoded != snippet and len(decoded) >= 5:
                    snippet = decoded
                    matches = [line for line, text in enumerate(source_lines, 1) if snippet in text]
            copy = dict(finding, location_verified=len(matches) == 1)
            if copy["location_verified"]:
                copy["line"] = matches[0]
                copy["evidence"] = snippet
            else:
                copy["path"] = path if path in excerpts else ""
                copy["evidence"] = ""
                copy.pop("line", None)
            findings.append(copy)
        return dict(diagnostic, findings=findings)

    @staticmethod
    def _read_excerpts(
        root,
        manifest: dict[str, str],
        student_request: str = "",
        *,
        prefer_page: bool = False,
        prefer_materials: bool = False,
    ) -> dict[str, str]:
        """读取项目内有限量的 HTML/CSS/JS 与 .txt/.md 文本素材内容，不含二进制与敏感文件。"""
        excerpts: dict[str, str] = {}
        total = 0
        request = student_request.casefold()
        entry_page = None
        if prefer_page:
            pages = (
                rel for rel in manifest
                if rel.lower().endswith((".html", ".htm")) and not is_reference_answer(rel)
            )
            entry_page = min(pages, key=lambda rel: (rel.casefold() != "index.html", rel.count("/"), rel), default=None)

        wants_materials = prefer_materials or ("素材" in request) or (".txt" in request) or (".md" in request)

        def priority(rel: str) -> tuple[int, int, int, int, str]:
            name = rel.rsplit("/", 1)[-1].casefold()
            is_material = name.endswith((".txt", ".md")) or ("素材" in rel)
            return (
                0 if name in request else 1,
                0 if wants_materials and is_material else 1,
                0 if ("问卷" in request or "表单" in request) and ("questionnaire" in name or "register" in name or is_material) else 1,
                0 if rel == entry_page else 1,
                rel,
            )

        for rel in sorted(manifest, key=priority):
            if is_reference_answer(rel):
                continue
            if len(excerpts) >= 8 or total >= 28000:
                break
            lower = rel.lower()
            if not lower.endswith((".html", ".htm", ".css", ".js", ".txt", ".md")):
                continue
            try:
                target = inside(root, rel)
                raw = target.read_bytes()
                if len(raw) > 262144:
                    continue
                text = raw.decode("utf-8-sig")
            except (Fault, OSError, UnicodeDecodeError):
                continue
            if sensitive_kinds(text):
                continue
            snippet = text[:12000]
            if len(text) > 12000:
                snippet = snippet.rsplit("\n", 1)[0] if "\n" in snippet else ""
                snippet += "\n…（已截断）"
            excerpts[rel] = snippet
            total += len(snippet)
        return excerpts

    @staticmethod
    def _collect_truncated_files(
        root: Path, manifest: dict[str, str], excerpts: dict[str, str]
    ) -> list[str]:
        truncated: list[str] = []
        for rel in sorted(manifest):
            if is_reference_answer(rel):
                continue
            if not rel.lower().endswith((".html", ".htm", ".css", ".js", ".txt", ".md")):
                continue
            if rel in excerpts:
                if excerpts[rel].endswith("\n…（已截断）"):
                    truncated.append(rel)
                continue
            try:
                target = inside(root, rel)
                if target.stat().st_size > 262144:
                    truncated.append(rel)
                    continue
                text = target.read_bytes().decode("utf-8-sig")
            except (Fault, OSError, UnicodeDecodeError):
                continue
            if not sensitive_kinds(text):
                truncated.append(rel)
        return truncated

    def _collect_project_assets(
        self,
        project_id: str,
        root: Path,
        manifest: dict[str, str],
        *,
        assignment: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """汇总项目内媒体资源与素材元数据，供素材助手与独立审查使用。"""
        recorded: dict[str, dict[str, Any]] = {}
        list_assets = getattr(self.work, "list_assets", None)
        if callable(list_assets):
            try:
                for item in list_assets(project_id, manifest):
                    recorded[item["path"]] = item
            except Exception:
                recorded = {}
        starter_set = set((assignment or {}).get("starter_files") or ())
        protected_set = set((assignment or {}).get("protected_files") or ())
        items: list[dict[str, Any]] = []
        for rel in sorted(manifest):
            if is_reference_answer(rel):
                continue
            ext = Path(rel).suffix.lower()
            is_media = ext in MEDIA_EXT
            is_text_material = ext == ".txt" or "素材" in rel
            if not is_media and not is_text_material and rel not in recorded:
                continue
            meta = recorded.get(rel)
            if meta:
                source = "imported"
                author = meta.get("author", "unknown")
                lic = meta.get("license", "unknown")
            elif rel in starter_set:
                source = "course_starter"
                author = "course_starter"
                lic = "course_starter"
            else:
                source = "local_file"
                author = "starter_or_local"
                lic = "unknown"
            entry: dict[str, Any] = {
                "path": rel,
                "kind": "media" if is_media else "text_material",
                "source": source,
                "author": author,
                "license": lic,
                "protected": rel in protected_set,
            }
            if meta and meta.get("origin_name"):
                entry["origin_name"] = meta["origin_name"]
            if meta and meta.get("generated"):
                entry["generated"] = meta["generated"]
            try:
                target = inside(root, rel)
                size = target.stat().st_size
                entry["size"] = size
                if ext in _IMAGE_MAGIC_EXT_FORMAT:
                    if size <= 5 * 1024 * 1024:
                        head = target.read_bytes()
                    else:
                        with target.open("rb") as fh:
                            head = fh.read(65536)
                    entry.update(_inspect_image_header(head, ext))
            except (Fault, OSError):
                pass
            items.append(entry)
            if len(items) >= 60:
                break
        return items

    def _collect_vision_attachments(
        self, state: RunState, role_id: str
    ) -> list[dict[str, str]]:
        """在调用模型前临时装载项目图片的 Data URI（绝不落库 state/SQLite）。"""
        tools = self._policy_tools(state)
        if tools is not None and "read_project" not in tools:
            return []
        decisions = state.get("decisions") if isinstance(state.get("decisions"), dict) else {}
        preferred_role = str(decisions.get("preferred_role") or "")
        student_req = str(decisions.get("student_request") or "").strip()
        req_lower = student_req.casefold()
        wants_images = (
            role_id == "asset"
            or preferred_role == "asset"
            or any(
                kw in req_lower
                for kw in (
                    "图片", "图像", "配图", "素材", "画面", "看图",
                    "logo", "bg", "背景图", "插图", "插画",
                    ".png", ".jpg", ".jpeg", ".gif", ".webp",
                )
            )
        )
        if not wants_images:
            return []
        try:
            _, root, manifest, _ = self.work.current(state["project_id"])
        except Fault:
            return []

        image_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
        supported_mimes = {"image/png", "image/jpeg", "image/gif", "image/webp"}
        max_images = 6
        max_single_bytes = 3 * 1024 * 1024
        max_total_bytes = 6 * 1024 * 1024

        def sort_key(rel: str) -> tuple[int, str]:
            name = rel.rsplit("/", 1)[-1].casefold()
            hit = rel.casefold() in req_lower or name in req_lower
            return (0 if hit else 1, rel)

        attachments: list[dict[str, str]] = []
        total_bytes = 0
        for rel in sorted(manifest, key=sort_key):
            if len(attachments) >= max_images:
                break
            if is_reference_answer(rel):
                continue
            ext = Path(rel).suffix.lower()
            if ext not in image_exts:
                continue
            try:
                target = inside(root, rel)
                size = target.stat().st_size
                if size <= 0 or size > max_single_bytes:
                    continue
                if total_bytes + size > max_total_bytes:
                    continue
                raw = target.read_bytes()
            except (Fault, OSError):
                continue
            meta = _inspect_image_header(raw, ext)
            mime = meta.get("mime", "")
            width = meta.get("width", 0)
            height = meta.get("height", 0)
            if mime not in supported_mimes or not (width > 0 and height > 0):
                continue
            total_bytes += len(raw)
            b64 = base64.b64encode(raw).decode("ascii")
            attachments.append(
                {
                    "path": rel,
                    "label": f"{rel} ({meta.get('format', '')} {width}x{height}, {len(raw)} 字节)",
                    "data_url": f"data:{mime};base64,{b64}",
                }
            )
        return attachments

    def _policy_problem(
        self, key: tuple[str, str], code: str, message: str, details: dict[str, Any] | None = None
    ):
        self._policy_errors[key] = {
            "code": code,
            "message": message,
            "details": details or {},
        }
        return None

    def _resolve_policy(self, installation_id: str, assignment_id: str):
        key = (installation_id, assignment_id)
        if key in self._policies:
            return self._policies[key]
        if not installation_id or not assignment_id:
            return self._policy_problem(
                key,
                "POLICY_NOT_CONFIGURED",
                "运行没有绑定课程安装或作业，无法解析策略",
            )
        try:
            assignment_row = self.work.db.execute(
                "SELECT data FROM course_assignments WHERE installation_id=? AND id=?",
                (installation_id, assignment_id),
            ).fetchone()
            if not assignment_row:
                return self._policy_problem(
                    key,
                    "ASSIGNMENT_NOT_FOUND",
                    "课程作业不存在，无法解析策略",
                    {"installation_id": installation_id, "assignment_id": assignment_id},
                )
            assignment = json.loads(assignment_row["data"])
            policy_ids = assignment.get("policy_ids") or []
            if not policy_ids:
                return self._policy_problem(
                    key, "POLICY_NOT_BOUND", "作业没有绑定策略，无法解析权限"
                )
            policy_row = self.work.db.execute(
                "SELECT data FROM course_policies WHERE installation_id=? AND id=?",
                (installation_id, policy_ids[0]),
            ).fetchone()
            if not policy_row:
                return self._policy_problem(
                    key,
                    "POLICY_NOT_FOUND",
                    "作业绑定的策略条目不存在",
                    {"policy_id": policy_ids[0]},
                )
            course_row = self.work.db.execute(
                "SELECT course_version FROM courses WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
            from ..policy import compile_policy

            policy = compile_policy(
                json.loads(policy_row["data"]),
                course_version=course_row["course_version"] if course_row else "",
                protected_files=assignment.get("protected_files") or (),
            )
        except Fault as exc:
            return self._policy_problem(
                key,
                exc.code or "POLICY_NOT_COMPILED",
                f"策略编译失败：{exc.message}",
                exc.details,
            )
        except Exception:
            return self._policy_problem(
                key,
                "POLICY_NOT_COMPILED",
                "策略编译失败：策略数据不可解析或包含不支持的结构",
            )
        self._policies[key] = policy
        self._policy_errors.pop(key, None)
        return policy

    @staticmethod
    def _text(value: Any, name: str, limit: int, *, allow_empty: bool = False) -> str:
        if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value):
            raise Fault("INVALID_PARAMS", f"{name} 必须是限长文本")
        return value

    @staticmethod
    def _decision_value(value: Any) -> Any:
        if isinstance(value, bool) or isinstance(value, (int, float)):
            return value
        if isinstance(value, str) and len(value) <= 2000:
            return value
        raise Fault("INVALID_PARAMS", "决定值必须是短文本或数字")

    @classmethod
    def _decisions(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if not isinstance(value, dict) or len(value) > MAX_DECISIONS:
            raise Fault("INVALID_PARAMS", "decisions 必须是小对象")
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key or len(key) > 96:
                raise Fault("INVALID_PARAMS", "决定ID必须是短文本")
            result[key] = cls._decision_value(item)
        return result

    @staticmethod
    def _map_fault(code: str) -> str:
        return FAULT_REASONS.get(code, "internal_error")
