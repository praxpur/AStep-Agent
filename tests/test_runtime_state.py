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
from app.roles.prompts import INTENT_TASKS, ROLE_PROMPTS, build_messages
from app.roles.schemas import (
    DesignSpec,
    DiagnosticReport,
    ExplainAnswer,
    PatchChange,
    PatchEdit,
    PatchProposal,
    SCHEMAS,
    json_schema,
    simplify_json_schema,
)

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
    assert explain.example_language == ""
    example = {"summary": "示例", "explanation": "查看仓库状态", "example_code": "git status"}
    assert ExplainAnswer.model_validate({**example, "example_language": "shell"}).example_language == "shell"
    with pytest.raises(ValidationError):
        ExplainAnswer.model_validate({**example, "example_language": "x" * 33})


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


def test_wire_json_schemas_strip_heavy_constraints_but_keep_structure():
    forbidden = {
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "pattern",
        "format",
    }

    def _collect_keys(node, acc):
        if isinstance(node, list):
            for item in node:
                _collect_keys(item, acc)
        elif isinstance(node, dict):
            for key, value in node.items():
                if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
                    for child in value.values():
                        _collect_keys(child, acc)
                else:
                    acc.add(key)
                    _collect_keys(value, acc)

    for output_type in SCHEMAS:
        schema = json_schema(output_type)
        keys = set()
        _collect_keys(schema, keys)
        assert not (keys & forbidden), f"{output_type} 仍包含受限解码高风险关键字: {keys & forbidden}"
        assert schema["additionalProperties"] is False
        assert "summary" in schema["properties"]

    diag = json_schema("diagnostic_report")
    assert set(diag["$defs"]["Finding"]["properties"]) == {
        "code",
        "message",
        "path",
        "line",
        "hint",
        "evidence",
    }

    preserved = simplify_json_schema(
        {
            "type": "object",
            "properties": {
                "format": {"type": "string", "maxLength": 100, "pattern": "^a$"},
                "count": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["format"],
        }
    )
    assert preserved["properties"]["format"] == {"type": "string"}
    assert preserved["properties"]["count"] == {"type": "integer"}


def test_patch_change_edits_and_mutual_exclusion():
    with pytest.raises(ValidationError):
        PatchEdit.model_validate({"search": "", "replace": "x"})

    edit = PatchEdit.model_validate({"search": "body {", "replace": "main {"})
    assert edit.search == "body {" and edit.replace == "main {"
    assert PatchEdit.model_validate({"search": "remove-me"}).replace == ""

    edit_change = PatchChange.model_validate(
        {"path": "styles.css", "edits": [{"search": "a", "replace": "b"}]}
    )
    assert edit_change.content is None
    assert len(edit_change.edits or []) == 1

    # content=None, edits=None 必须在 Pydantic 层放行，交由 judge_change_set 裁决 PATCH_DESTRUCTIVE_DENIED
    empty_change = PatchChange.model_validate({"path": "styles.css"})
    assert empty_change.content is None and empty_change.edits is None

    # content 与非空 edits 同时传入时必须拒绝
    with pytest.raises(ValidationError, match="同一文件的 content 与 edits 只能二选一"):
        PatchChange.model_validate(
            {
                "path": "styles.css",
                "content": "body { color: red; }",
                "edits": [{"search": "body", "replace": "main"}],
            }
        )

    # 空列表 edits 不冲突
    ok_with_empty_edits = PatchChange.model_validate(
        {"path": "styles.css", "content": "body { color: red; }", "edits": []}
    )
    assert ok_with_empty_edits.content == "body { color: red; }"


def test_build_messages_renders_truncated_files_and_handoff_notes():
    assert "edits" in INTENT_TASKS["generate"]
    assert "…（已截断）" in INTENT_TASKS["generate"]

    long_lines = "\n".join(f"/* line {idx:04d} */" for idx in range(1200))
    assert len(long_lines) > 18000
    msgs = build_messages(
        "layout",
        intent="generate",
        policy_snapshot={"chapter_id": "ch04"},
        context={
            "file_excerpts": {"styles.css": long_lines},
            "truncated_files": ["index.html", "app.js"],
            "handoff_notes": [
                {
                    "from": "visual",
                    "to": "layout",
                    "reason": "需要调整双栏布局",
                    "summary": "已完成配色检查",
                }
            ],
            "scope": {"write_scopes": ["*.css", "index.html"]},
        },
    )
    user_msg = msgs[1]["content"]
    # source_lines limit raised from 18000 -> 32000 so 1200 short lines (~28k chars with line prefixes) fit intact
    assert "/* line 1199 */" in user_msg
    assert "index.html, app.js" in user_msg
    assert "edits" in user_msg
    assert "visual -> layout" in user_msg
    assert "需要调整双栏布局" in user_msg
    assert "已完成配色检查" in user_msg
    ctx_section = user_msg.split("项目与作业上下文：", 1)[1]
    assert '"truncated_files"' not in ctx_section
    assert '"handoff_notes"' not in ctx_section
def test_classroom_prompt_prioritizes_rubric_over_approved_plan():
    context = {"decisions": {"approved_plan": "增加 localStorage"}}
    regular = build_messages("interaction", intent="generate", policy_snapshot={}, context=context)
    classroom = build_messages("interaction", intent="generate", policy_snapshot={}, context={
        **context,
        "classroom_task": {
            "checks": ["两组输入框间距为 16px。", "清空两框并将合计归零。"],
            "sample": "测试 18 + 22 = 40",
            "preview_injects_assets": True,
        },
    })
    assert "16px" in classroom[0]["content"]
    assert "过滤旧方案中的额外功能" in classroom[0]["content"]
    assert "自动加载根目录" in classroom[0]["content"]
    assert "课堂辅助轮" not in regular[0]["content"]
