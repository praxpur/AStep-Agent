"""应用事务：幂等、崩溃恢复、已提交提案的重复恢复。"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.workspace import Workspace

from test_runtime_support import (
    HOST,
    create_project,
    css_proposal,
    file_text,
    make_desk,
    make_policy,
    operations_count,
    run_start,
    two_file_proposal,
)


class Crash(BaseException):
    """绕过 Workspace.mutate 的 Exception 处理，模拟进程级中断。"""


@pytest.fixture
def desk(tmp_path):
    work = make_desk(tmp_path)
    yield work, tmp_path
    work.close()


def _waiting_run(work, tmp_path, proposal=None):
    project = create_project(work, tmp_path)
    service = TaskService(
        work,
        model=FakeModel([proposal or css_proposal()]),
        policy=make_policy(),
    )
    started = run_start(service, project)
    assert started["status"] == "waiting_apply"
    return project, service, started, service.proposal(started["run_id"])


def test_apply_twice_has_one_side_effect(desk):
    work, tmp_path = desk
    project, service, started, proposal = _waiting_run(work, tmp_path)
    calls = []
    original = work.mutate

    def counting(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    work.mutate = counting

    first = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    second = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert first["status"] == "completed"
    assert second["status"] == "applied"
    assert second["idempotent"] is True
    assert second["revision"] == first["revision"]
    assert len(calls) == 1
    assert operations_count(work) == 1
    assert file_text(project, "styles.css") == "body { color: #173d4c; }\n"
    row = work.db.execute("SELECT applied_at,operation_id FROM proposals").fetchone()
    assert row["applied_at"] is not None and row["operation_id"] == first["operation_id"]


def test_recovery_after_mid_write_crash_does_not_replay(desk):
    work, tmp_path = desk
    project, service, started, proposal = _waiting_run(work, tmp_path, two_file_proposal())
    original_css = file_text(project, "styles.css")
    original_html = file_text(project, "index.html")

    def crash(*args):
        raise Crash()

    work.fault_hook = crash
    with pytest.raises(Crash):
        service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])

    assert work.db.execute("SELECT status FROM runs").fetchone()[0] == "applying"
    work.close()

    recovered = Workspace(tmp_path / "data", HOST)
    try:
        assert recovered.db.execute("SELECT state FROM operations").fetchone()[0] == "rolled_back"
        service2 = TaskService(recovered, model=FakeModel([]), policy=make_policy())
        row = recovered.db.execute(
            "SELECT status,reason FROM runs WHERE run_id=?", (started["run_id"],)
        ).fetchone()
        assert row["status"] == "interrupted"
        assert row["reason"] == "interrupted"
        assert file_text(project, "styles.css") == original_css
        assert file_text(project, "index.html") == original_html
        assert recovered.db.execute("SELECT applied_at FROM proposals").fetchone()[0] is None
        assert operations_count(recovered) == 1

        with pytest.raises(Exception) as error:
            service2.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
        assert getattr(error.value, "code", "") == "INVALID_STATE"
        assert file_text(project, "styles.css") == original_css
        assert operations_count(recovered) == 1
    finally:
        recovered.close()


def test_recovery_adopts_committed_operation_without_rewrite(desk):
    work, tmp_path = desk
    project, service, started, proposal = _waiting_run(work, tmp_path)

    def crash(*args, **kwargs):
        raise Crash()

    # 写入与 operation 提交已完成，但运行记录还没更新就"崩溃"。
    service.staging.mark_applied = crash
    with pytest.raises(Crash):
        service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert work.db.execute("SELECT state FROM operations").fetchone()[0] == "committed"
    assert work.db.execute("SELECT status FROM runs").fetchone()[0] == "applying"
    assert work.db.execute("SELECT applied_at FROM proposals").fetchone()[0] is None
    work.close()

    recovered = Workspace(tmp_path / "data", HOST)
    try:
        service2 = TaskService(recovered, model=FakeModel([]), policy=make_policy())
        row = recovered.db.execute(
            "SELECT status,result FROM runs WHERE run_id=?", (started["run_id"],)
        ).fetchone()
        assert row["status"] == "completed"
        assert recovered.db.execute("SELECT applied_at FROM proposals").fetchone()[0] is not None
        assert operations_count(recovered) == 1
        assert file_text(project, "styles.css") == "body { color: #173d4c; }\n"

        again = service2.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
        assert again["status"] == "applied"
        assert again["idempotent"] is True
        assert operations_count(recovered) == 1
    finally:
        recovered.close()
