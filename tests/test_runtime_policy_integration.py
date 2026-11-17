"""真实策略集成：compile_policy 解析、快照、预览复核、检索接线与新列落库。"""
from __future__ import annotations

import json

import pytest

from app.policy import compile_policy
from app.protocol import Fault
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.validators import validate as p0_validate

from test_runtime_support import (
    candidate_with_scopes,
    create_project,
    css_proposal,
    diagnostic_report,
    file_text,
    install_course,
    load_candidate_policy,
    make_desk,
    seed_index,
)


@pytest.fixture
def desk(tmp_path):
    work = make_desk(tmp_path)
    yield work, tmp_path
    work.close()


def _padding_proposal():
    return {
        "summary": "增加内边距并调整文字颜色",
        "changes": [
            {
                "path": "styles.css",
                "content": "body { padding: 12px; color: #173d4c; }\n",
                "rationale": "P0 探针不支持 padding，但第 3 章策略允许",
            }
        ],
        "handoff": None,
    }


def test_real_policy_compiles_snapshot_and_writes_compliant_css(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    candidate = load_candidate_policy()
    install_course(work, candidate)
    content = "body { padding: 12px; color: #173d4c; }\n"
    # P0 探针不支持 padding；策略允许。preview_test 必须按策略放行。
    assert p0_validate("css", content)["status"] == "fail"
    first = compile_policy(candidate, course_version="0.3.0")
    second = compile_policy(candidate, course_version="0.3.0")
    assert first.hash and first.hash == second.hash

    service = TaskService(work, model=FakeModel([_padding_proposal()]), policy=None)
    started = service.start(project["project_id"], "inst-1", "P03", "collaborate", "generate")
    assert started["status"] == "waiting_apply"
    assert started["policy_hash"] == first.hash

    record = service.run(started["run_id"])
    snapshot = record["state"]["policy_snapshot"]
    assert snapshot["policy_hash"] == first.hash
    assert snapshot["rules"]["css"]["properties"]
    assert len(snapshot["rules"]["css"]["properties"]) >= 70
    assert snapshot["write_scopes"] == ["index.html", "*.html", "*.css"]
    assert snapshot["protected_files"] == []
    assert snapshot["limits"] == {"model_calls": 12, "tool_calls": 30}
    assert "css_rules" not in snapshot and "html_rules" not in snapshot
    assert record["state"]["context"]["retrieval"]["source"] == "course_index"

    proposal = service.proposal(started["run_id"])
    applied = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert applied["status"] == "completed"
    assert file_text(project, "styles.css") == "body { padding: 12px; color: #173d4c; }\n"

    status = service.status(started["run_id"])
    assert status["intent"] == "generate"
    assert status["error_code"] is None
    assert status["finished_at"] is not None
    assert status["result"]["preview"]["source"] == "policy_change_set"
    assert status["result"]["preview"]["status"] == "pass"

    row = work.db.execute(
        "SELECT applied_revision,result,discarded_at FROM proposals WHERE proposal_id=?",
        (proposal["proposal_id"],),
    ).fetchone()
    assert row["applied_revision"] == applied["revision"]
    assert json.loads(row["result"])["revision"] == applied["revision"]
    assert row["discarded_at"] is None


def test_real_policy_denies_display_grid_without_touching_file(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    install_course(work, load_candidate_policy())
    before = file_text(project, "styles.css")
    grid = {
        "summary": "使用 grid",
        "changes": [
            {"path": "styles.css", "content": "body { display: grid; }\n", "rationale": "布局"}
        ],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([grid]), policy=None)
    started = service.start(project["project_id"], "inst-1", "P03", "collaborate", "generate")
    assert started["status"] == "failed"
    assert started["reason"] == "policy_denied"
    assert service.status(started["run_id"])["error_code"] == "POLICY_DENIED"
    assert file_text(project, "styles.css") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    verdict = service.status(started["run_id"])["result"]["verdict"]
    assert verdict["status"] == "fail"
    assert verdict["issues"][0]["code"] in {"CSS_VALUE_DENIED", "CSS_PROPERTY_DENIED"}


def test_missing_or_uncompilable_policy_ends_as_policy_denied(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)

    missing = TaskService(work, model=FakeModel([]), policy=None)
    started = missing.start(project["project_id"], "", "P03", "collaborate", "generate")
    assert started["status"] == "failed" and started["reason"] == "policy_denied"
    assert started["policy_hash"] == ""
    assert missing.status(started["run_id"])["result"]["policy_error"]["code"] == "POLICY_NOT_CONFIGURED"

    bad = {
        "schema_version": 1,
        "id": "ch03.bad",
        "chapter_id": "ch03",
        "role_id": "visual",
        "write_scopes": ["*.css"],
        "css_rules": {"properties": {"color": "not-a-list"}},
    }
    install_course(work, bad, installation_id="inst-bad")
    broken = TaskService(work, model=FakeModel([]), policy=None)
    started = broken.start(project["project_id"], "inst-bad", "P03", "collaborate", "generate")
    assert started["status"] == "failed" and started["reason"] == "policy_denied"
    error = broken.status(started["run_id"])["result"]["policy_error"]
    assert error["code"] == "POLICY_NOT_COMPILED"
    assert "策略编译失败" in error["message"]
    assert started["policy_hash"] == ""


def test_old_run_snapshot_is_not_affected_by_new_policy(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    install_course(work, load_candidate_policy())

    first_service = TaskService(work, model=FakeModel([css_proposal()]), policy=None)
    first = first_service.start(project["project_id"], "inst-1", "P03", "collaborate", "generate")
    assert first["status"] == "waiting_apply"
    old_snapshot = json.loads(
        work.db.execute(
            "SELECT policy_snapshot FROM runs WHERE run_id=?", (first["run_id"],)
        ).fetchone()[0]
    )

    replacement = candidate_with_scopes(["index.html"])
    work.db.execute(
        "UPDATE course_policies SET data=? WHERE installation_id=?",
        (json.dumps(replacement, ensure_ascii=False), "inst-1"),
    )
    work.db.commit()

    second_service = TaskService(work, model=FakeModel([diagnostic_report()]), policy=None)
    second = second_service.start(project["project_id"], "inst-1", "P03", "collaborate", "diagnose")
    assert second["status"] == "completed"
    new_snapshot = json.loads(
        work.db.execute(
            "SELECT policy_snapshot FROM runs WHERE run_id=?", (second["run_id"],)
        ).fetchone()[0]
    )
    assert new_snapshot["policy_hash"] != old_snapshot["policy_hash"]
    assert new_snapshot["write_scopes"] == ["index.html"]
    assert old_snapshot["write_scopes"] == ["index.html", "*.html", "*.css"]

    old_snapshot_after = json.loads(
        work.db.execute(
            "SELECT policy_snapshot FROM runs WHERE run_id=?", (first["run_id"],)
        ).fetchone()[0]
    )
    assert old_snapshot_after == old_snapshot
    assert first_service.status(first["run_id"])["status"] == "waiting_apply"


def test_retrieve_calls_course_index_with_derived_terms(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    install_course(work, load_candidate_policy())
    seeded = seed_index(work)
    assert seeded["indexed_units"] == 1

    service = TaskService(work, model=FakeModel([diagnostic_report()]), policy=None)
    started = service.start(project["project_id"], "inst-1", "P03", "collaborate", "diagnose")
    assert started["status"] == "completed"

    state = service.run(started["run_id"])["state"]
    retrieval = state["context"]["retrieval"]
    assert retrieval["source"] == "course_index"
    assert retrieval["indexed"] is True
    assert retrieval["notice"] == ""
    assert retrieval["count"] >= 1
    assert "ch03.3.typography_color" in retrieval["terms"]
    assert "ch03.1.css_overview" in retrieval["terms"]
    assert state["context"]["knowledge"][0]["knowledge_id"] == "ch03.3.typography_color"
    # 检索只进上下文，不改变策略裁决
    assert state["verdict"]["status"] == "pass"


def test_cancel_waiting_apply_soft_discards_proposal(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    install_course(work, load_candidate_policy())
    service = TaskService(work, model=FakeModel([css_proposal()]), policy=None)
    started = service.start(project["project_id"], "inst-1", "P03", "collaborate", "generate")
    assert started["status"] == "waiting_apply"
    proposal = service.proposal(started["run_id"])

    cancelled = service.cancel(started["run_id"])
    assert cancelled["cancelled"] is True
    row = work.db.execute(
        "SELECT discarded_at,applied_at FROM proposals WHERE proposal_id=?",
        (proposal["proposal_id"],),
    ).fetchone()
    assert row["discarded_at"] is not None and row["applied_at"] is None
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 1
    assert file_text(project, "styles.css") == before

    status = service.status(started["run_id"])
    assert status["status"] == "cancelled"
    assert status["error_code"] == "CANCELLED"
    assert status["finished_at"] is not None

    with pytest.raises(Fault) as error:
        service.proposal(started["run_id"])
    assert error.value.code == "PROPOSAL_DISCARDED"
    with pytest.raises(Fault) as error:
        service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert error.value.code == "PROPOSAL_DISCARDED"
