"""P3 角色产物 schema。全部 pydantic 严格模式，``extra="forbid"``。

安全约束：
- 模型只能提交"内容提案"，不能提交"已验证通过"之类的自证字段；
- 路径必须是项目内相对 POSIX 路径，不允许绝对路径、反斜杠、``..``；
- 产物只描述想做什么，是否允许由 policy 裁决，是否落盘由 apply 决定。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RoleName = Literal[
    "environment",
    "semantic",
    "visual",
    "layout",
    "motion",
    "logic",
    "dom",
    "interaction",
    "responsive",
    "release",
    "asset",
    "review",
    "tutor",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Handoff(StrictModel):
    """角色转交请求。只改变提示角色，不改变编译后权限。"""

    role: RoleName
    reason: str = Field(min_length=1, max_length=300)


class PatchChange(StrictModel):
    path: str = Field(min_length=1, max_length=240)
    content: str | None = Field(default=None, description="null 表示删除该文件")
    rationale: str = Field(default="", max_length=600)

    @field_validator("path")
    @classmethod
    def safe_relative_path(cls, value: str) -> str:
        if "\\" in value or value.startswith("/") or ":" in value or "\x00" in value:
            raise ValueError("路径必须是项目内相对 POSIX 路径")
        parts = value.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError("路径不允许空段、. 或 ..")
        if any(part.startswith(".") for part in parts):
            raise ValueError("路径不允许隐藏文件或目录")
        if any(ord(char) < 32 for char in value):
            raise ValueError("路径包含控制字符")
        return value


class PatchProposal(StrictModel):
    summary: str = Field(min_length=1, max_length=2000)
    changes: list[PatchChange] = Field(min_length=1, max_length=20)
    handoff: Handoff | None = None


class DesignSpec(StrictModel):
    summary: str = Field(min_length=1, max_length=2000)
    knowledge_ids: list[str] = Field(default_factory=list, max_length=50)
    layout_notes: list[str] = Field(default_factory=list, max_length=30)
    visual_notes: list[str] = Field(default_factory=list, max_length=30)
    constraints: list[str] = Field(default_factory=list, max_length=30)


class Finding(StrictModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Z][A-Z0-9_]*$")
    message: str = Field(min_length=1, max_length=1000)
    path: str = Field(default="", max_length=240)
    line: int = Field(default=1, ge=1, le=1_000_000)
    hint: str = Field(default="", max_length=600)


class DiagnosticReport(StrictModel):
    summary: str = Field(min_length=1, max_length=2000)
    findings: list[Finding] = Field(default_factory=list, max_length=50)
    suggestions: list[str] = Field(default_factory=list, max_length=30)


class ExplainAnswer(StrictModel):
    summary: str = Field(min_length=1, max_length=2000)
    explanation: str = Field(min_length=1, max_length=6000)
    key_points: list[str] = Field(default_factory=list, max_length=12)
    example_code: str = Field(default="", max_length=3000)
    next_steps: list[str] = Field(default_factory=list, max_length=8)


SCHEMAS: dict[str, type[StrictModel]] = {
    "patch_proposal": PatchProposal,
    "design_spec": DesignSpec,
    "diagnostic_report": DiagnosticReport,
    "explain_answer": ExplainAnswer,
}


def schema_model(output_type: str) -> type[StrictModel]:
    try:
        return SCHEMAS[output_type]
    except KeyError:  # pragma: no cover - 由调用方保证
        raise ValueError(f"未知产物类型: {output_type}") from None


def json_schema(output_type: str) -> dict:
    return schema_model(output_type).model_json_schema()
