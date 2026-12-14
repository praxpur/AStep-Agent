"""四维形成性评价的端到端请求、边界与可逆性。"""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app import main
from app.assessment import portrait
from app.memory import MemoryStore
from app.practice_bank import BANK, DIMENSIONS, TOPICS
from app.protocol import Fault, Request
from app.roles.prompts import build_messages
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.storage import Database, MIGRATIONS
from app.workspace import Workspace


def call(work, method, **params):
    request = Request(v=1, id="assessment", method=method, params=params)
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


def submit(work, answer, dim="concept", form="base", assignment="P09", **extra):
    return call(work, "memory.practice", project_id="project", item_id=f"{assignment}.{dim}.{form}.v1",
                action="submit", answer=answer, **extra)


def read(work, assignment="P09", **kwargs):
    return call(work, "memory.list", assignment_id=assignment, **kwargs)["portrait"]


def test_legacy_migration_preserves_history_but_no_fabricated_marks(tmp_path):
    source = tmp_path / "data.sqlite"
    db = sqlite3.connect(source)
    db.executescript("".join(MIGRATIONS[v] for v in range(1, 9)) + "PRAGMA user_version=8;")
    db.execute("INSERT INTO learning_evidence VALUES('old','default','pid',NULL,?,'student','independent','past','',0)",
               (TOPICS["P09"][0],))
    db.commit()
    db.close()
    store = Database(source)
    try:
        assert source.with_suffix(".before-v8.sqlite").exists()
        assert store.db.execute("SELECT outcome FROM learning_evidence").fetchone()[0] == "observed"
        assert all(not d["attempted"] for d in portrait(store.db, "default", "P09")["dimensions"])
    finally:
        store.close()


def test_bank_coverage_and_server_grading(desk):
    assert len(BANK) == 60 and len(TOPICS) == 13
    for project in TOPICS:
        data = read(desk, project)
        assert [d["id"] for d in data["dimensions"]] == list(DIMENSIONS)
        for row in data["dimensions"]:
            public = row["items"][0]
            assert "answer" not in public and "cases" not in public and "hint" not in public
            item = BANK[public["id"]]
            if item.kind != "code":
                assert submit(desk, item.answer, row["id"], assignment=project)["outcome"] == "success"
    assert [row["attempted"] for row in read(desk)["course"]] == [13, 12, 13, 13]
    assert all(d["points"] is None for d in read(desk, profile_id="other")["course"])
    with pytest.raises(Fault):
        submit(desk, "NaN", outcome="success")
    with pytest.raises(Fault):
        submit(desk, "not an option")
    with pytest.raises(Fault):
        submit(desk, "NaN", external_help="no")


def test_retries_support_and_local_next_step(desk):
    assert read(desk)["strategy"]["phase"] == "初测"
    submit(desk, "20")
    submit(desk, "20")
    assert not desk.memory.list_all()["candidates"]
    assert read(desk)["strategy"]["phase"] == "纠错"
    assert submit(desk, "NaN")["assistance_level"] == "hint"
    data = read(desk)
    d = data["dimensions"][0]
    assert (d["attempted"], d["first"], d["points"], d["assisted"]) == (1, 0, 1, 1)
    assert data["strategy"]["item_id"] == "P09.concept.parallel.v1"
    with pytest.raises(Fault, match="先独立"):
        submit(desk, "10 分钟", form="transfer")
    submit(desk, "2", form="parallel")
    assert read(desk)["dimensions"][0]["status"] == "独立达成"
    submit(desk, "10 分钟", form="transfer")
    row = read(desk)["dimensions"][0]
    assert row["status"] == "迁移已验证" and row["points"] == 5
    submit(desk, "2", form="parallel")
    assert read(desk)["dimensions"][0]["status"] == "迁移已验证"
    for ev in desk.memory.list_all()["evidence"]:
        if ev["item_id"] == "P09.concept.parallel.v1":
            desk.memory.delete_item("evidence", ev["id"])
    row = read(desk)["dimensions"][0]
    assert row["items"][2]["locked"] and row["points"] == 1
    assert read(desk)["course"][0]["attempted"] == 1


def test_hint_is_not_a_score_and_manual_reports_never_grant_points(desk):
    call(desk, "memory.practice", project_id="p", item_id="P09.concept.base.v1", action="hint")
    assert read(desk)["dimensions"][0]["points"] is None
    assert submit(desk, "NaN")["assistance_level"] == "hint"
    assert submit(desk, "[{}]", "debug", external_help=True)["assistance_level"] == "hint"
    desk.memory.set_learning_state(TOPICS["P09"][0], "transfer_verified")
    for outcome in ("observed", "success", "error"):
        call(desk, "memory.record", project_id="p", knowledge_id=TOPICS["P09"][0], actor="student",
             outcome=outcome, run_id=outcome, observation="manual", assistance_level="independent")
    assert not desk.memory.list_all()["candidates"]
    assert [d["points"] for d in read(desk)["dimensions"]] == [1, None, 1, None]
    assert desk.memory.list_all()["learning_state"][0]["origin"] == "self"


def test_two_distinct_errors_same_dimension_and_undo(desk):
    submit(desk, "20")
    submit(desk, "[]", "debug")
    assert not desk.memory.list_all()["candidates"]
    submit(desk, "1", form="parallel")
    candidate, = desk.memory.list_all()["candidates"]
    assert candidate["dimension"] == "concept" and len(candidate["evidence_ids"]) == 2
    assert not desk.memory.hints_for_context()
    desk.memory.confirm_candidate(candidate["id"])
    assert call(desk, "memory.list", assignment_id="P09", coach_only=True)["hints"]
    desk.memory.delete_item("evidence", candidate["evidence_ids"][0])
    assert not desk.memory.hints_for_context()
    desk.memory.set_enabled(False)
    count = len(desk.memory.list_all()["evidence"])
    with pytest.raises(Fault, match="已关闭"):
        submit(desk, "20")
    assert read(desk, coach_only=True) is None
    desk.memory.record_evidence(project_id="p", knowledge_id="x", actor="student", assistance_level="independent",
                                outcome="error", observation="ignore")
    desk.memory.set_enabled(True)
    assert len(desk.memory.list_all()["evidence"]) == count
    desk.memory.reset_all()
    assert all(row["points"] is None for row in read(desk)["dimensions"])


def test_code_cases_are_executed_locally_and_not_saved(desk):
    answer = "function sumWords(rows) { let s=0; for(let i=0;i<rows.length;i++){s+=rows[i].words || 0;} return s; }"
    result = submit(desk, answer, "implementation")
    assert result["outcome"] == "success" and "4/4" in result["feedback"]
    assert "function sumWords" not in json.dumps(desk.memory.list_all())
    wrong = submit(desk, "function meanMinutes(rows){return 0;}", "implementation", "transfer")
    assert wrong["outcome"] == "error" and "缺失与零值" in wrong["feedback"]
    with pytest.raises(Fault, match="未计分"):
        submit(desk, "document.querySelector('p');", "implementation")
    assert len(desk.memory.list_all()["evidence"]) == 2
    parallel = submit(desk, "function countWords(rows){let n=0;for(let i=0;i<rows.length;i++){"
                      "if(typeof rows[i].words==='number'){n++;}}return n;}", "implementation", "parallel")
    assert parallel["outcome"] == "success" and "4/4" in parallel["feedback"]


def test_browser_failure_does_not_change_marks(desk, monkeypatch):
    def unavailable(*args, **kwargs):
        raise Fault("BROWSER_UNAVAILABLE", "浏览器不可用")
    monkeypatch.setattr("app.p5_browser_tools.run_logic_cases", unavailable)
    with pytest.raises(Fault, match="浏览器不可用"):
        submit(desk, "function sumWords(rows){return 0;}", "implementation")
    assert not desk.memory.list_all()["evidence"]


def test_reset_during_code_grading_does_not_revive_evidence(desk, monkeypatch):
    import threading
    from app.assessment import practice

    started = threading.Event()
    resume = threading.Event()

    def paused_worker(source, cases, **kwargs):
        started.set()
        assert resume.wait(5)
        return {"status": "pass", "passed": len(cases),
                "results": [{"name": case["name"], "passed": True} for case in cases]}

    monkeypatch.setattr("app.p5_browser_tools.run_logic_cases", paused_worker)

    async def exercise():
        job = asyncio.create_task(practice(desk, "project", "P09.implementation.base.v1",
                                           "submit", "function sumWords(rows){return 0;}", False))
        try:
            assert await asyncio.to_thread(started.wait, 5)
            desk.memory.reset_all()
        finally:
            resume.set()
        with pytest.raises(Fault, match="未保存"):
            await job

    asyncio.run(exercise())
    assert not desk.memory.list_all()["evidence"]


def test_local_coach_moves_from_baseline_to_new_context(desk):
    submit(desk, "NaN")
    assert read(desk, coach_only=True)["strategy"]["focus"] == "implementation"
    submit(desk, "[{}]", "debug")
    submit(desk, BANK["P09.review.base.v1"].answer, "review")
    submit(desk, "function sumWords(rows){let s=0;for(let i=0;i<rows.length;i++){s+=rows[i].words||0;}return s;}",
           "implementation")
    assert read(desk, coach_only=True)["strategy"]["item_id"] == "P09.concept.transfer.v1"
    submit(desk, "10 分钟", form="transfer")
    assert read(desk, coach_only=True)["strategy"]["item_id"] == "P09.implementation.transfer.v1"
    result = submit(desk, "function meanMinutes(rows){let s=0;let n=0;for(let i=0;i<rows.length;i++){"
                    "if(typeof rows[i].value==='number'){s+=rows[i].value;n++;}}return n?s/n:0;}",
                    "implementation", "transfer")
    assert result["outcome"] == "success" and "5/5" in result["feedback"]
    row = read(desk)["dimensions"][1]
    assert row["status"] == "迁移已验证" and row["points"] == 4
    submit(desk, "[{value:8}]", "debug", "transfer")
    assert read(desk)["strategy"]["phase"] == "纠错"
    assert read(desk)["strategy"]["focus"] == "debug"


def test_same_run_and_disabled_data_cannot_create_weakness_or_transfer(desk):
    def record(run, outcome):
        return desk.memory.record_evidence(project_id="p", knowledge_id="k", actor="student",
                                           assistance_level="independent", run_id=run,
                                           outcome=outcome, observation="sample")

    desk.memory.set_enabled(False)
    record("disabled", "error")
    desk.memory.set_enabled(True)
    record("observation", "observed")
    record("a", "error")
    record("a", "error")
    assert not desk.memory.list_all()["candidates"]
    for _ in range(3):
        record("a", "success")
    assert desk.memory.list_all()["learning_state"][0]["status"] == "independent"
    for ev in desk.memory.list_all()["evidence"]:
        if ev["outcome"] == "success":
            desk.memory.delete_item("evidence", ev["id"])
    assert not desk.memory.list_all()["learning_state"]


def test_project_activity_uses_correct_topic_without_disclosing_local_data(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    work = Workspace(tmp_path / "data", "portrait")
    try:
        project = work.create({"name":"p09", "_authorized_path":str(projects), "_host_nonce":"portrait"})
        info = call(work, "curriculum.bootstrap")
        model = FakeModel([{"summary":"数组", "explanation":"按项累加"}])
        service = TaskService(work, model=model)
        for key, (topic, _) in TOPICS.items():
            assert topic in service._policy_knowledge_ids(info["installation_id"], key)
        result = service.start(project["project_id"], info["installation_id"], "P09", "collaborate", "explain",
                               decisions={"preferred_role":"tutor", "student_request":"怎么统计作品字数？"})
        assert result["status"] == "completed"
        ev, = work.memory.list_all()["evidence"]
        assert ev["actor"] == "agent" and ev["knowledge_id"] == "ch06.5.array_object"
        assert all(row["points"] is None for row in read(work)["dimensions"])
        messages = build_messages("tutor", intent="explain", policy_snapshot={},
                                  context={"memory_hints":["private-note"], "portrait":"private-note",
                                           "teaching_action":"private-note"})
        assert "private-note" not in str(messages)
    finally:
        work.close()
