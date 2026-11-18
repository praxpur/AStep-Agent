"""P3 角色注册表。

角色只影响提示与产物类型，不携带权限。所有权限来自 ``CompiledPolicy``。
"""
from __future__ import annotations

from dataclasses import dataclass

from .schemas import DesignSpec, DiagnosticReport, ExplainAnswer, PatchProposal, schema_model, json_schema

OUTPUT_TYPES = ("design_spec", "patch_proposal", "diagnostic_report", "explain_answer")


@dataclass(frozen=True, slots=True)
class RoleDefinition:
    id: str
    title: str
    description: str
    outputs: tuple[str, ...]
    default_output: str


ROLES: dict[str, RoleDefinition] = {
    "visual": RoleDefinition(
        id="visual",
        title="视觉设计",
        description="颜色、字号、间距、边框与可读性；产物以 CSS 提案、设计方案、答疑或诊断为主。",
        outputs=("patch_proposal", "design_spec", "diagnostic_report", "explain_answer"),
        default_output="patch_proposal",
    ),
    "semantic": RoleDefinition(
        id="semantic",
        title="语义结构",
        description="HTML 结构、标题层级与正文可读性；可提交结构提案、设计说明、答疑或诊断。",
        outputs=("patch_proposal", "diagnostic_report", "design_spec", "explain_answer"),
        default_output="patch_proposal",
    ),
    "layout": RoleDefinition(
        id="layout",
        title="布局",
        description="文档流、盒模型、内外边距与对齐；产物为提案、设计说明、答疑或诊断。",
        outputs=("patch_proposal", "design_spec", "diagnostic_report", "explain_answer"),
        default_output="patch_proposal",
    ),
    "tutor": RoleDefinition(
        id="tutor",
        title="诊断导师",
        description="全项目通用教学答疑与诊断伙伴，支持概念问答、代码诊断、设计规划并可转交生成。",
        outputs=("explain_answer", "diagnostic_report", "design_spec"),
        default_output="explain_answer",
    ),
}

INTENT_OUTPUT = {
    "generate": "patch_proposal",
    "diagnose": "diagnostic_report",
    "design": "design_spec",
    "explain": "explain_answer",
}


from .p4_roles import P4_ROLES, P4_ROLE_PROMPTS
from .p5_roles import P5_ROLES, P5_ROLE_PROMPTS
from .p6_roles import P6_ROLES, P6_ROLE_PROMPTS
from .prompts import ROLE_PROMPTS

ROLES.update(P4_ROLES)
ROLES.update(P5_ROLES)
ROLES.update(P6_ROLES)
ROLE_PROMPTS.update(P4_ROLE_PROMPTS)
ROLE_PROMPTS.update(P5_ROLE_PROMPTS)
ROLE_PROMPTS.update(P6_ROLE_PROMPTS)


def get_role(role_id: str) -> RoleDefinition:
    return ROLES.get(role_id, ROLES["visual"])


def output_for_intent(intent: str) -> str:
    try:
        return INTENT_OUTPUT[intent]
    except KeyError:
        raise ValueError(f"未知意图: {intent}") from None


def role_for(intent: str, preferred: str = "") -> RoleDefinition:
    """选择能产出该意图产物的角色；不支持的偏好回退到合适角色。"""
    output = output_for_intent(intent)
    role = get_role(preferred)
    if output in role.outputs:
        return role
    for candidate in ROLES.values():
        if output in candidate.outputs:
            return candidate
    raise ValueError(f"没有角色可以产出 {output}")


def supports(role_id: str, output: str) -> bool:
    return output in get_role(role_id).outputs


__all__ = [
    "ROLES",
    "OUTPUT_TYPES",
    "RoleDefinition",
    "get_role",
    "output_for_intent",
    "role_for",
    "supports",
    "schema_model",
    "json_schema",
    "PatchProposal",
    "DesignSpec",
    "DiagnosticReport",
    "ExplainAnswer",
]
