"""P3 角色产物 schema。全部 pydantic 严格模式，``extra="forbid"``。

安全约束：
- 模型只能提交"内容提案"，不能提交"已验证通过"之类的自证字段；
- 路径必须是项目内相对 POSIX 路径，不允许绝对路径、反斜杠、``..``；
- 产物只描述想做什么，是否允许由 policy 裁决，是否落盘由 apply 决定。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


class PatchEdit(StrictModel):
    search: str = Field(min_length=1, max_length=12000)
    replace: str = Field(default="", max_length=24000)


class PatchChange(StrictModel):
    path: str = Field(min_length=1, max_length=240)
    content: str | None = Field(default=None, description="文件的完整内容；新建或短文件重写时使用，与 edits 二选一")
    edits: list[PatchEdit] | None = Field(
        default=None,
        max_length=30,
        description="局部精确替换列表，与 content 二选一；对截断文件或局部修改优先使用 edits",
    )
    rationale: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def validate_content_or_edits(self) -> "PatchChange":
        if self.content is not None and self.edits:
            raise ValueError("同一文件的 content 与 edits 只能二选一")
        return self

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


class ChapterResponse(StrictModel):
    chapter_boundary: bool = Field(
        default=False,
        description="学生要求使用当前章节未开放的能力时为 true。原因与一个本章可做的替代方案写在 summary。",
    )


class PatchProposal(ChapterResponse):
    summary: str = Field(min_length=1, max_length=2000)
    changes: list[PatchChange] = Field(max_length=20, description="无法合规完成请求时返回空列表，并在 summary 中说明原因")
    handoff: Handoff | None = None


class ModificationPlan(StrictModel):
    kind: Literal['code', 'image']
    instructions: str = Field(min_length=1, max_length=1500)


class DesignSpec(ChapterResponse):
    summary: str = Field(min_length=1, max_length=2000)
    knowledge_ids: list[str] = Field(default_factory=list, max_length=50)
    layout_notes: list[str] = Field(default_factory=list, max_length=30)
    visual_notes: list[str] = Field(default_factory=list, max_length=30)
    constraints: list[str] = Field(default_factory=list, max_length=30)
    change_plan: ModificationPlan | None = None


class Finding(StrictModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Z][A-Z0-9_]*$")
    message: str = Field(min_length=1, max_length=1000)
    path: str = Field(default="", max_length=240)
    line: int = Field(default=1, ge=1, le=1_000_000)
    hint: str = Field(default="", max_length=600)
    evidence: str = Field(default="", max_length=400, description="从给出的文件摘录逐字复制一段同一行的源码；无法引用时留空")


class DiagnosticReport(ChapterResponse):
    summary: str = Field(min_length=1, max_length=2000)
    findings: list[Finding] = Field(default_factory=list, max_length=50)
    suggestions: list[str] = Field(default_factory=list, max_length=30)
    change_plan: ModificationPlan | None = None


class ExplainAnswer(ChapterResponse):
    summary: str = Field(min_length=1, max_length=2000)
    example_language: str = Field(
        default="", max_length=32,
        description="example_code 的语言，如 html、css、javascript、typescript、json、shell 或 powershell。无示例或不确定时留空。",
    )
    example_code: str = Field(default="", max_length=3000)
    explanation: str = Field(min_length=1, max_length=6000)
    key_points: list[str] = Field(default_factory=list, max_length=12)
    next_steps: list[str] = Field(default_factory=list, max_length=8)


SCHEMAS: dict[str, type[StrictModel]] = {
    "patch_proposal": PatchProposal,
    "design_spec": DesignSpec,
    "diagnostic_report": DiagnosticReport,
    "explain_answer": ExplainAnswer,
}


_WIRE_CONSTRAINT_STRIP_KEYS = frozenset(
    {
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
)


def simplify_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """裁剪会引起模型受限解码（如 Google AI Studio / Gemini FST）状态爆炸的量化与正则约束。

    仅用于发送给模型接口的 wire schema；完整字段长度、数组上限与正则校验仍由 ``schema_model`` 在本地执行。
    """

    def _clean(node: Any) -> Any:
        if isinstance(node, list):
            return [_clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        cleaned: dict[str, Any] = {}
        for key, value in node.items():
            if key in _WIRE_CONSTRAINT_STRIP_KEYS:
                continue
            if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
                cleaned[key] = {
                    prop_name: _clean(prop_schema)
                    for prop_name, prop_schema in value.items()
                }
            else:
                cleaned[key] = _clean(value)
        return cleaned

    result = _clean(schema)
    return result if isinstance(result, dict) else {}


def schema_model(output_type: str) -> type[StrictModel]:
    try:
        return SCHEMAS[output_type]
    except KeyError:  # pragma: no cover - 由调用方保证
        raise ValueError(f"未知产物类型: {output_type}") from None


def json_schema(output_type: str) -> dict:
    return simplify_json_schema(schema_model(output_type).model_json_schema())
