"""P6 学习证据归因与可撤销记忆管理。

严格遵守验收边界：
- MEM-01 错误归因：``actor`` 为 ``agent``/``environment``/``template`` 的失败事件绝不记为学生薄弱点。
- MEM-02 掌握证据：``assistance_level == "full_generation"``（AI 完整生成并应用成功）绝不直接把
  ``learning_state`` 升为 ``independent`` 或 ``transfer_verified``，最高仅记为 ``with_hint``。
- MEM-03 删除与禁用：删除学习证据/记忆候选/掌握状态时同步清理摘要与 ``runs`` 上下文缓存
  （``context.memory_hints``），绝不从历史记录或 checkpoint 复活；关闭记忆开关后停止新增跨任务画像。
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from .protocol import Fault

ACTORS = frozenset({"student", "agent", "template", "environment"})
ASSISTANCE_LEVELS = frozenset({"independent", "hint", "partial_generation", "full_generation"})
STATE_VALUES = frozenset({"unobserved", "needs_practice", "with_hint", "independent", "transfer_verified"})
CANDIDATE_STATUSES = frozenset({"pending", "confirmed", "rejected"})
DEFAULT_PROFILE = "default"
RETENTION_NOTICE = (
    "删除学习记忆仅清除学习证据、画像候选、掌握状态与历史运行中的记忆提示缓存；"
    "项目代码文件、本地快照、课程包与系统密钥配置保持保留。"
)


class MemoryStore:
    def __init__(self, work):
        self.work = work
        self.db = work.db

    def _ensure_profile(self, profile_id: str = DEFAULT_PROFILE) -> None:
        if not isinstance(profile_id, str) or not profile_id or len(profile_id) > 64:
            raise Fault("INVALID_PARAMS", "profile_id 不合法")
        self.db.execute(
            "INSERT OR IGNORE INTO profiles(profile_id,display_name,preferences,memory_enabled,updated_at) "
            "VALUES(?,?,?,?,?)",
            (profile_id, "本地学习者", "{}", 1, time.time()),
        )
        self.db.commit()

    def is_enabled(self, profile_id: str = DEFAULT_PROFILE) -> bool:
        self._ensure_profile(profile_id)
        row = self.db.execute(
            "SELECT memory_enabled FROM profiles WHERE profile_id=?", (profile_id,)
        ).fetchone()
        return bool(row["memory_enabled"]) if row else True

    def set_enabled(self, enabled: bool, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        if type(enabled) is not bool:
            raise Fault("INVALID_PARAMS", "enabled 必须是布尔值")
        self._ensure_profile(profile_id)
        self.db.execute(
            "UPDATE profiles SET memory_enabled=?, updated_at=? WHERE profile_id=?",
            (1 if enabled else 0, time.time(), profile_id),
        )
        self.db.commit()
        return {"profile_id": profile_id, "memory_enabled": enabled}

    def record_evidence(
        self,
        *,
        project_id: str,
        knowledge_id: str,
        actor: str,
        assistance_level: str,
        observation: str,
        outcome: str = "observed",
        run_id: str | None = None,
        source_ref: str = "",
        profile_id: str = DEFAULT_PROFILE,
    ) -> dict[str, Any]:
        """记录一条结构化学习证据，并按 MEM-01 / MEM-02 规则更新候选与状态。"""
        if actor not in ACTORS:
            raise Fault("INVALID_PARAMS", f"不支持的 actor: {actor}")
        if assistance_level not in ASSISTANCE_LEVELS:
            raise Fault("INVALID_PARAMS", f"不支持的 assistance_level: {assistance_level}")
        if not isinstance(knowledge_id, str) or not knowledge_id or len(knowledge_id) > 128:
            raise Fault("INVALID_PARAMS", "knowledge_id 必须是限长文本")
        if not isinstance(observation, str) or not observation:
            raise Fault("INVALID_PARAMS", "observation 不能为空")

        enabled = self.is_enabled(profile_id)
        evidence_id = uuid.uuid4().hex
        now = time.time()
        self.db.execute(
            "INSERT INTO learning_evidence(id,profile_id,project_id,run_id,knowledge_id,actor,"
            "assistance_level,observation,source_ref,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                evidence_id,
                profile_id,
                project_id,
                run_id,
                knowledge_id,
                actor,
                assistance_level,
                observation[:1000],
                source_ref[:500],
                now,
            ),
        )
        self.db.commit()

        # 关闭记忆后不新增跨任务画像候选或提升状态（仍保留本条运行审计证据）。
        if not enabled:
            return {"evidence_id": evidence_id, "memory_enabled": False, "candidate_created": False}

        # MEM-01：非学生错误（agent/environment/template）绝不计为学生薄弱点，也不改变学生掌握状态。
        if actor != "student":
            return {
                "evidence_id": evidence_id,
                "memory_enabled": True,
                "candidate_created": False,
                "attributed_to": actor,
            }

        # MEM-02：独立成功 vs 提示/完整生成。
        if outcome == "success":
            self._apply_student_success(profile_id, knowledge_id, assistance_level, evidence_id, now)
            return {"evidence_id": evidence_id, "memory_enabled": True, "candidate_created": False}

        candidate_created = False
        if outcome == "error":
            candidate_created = self._maybe_create_weakness_candidate(
                profile_id, knowledge_id, evidence_id, observation, now
            )
        return {"evidence_id": evidence_id, "memory_enabled": True, "candidate_created": candidate_created}

    def _apply_student_success(
        self, profile_id: str, knowledge_id: str, assistance_level: str, evidence_id: str, now: float
    ) -> None:
        row = self.db.execute(
            "SELECT status, evidence_ids FROM learning_state WHERE profile_id=? AND knowledge_id=?",
            (profile_id, knowledge_id),
        ).fetchone()
        current = row["status"] if row else "unobserved"
        ev_ids = json.loads(row["evidence_ids"]) if row and row["evidence_ids"] else []
        if evidence_id not in ev_ids:
            ev_ids.append(evidence_id)

        if assistance_level == "independent":
            next_status = "transfer_verified" if current == "independent" else "independent"
            # 最近独立成功可降低旧薄弱点候选的权重/待练状态。
            self.db.execute(
                "UPDATE memory_candidates SET confidence='attenuated', updated_at=? "
                "WHERE profile_id=? AND knowledge_id=? AND status IN ('pending','confirmed')",
                (now, profile_id, knowledge_id),
            )
        else:
            # full_generation / partial_generation / hint：绝不自动升级为 independent。
            rank = {"unobserved": 0, "needs_practice": 1, "with_hint": 2, "independent": 3, "transfer_verified": 4}
            next_status = current if rank.get(current, 0) >= rank["with_hint"] else "with_hint"

        self.db.execute(
            "INSERT INTO learning_state(profile_id,knowledge_id,status,evidence_ids,updated_at) "
            "VALUES(?,?,?,?,?) ON CONFLICT(profile_id,knowledge_id) DO UPDATE SET "
            "status=excluded.status, evidence_ids=excluded.evidence_ids, updated_at=excluded.updated_at",
            (profile_id, knowledge_id, next_status, json.dumps(ev_ids[-30:]), now),
        )
        self.db.commit()

    def _maybe_create_weakness_candidate(
        self, profile_id: str, knowledge_id: str, evidence_id: str, observation: str, now: float
    ) -> bool:
        """只有同一知识点在至少两个不同任务/运行中出现学生自身错误时才生成候选。"""
        rows = self.db.execute(
            "SELECT id, project_id, run_id FROM learning_evidence "
            "WHERE profile_id=? AND knowledge_id=? AND actor='student' ORDER BY created_at DESC LIMIT 20",
            (profile_id, knowledge_id),
        ).fetchall()
        distinct_tasks = {row["run_id"] or row["project_id"] or row["id"] for row in rows}
        if len(distinct_tasks) < 2:
            return False

        existing = self.db.execute(
            "SELECT id, evidence_ids FROM memory_candidates "
            "WHERE profile_id=? AND knowledge_id=? AND status IN ('pending','confirmed') LIMIT 1",
            (profile_id, knowledge_id),
        ).fetchone()
        if existing:
            ids = json.loads(existing["evidence_ids"]) if existing["evidence_ids"] else []
            if evidence_id not in ids:
                ids.append(evidence_id)
            self.db.execute(
                "UPDATE memory_candidates SET evidence_ids=?, confidence='recurring', updated_at=? WHERE id=?",
                (json.dumps(ids[-20:]), now, existing["id"]),
            )
            self.db.commit()
            return False

        cand_id = uuid.uuid4().hex
        claim = f"在 {knowledge_id} 上多次独立练习出现偏差：{observation[:160]}"
        ev_list = [row["id"] for row in rows[:5]]
        self.db.execute(
            "INSERT INTO memory_candidates(id,profile_id,evidence_ids,claim,knowledge_id,confidence,status,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (cand_id, profile_id, json.dumps(ev_list), claim, knowledge_id, "recurring", "pending", now),
        )
        state_row = self.db.execute(
            "SELECT status FROM learning_state WHERE profile_id=? AND knowledge_id=?",
            (profile_id, knowledge_id),
        ).fetchone()
        if not state_row or state_row["status"] == "unobserved":
            self.db.execute(
                "INSERT INTO learning_state(profile_id,knowledge_id,status,evidence_ids,updated_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(profile_id,knowledge_id) DO NOTHING",
                (profile_id, knowledge_id, "needs_practice", json.dumps(ev_list), now),
            )
        self.db.commit()
        return True

    def list_all(self, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        self._ensure_profile(profile_id)
        enabled = self.is_enabled(profile_id)
        ev_rows = self.db.execute(
            "SELECT * FROM learning_evidence WHERE profile_id=? ORDER BY created_at DESC LIMIT 200",
            (profile_id,),
        ).fetchall()
        cand_rows = self.db.execute(
            "SELECT * FROM memory_candidates WHERE profile_id=? ORDER BY updated_at DESC LIMIT 100",
            (profile_id,),
        ).fetchall()
        state_rows = self.db.execute(
            "SELECT * FROM learning_state WHERE profile_id=? ORDER BY knowledge_id",
            (profile_id,),
        ).fetchall()
        return {
            "profile_id": profile_id,
            "memory_enabled": enabled,
            "retention_notice": RETENTION_NOTICE,
            "evidence": [dict(row) for row in ev_rows],
            "candidates": [
                {**dict(row), "evidence_ids": json.loads(row["evidence_ids"]) if row["evidence_ids"] else []}
                for row in cand_rows
            ],
            "learning_state": [
                {**dict(row), "evidence_ids": json.loads(row["evidence_ids"]) if row["evidence_ids"] else []}
                for row in state_rows
            ],
        }

    def confirm_candidate(self, candidate_id: str, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        return self._set_candidate_status(candidate_id, "confirmed", profile_id)

    def reject_candidate(self, candidate_id: str, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        return self._set_candidate_status(candidate_id, "rejected", profile_id)

    def edit_candidate(self, candidate_id: str, claim: str, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        if not isinstance(claim, str) or not claim.strip() or len(claim) > 500:
            raise Fault("INVALID_PARAMS", "claim 必须是 1-500 字符的说明文本")
        cur = self.db.execute(
            "UPDATE memory_candidates SET claim=?, updated_at=? WHERE id=? AND profile_id=?",
            (claim.strip(), time.time(), candidate_id, profile_id),
        )
        if cur.rowcount == 0:
            raise Fault("MEMORY_NOT_FOUND", "学习记忆候选不存在")
        self.db.commit()
        return {"candidate_id": candidate_id, "claim": claim.strip()}

    def _set_candidate_status(self, candidate_id: str, status: str, profile_id: str) -> dict[str, Any]:
        if status not in CANDIDATE_STATUSES:
            raise Fault("INVALID_PARAMS", "非法候选状态")
        cur = self.db.execute(
            "UPDATE memory_candidates SET status=?, updated_at=? WHERE id=? AND profile_id=?",
            (status, time.time(), candidate_id, profile_id),
        )
        if cur.rowcount == 0:
            raise Fault("MEMORY_NOT_FOUND", "学习记忆候选不存在")
        self.db.commit()
        return {"candidate_id": candidate_id, "status": status}

    def set_learning_state(
        self, knowledge_id: str, status: str, profile_id: str = DEFAULT_PROFILE
    ) -> dict[str, Any]:
        if not isinstance(knowledge_id, str) or not knowledge_id or len(knowledge_id) > 128:
            raise Fault("INVALID_PARAMS", "knowledge_id 不合法")
        if status not in STATE_VALUES:
            raise Fault("INVALID_PARAMS", f"掌握状态必须是 {sorted(STATE_VALUES)}")
        self._ensure_profile(profile_id)
        now = time.time()
        self.db.execute(
            "INSERT INTO learning_state(profile_id,knowledge_id,status,evidence_ids,updated_at) "
            "VALUES(?,?,?,?,?) ON CONFLICT(profile_id,knowledge_id) DO UPDATE SET "
            "status=excluded.status, updated_at=excluded.updated_at",
            (profile_id, knowledge_id, status, "[]", now),
        )
        self.db.commit()
        return {"knowledge_id": knowledge_id, "status": status}

    def delete_item(
        self, kind: str, target_id: str, profile_id: str = DEFAULT_PROFILE
    ) -> dict[str, Any]:
        """删除单条学习记忆并清理运行上下文中的关联摘要，防止从 checkpoint 复活。"""
        if kind == "evidence":
            cur = self.db.execute(
                "DELETE FROM learning_evidence WHERE id=? AND profile_id=?", (target_id, profile_id)
            )
            # 从候选的 evidence_ids 中移除被删证据
            for row in self.db.execute(
                "SELECT id, evidence_ids FROM memory_candidates WHERE profile_id=?", (profile_id,)
            ).fetchall():
                ids = json.loads(row["evidence_ids"]) if row["evidence_ids"] else []
                if target_id in ids:
                    remaining = [item for item in ids if item != target_id]
                    if not remaining:
                        self.db.execute("DELETE FROM memory_candidates WHERE id=?", (row["id"],))
                    else:
                        self.db.execute(
                            "UPDATE memory_candidates SET evidence_ids=? WHERE id=?",
                            (json.dumps(remaining), row["id"]),
                        )
            knowledge_id = None
        elif kind == "candidate":
            row = self.db.execute(
                "SELECT knowledge_id FROM memory_candidates WHERE id=? AND profile_id=?",
                (target_id, profile_id),
            ).fetchone()
            knowledge_id = row["knowledge_id"] if row else None
            cur = self.db.execute(
                "DELETE FROM memory_candidates WHERE id=? AND profile_id=?", (target_id, profile_id)
            )
        elif kind == "state":
            knowledge_id = target_id
            cur = self.db.execute(
                "DELETE FROM learning_state WHERE knowledge_id=? AND profile_id=?",
                (target_id, profile_id),
            )
        else:
            raise Fault("INVALID_PARAMS", "kind 必须是 evidence/candidate/state")

        if cur.rowcount == 0:
            raise Fault("MEMORY_NOT_FOUND", "要删除的学习记忆条目不存在")
        self.db.commit()
        purged = self._purge_run_memory_cache(knowledge_id)
        return {"deleted": True, "kind": kind, "id": target_id, "purged_runs": purged}

    def reset_all(self, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        """清空全部学习证据、记忆候选与掌握状态，同时抹除历史 run 中的记忆缓存。"""
        self._ensure_profile(profile_id)
        self.db.execute("DELETE FROM learning_evidence WHERE profile_id=?", (profile_id,))
        self.db.execute("DELETE FROM memory_candidates WHERE profile_id=?", (profile_id,))
        self.db.execute("DELETE FROM learning_state WHERE profile_id=?", (profile_id,))
        self.db.commit()
        purged = self._purge_run_memory_cache(None)
        return {
            "reset": True,
            "profile_id": profile_id,
            "purged_runs": purged,
            "retention_notice": RETENTION_NOTICE,
        }

    def _purge_run_memory_cache(self, knowledge_id: str | None) -> int:
        """MEM-03：清除 runs.result 中缓存的 memory_hints，避免重启/恢复后从 checkpoint 复活。"""
        rows = self.db.execute("SELECT run_id, result FROM runs WHERE result IS NOT NULL AND result != ''").fetchall()
        touched = 0
        for row in rows:
            try:
                payload = json.loads(row["result"])
            except (TypeError, ValueError):
                continue
            state = payload.get("state")
            if not isinstance(state, dict):
                continue
            ctx = state.get("context")
            if not isinstance(ctx, dict) or not ctx.get("memory_hints"):
                continue
            if knowledge_id is None:
                ctx["memory_hints"] = []
            else:
                ctx["memory_hints"] = [
                    item for item in ctx["memory_hints"] if item.get("knowledge_id") != knowledge_id
                ]
            self.db.execute(
                "UPDATE runs SET result=? WHERE run_id=?",
                (json.dumps(payload, ensure_ascii=False), row["run_id"]),
            )
            touched += 1
        if touched:
            self.db.commit()
        return touched

    def hints_for_context(
        self, knowledge_ids: list[str] | None = None, profile_id: str = DEFAULT_PROFILE
    ) -> list[dict[str, Any]]:
        """供 TaskService 在新建任务时读取安全学习提示（禁用或删除后始终返回空）。"""
        if not self.is_enabled(profile_id):
            return []
        rows = self.db.execute(
            "SELECT id, knowledge_id, claim, confidence, status FROM memory_candidates "
            "WHERE profile_id=? AND status IN ('confirmed','pending') AND confidence != 'attenuated' "
            "ORDER BY updated_at DESC LIMIT 20",
            (profile_id,),
        ).fetchall()
        target_set = set(knowledge_ids or ())
        hints: list[dict[str, Any]] = []
        for row in rows:
            if target_set and row["knowledge_id"] and row["knowledge_id"] not in target_set:
                continue
            hints.append(
                {
                    "candidate_id": row["id"],
                    "knowledge_id": row["knowledge_id"],
                    "claim": row["claim"][:300],
                    "status": row["status"],
                }
            )
            if len(hints) >= 5:
                break
        return hints
