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
import logging
import time
import uuid
from typing import Any

from .protocol import Fault
from .practice_bank import DIMENSIONS, Item

ACTORS = frozenset({"student", "agent", "template", "environment"})
ASSISTANCE_LEVELS = frozenset({"independent", "hint", "partial_generation", "full_generation", "unclassified"})
ACTIVITY_TYPES = frozenset({
    "question_answering", "diagnosis", "design", "ai_generation", "ai_proposal", "ai_review",
    "code_edit", "coding_session", "preview_refresh", "release_check", "legacy_practice",
})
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
        self.generation = 0  # 写入前核对，防止耗时的判题在用户清空后重新写入。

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
        if not enabled:
            self.generation += 1
            self._purge_run_memory_cache(None)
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
        assignment_id: str = "",
        item: Item | None = None,
        profile_id: str = DEFAULT_PROFILE,
        activity_type: str = "",
        score: int = 0,
        dimension: str = "",
        metadata: dict[str, Any] | None = None,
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
        if activity_type and activity_type not in ACTIVITY_TYPES:
            raise Fault("INVALID_PARAMS", f"不支持的 activity_type: {activity_type}")
        if type(score) is not int or score < 0 or score > 2:
            raise Fault("INVALID_PARAMS", "score 必须是 0-2 的整数")

        if outcome not in {"observed", "success", "error"}:
            raise Fault("INVALID_PARAMS", "无效的学习结果")
        if not self.is_enabled(profile_id):
            return {"evidence_id": None, "memory_enabled": False, "candidate_created": False}
        evidence_id = uuid.uuid4().hex
        dimension = dimension or (item.dimension if item else "")
        if dimension and dimension not in DIMENSIONS:
            raise Fault("INVALID_PARAMS", f"不支持的 dimension: {dimension}")
        with self.db:
            self.db.execute(
                "INSERT INTO learning_evidence(id,profile_id,project_id,run_id,knowledge_id,actor,"
                "assistance_level,observation,source_ref,created_at,outcome,dimension,assignment_id,item_id,"
                "activity_type,score,metadata) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (evidence_id, profile_id, project_id, run_id, knowledge_id, actor, assistance_level,
                 observation[:1000], source_ref[:500], time.time(), outcome, dimension, assignment_id,
                 item.id if item else "", activity_type, score, json.dumps(metadata or {}, ensure_ascii=False)),
            )
            created = False
            if actor == "student" and outcome != "observed":
                created = self._reconcile(profile_id, knowledge_id, dimension, create=outcome == "error")
        return {"evidence_id": evidence_id, "memory_enabled": True,
                "candidate_created": created, "attributed_to": actor}

    def record_activity(self, project_id: str, assignment_id: str, activity_type: str, *,
                        source_ref: str = "", run_id: str | None = None,
                        metadata: dict[str, Any] | None = None) -> bool:
        """Record observable behavior for a course project without claiming mastery."""
        from .assessment import ACTIVITY_LABELS, ACTIVITY_SCORES, dimension_for_activity
        from .practice_bank import TOPICS
        if assignment_id not in TOPICS or activity_type not in ACTIVITY_SCORES:
            return False
        if source_ref and self.db.execute(
            "SELECT 1 FROM learning_evidence WHERE profile_id=? AND activity_type=? AND source_ref=?",
            (DEFAULT_PROFILE, activity_type, source_ref),
        ).fetchone():
            return True
        actor = "agent" if activity_type == "ai_proposal" else "student"
        if activity_type in {"ai_generation", "ai_proposal"}:
            assistance = "full_generation"
        elif activity_type in {"code_edit", "coding_session", "preview_refresh", "release_check"}:
            assistance = "unclassified"
        elif activity_type == "ai_review":
            assistance = "independent"
        else:
            assistance = "hint"
        try:
            result = self.record_evidence(
                project_id=project_id, assignment_id=assignment_id, knowledge_id=TOPICS[assignment_id][0],
                actor=actor, assistance_level=assistance,
                observation=ACTIVITY_LABELS[activity_type], run_id=run_id, source_ref=source_ref,
                dimension=dimension_for_activity(activity_type), activity_type=activity_type,
                score=ACTIVITY_SCORES[activity_type], metadata=metadata,
            )
            return bool(result["evidence_id"])
        except Exception:
            logging.getLogger(__name__).exception("Unable to record learning activity %s", activity_type)
            return False

    def _reconcile(self, profile, knowledge, dimension, *, create):
        """按实际题目去重。观察、成功、未分配结果的旧数据不能构成重复错误。"""
        key = (profile, knowledge, dimension)
        rows = self.db.execute(
            "SELECT * FROM learning_evidence WHERE profile_id=? AND knowledge_id=? AND dimension=? "
            "AND actor='student' AND outcome IN ('error','success') ORDER BY rowid DESC", key
        ).fetchall()
        errors = {}
        seen = set()
        for row in rows:
            if row["outcome"] == "success" and row["assistance_level"] == "independent":
                break
            task = row["item_id"] or row["run_id"] or row["project_id"]
            if task and task not in seen:
                seen.add(task)
                if row["outcome"] == "error" and row["assistance_level"] in ("independent", "hint"):
                    errors[task] = row["id"]
        ids = list(errors.values())[:20]
        now = time.time()
        # 旧接口只保留单知识点记录，不参与四维量化。手动自评永远单列。
        if not dimension:
            successes = [r for r in rows if r["outcome"] == "success"]
            independent = [r for r in successes if r["assistance_level"] == "independent"]
            status = "independent" if independent else "with_hint" if successes else "needs_practice" if len(ids) >= 2 else None
            if status:
                refs = [r["id"] for r in (independent or successes)[:30]] or ids
                self.db.execute(
                    "INSERT INTO learning_state(profile_id,knowledge_id,status,evidence_ids,updated_at,origin) "
                    "VALUES(?,?,?,?,?,'record') ON CONFLICT(profile_id,knowledge_id) DO UPDATE SET "
                    "status=excluded.status,evidence_ids=excluded.evidence_ids,updated_at=excluded.updated_at,"
                    "origin='record' WHERE learning_state.origin!='self'",
                    (profile, knowledge, status, json.dumps(refs), now),
                )
            else:
                self.db.execute("DELETE FROM learning_state WHERE profile_id=? AND knowledge_id=? AND origin='record'",
                                (profile, knowledge))

        existing = self.db.execute(
            "SELECT * FROM memory_candidates WHERE profile_id=? AND knowledge_id=? AND dimension=? "
            "AND status IN ('pending','confirmed') ORDER BY updated_at DESC LIMIT 1", key
        ).fetchone()
        if existing:
            if len(ids) < 2:
                self.db.execute("UPDATE memory_candidates SET confidence='attenuated',updated_at=? WHERE id=?",
                                (now, existing["id"]))
            else:
                self.db.execute("UPDATE memory_candidates SET evidence_ids=?,confidence='recurring',updated_at=? WHERE id=?",
                                (json.dumps(ids), now, existing["id"]))
            return False
        if not create or len(ids) < 2:
            return False
        label = DIMENSIONS.get(dimension, "练习")
        claim = f"{knowledge} 的{label}在不同任务中出现困难，建议安排一次复核。"
        self.db.execute(
            "INSERT INTO memory_candidates(id,profile_id,evidence_ids,claim,knowledge_id,confidence,status,updated_at,dimension) "
            "VALUES(?,?,?,?,?,'recurring','pending',?,?)",
            (uuid.uuid4().hex, profile, json.dumps(ids), claim, knowledge, now, dimension),
        )
        return True

    def list_all(self, profile_id: str = DEFAULT_PROFILE, assignment_id: str = "") -> dict[str, Any]:
        self._ensure_profile(profile_id)
        enabled = self.is_enabled(profile_id)
        from .assessment import portrait
        current = portrait(self.db, profile_id, assignment_id) if assignment_id else None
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
            "portrait": current,
            "evidence": [{**dict(row), "metadata": json.loads(row["metadata"])} for row in ev_rows],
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
        self._purge_run_memory_cache(None)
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
        self._purge_run_memory_cache(None)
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
            "INSERT INTO learning_state(profile_id,knowledge_id,status,evidence_ids,updated_at,origin) "
            "VALUES(?,?,?,?,?,'self') ON CONFLICT(profile_id,knowledge_id) DO UPDATE SET "
            "status=excluded.status, updated_at=excluded.updated_at,origin='self',evidence_ids='[]'",
            (profile_id, knowledge_id, status, "[]", now),
        )
        self.db.commit()
        return {"knowledge_id": knowledge_id, "status": status}

    def delete_item(
        self, kind: str, target_id: str, profile_id: str = DEFAULT_PROFILE
    ) -> dict[str, Any]:
        """删除单条学习记忆并清理运行上下文中的关联摘要，防止从 checkpoint 复活。"""
        if kind == "evidence":
            original = self.db.execute(
                "SELECT knowledge_id,dimension,actor,outcome FROM learning_evidence WHERE id=? AND profile_id=?",
                (target_id, profile_id),
            ).fetchone()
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
            knowledge_id = original["knowledge_id"] if original else None
            if original and original["actor"] == "student":
                self._reconcile(profile_id, knowledge_id, original["dimension"], create=False)
                for state in self.db.execute(
                    "SELECT * FROM learning_state WHERE profile_id=? AND knowledge_id=? AND origin='legacy'",
                    (profile_id, knowledge_id),
                ).fetchall():
                    if target_id in json.loads(state["evidence_ids"]):
                        self.db.execute("DELETE FROM learning_state WHERE profile_id=? AND knowledge_id=?",
                                        (profile_id, knowledge_id))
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
        self.generation += 1
        purged = self._purge_run_memory_cache(knowledge_id)
        return {"deleted": True, "kind": kind, "id": target_id, "purged_runs": purged}

    def reset_all(self, profile_id: str = DEFAULT_PROFILE) -> dict[str, Any]:
        """清空全部学习证据、记忆候选与掌握状态，同时抹除历史 run 中的记忆缓存。"""
        self._ensure_profile(profile_id)
        self.db.execute("DELETE FROM learning_evidence WHERE profile_id=?", (profile_id,))
        self.db.execute("DELETE FROM memory_candidates WHERE profile_id=?", (profile_id,))
        self.db.execute("DELETE FROM learning_state WHERE profile_id=?", (profile_id,))
        if profile_id == DEFAULT_PROFILE:
            from .ability import SETTINGS_KEY
            self.db.execute("DELETE FROM settings WHERE key=?", (SETTINGS_KEY,))
        self.db.commit()
        self.generation += 1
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
            "WHERE profile_id=? AND status='confirmed' AND confidence != 'attenuated' "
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
