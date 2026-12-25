"""提案应用事务。

顺序严格为：确认票据 → policy_hash/base_revision 核对 → 二次裁决 → 幂等写入
→ 独立校验 revision 与文件 hash。任何一步不一致都不写文件。

幂等键由 ``run_id + proposal_id`` 派生，写入统一走 ``Workspace.mutate``，
复用其 operations 日志与崩溃恢复，不另写文件写入逻辑。
"""
from __future__ import annotations

from difflib import SequenceMatcher
import hashlib
import hmac
import json
from typing import Any

from ..protocol import Fault
from ..workspace import digest
from .review import build_review

APPLY_KIND = "ai.patch"


class ApplyDenied(Exception):
    """应用被拒绝（策略/基线/恢复状态）。service 会转为对应可机读原因。"""

    def __init__(self, reason: str, message: str, details: dict[str, Any] | None = None):
        self.reason = reason
        self.message = message
        self.details = details or {}
        super().__init__(message)


def operation_id_for(run_id: str, proposal_id: str) -> str:
    raw = f"{run_id}:{proposal_id}".encode()
    return "ai-" + hashlib.sha256(raw).hexdigest()[:40]


def confirm_token_for(work, run_id: str, proposal_id: str, base_revision: str) -> str:
    key = str(getattr(work, "database_id", "")).encode()
    message = f"{run_id}:{proposal_id}:{base_revision}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:32]


def verify_token(work, run_id: str, proposal_id: str, base_revision: str, token: str) -> None:
    expected = confirm_token_for(work, run_id, proposal_id, base_revision)
    if not isinstance(token, str) or not hmac.compare_digest(token, expected):
        raise Fault("CONFIRMATION_REQUIRED", "应用票据无效；请重新查看提案后再确认")


def existing_result(service, proposal) -> dict[str, Any] | None:
    """已提交的提案读取既有结果，绝不重复写入。"""
    if proposal.result is not None:
        result = dict(proposal.result)
        result.setdefault("proposal_id", proposal.proposal_id)
        result.setdefault("paths", sorted(proposal.changes))
        if proposal.applied_revision:
            result.setdefault("revision", proposal.applied_revision)
        result["idempotent"] = True
        return result
    if not proposal.operation_id:
        return None
    row = service.work.db.execute(
        "SELECT * FROM operations WHERE id=?", (proposal.operation_id,)
    ).fetchone()
    if not row or row["state"] != "committed" or not row["result"]:
        return None
    result = json.loads(row["result"])
    result.setdefault("proposal_id", proposal.proposal_id)
    result.setdefault("paths", operation_paths(row))
    result["idempotent"] = True
    return result


def operation_paths(operation) -> list[str]:
    before = json.loads(operation['before_manifest'])
    after = json.loads(operation['after_manifest'])
    return sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))


def _payload(run_id: str, proposal, changes, decisions) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "proposal_id": proposal.proposal_id,
        "policy_hash": proposal.policy_hash,
        "changes": {
            path: None if data is None else digest(data)
            for path, data in sorted(changes.items())
        },
        'review_decisions': decisions,
    }


def _verify_written(work, project_id: str, changes: dict[str, bytes | None], revision: str) -> None:
    listing = work.files(project_id)
    actual = {item["path"]: item["hash"] for item in listing["files"]}
    for path, data in changes.items():
        if data is None:
            if path in actual:
                raise ApplyDenied("verify_failed", f"删除后文件仍存在: {path}", {"path": path})
        elif actual.get(path) != digest(data):
            raise ApplyDenied("verify_failed", f"写入后文件 hash 不一致: {path}", {"path": path})
    if listing["revision"] != revision:
        raise ApplyDenied(
            "revision_conflict",
            "写入后项目 revision 与操作结果不一致，可能发生外部修改",
            {"expected": revision, "actual": listing["revision"]},
        )


def inserted_characters(before: str, after: str) -> int:
    # Line matching limits work on large files. Within changed blocks exclude identical edges.
    old_lines, new_lines = before.splitlines(keepends=True), after.splitlines(keepends=True)
    total = 0
    for tag, a, b, c, d in SequenceMatcher(None, old_lines, new_lines).get_opcodes():
        if tag in {"equal", "delete"}:
            continue
        old, new = "".join(old_lines[a:b]), "".join(new_lines[c:d])
        prefix = 0
        while prefix < min(len(old), len(new)) and old[prefix] == new[prefix]:
            prefix += 1
        suffix = 0
        while suffix < min(len(old), len(new)) - prefix and old[-1-suffix] == new[-1-suffix]:
            suffix += 1
        total += len(new) - prefix - suffix
    return total


def perform_apply(service, state: dict[str, Any]) -> dict[str, Any]:
    """执行应用节点。返回结果字典；拒绝时抛 ApplyDenied。"""
    work = service.work
    run_id = state["run_id"]
    proposal_id = state.get("proposal_id")
    if not proposal_id:
        raise ApplyDenied("schema_invalid", "运行没有可应用的提案")
    proposal = service.staging.get(proposal_id)
    if proposal.run_id != run_id:
        raise Fault("INVALID_PARAMS", "提案不属于当前运行")
    if proposal.discarded_at is not None:
        raise ApplyDenied("interrupted", "提案已随运行取消作废，不能应用")

    # 已应用：重复调用直接返回既有结果（恢复与幂等共用）。
    if proposal.applied_at is not None:
        result = existing_result(service, proposal)
        if result is None:
            result = {"proposal_id": proposal.proposal_id, "revision": proposal.applied_revision or state.get("base_revision"), "idempotent": True}
        return result

    # policy_hash 与 base_revision 必须与运行记录一致。
    if state.get("policy_hash") != proposal.policy_hash:
        raise ApplyDenied("policy_denied", "运行策略指纹与提案不一致，禁止应用")
    if proposal.base_revision != state.get("base_revision"):
        raise ApplyDenied("revision_conflict", "提案基线落后于当前运行基线，禁止覆盖")

    # 二次裁决：应用前重新走完整 change_set 判定，并确认编译策略未变化。
    policy = service._policy_for(state)
    if getattr(policy, "hash", "") != proposal.policy_hash:
        raise ApplyDenied(
            "policy_denied",
            "编译策略在提案生成后发生变化，禁止应用",
            {"proposal_policy_hash": proposal.policy_hash, "current_policy_hash": getattr(policy, "hash", "")},
        )
    decisions = state.get('review_decisions')
    changes = proposal.changes
    if decisions is not None:
        try:
            changes = build_review(work, state['project_id'], proposal, policy).select(decisions)
        except Fault as exc:
            reason = 'revision_conflict' if exc.code == 'REVISION_CONFLICT' else 'policy_denied'
            raise ApplyDenied(reason, exc.message) from exc
    verdict = policy.judge_change_set(changes)
    if verdict.blocked:
        raise ApplyDenied(
            "policy_denied",
            "应用前二次裁决未通过，未写入任何文件",
            {"verdict": verdict.as_dict()},
        )

    try:
        _, _, before_manifest, current_revision = work.current(state["project_id"])
    except Fault as exc:
        raise ApplyDenied("scope_denied", exc.message, {"code": exc.code}) from None
    if current_revision != proposal.base_revision:
        raise ApplyDenied(
            "revision_conflict",
            "项目文件在提案生成后发生变化，未覆盖任何文件",
            {"base_revision": proposal.base_revision, "current_revision": current_revision},
        )

    if not changes:
        # The review is complete, but there is no project write or snapshot.
        _verify_written(work, state["project_id"], {}, current_revision)
        retained = {
            "proposal_id": proposal.proposal_id,
            "operation_id": None,
            "revision": current_revision,
            "safety_snapshot_id": None,
            "paths": [],
            "file_hashes": {},
            "idempotent": False,
        }
        service.staging.mark_applied(
            proposal.proposal_id, None, revision=current_revision, result=retained
        )
        return retained

    operation_id = operation_id_for(run_id, proposal.proposal_id)
    existing = work.db.execute("SELECT * FROM operations WHERE id=?", (operation_id,)).fetchone()
    if existing:
        if existing["state"] == "committed" and existing["result"]:
            result = json.loads(existing["result"])
            result.setdefault("proposal_id", proposal.proposal_id)
            result.setdefault("paths", operation_paths(existing))
            result["idempotent"] = True
            service.staging.mark_applied(
                proposal.proposal_id,
                operation_id,
                revision=result.get("revision"),
                result=result,
            )
            return result
        raise ApplyDenied(
            "interrupted",
            "检测到同一操作的历史未提交记录，恢复流程不会盲目重放；请重新生成提案",
            {"operation_id": operation_id, "state": existing["state"]},
        )

    result = work.mutate(
        state["project_id"],
        proposal.base_revision,
        changes,
        operation_id,
        APPLY_KIND,
        _payload(run_id, proposal, changes, decisions),
    )
    revision = result.get("revision", "")
    _verify_written(work, state["project_id"], changes, revision)
    applied = {
        "proposal_id": proposal.proposal_id,
        "operation_id": operation_id,
        "revision": revision,
        "safety_snapshot_id": result.get("safety_snapshot_id"),
        "paths": sorted(changes),
        "ai_inserted_chars": sum(
            inserted_characters(work.blob(before_manifest[path]).decode("utf-8-sig", errors="replace") if path in before_manifest else "",
                                data.decode("utf-8-sig", errors="replace"))
            for path, data in changes.items() if data is not None and path.lower().endswith((".html", ".htm", ".css", ".js"))
        ),
        'file_hashes': {path: digest(data) if data is not None else None for path, data in changes.items()},
        "idempotent": False,
    }
    service.staging.mark_applied(
        proposal.proposal_id, operation_id, revision=revision, result=applied
    )
    return applied
