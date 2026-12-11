"""恢复与幂等核对。

恢复顺序（任何一步失败都不得重放副作用）：
1. 运行当前状态：只处理 queued/running/validating/applying 的残留运行；
2. ``policy_hash``：运行记录、提案、策略快照必须一致；
3. 提案 ``base_revision``：必须等于运行基线；
4. 实际文件 hash：只有与 operation.after_manifest 完全一致才认为已提交。

``Workspace.recover`` 负责把 prepared 操作回滚；本模块只读操作日志，
从不重新调用 ``mutate``。
"""
from __future__ import annotations

import json
from typing import Any

from .apply import operation_id_for, operation_paths

STALE_STATUSES = ("queued", "running", "validating", "applying")


def _operation(service, operation_id: str | None):
    if not operation_id:
        return None
    return service.work.db.execute(
        "SELECT * FROM operations WHERE id=?", (operation_id,)
    ).fetchone()


def _actual_manifest(service, project_id: str) -> dict[str, str] | None:
    try:
        _, root = service.work.project(project_id, True)
        return service.work.scan(root)
    except Exception:
        return None


def _committed_matches(service, project_id: str, operation) -> bool:
    if not operation or operation["state"] != "committed":
        return False
    try:
        expected = json.loads(operation["after_manifest"])
    except (TypeError, ValueError):
        return False
    actual = _actual_manifest(service, project_id)
    return actual is not None and dict(sorted(actual.items())) == dict(sorted(expected.items()))


def _result_from_operation(operation) -> dict[str, Any]:
    if not operation or not operation["result"]:
        return {}
    try:
        return json.loads(operation["result"])
    except (TypeError, ValueError):
        return {}


def _recover_one(service, row) -> None:
    run_id = row["run_id"]
    status = row["status"]

    if status != "applying":
        service._recover_set(
            run_id,
            "interrupted",
            "interrupted",
            row["step"] or status,
            output={"message": "上次运行在完成前中止，未重放任何模型或写入副作用"},
        )
        return

    proposal = service.staging.for_run(run_id)
    if proposal is None:
        service._recover_set(
            run_id, "interrupted", "interrupted", "transactional_apply",
            output={"message": "运行中断且找不到提案，未写入任何文件"},
        )
        return

    # 2 policy_hash
    if proposal.policy_hash != row["policy_hash"]:
        service._recover_set(
            run_id, "interrupted", "policy_denied", "transactional_apply",
            output={"message": "恢复时策略指纹不一致，禁止重放", "policy_hash": row["policy_hash"]},
        )
        return

    # 3 base_revision
    if proposal.base_revision != row["base_revision"]:
        service._recover_set(
            run_id, "interrupted", "revision_conflict", "transactional_apply",
            output={"message": "恢复时提案基线与运行基线不一致，禁止重放"},
        )
        return

    operation_id = proposal.operation_id or operation_id_for(run_id, proposal.proposal_id)
    operation = _operation(service, operation_id)

    # 已应用但进程在更新 run 前崩溃：operation 已 committed 且文件一致 → 视为完成。
    if operation and operation["state"] == "committed":
        if not _committed_matches(service, row["project_id"], operation):
            service._recover_set(
                run_id, "interrupted", "revision_conflict", "transactional_apply",
                output={
                    "message": "操作日志显示已提交，但实际文件 hash 不一致；未覆盖任何文件",
                    "operation_id": operation_id,
                },
            )
            return
        result = _result_from_operation(operation)
        result.setdefault("proposal_id", proposal.proposal_id)
        result.setdefault("paths", operation_paths(operation))
        result["idempotent"] = True
        service.staging.mark_applied(
            proposal.proposal_id,
            operation_id,
            revision=result.get("revision"),
            result=result,
        )
        service._recover_set(run_id, "completed", None, "finish", output=result)
        return

    # prepared：若 Workspace 尚未回滚，也不得在此重放；交给 Workspace.recover。
    service._recover_set(
        run_id, "interrupted", "interrupted", "transactional_apply",
        output={
            "message": "上次应用未提交，已停止重放；项目文件由工作区恢复流程回滚",
            "operation_id": operation_id,
            "operation_state": operation["state"] if operation else None,
        },
    )


def recover(service) -> list[str]:
    """扫描残留运行并收敛状态。返回被处理的 run_id 列表。"""
    placeholders = ",".join("?" for _ in STALE_STATUSES)
    rows = service.work.db.execute(
        f"SELECT * FROM runs WHERE status IN ({placeholders})", STALE_STATUSES
    ).fetchall()
    touched: list[str] = []
    for row in rows:
        try:
            _recover_one(service, row)
        except Exception:
            try:
                service._recover_set(
                    row["run_id"], "interrupted", "internal_error", row["step"] or "recover",
                    output={"message": "恢复检查异常，已停止重放"},
                )
            except Exception:
                pass
        touched.append(row["run_id"])
    return touched
