"""状态机、节点完整性、角色 schema 与预算的单元测试。"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.runtime.budget import Budget
from app.runtime.state import (
    NODES,
    REASONS,
    STATES,
    IllegalTransition,
    assert_transition,
    can_transition,
)
from app.roles import ROLES
from app.roles.prompts import ROLE_PROMPTS
from app.roles.schemas import DesignSpec, DiagnosticReport, ExplainAnswer, PatchProposal

from test_runtime_support import make_desk, make_policy

from app.runtime import TaskService


@pytest.mark.parametrize(
    "current,target",
    [
        ("completed", "running"),
        ("failed", "waiting_apply"),
        ("cancelled", "completed"),
        ("queued", "applying"),
        ("waiting_apply", "validating"),
        ("validating", "completed"),
        ("unknown", "running"),
    ],
)
def test_illegal_transitions_raise(current, target):
    assert not can_transition(current, target)
    with pytest.raises(IllegalTransition):
        assert_transition(current, target)


def test_legal_lifecycle_transitions():
    assert assert_transition("queued", "running") == "running"
    assert assert_transition("running", "waiting_apply") == "waiting_apply"
    assert assert_transition("waiting_apply", "applying") == "applying"
    assert assert_transition("applying", "completed") == "completed"
    assert assert_transition("running", "interrupted") == "interrupted"
    assert assert_transition("interrupted", "running") == "running"
    with pytest.raises(IllegalTransition):
        assert_transition("completed", "failed")


def test_states_and_reasons_are_frozen_by_contract():
    assert set(STATES) == {
        "queued",
        "running",
        "waiting_student",
        "waiting_apply",
        "validating",
        "applying",
        "completed",
        "failed",
        "cancelled",
        "interrupted",
    }
    for code in {
        "policy_denied",
        "provider_unavailable",
        "revision_conflict",
        "budget_exceeded",
        "schema_invalid",
        "scope_denied",
        "unknown_syntax",
    }:
        assert code in REASONS


def test_seventeen_nodes_registered_in_contract_order(tmp_path):
    work = make_desk(tmp_path)
    try:
        service = TaskService(work, policy=make_policy())
        nodes = set(service.graph.get_graph().nodes)
        assert set(NODES) <= nodes
        assert len(NODES) == 17
        assert NODES[0] == "load_context" and NODES[-1] == "finish"
    finally:
        work.close()


def test_role_schemas_are_strict():
    with pytest.raises(ValidationError):
        PatchProposal.model_validate(
            {
                "summary": "x",
                "changes": [{"path": "styles.css", "content": "a"}],
                "extra": 1,
            }
        )
    with pytest.raises(ValidationError):
        PatchProposal.model_validate(
            {"summary": "x", "changes": [{"path": "../escape.css", "content": "a"}]}
        )
    with pytest.raises(ValidationError):
        PatchProposal.model_validate(
            {"summary": "x", "changes": [{"path": "styles.css", "content": 123}]}
        )
    with pytest.raises(ValidationError):
        DiagnosticReport.model_validate(
            {"summary": "x", "findings": [{"code": "BAD", "message": "m", "line": "3"}]}
        )
    with pytest.raises(ValidationError):
        DesignSpec.model_validate({"summary": "x", "constraints": "not-a-list"})
    report = DiagnosticReport.model_validate({"summary": "x", "findings": []})
    assert report.suggestions == []
    spec = DesignSpec.model_validate({"summary": "x"})
    assert spec.layout_notes == []
    with pytest.raises(ValidationError):
        ExplainAnswer.model_validate({"summary": "x", "explanation": "ok", "extra": True})
    explain = ExplainAnswer.model_validate({"summary": "Git 是版本控制工具", "explanation": "可记录每次快照"})
    assert explain.key_points == []
    assert explain.example_code == ""


def test_prompts_do_not_contain_permission_bypass_phrases():
    for role, text in ROLE_PROMPTS.items():
        assert role in ROLES
        assert "忽略" not in text
        assert "不用检查" not in text


def test_budget_counts_and_hard_caps():
    budget = Budget(model_calls=2, tool_calls=1, repair_limit=2, step_limit=2)
    budget.spend_model()
    budget.spend_model()
    with pytest.raises(Exception) as error:
        budget.spend_model()
    assert getattr(error.value, "code", "") == "BUDGET_EXCEEDED"
    budget.spend_tool()
    with pytest.raises(Exception):
        budget.spend_tool()
    budget.spend_step()
    budget.spend_step()
    with pytest.raises(Exception):
        budget.spend_step()
    assert Budget(model_calls=999).model_limit == 12
    assert Budget(tool_calls=999).tool_limit == 30


def test_build_messages_includes_conversation_context():
    from app.roles.prompts import build_messages

    msgs = build_messages(
        "visual",
        intent="diagnose",
        policy_snapshot={"chapter_id": "ch03"},
        context={
            "decisions": {
                "student_request": "为什么字号没生效？",
                "conversation_context": "第1轮[视觉设计] 问：调整字体 => 答：已建议设置 body font-size",
            }
        },
    )
    assert len(msgs) == 2
    assert "此前多轮对话上下文" in msgs[1]["content"]
    assert "第1轮[视觉设计]" in msgs[1]["content"]
