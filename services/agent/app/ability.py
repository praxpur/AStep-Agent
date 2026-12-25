"""Stage-based, versioned ability estimates from verified classroom evidence."""
import json


VERSION = "ability-v1"
SETTINGS_KEY = "verified_classroom_ability_v1"
STAGES = {"pre": ("独立前测", .65), "assist": ("AI 辅助调试", .35),
          "post": ("独立后测", .65), "review": ("固定情境审阅", .50)}
WEIGHTS = {
    "concept": {"question_quality": .30, "knowledge_check": .70},
    "implementation": {"independent_correctness": .60, "editor_contribution": .25, "coding_effort": .15},
    "debug": {"diagnosis_correctness": .30, "repair_success": .50, "retest": .20},
    "review": {"review_quality": .60, "review_completion": .25, "appropriate_ai_use": .15},
}
QUALITY = {
    "concept": {"question_quality", "knowledge_check"},
    "implementation": {"independent_correctness", "editor_contribution"},
    "debug": {"diagnosis_correctness", "repair_success"},
    "review": {"review_quality"},
}
BEHAVIOR = {"editor_contribution", "coding_effort", "retest", "review_completion"}
STAGE_INDICATORS = {
    "pre": {"knowledge_check", "independent_correctness"},
    "assist": {"question_quality", "coding_effort", "diagnosis_correctness", "repair_success", "retest",
               "review_quality", "appropriate_ai_use"},
    "post": {"knowledge_check", "independent_correctness"},
    "review": {"review_quality"},
}


def read_verified(db):
    row = db.execute("SELECT value FROM settings WHERE key=?", (SETTINGS_KEY,)).fetchone()
    return json.loads(row[0]) if row else {}


def from_workspace(db, profile, assignment, metrics=None):
    if profile != "default":
        return None
    row = db.execute("SELECT value FROM settings WHERE key='classroom_experiment'").fetchone()
    experiment = json.loads(row[0]) if row else {}
    if assignment != experiment.get("assignment_id"):
        return None
    from .assessment import _behavior_metrics
    verified = read_verified(db)
    interrupted = bool(experiment.get("memory_interrupted"))
    if interrupted:
        metrics = None
    elif metrics is None and verified and experiment.get("finished_at"):
        metrics = _behavior_metrics(db.execute(
            "SELECT activity_type,run_id,metadata,assignment_id FROM learning_evidence "
            "WHERE profile_id=? AND project_id=? AND assignment_id=? AND activity_type!='' "
            "AND created_at BETWEEN ? AND ?",
            (profile, experiment["project_id"], assignment, experiment["started_at"], experiment["finished_at"]),
        ).fetchall())
    return {**estimate(combine_verified(verified, metrics)), "memory_interrupted": interrupted}


def estimate(stages):
    dimensions = {}
    for dimension, weights in WEIGHTS.items():
        history, current, evidence_count = [], None, 0
        for stage, (label, strength) in STAGES.items():
            signals = {k: v for k, v in stages.get(stage, {}).items() if k in weights}
            if not signals.keys() & QUALITY[dimension]:
                continue
            coverage = sum(weights[k] for k in signals)
            support = {k: weights[k] * min(v["n"] / 4, 1) for k, v in signals.items()}
            sufficiency = sum(support.values())
            score = sum(weights[k] * v["score"] for k, v in signals.items()) / coverage
            alpha = strength * sum(value * (.5 if k in BEHAVIOR else 1) for k, value in support.items())
            previous = current
            current = (1 - alpha) * current + alpha * score if current is not None else score
            count = sum(v["n"] for v in signals.values())
            evidence_count += count
            history.append(dict(
                stage=stage, label=label, score=round(current, 1), stage_score=round(score, 1),
                delta=round(current - previous, 1) if previous is not None else None,
                alpha=round(alpha, 3) if previous is not None else None,
                coverage=round(coverage * 100), sufficiency=round(sufficiency * 100), count=count,
                indicators={k: {
                    "score": round(v["score"], 1), "n": v["n"],
                    "weight": round(100 * weights[k] / coverage, 1),
                    "contribution": round(weights[k] * v["score"] / coverage, 1),
                } for k, v in signals.items()},
            ))
        dimensions[dimension] = {"current": history[-1] if history else None, "count": evidence_count, "history": history}
    return {"version": VERSION, "dimensions": dimensions}


def combine_verified(verified, metrics):
    """Only score observable behavior conditional on a verified quality outcome."""
    stages = {stage: dict(values) for stage, values in verified.items()}
    if metrics and "assist" in stages:
        assist = stages["assist"]
        repair = assist.get("repair_success")
        share = metrics["editor_code_share"]
        if repair and share is not None and metrics["counts"].get("code_edit"):
            assist["editor_contribution"] = {"score": repair["score"] * share,
                                              "n": min(repair["n"], metrics["counts"]["code_edit"])}
        review = assist.get("review_quality")
        completion = metrics["review_completion_rate"]
        if review and completion is not None:
            assist["review_completion"] = {"score": review["score"] * completion, "n": metrics["proposals"]}
    return stages
