"""P4/P5 统一接线验证：roles 注册、RPC 白名单、git/derive/responsive/storage/logic 调度。"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

import app.main as main
from app.protocol import Fault, Request
from app.roles import ROLES, role_for
from app.roles.prompts import ROLE_PROMPTS
from app.roles.schemas import Handoff
from app.runtime.service import TaskService
from app.workspace import Workspace


def _call(work: Workspace, method: str, params: dict):
    return asyncio.run(main.dispatch(Request(v=1, id="w1", method=method, params=params), {}, work))


@pytest.fixture
def desk(tmp_path):
    projects = tmp_path / "projects"
    derived = tmp_path / "derived"
    projects.mkdir()
    derived.mkdir()
    work = Workspace(tmp_path / "data", "host-wiring")
    work.task_service = TaskService(work)
    project = work.create({"name": "主项目", "_authorized_path": str(projects), "_host_nonce": "host-wiring"})
    try:
        yield work, project, derived
    finally:
        work.close()


def test_all_p4_and_p5_roles_registered_and_valid_in_handoff():
    expected = {
        "environment",
        "semantic",
        "visual",
        "layout",
        "motion",
        "logic",
        "dom",
        "interaction",
        "responsive",
        "asset",
        "tutor",
    }
    assert expected <= set(ROLES)
    assert expected <= set(ROLE_PROMPTS)
    for role_id in expected:
        handoff = Handoff.model_validate({"role": role_id, "reason": "章节匹配"})
        assert handoff.role == role_id
    assert role_for("generate", "logic").id == "logic"
    assert role_for("diagnose", "asset").id == "asset"


def test_health_advertises_p4_p5_methods(desk):
    work, _, _ = desk
    health = _call(work, "system.health", {})
    for method in ("git.detect", "git.status", "project.derive", "preview.responsive", "preview.storage_verify", "logic.run_cases"):
        assert method in health["capabilities"], method


def test_git_detect_and_status_via_dispatch(desk):
    work, project, _ = desk
    detected = _call(work, "git.detect", {"project_id": project["project_id"]})
    assert "git_available" in detected
    assert detected["fallback"] == "local_snapshots"
    status = _call(work, "git.status", {"project_id": project["project_id"]})
    assert status["fallback"] == "local_snapshots"
    with pytest.raises(Fault) as exc:
        _call(work, "git.status", {"project_id": project["project_id"], "extra": 1})
    assert exc.value.code == "INVALID_PARAMS"


def test_project_derive_via_dispatch_keeps_source_untouched(desk):
    work, project, derived_dir = desk
    before_rev = project["revision"]
    derived = _call(
        work,
        "project.derive",
        {
            "source_project_id": project["project_id"],
            "target_assignment_id": "P11",
            "name": "主项目-P11",
            "_authorized_path": str(derived_dir),
            "_host_nonce": "host-wiring",
        },
    )
    assert derived["project_id"] != project["project_id"]
    assert derived["derived_from_project_id"] == project["project_id"]
    assert work.files(project["project_id"])["revision"] == before_rev


def test_p5_browser_methods_via_dispatch(desk):
    work, project, _ = desk
    # 写入纯逻辑函数并经隔离浏览器运行用例
    js_code = "function sum(arr) { return arr.reduce(function(a, b) { return a + b; }, 0); }\n"
    work.save(
        {
            "project_id": project["project_id"],
            "path": "main.js",
            "text": js_code,
            "base_hash": [f["hash"] for f in project["files"] if f["path"] == "main.js"][0],
            "expected_revision": project["revision"],
            "operation_id": "op-logic-1",
        }
    )
    logic_res = _call(
        work,
        "logic.run_cases",
        {
            "project_id": project["project_id"],
            "path": "main.js",
            "cases": [
                {"name": "sum", "call": "sum([1, 2, 3])", "expected": 6},
                {"name": "empty", "call": "sum([])", "expected": 0},
            ],
        },
    )
    assert logic_res["status"] == "pass" and logic_res["passed"] == 2

    resp = _call(work, "preview.responsive", {"project_id": project["project_id"], "entry": "index.html"})
    assert len(resp["viewports"]) == 3
    assert resp["all_no_overflow"] is True

    storage = _call(
        work,
        "preview.storage_verify",
        {
            "project_id": project["project_id"],
            "entry": "index.html",
            "test_mode": True,
            "actions": [{"kind": "evaluate", "script": "localStorage.setItem('fav', 'DuFu')"}],
        },
    )
    assert storage["status"] == "pass"
    assert "_storage_state" not in storage
