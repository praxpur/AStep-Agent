"""学生学习行为画像的记录、评分和可逆性。"""
import asyncio
import sqlite3
from types import SimpleNamespace

import pytest

from app import main
from app.assessment import portrait
from app.memory import MemoryStore
from app.practice_bank import DIMENSIONS, TOPICS
from app.protocol import Fault, Request
from app.storage import Database, MIGRATIONS, SCHEMA_VERSION


def call(work, method, **params):
    request = Request(v=1, id="behavior-profile", method=method, params=params)
    return asyncio.run(main.dispatch(request, {}, work))


@pytest.fixture
def desk(tmp_path):
    store = Database(tmp_path / "data.sqlite")
    work = SimpleNamespace(db=store.db, project=lambda pid: pid)
    work.memory = MemoryStore(work)
    try:
        yield work
    finally:
        store.close()


def read(work, assignment="P09"):
    return call(work, "memory.list", assignment_id=assignment)["portrait"]


def record(work, *, activity_type, dimension, score, run_id):
    return call(
        work,
        "memory.record",
        project_id="project",
        knowledge_id=TOPICS["P09"][0],
        assignment_id="P09",
        actor="student",
        assistance_level="independent" if score == 2 else "full_generation" if score == 0 else "hint",
        activity_type=activity_type,
        dimension=dimension,
        score=score,
        run_id=run_id,
        observation=activity_type,
    )


def test_current_schema_migrates_legacy_evidence_without_fabricated_behavior(tmp_path):
    source = tmp_path / "data.sqlite"
    db = sqlite3.connect(source)
    db.executescript("".join(MIGRATIONS[v] for v in range(1, 9)) + "PRAGMA user_version=8;")
    db.execute(
        "INSERT INTO learning_evidence VALUES('old','default','pid',NULL,?,'student','independent','past','',0)",
        (TOPICS["P09"][0],),
    )
    db.commit()
    db.close()

    store = Database(source)
    try:
        assert store.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 11
        assert store.db.execute("SELECT outcome FROM learning_evidence").fetchone()[0] == "observed"
        assert all(not row["attempted"] for row in portrait(store.db, "default", "P09")["dimensions"])
    finally:
        store.close()


def test_portrait_scores_learning_behavior_without_question_items(desk):
    data = read(desk)
    assert [row["id"] for row in data["dimensions"]] == list(DIMENSIONS)
    assert all("items" not in row for row in data["dimensions"])
    assert all(row["score"] == 0 and row["attempted"] == 0 for row in data["dimensions"])

    record(desk, activity_type="question_answering", dimension="concept", score=1, run_id="question")
    record(desk, activity_type="diagnosis", dimension="debug", score=1, run_id="diagnosis")
    result = read(desk)
    assert result["dimensions"][0]["score"] == 1
    assert result["dimensions"][0]["status"] == "主动提问答疑"
    assert result["dimensions"][2]["score"] == 1
    assert result["dimensions"][2]["status"] == "主动学习行为"


def test_ai_generation_is_recorded_but_only_review_gets_learning_score(desk):
    record(desk, activity_type="ai_generation", dimension="review", score=0, run_id="generate")
    record(desk, activity_type="ai_review", dimension="review", score=2, run_id="review")
    row = read(desk)["dimensions"][3]
    assert row["score"] == 2 and row["max_score"] == 4
    assert row["ai_generated"] == 1
    assert row["latest_activity"] == "AI 结果审查"
    evidence = desk.memory.list_all()["evidence"]
    assert [(item["activity_type"], item["score"]) for item in evidence] == [
        ("ai_review", 2), ("ai_generation", 0)
    ]


def test_manual_observation_does_not_change_behavior_score(desk):
    call(
        desk,
        "memory.record",
        project_id="p",
        knowledge_id=TOPICS["P09"][0],
        actor="student",
        assistance_level="independent",
        outcome="success",
        observation="manual legacy record",
    )
    assert all(row["score"] == 0 for row in read(desk)["dimensions"])

    with pytest.raises(Fault):
        record(desk, activity_type="unknown", dimension="concept", score=1, run_id="bad")


def test_delete_disable_and_reset_remove_behavior_profile(desk):
    record(desk, activity_type="question_answering", dimension="concept", score=1, run_id="question")
    evidence_id = desk.memory.list_all()["evidence"][0]["id"]
    desk.memory.delete_item("evidence", evidence_id)
    assert read(desk)["dimensions"][0]["attempted"] == 0

    desk.memory.set_enabled(False)
    result = record(desk, activity_type="question_answering", dimension="concept", score=1, run_id="disabled")
    assert result["memory_enabled"] is False
    assert read(desk)["dimensions"][0]["attempted"] == 0

    desk.memory.set_enabled(True)
    record(desk, activity_type="design", dimension="implementation", score=1, run_id="design")
    desk.memory.reset_all()
    assert all(row["attempted"] == 0 for row in read(desk)["dimensions"])


def test_process_metrics_track_unreviewed_proposals_and_review_units(desk):
    activity = desk.memory.record_activity
    for run in ("r1", "r2"):
        activity("project", "P09", "ai_generation", source_ref=run, run_id=run)
        activity("project", "P09", "ai_proposal", source_ref=run, run_id=run)
    activity("project", "P09", "question_answering", source_ref="q", run_id="q")
    activity("project", "P09", "ai_review", source_ref="r1", run_id="r1",
             metadata={"accepted_units": 2, "rejected_units": 1})
    activity("project", "P09", "ai_review", source_ref="r1", run_id="r1",
             metadata={"accepted_units": 2, "rejected_units": 1})
    activity("project", "P09", "code_edit", source_ref="save", metadata={"added_lines": 3, "removed_lines": 1})
    activity("project", "P10", "preview_refresh")
    metrics = read(desk)["metrics"]
    assert metrics["generation_request_share"] == 2 / 3
    assert metrics["review_completion_rate"] == 0.5
    assert metrics["acceptance_rate"] == 2 / 3
    assert (metrics["added_lines"], metrics["removed_lines"]) == (3, 1)
    assert read(desk)["course_metrics"]["counts"]["preview_refresh"] == 1
    evidence = desk.memory.list_all()["evidence"]
    assert all(r["actor"] == "agent" for r in evidence if r["activity_type"] == "ai_proposal")
    assert len([r for r in evidence if r["activity_type"] == "ai_review"]) == 1


def test_coding_heartbeat_counts_once_and_calculates_source_shares(desk):
    payload = dict(project_id="project", assignment_id="P09", activity_type="coding_session",
                   source_ref="heartbeat-1", metadata={"active_ms": 12000, "editor_chars": 50, "pasted_chars": 20})
    call(desk, "memory.record", **payload)
    call(desk, "memory.record", **payload)
    desk.memory.record_activity("project", "P09", "ai_review", source_ref="review", run_id="review",
                                metadata={"ai_inserted_chars": 30})
    result = read(desk)["metrics"]
    assert result["coding_seconds"] == 12
    assert (result["editor_code_share"], result["pasted_code_share"], result["ai_code_share"]) == (0.5, 0.2, 0.3)
    assert result["counts"]["coding_session"] == 1
    assert read(desk)["dimensions"][1]["attempted"] == 0
    with pytest.raises(Fault):
        call(desk, "memory.record", **{**payload, "metadata": {"active_ms": -1, "editor_chars": 0, "pasted_chars": 0}})
