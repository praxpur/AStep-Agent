"""P4（第 1–5 章）候选策略、课程包组装与静态检查辅助。

安全与边界设计：
- 所有策略均可经 ``app.policy.compile_policy`` 与 ``app.course_schema.Policy`` 严格校验；
- 能力权限严格单调累积（ch01 <= ch02 <= ch03 <= ch04 <= ch05）：后续章节继承前置章节的
  ``write_scopes``、``html_rules`` 与 ``css_rules``，只做增量开放；
- 第 1、2 章严禁 CSS/JS（``css_rules={}``、``js_rules={}``）；
- 第 3 章在 ``tests/fixtures/p3-corpus/ch03.policy.candidate.json`` 基础上继承第 1–2 章 HTML 与写范围；
- 第 4 章在第 3 章基础上开放盒模型、浮动定位与 Flex/Grid，但严禁 ``@media``（不教响应式）与 JS；
- 第 5 章在第 4 章基础上开放滤镜混合、过渡、变形与 ``@keyframes``，通过 ``include_electives`` 控制选学新特性，
  严禁 ``@media``，并配合只读受保护模板 ``reduced-motion.css`` 保障减少动态效果。
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Mapping

import html5lib
import tinycss2

from .paths import overlaps
from .policy import CompiledPolicy, compile_policy
from .protocol import Fault

REDUCED_MOTION_FILE = "reduced-motion.css"
REDUCED_MOTION_TEMPLATE = (
    "/* 受保护教材模板：尊重系统“减少动态效果”偏好（第5章只读模板，不可由 AI 修改） */\n"
    "@media (prefers-reduced-motion: reduce) {\n"
    "  *,\n"
    "  *::before,\n"
    "  *::after {\n"
    "    animation-duration: 0.01ms !important;\n"
    "    animation-iteration-count: 1 !important;\n"
    "    transition-duration: 0.01ms !important;\n"
    "    scroll-behavior: auto !important;\n"
    "  }\n"
    "}\n"
)

_CH01_KNOWLEDGE = [
    "ch01.intro.media_literacy",
    "ch01.1_1.web_elements",
    "ch01.1_2.web_composition",
    "ch01.2_1.web_concepts",
    "ch01.2_2.addressing_dns",
    "ch01.2_3.static_vs_dynamic",
    "ch01.2_4.web_workflow",
    "ch01.3.ecosystem",
    "ch01.4_1.editors_browsers",
    "ch01.4_2_and_1_6.git_archive",
    "ch01.5.human_ai_collab",
    "ch01.p01_practice.minimal_page",
]

_CH02_KNOWLEDGE = [
    "ch02.1_1.tags_and_dom",
    "ch02.1_2_to_4.history_engines_standards",
    "ch02.2_1_to_2.structure_and_syntax",
    "ch02.2_3.head_metadata",
    "ch02.3_1.containers_id_class",
    "ch02.3_2.text_and_entities",
    "ch02.3_3.semantic_tags",
    "ch02.4_1.images",
    "ch02.4_2.audio_video",
    "ch02.4_3.iframe",
    "ch02.5.hyperlinks",
    "ch02.6.tables",
    "ch02.7_1_to_3.forms_controls_a11y",
    "ch02.7_4.browser_apis_extension",
]

_CH04_KNOWLEDGE = [
    "ch04.1.box_model",
    "ch04.2.float_position",
    "ch04.3.flex",
    "ch04.4.grid",
    "ch04.5.layout_case",
]

_CH05_KNOWLEDGE = [
    "ch05.1.filter_blend",
    "ch05.2.transition",
    "ch05.3.animation",
    "ch05.4.transform",
    "ch05.5.new_features",
]

_CH04_EXTRA_HTML_TAGS = [
    "h6",
    "aside",
    "figure",
    "figcaption",
    "caption",
    "tfoot",
    "dl",
    "dt",
    "dd",
    "colgroup",
    "col",
]

_CH04_EXTRA_HTML_ATTRS = [
    "target",
    "width",
    "height",
    "colspan",
    "rowspan",
    "scope",
    "headers",
    "role",
    "aria-label",
]

_CH04_CSS_PROPERTIES: dict[str, list[str]] = {
    "box-sizing": ["content-box", "border-box"],
    "margin": [],
    "margin-top": [],
    "margin-right": [],
    "margin-bottom": [],
    "margin-left": [],
    "padding": [],
    "padding-top": [],
    "padding-right": [],
    "padding-bottom": [],
    "padding-left": [],
    "width": [],
    "height": [],
    "min-width": [],
    "max-width": [],
    "min-height": [],
    "max-height": [],
    "overflow": ["visible", "hidden", "scroll", "auto", "clip"],
    "overflow-x": ["visible", "hidden", "scroll", "auto", "clip"],
    "overflow-y": ["visible", "hidden", "scroll", "auto", "clip"],
    "outline": [],
    "outline-width": [],
    "outline-style": ["none", "solid", "dashed", "dotted"],
    "outline-color": [],
    "outline-offset": [],
    "display": [
        "none",
        "block",
        "inline",
        "inline-block",
        "flex",
        "inline-flex",
        "grid",
        "inline-grid",
        "flow-root",
        "table",
        "table-row",
        "table-cell",
    ],
    "visibility": ["visible", "hidden", "collapse"],
    "opacity": [],
    "float": ["left", "right", "none", "inline-start", "inline-end"],
    "clear": ["none", "left", "right", "both", "inline-start", "inline-end"],
    "position": ["static", "relative", "absolute", "fixed", "sticky"],
    "top": [],
    "right": [],
    "bottom": [],
    "left": [],
    "z-index": [],
    "flex": [],
    "flex-direction": ["row", "row-reverse", "column", "column-reverse"],
    "flex-wrap": ["nowrap", "wrap", "wrap-reverse"],
    "flex-flow": [],
    "flex-grow": [],
    "flex-shrink": [],
    "flex-basis": [],
    "justify-content": [
        "flex-start",
        "flex-end",
        "center",
        "space-between",
        "space-around",
        "space-evenly",
        "start",
        "end",
    ],
    "align-items": ["stretch", "flex-start", "flex-end", "center", "baseline", "start", "end"],
    "align-content": [
        "stretch",
        "flex-start",
        "flex-end",
        "center",
        "space-between",
        "space-around",
        "space-evenly",
    ],
    "align-self": ["auto", "stretch", "flex-start", "flex-end", "center", "baseline"],
    "order": [],
    "grid": [],
    "grid-template": [],
    "grid-template-columns": [],
    "grid-template-rows": [],
    "grid-template-areas": [],
    "grid-auto-columns": [],
    "grid-auto-rows": [],
    "grid-auto-flow": ["row", "column", "dense", "row dense", "column dense"],
    "grid-column": [],
    "grid-column-start": [],
    "grid-column-end": [],
    "grid-row": [],
    "grid-row-start": [],
    "grid-row-end": [],
    "grid-area": [],
    "gap": [],
    "row-gap": [],
    "column-gap": [],
    "justify-items": ["start", "end", "center", "stretch"],
    "justify-self": ["auto", "start", "end", "center", "stretch"],
    "place-items": [],
    "place-content": [],
    "place-self": [],
    "aspect-ratio": [],
    "object-fit": ["fill", "contain", "cover", "none", "scale-down"],
    "object-position": [],
    "cursor": ["auto", "default", "pointer", "text", "not-allowed"],
    "list-style": [],
}

_CH05_MOTION_PROPERTIES: dict[str, list[str]] = {
    "filter": [],
    "backdrop-filter": [],
    "mix-blend-mode": [
        "normal",
        "multiply",
        "screen",
        "overlay",
        "darken",
        "lighten",
        "color-dodge",
        "color-burn",
        "hard-light",
        "soft-light",
        "difference",
        "exclusion",
        "hue",
        "saturation",
        "color",
        "luminosity",
    ],
    "isolation": ["auto", "isolate"],
    "transition": [],
    "transition-property": [],
    "transition-duration": [],
    "transition-timing-function": [],
    "transition-delay": [],
    "transform": [],
    "transform-origin": [],
    "transform-style": ["flat", "preserve-3d"],
    "perspective": [],
    "perspective-origin": [],
    "backface-visibility": ["visible", "hidden"],
    "animation": [],
    "animation-name": [],
    "animation-duration": [],
    "animation-timing-function": [],
    "animation-delay": [],
    "animation-iteration-count": [],
    "animation-direction": ["normal", "reverse", "alternate", "alternate-reverse"],
    "animation-fill-mode": ["none", "forwards", "backwards", "both"],
    "animation-play-state": ["running", "paused"],
    "will-change": [],
}

_CH05_ELECTIVE_PROPERTIES: dict[str, list[str]] = {
    "scroll-timeline": [],
    "scroll-timeline-name": [],
    "scroll-timeline-axis": ["block", "inline", "x", "y"],
    "animation-timeline": [],
    "view-timeline": [],
    "view-timeline-name": [],
    "view-timeline-axis": ["block", "inline", "x", "y"],
    "transition-behavior": ["normal", "allow-discrete"],
}


_CH03_CANDIDATE_FALLBACK: dict[str, Any] = {
    "schema_version": 1,
    "id": "ch03.policy.candidate",
    "chapter_id": "ch03",
    "role_id": "visual",
    "knowledge_ids": [
        "ch03.1.css_overview",
        "ch03.2.creation_and_selectors",
        "ch03.3.typography_color",
        "ch03.4.box_display_cascade",
    ],
    "output_types": ["design_spec", "patch_proposal", "diagnostic_report"],
    "tool_ids": [
        "read_project",
        "retrieve_course",
        "propose_patch",
        "validate_patch",
        "capture_preview",
        "snapshot",
    ],
    "write_scopes": ["index.html", "*.html", "*.css"],
    "html_rules": {
        "tags": [
            "html", "head", "meta", "title", "link", "style", "body", "div", "p", "span", "a", "img",
            "br", "hr", "em", "strong", "pre", "blockquote", "h1", "h2", "h3", "h4", "h5", "ul", "ol",
            "li", "table", "thead", "tbody", "tr", "th", "td", "section", "article", "header", "nav",
            "main", "footer", "address",
        ],
        "attributes": [
            "charset", "name", "content", "lang", "id", "class", "style", "title", "href", "src", "alt", "rel",
        ],
        "url_kinds": ["relative", "fragment"],
    },
    "css_rules": {
        "properties": {
            "color": [],
            "background": [],
            "background-color": [],
            "background-image": [],
            "background-repeat": ["repeat", "repeat-x", "repeat-y", "no-repeat", "no-repeat,repeat"],
            "background-position": [],
            "background-attachment": ["scroll", "fixed", "inherit"],
            "background-size": [],
            "background-clip": ["border-box", "padding-box", "content-box"],
            "background-origin": ["padding-box", "border-box", "content-box"],
            "background-blend-mode": [
                "normal", "multiply", "screen", "overlay", "darken", "lighten",
                "color-dodge", "saturation", "color", "luminosity",
            ],
            "font": [],
            "font-family": [],
            "font-size": [],
            "font-weight": [],
            "font-style": ["normal", "italic", "oblique"],
            "font-variant": ["normal", "small-caps"],
            "text-align": ["left", "center", "right", "justify"],
            "text-indent": [],
            "line-height": [],
            "word-spacing": [],
            "letter-spacing": [],
            "text-decoration": ["none", "underline", "overline", "line-through"],
            "text-transform": ["none", "uppercase", "lowercase", "capitalize"],
            "white-space": ["normal", "pre", "nowrap", "pre-wrap", "pre-line"],
            "text-overflow": ["clip", "ellipsis"],
            "text-shadow": [],
            "vertical-align": ["top", "middle", "bottom"],
            "display": ["none", "block", "inline", "inline-block"],
            "visibility": ["hidden"],
            "width": [],
            "height": [],
            "margin": [],
            "padding": [],
            "padding-top": [],
            "padding-bottom": [],
            "border": [],
            "border-style": [
                "none", "dotted", "dashed", "solid", "double", "groove", "ridge", "inset", "outset",
            ],
            "border-width": [],
            "border-color": [],
            "border-top": [],
            "border-right": [],
            "border-bottom": [],
            "border-left": [],
            "border-top-style": [
                "none", "dotted", "dashed", "solid", "double", "groove", "ridge", "inset", "outset",
            ],
            "border-right-style": [
                "none", "dotted", "dashed", "solid", "double", "groove", "ridge", "inset", "outset",
            ],
            "border-bottom-style": [
                "none", "dotted", "dashed", "solid", "double", "groove", "ridge", "inset", "outset",
            ],
            "border-left-style": [
                "none", "dotted", "dashed", "solid", "double", "groove", "ridge", "inset", "outset",
            ],
            "border-top-width": [],
            "border-right-width": [],
            "border-bottom-width": [],
            "border-left-width": [],
            "border-top-color": [],
            "border-right-color": [],
            "border-bottom-color": [],
            "border-left-color": [],
            "border-collapse": ["separate", "collapse"],
            "border-radius": [],
            "border-top-left-radius": [],
            "border-top-right-radius": [],
            "border-bottom-right-radius": [],
            "border-bottom-left-radius": [],
            "box-shadow": [],
            "border-image": [],
            "border-image-source": [],
            "border-image-slice": [],
            "border-image-width": [],
            "border-image-outset": [],
            "border-image-repeat": ["stretch", "repeat", "round", "space"],
            "list-style-type": [
                "none", "disc", "circle", "square", "decimal", "decimal-leading-zero",
                "lower-alpha", "upper-alpha", "lower-latin", "upper-latin", "lower-roman", "upper-roman",
            ],
            "list-style-position": ["inside", "outside"],
            "list-style-image": [],
            "content": [],
        },
        "at_rules": ["import"],
    },
    "js_rules": {"node_types": [], "globals": [], "member_access": "deny", "allowed_members": []},
    "external_network": False,
    "dependency_changes": False,
    "review_state": "needs_review",
    "model_call_limit": 12,
    "tool_call_limit": 30,
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _load_ch03_candidate() -> dict[str, Any]:
    candidates = [
        _repo_root() / "tests" / "fixtures" / "p3-corpus" / "ch03.policy.candidate.json",
        Path.cwd() / "tests" / "fixtures" / "p3-corpus" / "ch03.policy.candidate.json",
        Path(sys.executable).resolve().parent / "courses" / "ch03.policy.candidate.json",
    ]
    for candidate_path in candidates:
        if candidate_path.is_file():
            return json.loads(candidate_path.read_text(encoding="utf-8"))
    return copy.deepcopy(_CH03_CANDIDATE_FALLBACK)


def _dedup_list(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _merge_css_properties(
    base: Mapping[str, list[str]],
    extra: Mapping[str, list[str]],
) -> dict[str, list[str]]:
    """合并 CSS 属性白名单；任一方为空列表（不限取值）时结果保持空列表。"""
    merged: dict[str, list[str]] = {k: list(v) for k, v in base.items()}
    for prop, values in extra.items():
        if prop not in merged:
            merged[prop] = list(values)
            continue
        existing = merged[prop]
        if not existing or not values:
            merged[prop] = []
        else:
            merged[prop] = _dedup_list([*existing, *values])
    return merged


def _ch01_policy() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "id": "ch01.policy",
        "chapter_id": "ch01",
        "role_id": "environment",
        "knowledge_ids": list(_CH01_KNOWLEDGE),
        "output_types": ["diagnostic_report", "patch_proposal", "design_spec", "release_bundle"],
        "tool_ids": [
            "read_project",
            "retrieve_course",
            "propose_patch",
            "validate_patch",
            "capture_preview",
            "snapshot",
            "export_site",
        ],
        # 项目一（P01）要求学生在第 1 章就创建并改写自己的 HTML 页面，
        # 因此 ch01 必须开放 *.html；ch02 起的其余章节在继承该范围的基础上继续累加。
        "write_scopes": ["index.html", "*.html", "docs/*.md", "*.md", "*.txt"],
        "html_rules": {
            "tags": [
                "html",
                "head",
                "meta",
                "title",
                "body",
                "h1",
                "h2",
                "h3",
                "p",
                "img",
                "a",
                "ul",
                "ol",
                "li",
                "br",
                "hr",
                "strong",
                "em",
            ],
            "attributes": [
                "lang",
                "charset",
                "name",
                "content",
                "id",
                "class",
                "src",
                "alt",
                "href",
                "title",
                "width",
                "height",
            ],
            "url_kinds": ["relative", "fragment"],
        },
        "css_rules": {},
        "js_rules": {},
        "external_network": False,
        "dependency_changes": False,
        "review_state": "needs_review",
        "model_call_limit": 12,
        "tool_call_limit": 30,
    }


def _ch02_policy() -> dict[str, Any]:
    base = _ch01_policy()
    ch02_tags = [
        "html",
        "head",
        "meta",
        "title",
        "body",
        "div",
        "span",
        "p",
        "br",
        "hr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "blockquote",
        "q",
        "cite",
        "pre",
        "code",
        "kbd",
        "samp",
        "var",
        "em",
        "strong",
        "b",
        "i",
        "small",
        "sub",
        "sup",
        "del",
        "ins",
        "abbr",
        "address",
        "ul",
        "ol",
        "li",
        "dl",
        "dt",
        "dd",
        "header",
        "nav",
        "main",
        "section",
        "article",
        "aside",
        "footer",
        "figure",
        "figcaption",
        "details",
        "summary",
        "mark",
        "time",
        "a",
        "img",
        "audio",
        "video",
        "source",
        "track",
        "picture",
        "table",
        "caption",
        "colgroup",
        "col",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "th",
        "td",
        "form",
        "label",
        "input",
        "textarea",
        "select",
        "optgroup",
        "option",
        "button",
        "fieldset",
        "legend",
        "datalist",
        "output",
        "progress",
        "meter",
    ]
    ch02_attributes = [
        "lang",
        "charset",
        "name",
        "content",
        "id",
        "class",
        "title",
        "hidden",
        "tabindex",
        "role",
        "aria-label",
        "aria-labelledby",
        "aria-describedby",
        "aria-required",
        "aria-live",
        "datetime",
        "open",
        "cite",
        "href",
        "src",
        "srcset",
        "sizes",
        "alt",
        "target",
        "rel",
        "download",
        "width",
        "height",
        "controls",
        "autoplay",
        "loop",
        "muted",
        "preload",
        "poster",
        "type",
        "media",
        "kind",
        "srclang",
        "label",
        "default",
        "loading",
        "colspan",
        "rowspan",
        "scope",
        "headers",
        "span",
        "action",
        "method",
        "enctype",
        "for",
        "value",
        "placeholder",
        "required",
        "disabled",
        "readonly",
        "checked",
        "selected",
        "multiple",
        "min",
        "max",
        "step",
        "minlength",
        "maxlength",
        "pattern",
        "autocomplete",
        "autofocus",
        "rows",
        "cols",
        "wrap",
        "accept",
        "list",
        "form",
    ]
    return {
        "schema_version": 1,
        "id": "ch02.policy",
        "chapter_id": "ch02",
        "role_id": "semantic",
        "knowledge_ids": list(_CH02_KNOWLEDGE),
        "output_types": [
            "content_outline",
            "patch_proposal",
            "design_spec",
            "asset_manifest",
            "diagnostic_report",
            "test_report",
        ],
        "tool_ids": [
            "read_project",
            "retrieve_course",
            "propose_patch",
            "validate_patch",
            "capture_preview",
            "import_asset",
            "snapshot",
        ],
        "write_scopes": _dedup_list([*base["write_scopes"], "index.html", "*.html"]),
        "html_rules": {
            "tags": _dedup_list([*base["html_rules"]["tags"], *ch02_tags]),
            "attributes": _dedup_list([*base["html_rules"]["attributes"], *ch02_attributes]),
            "url_kinds": _dedup_list([*base["html_rules"]["url_kinds"], "relative", "fragment"]),
        },
        "css_rules": {},
        "js_rules": {},
        "external_network": False,
        "dependency_changes": False,
        "review_state": "needs_review",
        "model_call_limit": 12,
        "tool_call_limit": 30,
    }


def _ch03_policy() -> dict[str, Any]:
    base = _ch02_policy()
    candidate = _load_ch03_candidate()
    ch03_html = candidate.get("html_rules") or {}
    candidate["write_scopes"] = _dedup_list([*base["write_scopes"], *(candidate.get("write_scopes") or [])])
    candidate["html_rules"] = {
        "tags": _dedup_list([*base["html_rules"]["tags"], *(ch03_html.get("tags") or [])]),
        "attributes": _dedup_list([*base["html_rules"]["attributes"], *(ch03_html.get("attributes") or [])]),
        "url_kinds": _dedup_list([*base["html_rules"]["url_kinds"], *(ch03_html.get("url_kinds") or [])]),
    }
    return candidate


def _ch04_policy() -> dict[str, Any]:
    base = p4_policy_for("ch03")
    html_tags = _dedup_list([*base["html_rules"]["tags"], *_CH04_EXTRA_HTML_TAGS])
    html_attrs = _dedup_list([*base["html_rules"]["attributes"], *_CH04_EXTRA_HTML_ATTRS])
    properties = _merge_css_properties(base["css_rules"]["properties"], _CH04_CSS_PROPERTIES)
    at_rules = _dedup_list([*(base["css_rules"].get("at_rules") or []), "import"])

    return {
        "schema_version": 1,
        "id": "ch04.policy",
        "chapter_id": "ch04",
        "role_id": "layout",
        "knowledge_ids": list(_CH04_KNOWLEDGE),
        "output_types": ["design_spec", "patch_proposal", "diagnostic_report", "test_report"],
        "tool_ids": [
            "read_project",
            "retrieve_course",
            "propose_patch",
            "validate_patch",
            "capture_preview",
            "snapshot",
        ],
        "write_scopes": list(base["write_scopes"]),
        "html_rules": {
            "tags": html_tags,
            "attributes": html_attrs,
            "url_kinds": list(base["html_rules"]["url_kinds"]),
        },
        "css_rules": {
            "properties": properties,
            # 第 4 章严禁 @media（测试窄窗口不等于教响应式）
            "at_rules": at_rules,
        },
        "js_rules": copy.deepcopy(base["js_rules"]),
        "external_network": False,
        "dependency_changes": False,
        "review_state": "needs_review",
        "model_call_limit": 12,
        "tool_call_limit": 30,
    }


def _ch05_policy(*, include_electives: bool = False) -> dict[str, Any]:
    base = p4_policy_for("ch04")
    properties = _merge_css_properties(base["css_rules"]["properties"], _CH05_MOTION_PROPERTIES)
    at_rules = _dedup_list([*(base["css_rules"].get("at_rules") or []), "keyframes"])
    if include_electives:
        properties = _merge_css_properties(properties, _CH05_ELECTIVE_PROPERTIES)
        at_rules = _dedup_list([*at_rules, "starting-style"])

    return {
        "schema_version": 1,
        "id": "ch05.policy",
        "chapter_id": "ch05",
        "role_id": "motion",
        "knowledge_ids": list(_CH05_KNOWLEDGE),
        "output_types": ["design_spec", "patch_proposal", "diagnostic_report", "test_report"],
        "tool_ids": [
            "read_project",
            "retrieve_course",
            "propose_patch",
            "validate_patch",
            "capture_preview",
            "snapshot",
        ],
        "write_scopes": list(base["write_scopes"]),
        "html_rules": copy.deepcopy(base["html_rules"]),
        "css_rules": {
            "properties": properties,
            # 第 5 章严禁 @media；减少动态效果由只读受保护模板 reduced-motion.css 提供
            "at_rules": at_rules,
        },
        "js_rules": copy.deepcopy(base["js_rules"]),
        "external_network": False,
        "dependency_changes": False,
        "review_state": "needs_review",
        "model_call_limit": 12,
        "tool_call_limit": 30,
    }


def p4_policy_for(chapter_id: str, *, include_electives: bool = False) -> dict[str, Any]:
    """构造第 1–5 章可经 ``compile_policy()`` 编译的完整候选策略。"""
    if chapter_id == "ch01":
        return _ch01_policy()
    if chapter_id == "ch02":
        return _ch02_policy()
    if chapter_id == "ch03":
        return _ch03_policy()
    if chapter_id == "ch04":
        return _ch04_policy()
    if chapter_id == "ch05":
        return _ch05_policy(include_electives=include_electives)
    raise ValueError(f"P4 仅支持 ch01–ch05，收到: {chapter_id!r}")


def compile_p4_policy(
    chapter_id: str,
    *,
    include_electives: bool = False,
    course_version: str = "0.4.0-p4",
    protected_files: tuple[str, ...] | list[str] | None = None,
) -> CompiledPolicy:
    """便捷编译第 1–5 章策略；ch05 默认保护 ``reduced-motion.css``。"""
    raw = p4_policy_for(chapter_id, include_electives=include_electives)
    if protected_files is None:
        protected = (REDUCED_MOTION_FILE,) if chapter_id == "ch05" else ()
    else:
        protected = tuple(protected_files)
    return compile_policy(raw, course_version=course_version, protected_files=protected)


def _walk_at_rules(rules, out: list[dict[str, Any]]) -> None:
    for rule in rules:
        if rule.type != "at-rule":
            continue
        name = (rule.at_keyword or "").strip().lower().lstrip("@")
        prelude = tinycss2.serialize(rule.prelude).strip()
        out.append(
            {
                "name": name,
                "prelude": prelude,
                "line": int(getattr(rule, "source_line", 1) or 1),
                "column": int(getattr(rule, "source_column", 1) or 1),
            }
        )
        if rule.content is not None:
            _walk_at_rules(
                tinycss2.parse_rule_list(rule.content, skip_comments=True, skip_whitespace=True),
                out,
            )


def check_no_media_queries(css_source: str, path: str = "style.css") -> dict[str, Any]:
    """用 tinycss2 检查 CSS 是否包含第 4/5 章禁止的 ``@media`` 规则。"""
    rules = tinycss2.parse_stylesheet(css_source, skip_comments=True, skip_whitespace=True)
    at_rules: list[dict[str, Any]] = []
    _walk_at_rules(rules, at_rules)
    media_issues = [
        {
            "code": "CH04_CH05_MEDIA_QUERY_DENIED",
            "path": path,
            "line": item["line"],
            "column": item["column"],
            "message": f"当前章节禁止生成 @media 规则（第 9 章才开放响应式媒体查询）：@media {item['prelude']}",
        }
        for item in at_rules
        if item["name"] == "media"
    ]
    return {
        "ok": not media_issues,
        "has_media_query": bool(media_issues),
        "issues": media_issues,
    }


def _first_px_number(tokens) -> float | None:
    for token in tokens:
        if token.type == "dimension" and token.lower_unit == "px":
            return float(token.value)
    return None


def check_ch04_layout_risks(
    css_source: str,
    *,
    path: str = "style.css",
    viewport_width: int = 375,
) -> dict[str, Any]:
    """第 4 章窄窗口/溢出/浮动塌陷与 @media 静态检查辅助。"""
    media_check = check_no_media_queries(css_source, path=path)
    rules = tinycss2.parse_stylesheet(css_source, skip_comments=True, skip_whitespace=True)
    overflow_risks: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    has_float = False
    has_clear_or_flow_root = False

    for rule in rules:
        if rule.type != "qualified-rule":
            continue
        selector = tinycss2.serialize(rule.prelude).strip()
        decls = tinycss2.parse_declaration_list(rule.content, skip_comments=True, skip_whitespace=True)
        decl_map: dict[str, tuple[Any, int]] = {}
        for decl in decls:
            if decl.type != "declaration":
                continue
            name = (decl.lower_name or "").strip().lower()
            decl_map[name] = (decl.value, int(getattr(decl, "source_line", 1) or 1))

        if "float" in decl_map:
            float_val = tinycss2.serialize(decl_map["float"][0]).strip().lower()
            if float_val != "none":
                has_float = True
        if "clear" in decl_map:
            clear_val = tinycss2.serialize(decl_map["clear"][0]).strip().lower()
            if clear_val != "none":
                has_clear_or_flow_root = True
        if "display" in decl_map and "flow-root" in tinycss2.serialize(decl_map["display"][0]).lower():
            has_clear_or_flow_root = True
        if "overflow" in decl_map and tinycss2.serialize(decl_map["overflow"][0]).strip().lower() in {"hidden", "auto"}:
            has_clear_or_flow_root = True

        if "width" in decl_map:
            px_val = _first_px_number(decl_map["width"][0])
            if px_val is not None and px_val > viewport_width and "max-width" not in decl_map:
                overflow_risks.append(
                    {
                        "code": "NARROW_VIEWPORT_OVERFLOW_RISK",
                        "path": path,
                        "line": decl_map["width"][1],
                        "selector": selector,
                        "message": f"固定宽度 {px_val:g}px 大于窄窗口 {viewport_width}px 且未设置 max-width，可能造成横向溢出",
                    }
                )

    if has_float and not has_clear_or_flow_root:
        warnings.append(
            {
                "code": "FLOAT_CLEAR_CHECK",
                "path": path,
                "line": 1,
                "message": "检测到 float 规则但未检测到 clear / flow-root / overflow 清除浮动设置，请确认父容器高度未塌陷",
            }
        )

    return {
        "ok": media_check["ok"],
        "has_media_query": media_check["has_media_query"],
        "issues": media_check["issues"],
        "overflow_risks": overflow_risks,
        "warnings": warnings,
        "viewport_width": viewport_width,
    }


def check_ch05_reduced_motion(
    html_source: str = "",
    css_source: str = "",
    *,
    protected_template_name: str = REDUCED_MOTION_FILE,
    project_files: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """第 5 章静态检查：AI CSS 不含 @media，且存在完整只读受保护减少动态模板。"""
    media_check = check_no_media_queries(css_source, path="style.css")
    issues = list(media_check["issues"])

    template_linked = False
    if html_source.strip():
        tree = html5lib.HTMLParser(namespaceHTMLElements=False).parse(html_source)
        for node in tree.iter():
            if not isinstance(node.tag, str) or node.tag.lower() != "link":
                continue
            rel = (node.attrib.get("rel") or "").strip().lower().split()
            href = (node.attrib.get("href") or "").strip()
            if "stylesheet" in rel and href.casefold() == protected_template_name.casefold():
                template_linked = True
                break

    template_present = False
    has_prefers_reduced_motion = False
    template_intact = False
    if project_files is not None and protected_template_name in project_files:
        template_present = True
        tpl_text = project_files[protected_template_name]
        tpl_rules = tinycss2.parse_stylesheet(tpl_text, skip_comments=True, skip_whitespace=True)
        at_rules: list[dict[str, Any]] = []
        _walk_at_rules(tpl_rules, at_rules)
        has_prefers_reduced_motion = any(
            item["name"] == "media" and "prefers-reduced-motion" in item["prelude"].lower()
            for item in at_rules
        )
        template_intact = tpl_text == REDUCED_MOTION_TEMPLATE
        if not has_prefers_reduced_motion or not template_intact:
            issues.append(
                {
                    "code": "PROTECTED_TEMPLATE_MODIFIED",
                    "path": protected_template_name,
                    "line": 1,
                    "column": 1,
                    "message": f"受保护模板 {protected_template_name} 内容与教材只读模板不一致或缺少 prefers-reduced-motion",
                }
            )
    elif project_files is not None:
        issues.append(
            {
                "code": "PROTECTED_TEMPLATE_MISSING",
                "path": protected_template_name,
                "line": 1,
                "column": 1,
                "message": f"缺少第 5 章受保护减少动态模板 {protected_template_name}",
            }
        )

    return {
        "ok": not issues,
        "has_media_query": media_check["has_media_query"],
        "template_present": template_present,
        "template_linked": template_linked,
        "has_prefers_reduced_motion": has_prefers_reduced_motion,
        "template_intact": template_intact,
        "issues": issues,
    }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_p4_course_package(destination: Path | str, *, include_electives: bool = False) -> Path:
    """基于 ``courses/frontend/package`` 组装含 P01–P08 试行策略与受保护模板的独立课程包。"""
    source_pkg = (_repo_root() / "courses" / "frontend" / "package").resolve()
    dest = Path(destination).resolve()
    if overlaps(dest, source_pkg):
        raise Fault("COURSE_PATH_DENIED", "目标课程包目录不能与源课程包 courses/frontend/package 重叠")
    if dest.exists() and any(dest.iterdir()):
        raise Fault("ALREADY_EXISTS", f"目标课程包目录已存在且非空: {dest}")

    shutil.copytree(source_pkg, dest, dirs_exist_ok=True)

    # 1. 写入第 1–5 章 P4 试行策略（第 3 章复用 candidate，id 保持 ch03.policy 以匹配 P04/P05）
    for chapter_id in ("ch01", "ch02", "ch03", "ch04", "ch05"):
        policy_data = p4_policy_for(chapter_id, include_electives=include_electives)
        if chapter_id == "ch03":
            policy_data["id"] = "ch03.policy"
        _write_json(dest / "policies" / f"{chapter_id}.json", policy_data)

    # 2. P01–P07 放开自身项目文件的写入保护；P08 引入只读受保护模板 reduced-motion.css
    for idx in range(1, 8):
        assignment_path = dest / "assignments" / f"P{idx:02d}" / "assignment.json"
        assignment = json.loads(assignment_path.read_text(encoding="utf-8"))
        assignment["protected_files"] = []
        _write_json(assignment_path, assignment)

    p08_dir = dest / "assignments" / "P08"
    p08_starter = p08_dir / "starter"
    (p08_starter / REDUCED_MOTION_FILE).write_text(REDUCED_MOTION_TEMPLATE, encoding="utf-8")
    p08_index = p08_starter / "index.html"
    p08_html = p08_index.read_text(encoding="utf-8")
    if REDUCED_MOTION_FILE not in p08_html:
        p08_html = p08_html.replace(
            "</head>",
            '  <link rel="stylesheet" href="style.css">\n  <link rel="stylesheet" href="reduced-motion.css">\n</head>',
        )
        p08_index.write_text(p08_html, encoding="utf-8")

    p08_assignment_path = p08_dir / "assignment.json"
    p08_assignment = json.loads(p08_assignment_path.read_text(encoding="utf-8"))
    p08_assignment["starter_files"][REDUCED_MOTION_FILE] = f"assignments/P08/starter/{REDUCED_MOTION_FILE}"
    p08_assignment["protected_files"] = [REDUCED_MOTION_FILE]
    _write_json(p08_assignment_path, p08_assignment)

    # 3. 更新 manifest.json 与全量 file_hashes
    manifest_path = dest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["course_version"] = "0.4.0-p4-electives" if include_electives else "0.4.0-p4"
    manifest["title"] = "Web前端教材课程包（P4 第1-5章试行策略）"

    hashes: dict[str, str] = {}
    for file_path in sorted(p for p in dest.rglob("*") if p.is_file()):
        rel = file_path.relative_to(dest).as_posix()
        if rel == "manifest.json":
            continue
        hashes[rel] = _sha256_bytes(file_path.read_bytes())
    manifest["file_hashes"] = hashes
    _write_json(manifest_path, manifest)

    return dest


__all__ = [
    "REDUCED_MOTION_FILE",
    "REDUCED_MOTION_TEMPLATE",
    "build_p4_course_package",
    "check_ch04_layout_risks",
    "check_ch05_reduced_motion",
    "check_no_media_queries",
    "compile_p4_policy",
    "p4_policy_for",
]
