"""提案暂存区（staging）。

提案只落在 ``proposals`` 表与内存对象中，绝不直接写项目文件。真正的写入只能
经过 ``apply.py`` 的二次裁决与 ``Workspace.mutate``。``changes`` 用 base64 存储，
因为 SQLite TEXT 列不接受任意字节。
"""
from __future__ import annotations

import base64
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any, Mapping

from ..protocol import Fault


def encode_changes(changes: Mapping[str, bytes | None]) -> dict[str, str | None]:
    encoded: dict[str, str | None] = {}
    for path, data in changes.items():
        if not isinstance(path, str) or not path:
            raise Fault("INVALID_PARAMS", "提案路径必须是非空文本")
        if data is None:
            encoded[path] = None
        elif isinstance(data, (bytes, bytearray)):
            encoded[path] = base64.b64encode(bytes(data)).decode("ascii")
        else:
            raise Fault("INVALID_PARAMS", "提案内容必须是 bytes 或 None")
    return encoded


def decode_changes(encoded: Mapping[str, Any] | None) -> dict[str, bytes | None]:
    decoded: dict[str, bytes | None] = {}
    for path, value in (encoded or {}).items():
        if value is None:
            decoded[path] = None
        else:
            decoded[path] = base64.b64decode(str(value).encode("ascii"), validate=True)
    return decoded


@dataclass
class Proposal:
    proposal_id: str
    run_id: str
    base_revision: str
    changes: dict[str, bytes | None]
    verdict: dict[str, Any]
    policy_hash: str
    created_at: float
    applied_at: float | None = None
    operation_id: str | None = None
    applied_revision: str | None = None
    result: dict[str, Any] | None = None
    discarded_at: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "run_id": self.run_id,
            "base_revision": self.base_revision,
            "changes": {path: None if data is None else data for path, data in self.changes.items()},
            "verdict": dict(self.verdict),
            "policy_hash": self.policy_hash,
            "created_at": self.created_at,
            "applied_at": self.applied_at,
            "operation_id": self.operation_id,
            "applied_revision": self.applied_revision,
            "result": self.result,
            "discarded_at": self.discarded_at,
        }

    def summary(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "run_id": self.run_id,
            "base_revision": self.base_revision,
            "policy_hash": self.policy_hash,
            "created_at": self.created_at,
            "applied_at": self.applied_at,
            "operation_id": self.operation_id,
            "applied_revision": self.applied_revision,
            "discarded_at": self.discarded_at,
            "verdict": dict(self.verdict),
            "paths": [
                {"path": path, "kind": "delete" if data is None else "write", "bytes": 0 if data is None else len(data)}
                for path, data in sorted(self.changes.items())
            ],
        }


class Staging:
    """SQLite 支撑的提案暂存区。同一进程内保留对象缓存以便重复读取 diff。"""

    def __init__(self, work):
        self.work = work
        self.db = work.db
        self._cache: dict[str, Proposal] = {}

    # ------------------------------------------------------------------ 写入
    def create(
        self,
        *,
        run_id: str,
        base_revision: str,
        changes: Mapping[str, bytes | None],
        verdict: Mapping[str, Any],
        policy_hash: str,
        operation_id: str | None = None,
    ) -> Proposal:
        if not changes:
            raise Fault("INVALID_PARAMS", "空提案不能进入暂存区")
        proposal_id = uuid.uuid4().hex
        now = time.time()
        encoded = encode_changes(changes)
        self.db.execute(
            "INSERT INTO proposals(proposal_id,run_id,base_revision,changes,verdict,policy_hash,created_at,applied_at,operation_id) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                proposal_id,
                run_id,
                base_revision,
                json.dumps(encoded, ensure_ascii=False, sort_keys=True),
                json.dumps(dict(verdict), ensure_ascii=False, sort_keys=True),
                policy_hash,
                now,
                None,
                operation_id,
            ),
        )
        self.db.commit()
        proposal = Proposal(
            proposal_id=proposal_id,
            run_id=run_id,
            base_revision=base_revision,
            changes=dict(changes),
            verdict=dict(verdict),
            policy_hash=policy_hash,
            created_at=now,
            applied_at=None,
            operation_id=operation_id,
            applied_revision=None,
            result=None,
            discarded_at=None,
        )
        self._cache[proposal_id] = proposal
        return proposal

    # ------------------------------------------------------------------ 读取
    def get(self, proposal_id: str) -> Proposal:
        if not isinstance(proposal_id, str) or not proposal_id:
            raise Fault("INVALID_PARAMS", "proposal_id 必须是文本")
        cached = self._cache.get(proposal_id)
        if cached is not None:
            return cached
        row = self.db.execute("SELECT * FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
        if not row:
            raise Fault("PROPOSAL_NOT_FOUND", "提案不存在或已过期")
        proposal = Proposal(
            proposal_id=row["proposal_id"],
            run_id=row["run_id"],
            base_revision=row["base_revision"],
            changes=decode_changes(json.loads(row["changes"])),
            verdict=json.loads(row["verdict"]),
            policy_hash=row["policy_hash"],
            created_at=row["created_at"],
            applied_at=row["applied_at"],
            operation_id=row["operation_id"],
            applied_revision=row["applied_revision"],
            result=json.loads(row["result"]) if row["result"] else None,
            discarded_at=row["discarded_at"],
        )
        self._cache[proposal_id] = proposal
        return proposal

    def for_run(self, run_id: str) -> Proposal | None:
        row = self.db.execute(
            "SELECT proposal_id FROM proposals WHERE run_id=? ORDER BY created_at DESC LIMIT 1",
            (run_id,),
        ).fetchone()
        return self.get(row["proposal_id"]) if row else None

    # ------------------------------------------------------------------ 状态
    def mark_applied(
        self,
        proposal_id: str,
        operation_id: str | None,
        *,
        revision: str | None = None,
        result: dict[str, Any] | None = None,
    ) -> Proposal:
        proposal = self.get(proposal_id)
        now = time.time() if proposal.applied_at is None else proposal.applied_at
        self.db.execute(
            "UPDATE proposals SET applied_at=COALESCE(applied_at,?), operation_id=?, "
            "applied_revision=COALESCE(?,applied_revision), result=COALESCE(?,result) WHERE proposal_id=?",
            (
                now,
                operation_id,
                revision,
                json.dumps(_jsonable(result), ensure_ascii=False) if result is not None else None,
                proposal_id,
            ),
        )
        self.db.commit()
        proposal.applied_at = proposal.applied_at or now
        proposal.operation_id = operation_id
        if revision is not None:
            proposal.applied_revision = revision
        if result is not None:
            proposal.result = dict(result)
        return proposal

    def discard_for_run(self, run_id: str) -> list[str]:
        """取消时软删除未应用提案：写 discarded_at，保留审计链。"""
        rows = self.db.execute(
            "SELECT proposal_id FROM proposals WHERE run_id=? AND applied_at IS NULL AND discarded_at IS NULL",
            (run_id,),
        ).fetchall()
        if not rows:
            return []
        now = time.time()
        ids = [row["proposal_id"] for row in rows]
        for proposal_id in ids:
            self.db.execute(
                "UPDATE proposals SET discarded_at=? WHERE proposal_id=? AND discarded_at IS NULL",
                (now, proposal_id),
            )
            cached = self._cache.get(proposal_id)
            if cached is not None:
                cached.discarded_at = now
        self.db.commit()
        return ids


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
