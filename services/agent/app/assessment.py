"""基于学生学习行为的四维画像。题库练习接口仅保留兼容性，不参与画像评分。"""
from __future__ import annotations

import asyncio
import json

from .practice_bank import BANK, DIMENSIONS, TOPICS
from .protocol import Fault

ACTIONS = {
    "concept": "先预测一个最小示例的结果，再用反例解释原因。",
    "implementation": "先写一组输入和预期输出，再补全核心步骤，用这组数据检查。",
    "debug": "先找一个失败用例并定位原因，修改后用原例和边界例复测。",
    "review": "找出 AI 建议依赖的假设，用一个反例说明应当采纳、修改还是拒绝。",
}
LEVELS = {None: "尚无证据", 0: "待练习", 1: "提示后达成", 2: "独立达成"}
FORMS = {"base": "基础", "parallel": "同类新题", "transfer": "换题复测"}

ACTIVITY_DIMENSIONS = {
    "question_answering": "concept",
    "diagnosis": "debug",
    "design": "implementation",
    "ai_generation": "review",
    "ai_proposal": "review",
    "ai_review": "review",
    "code_edit": "implementation",
    "coding_session": "implementation",
    "preview_refresh": "debug",
    "release_check": "debug",
}
ACTIVITY_LABELS = {
    "question_answering": "提问答疑",
    "diagnosis": "问题诊断",
    "design": "方案设计",
    "ai_generation": "AI 生成",
    "ai_review": "AI 结果审查",
    "ai_proposal": "AI 提案已生成",
    "code_edit": "编辑器保存代码",
    "coding_session": "编码活动记录",
    "preview_refresh": "主动刷新预览",
    "release_check": "运行发布检查",
}
ACTIVITY_SCORES = {activity: 1 for activity in ACTIVITY_DIMENSIONS}
ACTIVITY_SCORES.update(ai_generation=0, ai_proposal=0, ai_review=2, coding_session=0)


def topic_for(assignment, allowed, prerequisites):
    # 任务完成仅是活动记录。课程策略列表的顺序没有教学含义。
    target = TOPICS.get(assignment, (None,))[0]
    if target in allowed:
        return target
    matches = [value for value in prerequisites if value in allowed]
    return matches[0] if len(matches) == 1 else assignment or "general"


def activity_for_intent(intent: str) -> str:
    return {
        "explain": "question_answering",
        "diagnose": "diagnosis",
        "design": "design",
        "generate": "ai_generation",
    }.get(intent, "")


def dimension_for_activity(activity_type: str) -> str:
    return ACTIVITY_DIMENSIONS.get(activity_type, "")


def _behavior_status(score: int | None, activity_type: str = "") -> str:
    if score is None:
        return "暂无学习行为"
    if activity_type in {"ai_generation", "ai_proposal"}:
        return ACTIVITY_LABELS[activity_type]
    if activity_type == "question_answering":
        return "主动提问答疑"
    if activity_type == "ai_review":
        return "完成 AI 结果审查"
    return "主动学习行为"


def _behavior_rows(db, profile: str, assignment: str | None = None):
    sql = ("SELECT id,assignment_id,dimension,activity_type,score,assistance_level,observation,"
           "created_at,run_id,metadata FROM learning_evidence WHERE profile_id=? "
           "AND (actor='student' OR (actor='agent' AND activity_type='ai_proposal')) "
           "AND activity_type!=''")
    args = [profile]
    if assignment:
        sql += " AND assignment_id=?"
        args.append(assignment)
    return db.execute(sql + " ORDER BY created_at", args).fetchall()


def _behavior_dimension(rows, dim: str):
    details = [row for row in rows if row["dimension"] == dim]
    selected = [row for row in details if row["activity_type"] != "coding_session"]
    latest = selected[-1] if selected else None
    score = sum(int(row["score"]) for row in selected)
    max_score = len(selected) * 2
    activity_counts = {}
    for row in selected:
        activity_counts[row["activity_type"]] = activity_counts.get(row["activity_type"], 0) + 1
    return {
        "id": dim,
        "name": DIMENSIONS[dim],
        "score": score,
        "max_score": max_score,
        "points": score,
        "attempted": len(selected),
        "available": len(selected),
        "independent": sum(row["score"] == 2 for row in selected),
        "assisted": sum(row["score"] == 1 for row in selected),
        "ai_generated": activity_counts.get("ai_generation", 0),
        "questions": activity_counts.get("question_answering", 0),
        "activity_counts": activity_counts,
        "latest": int(latest["score"]) if latest else None,
        "status": _behavior_status(int(latest["score"]) if latest else None,
                                   latest["activity_type"] if latest else ""),
        "latest_activity": ACTIVITY_LABELS.get(latest["activity_type"], latest["activity_type"])
        if latest else "",
        "activities": [
            {"id": row["id"], "activity_type": row["activity_type"],
             "label": ACTIVITY_LABELS.get(row["activity_type"], row["activity_type"]),
             "score": row["score"], "observation": row["observation"],
             "created_at": row["created_at"], "run_id": row["run_id"],
             "metadata": json.loads(row["metadata"])}
             for row in reversed(details[-20:])
        ],
    }


def _behavior_metrics(rows):
    counts = {}
    proposals = set()
    reviewed = set()
    accepted = rejected = added = removed = checks_passed = checks_failed = 0
    coding_ms = editor_chars = pasted_chars = ai_chars = 0
    for row in rows:
        activity = row["activity_type"]
        counts[activity] = counts.get(activity, 0) + 1
        details = json.loads(row["metadata"])
        if activity == "ai_proposal" and row["run_id"]:
            proposals.add(row["run_id"])
        elif activity == "ai_review":
            if row["run_id"]:
                reviewed.add(row["run_id"])
            accepted += details.get("accepted_units", 0)
            rejected += details.get("rejected_units", 0)
            ai_chars += details.get("ai_inserted_chars", 0)
        elif activity == "code_edit":
            added += details.get("added_lines", 0)
            removed += details.get("removed_lines", 0)
        elif activity == "coding_session":
            coding_ms += details.get("active_ms", 0)
            editor_chars += details.get("editor_chars", 0)
            pasted_chars += details.get("pasted_chars", 0)
        elif activity == "release_check":
            checks_passed += details.get("status") == "pass"
            checks_failed += details.get("status") == "fail"
    requests = sum(counts.get(activity, 0) for activity in ("question_answering", "diagnosis", "design", "ai_generation"))
    return {
        "coding_seconds": coding_ms / 1000,
        "editor_chars": editor_chars, "pasted_chars": pasted_chars, "ai_chars": ai_chars,
        "ai_code_share": ai_chars / (ai_chars + editor_chars + pasted_chars) if ai_chars + editor_chars + pasted_chars else None,
        "editor_code_share": editor_chars / (ai_chars + editor_chars + pasted_chars) if ai_chars + editor_chars + pasted_chars else None,
        "pasted_code_share": pasted_chars / (ai_chars + editor_chars + pasted_chars) if ai_chars + editor_chars + pasted_chars else None,
        "generation_request_share": counts.get("ai_generation", 0) / requests if requests else None,
        "counts": counts, "active_projects": len({r["assignment_id"] for r in rows if r["assignment_id"]}),
        "reviewed_proposals": len(proposals & reviewed), "proposals": len(proposals),
        "review_completion_rate": len(proposals & reviewed) / len(proposals) if proposals else None,
        "accepted_units": accepted, "rejected_units": rejected,
        "acceptance_rate": accepted / (accepted + rejected) if accepted + rejected else None,
        "added_lines": added, "removed_lines": removed,
        "checks_passed": checks_passed, "checks_failed": checks_failed,
    }


def _points(row):
    if row["outcome"] == "error":
        return 0
    return 2 if row["assistance_level"] == "independent" else 1


def _history(db, profile, assignment=None):
    sql = ("SELECT rowid AS seq, item_id, outcome, assistance_level, id, created_at "
           "FROM learning_evidence WHERE profile_id=? AND actor='student' AND item_id!=''")
    args = [profile]
    if assignment:
        sql += " AND assignment_id=?"
        args.append(assignment)
    history = {}
    for row in db.execute(sql + " ORDER BY rowid", args):
        key = row["item_id"]
        if key not in BANK:
            continue
        entry = history.setdefault(key, {"attempts": 0, "helped": False})
        if row["outcome"] == "observed":
            entry["helped"] = True
            continue
        entry["attempts"] += 1
        entry.setdefault("first", _points(row))
        if _points(row) == 2:
            entry.setdefault("independent_since", row["seq"])
        entry.update(points=_points(row), evidence_id=row["id"], seq=row["seq"], date=row["created_at"])
        if _points(row) < 2:
            entry["helped"] = True
    # 删除先修证据后，不能把此前的迁移成果转移到后补的基础题上。
    for item in BANK.values():
        if item.form != "transfer" or item.id not in history:
            continue
        entry = history[item.id]
        qualified = any(i.assignment == item.assignment and i.dimension == item.dimension
                        and i.form != "transfer" and history.get(i.id, {}).get("points") == 2
                        and history[i.id]["independent_since"] < entry.get("seq", 0)
                        for i in BANK.values())
        if not qualified:
            history[item.id] = {"helped": entry["helped"]}
    return history


def _summary(items, history):
    scored = [history[i.id] for i in items if history.get(i.id, {}).get("attempts")]
    return dict(available=len(items), attempted=len(scored),
                independent=sum(s["points"] == 2 for s in scored),
                assisted=sum(s["points"] == 1 for s in scored),
                points=sum(s["points"] for s in scored) if scored else None,
                first=sum(s["first"] for s in scored) if scored else None)


def _dimension(assignment, dim, history):
    items = [i for i in BANK.values() if i.assignment == assignment and i.dimension == dim]
    # 只有在本维度独立通过一个基础/平行题后，才开放新的情境。
    baseline = [history[i.id]["independent_since"] for i in items
                if i.form != "transfer" and history.get(i.id, {}).get("points") == 2]
    results = []
    for item in items:
        entry = history.get(item.id, {})
        locked = item.form == "transfer" and not baseline
        results.append({**item.public(), **entry, "locked": locked, "label": FORMS[item.form]})
    scored = [r for r in results if r.get("attempts")]
    latest = max(scored, key=lambda r: r["seq"], default={})
    verified = bool(baseline) and any(
        r["form"] == "transfer" and r["points"] == 2 and r["seq"] > min(baseline)
        for r in scored
    )
    score = latest.get("points")
    status = "迁移已验证" if verified and score == 2 else LEVELS[score]
    return dict(id=dim, name=DIMENSIONS[dim], status=status, latest=score,
                items=results, **_summary(items, history))


def _strategy(rows):
    # 纠错 → 减少提示 → 补足缺测 → 新情境。避免因为一次求助而无限重复同题。
    def choose(row, item, phase, action):
        return {"focus": row["id"], "reason": row["name"] + " · " + row["status"],
                "phase": phase, "action": action, "item_id": item["id"] if item else None}

    for row in rows:
        if row["latest"] == 0:
            failed = max((x for x in row["items"] if x.get("attempts")), key=lambda x: x["seq"])
            return choose(row, failed, "纠错", ACTIONS[row["id"]])
    for row in rows:
        if row["latest"] == 1:
            new = next((x for x in row["items"] if x["form"] != "transfer"
                        and not x.get("attempts") and not x.get("helped")), None)
            if new:
                return choose(row, new, "减少提示", "换一道同类新题，先独立作答，再检查结果。")
    for row in rows:
        if row["latest"] is None:
            return choose(row, row["items"][0], "初测", "先试一道短题，遇到困难再看提示。")
    for row in rows:
        transfer = next((x for x in row["items"] if x["form"] == "transfer"
                         and not x["locked"] and not x.get("attempts")), None)
        if transfer:
            return choose(row, transfer, "迁移", "换到借阅统计，先辨别数据中的有效值。")
    target = min(rows, key=lambda row: row["latest"])
    action = (ACTIONS[target["id"]] if target["latest"] < 2 else
              "任选另一个项目，改变一个约束，说明原方案何时不再适用。")
    return choose(target, None, "开放练习", action)


def portrait(db, profile, assignment):
    from .ability import from_workspace
    if assignment not in TOPICS:
        raise Fault("INVALID_PARAMS", "未找到该课程项目的评价量规")
    rows = _behavior_rows(db, profile, assignment)
    dimensions = [_behavior_dimension(rows, dim) for dim in DIMENSIONS]
    course_rows = _behavior_rows(db, profile)
    course = [_behavior_dimension(course_rows, dim) for dim in DIMENSIONS]
    knowledge, title = TOPICS[assignment]
    latest = max(rows, key=lambda row: row["created_at"], default=None)
    return dict(
        assignment=assignment,
        knowledge_id=knowledge,
        title=title,
        dimensions=dimensions,
        course=course,
        metrics=_behavior_metrics(rows),
        course_metrics=_behavior_metrics(course_rows),
        ability=from_workspace(db, profile, assignment),
        strategy={
            "phase": "学习行为",
            "action": "继续记录真实学习行为，系统会区分提问答疑、诊断、设计、AI 生成和 AI 结果审查。",
            "focus": latest["dimension"] if latest else "concept",
            "reason": "画像依据学生学习行为累计",
            "item_id": None,
        },
    )


async def practice(work, project, item_id, action, answer, external_help, profile="default"):
    work.project(project)
    memory = work.memory
    item = BANK.get(item_id)
    if item is None or action not in ("hint", "submit") or type(external_help) is not bool:
        raise Fault("INVALID_PARAMS", "无效的题目、操作或辅助标记")
    if not memory.is_enabled(profile):
        raise Fault("MEMORY_DISABLED", "学习画像已关闭，未记录练习")

    def checked_entry():
        history = _history(work.db, profile, item.assignment)
        group = _dimension(item.assignment, item.dimension, history)
        entry = next(x for x in group["items"] if x["id"] == item_id)
        if entry["locked"]:
            raise Fault("PRACTICE_LOCKED", "先独立通过同维度的基础题或同类新题")
        return entry

    generation = memory.generation
    entry = checked_entry()
    if action == "hint":
        if entry.get("helped"):
            return {"feedback": item.hint}
        outcome, assisted, feedback = "observed", True, item.hint
    else:
        answer = answer.strip()
        if not answer or (item.options and answer not in item.options):
            raise Fault("INVALID_PARAMS", "请提交本题的有效作答")
        feedback = ""
        if item.kind == "code":
            from .p5_browser_tools import run_logic_cases
            from .p5_policies import compile_p5_policy
            verdict = compile_p5_policy("ch06").judge_js(answer, "app.js")
            if verdict.blocked:
                raise Fault("PRACTICE_SCOPE", "未计分，请按第 6 章纯函数要求修改。" + verdict.issues[0].message)
            cases = [dict(name=name, call=call, expected=expected) for name, call, expected in item.cases]
            report = await asyncio.to_thread(run_logic_cases, answer, cases, timeout=15)
            if len(report["results"]) != len(cases):
                raise Fault("PRACTICE_INCOMPLETE", "运行不完整，本次未计分")
            passed = report["status"] == "pass"
            failed = [case["name"] for case in report["results"] if not case["passed"]]
            feedback = f"测试通过 {report['passed']}/{len(cases)}"
            if failed:
                feedback += "，请检查" + "、".join(failed)
            if memory.generation != generation or not memory.is_enabled(profile):
                raise Fault("MEMORY_CHANGED", "画像记录已更改，本次结果未保存")
            entry = checked_entry()
        else:
            passed = answer == item.answer
        assisted = bool(external_help or entry.get("helped"))
        outcome = "success" if passed else "error"
        if not feedback:
            feedback = "判断正确" if passed else "还没答对，可以查看提示后再试"
    # 保存结果和题号，不保存学生的代码、原始答案或执行日志。
    level = "hint" if assisted else "independent"
    summary = f"{DIMENSIONS[item.dimension]} · {FORMS[item.form]} · "
    memory.record_evidence(
        project_id=project, profile_id=profile, knowledge_id=item.knowledge, actor="student",
        assignment_id=item.assignment, item=item, source_ref=item.id, outcome=outcome,
        assistance_level=level, observation=summary + ("查看提示" if action == "hint" else feedback),
    )
    return {"feedback": feedback, "outcome": outcome, "assistance_level": level}
