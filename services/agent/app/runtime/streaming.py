"""Project an unfinished model JSON response into non-actionable reading fields."""
from __future__ import annotations

from typing import Any

from pydantic_core import from_json

from ..paths import sensitive_kinds

# Bound the work and IPC size independently of the full model response limit.
PREVIEW_LIMIT = 32_768
_LIST_FIELDS = {
    "explain_answer": ("key_points", "next_steps"),
    "design_spec": ("layout_notes", "visual_notes", "constraints"),
    "diagnostic_report": ("suggestions",),
}


def reading_preview(prefix: str, output: str, api_key: str = "") -> dict[str, Any]:
    """Parse a prefix afresh, so split escapes and nested arrays never need regex repair."""
    source = prefix[:PREVIEW_LIMIT].lstrip()
    if source.startswith("```"):
        source = source.partition("\n")[2]
    if not source.lstrip().startswith("{"):
        return {}
    try:
        partial = from_json(source, allow_partial="trailing-strings", cache_strings=False)
    except ValueError:
        return {}
    if not isinstance(partial, dict):
        return {}

    def text(value: Any, limit: int = 1000) -> str:
        if not isinstance(value, str):
            return ""
        if api_key:
            value = value.replace(api_key, "[已隐藏凭据]")
        return "[已省略疑似凭据]" if sensitive_kinds(value) else value[:limit]

    answer: dict[str, Any] = {"summary": text(partial.get("summary"), 2000)}
    if partial.get("chapter_boundary") is True:
        return {**answer, "chapter_boundary": True} if answer["summary"] else {}
    if output == "explain_answer":
        answer["explanation"] = text(partial.get("explanation"), 6000)
        answer["example_code"] = text(partial.get("example_code"), 3000)
        if answer["example_code"]:
            answer["example_language"] = text(partial.get("example_language"), 32)
    if output == "diagnostic_report":
        findings = partial.get("findings")
        if isinstance(findings, list):
            # Never grant a location or action based on the model's own claims.
            answer["findings"] = [
                {"message": message, "hint": text(item.get("hint"), 600)}
                for item in findings[:50]
                if isinstance(item, dict) and (message := text(item.get("message")))
            ]
    for field in _LIST_FIELDS.get(output, ()):
        values = partial.get(field)
        if isinstance(values, list):
            answer[field] = [s for value in values[:30] if (s := text(value))]
    # For patch proposals only the summary may leave the runtime before validation.
    return {key: value for key, value in answer.items() if value}
