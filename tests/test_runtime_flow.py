"""主流程：happy path、越界、取消、诊断、基线冲突与票据。"""
from __future__ import annotations

import pytest

from app.protocol import Fault
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.runtime.state import NODES

from test_runtime_support import (
    create_project,
    css_proposal,
    diagnostic_report,
    file_text,
    make_desk,
    make_policy,
    run_start,
)


@pytest.fixture
def desk(tmp_path):
    work = make_desk(tmp_path)
    yield work, tmp_path
    work.close()


def test_happy_path_writes_file_and_completes(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([css_proposal()])
    service = TaskService(work, model=model, policy=make_policy())

    started = run_start(service, project)
    assert started["status"] == "waiting_apply"
    assert started["step"] == "await_apply"
    assert started["policy_hash"] == "a" * 64
    assert file_text(project, "styles.css") != "body { color: #173d4c; }\n"

    proposal = service.proposal(started["run_id"])
    assert proposal["proposal_id"]
    assert proposal["policy_hash"] == "a" * 64
    assert "+body { color: #173d4c; }" in proposal["diff"][0]["diff"]
    assert proposal["confirm_token"]

    applied = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert applied["status"] == "completed"
    assert applied["verified"] is True
    assert applied["paths"] == ["styles.css"]
    assert file_text(project, "styles.css") == "body { color: #173d4c; }\n"

    status = service.status(started["run_id"])
    assert status["status"] == "completed"
    assert status["step"] == "finish"
    assert status["reason"] is None
    assert status["result"]["revision"] == applied["revision"]
    assert status["result"]["evidence"]["checks"] == ["schema", "policy", "preview", "apply", "verify"]

    events = work.db.execute(
        "SELECT node,kind FROM run_events WHERE run_id=? ORDER BY seq", (started["run_id"],)
    ).fetchall()
    starts = [row["node"] for row in events if row["kind"] == "node.start"]
    assert starts == list(NODES)

    history = service.runs(project["project_id"])["runs"]
    assert [item["run_id"] for item in history] == [started["run_id"]]
    record = service.run(started["run_id"])
    assert record["status"] == "completed"
    assert any(item["kind"] == "evidence.recorded" for item in record["events"])


def test_policy_denied_leaves_project_untouched(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    grid = {
        "summary": "使用 grid",
        "changes": [
            {"path": "styles.css", "content": "body { display: grid; }\n", "rationale": "布局"}
        ],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([grid]), policy=make_policy())

    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "policy_denied"
    assert file_text(project, "styles.css") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    result = service.status(started["run_id"])["result"]
    assert result["verdict"]["status"] == "fail"
    assert result["verdict"]["issues"][0]["code"] == "CSS_PROPERTY_DENIED"


def test_cancel_after_model_call_discards_late_result(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    holder: dict = {}

    def cancel_on_call(index, model):
        row = work.db.execute(
            "SELECT run_id FROM runs ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        holder["service"].cancel(row["run_id"])

    service = TaskService(
        work,
        model=FakeModel([css_proposal()], on_call=cancel_on_call),
        policy=make_policy(),
    )
    holder["service"] = service

    started = run_start(service, project)
    assert started["status"] == "cancelled"
    assert file_text(project, "styles.css") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    assert service.status(started["run_id"])["reason"] == "cancelled_by_user"

    with pytest.raises(Fault) as error:
        service.decide(started["run_id"], "d1", "x")
    assert error.value.code in {"INVALID_STATE", "CANCELLED"}


def test_diagnose_completes_without_staging(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "index.html")
    service = TaskService(
        work, model=FakeModel([diagnostic_report()]), policy=make_policy()
    )

    started = service.start(
        project["project_id"], "", "P03", "collaborate", "diagnose"
    )
    assert started["status"] == "completed"
    assert file_text(project, "index.html") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    result = service.status(started["run_id"])["result"]
    assert result["diagnostic"]["summary"] == "页面结构基本完整"
    assert result["evidence"]["checks"] == ["schema", "policy"]
    starts = [
        row["node"]
        for row in work.db.execute(
            "SELECT node,kind FROM run_events WHERE run_id=? ORDER BY seq",
            (started["run_id"],),
        )
        if row["kind"] == "node.start"
    ]
    assert "stage" not in starts and "transactional_apply" not in starts
    assert starts[-2:] == ["record_evidence", "finish"]


def test_stale_revision_blocks_apply_without_overwrite(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    service = TaskService(work, model=FakeModel([css_proposal()]), policy=make_policy())
    started = run_start(service, project)
    proposal = service.proposal(started["run_id"])

    from pathlib import Path

    Path(project["root"], "styles.css").write_text("/* 外部修改 */\n", encoding="utf-8")
    result = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert result["status"] == "failed"
    assert result["reason"] == "revision_conflict"
    assert file_text(project, "styles.css") == "/* 外部修改 */\n"


def test_scope_denied_stops_before_model(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([css_proposal()])
    service = TaskService(work, model=model, policy=make_policy(scopes=()))
    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "scope_denied"
    assert model.calls == []


def test_wrong_confirm_token_fails_before_invoking(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    service = TaskService(work, model=FakeModel([css_proposal()]), policy=make_policy())
    started = run_start(service, project)
    proposal = service.proposal(started["run_id"])

    with pytest.raises(Fault) as error:
        service.apply(started["run_id"], proposal["proposal_id"], "not-the-token")
    assert error.value.code == "CONFIRMATION_REQUIRED"
    assert file_text(project, "styles.css") == before
    assert service.status(started["run_id"])["status"] == "waiting_apply"


def test_student_choice_waits_then_resumes_to_specialist(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    work.db.execute(
        "INSERT INTO courses VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        ("inst-1", "demo", "0.3.0", 1, "示例课程", "0" * 64, "maintainer_fixture", "store-1", 0.0, "not_approved", "{}"),
    )
    work.db.execute(
        "INSERT INTO course_chapters VALUES(?,?,?,?)",
        ("inst-1", "ch03", 3, "{}"),
    )
    assignment = {
        "id": "P03",
        "title": "颜色练习",
        "required_decisions": [
            {"id": "palette", "prompt": "选择配色", "kind": "choice", "options": ["冷色", "暖色"]}
        ],
    }
    import json

    work.db.execute(
        "INSERT INTO course_assignments VALUES(?,?,?,?)",
        ("inst-1", "P03", "ch03", json.dumps(assignment, ensure_ascii=False)),
    )
    work.db.commit()

    service = TaskService(work, model=FakeModel([css_proposal()]), policy=make_policy())
    started = service.start(
        project["project_id"], "inst-1", "P03", "collaborate", "generate"
    )
    assert started["status"] == "waiting_student"
    waiting = service.status(started["run_id"])
    assert waiting["waiting"]["decision"]["id"] == "palette"
    assert waiting["budget"]["elapsed_seconds"] < 5

    resumed = service.decide(started["run_id"], "palette", "冷色")
    assert resumed["status"] == "waiting_apply"
    assert resumed["proposal_id"]
    assert service.status(started["run_id"])["result"]["proposal_id"] == resumed["proposal_id"]
