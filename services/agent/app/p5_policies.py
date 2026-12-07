"""P5 策略构造函数、课程包构建器与项目派生工具（第 6–9 章，P09–P12）。

本模块提供：
1. ``p5_policy_for(chapter_id, *, include_electives=False)``：第 6–9 章可经 ``compile_policy()`` 编译的策略字典；
2. ``compile_p5_policy(...)``：直接编译为不可变 ``CompiledPolicy``；
3. ``derive_project_plan(...)`` / ``derive_project_copy(...)``：P11 从 P02 派生、P12 从 P08 派生独立副本，
   复制文件、选定快照与资产来源记录，绝不修改原项目目录与 revision；
4. ``build_p5_course_package(destination, *, include_electives=False)``：基于原课程包副本生成完整 P5 课程包并重算 hash。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from .courses import capture_directory, validate_package
from .p4_policies import p4_policy_for
from .paths import inside, no_links, overlaps, project_name
from .policy import CompiledPolicy, compile_policy
from .protocol import Fault
from .workspace import digest, revision

BASE_PACKAGE_DIR = Path(__file__).resolve().parents[3] / "courses" / "frontend" / "package"

DERIVATION_SOURCES: dict[str, str] = {
    "P11": "P02",
    "P12": "P08",
}

_SAFE_JS_NODES: list[str] = [
    "Program",
    "BlockStatement",
    "EmptyStatement",
    "ExpressionStatement",
    "ReturnStatement",
    "IfStatement",
    "SwitchStatement",
    "SwitchCase",
    "BreakStatement",
    "ContinueStatement",
    "ForStatement",
    "ForInStatement",
    "ForOfStatement",
    "WhileStatement",
    "DoWhileStatement",
    "TryStatement",
    "CatchClause",
    "ThrowStatement",
    "VariableDeclaration",
    "VariableDeclarator",
    "FunctionDeclaration",
    "FunctionExpression",
    "ArrowFunctionExpression",
    "Identifier",
    "Literal",
    "TemplateLiteral",
    "TemplateElement",
    "ArrayExpression",
    "ObjectExpression",
    "Property",
    "ObjectPattern",
    "ArrayPattern",
    "AssignmentPattern",
    "RestElement",
    "SpreadElement",
    "CallExpression",
    "MemberExpression",
    "AssignmentExpression",
    "BinaryExpression",
    "LogicalExpression",
    "UnaryExpression",
    "UpdateExpression",
    "ConditionalExpression",
    "AwaitExpression",
    "LabeledStatement",
]

_SAFE_JS_GLOBALS: list[str] = [
    "Math",
    "Number",
    "String",
    "Boolean",
    "Array",
    "Object",
    "JSON",
    "parseInt",
    "parseFloat",
    "isNaN",
    "isFinite",
    "console",
    "undefined",
    "NaN",
    "Infinity",
]

_CH06_MEMBERS: list[str] = [
    "length",
    "push",
    "pop",
    "shift",
    "unshift",
    "slice",
    "splice",
    "concat",
    "join",
    "indexOf",
    "includes",
    "find",
    "findIndex",
    "filter",
    "map",
    "reduce",
    "forEach",
    "some",
    "every",
    "sort",
    "reverse",
    "trim",
    "split",
    "replace",
    "toLowerCase",
    "toUpperCase",
    "startsWith",
    "endsWith",
    "charAt",
    "substring",
    "toFixed",
    "toString",
    "isArray",
    "keys",
    "values",
    "entries",
    "assign",
    "parse",
    "stringify",
    "round",
    "floor",
    "ceil",
    "abs",
    "max",
    "min",
    "sqrt",
    "pow",
    "log",
    "warn",
    "error",
    "info",
    # 教学示例与统计数据常见字段
    "id",
    "name",
    "title",
    "author",
    "dynasty",
    "year",
    "category",
    "tag",
    "tags",
    "content",
    "text",
    "lines",
    "score",
    "scores",
    "count",
    "total",
    "sum",
    "average",
    "avg",
    "minScore",
    "maxScore",
    "passed",
    "status",
    "label",
    "type",
    "kind",
    "items",
    "poems",
    "works",
    "list",
    "data",
    "stats",
    "summary",
    "result",
    "key",
    "value",
    "index",
    "words",
    "chars",
    "totalLength",
    "wordCount",
    "charCount",
    "poemCount",
    "authorCount",
    "dynastyCount",
    "description",
    "bio",
    "era",
    "theme",
    "note",
    "notes",
    "empty",
]

_CH07_DOM_MEMBERS: list[str] = [
    "querySelector",
    "querySelectorAll",
    "getElementById",
    "getElementsByClassName",
    "getElementsByTagName",
    "createElement",
    "createTextNode",
    "createDocumentFragment",
    "appendChild",
    "append",
    "prepend",
    "insertBefore",
    "remove",
    "removeChild",
    "replaceChild",
    "replaceChildren",
    "textContent",
    "classList",
    "add",
    "toggle",
    "contains",
    "setAttribute",
    "getAttribute",
    "removeAttribute",
    "hasAttribute",
    "dataset",
    "children",
    "firstElementChild",
    "lastElementChild",
    "nextElementSibling",
    "previousElementSibling",
    "className",
    "tagName",
    "disabled",
    "hidden",
    "alt",
    "src",
    "href",
    "body",
    "head",
    "documentElement",
    "ariaLabel",
    "role",
]

_CH08_INTERACTION_MEMBERS: list[str] = [
    "addEventListener",
    "removeEventListener",
    "preventDefault",
    "stopPropagation",
    "target",
    "currentTarget",
    "code",
    "checked",
    "selectedIndex",
    "focus",
    "blur",
    "click",
    "closest",
    "matches",
    "getItem",
    "setItem",
    "removeItem",
    "clear",
    "tabIndex",
    "ariaPressed",
    "ariaExpanded",
    "ariaLive",
    "ariaHidden",
    "favorite",
    "favorites",
    "filter",
    "query",
    "keyword",
    "mode",
    "active",
    "state",
]

_CH07_HTML_RULES: dict[str, Any] = {
    "tags": [
        "html",
        "head",
        "meta",
        "title",
        "link",
        "body",
        "header",
        "nav",
        "main",
        "section",
        "article",
        "aside",
        "footer",
        "div",
        "span",
        "p",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "a",
        "img",
        "ul",
        "ol",
        "li",
        "button",
        "strong",
        "em",
        "br",
        "hr",
        "figure",
        "figcaption",
    ],
    "attributes": [
        "charset",
        "name",
        "content",
        "lang",
        "id",
        "class",
        "title",
        "href",
        "src",
        "alt",
        "rel",
        "type",
        "disabled",
        "hidden",
        "role",
        "aria-label",
        "aria-live",
        "aria-hidden",
        "data-id",
        "data-role",
    ],
    "url_kinds": ["relative", "fragment"],
}

_CH08_HTML_RULES: dict[str, Any] = {
    "tags": list(
        dict.fromkeys(
            _CH07_HTML_RULES["tags"]
            + ["form", "label", "input", "select", "option", "textarea", "fieldset", "legend"]
        )
    ),
    "attributes": list(
        dict.fromkeys(
            _CH07_HTML_RULES["attributes"]
            + [
                "for",
                "value",
                "placeholder",
                "checked",
                "selected",
                "required",
                "tabindex",
                "aria-pressed",
                "aria-expanded",
                "aria-selected",
                "aria-controls",
                "aria-describedby",
                "data-category",
                "data-filter",
                "data-action",
                "data-favorite",
            ]
        )
    ),
    "url_kinds": ["relative", "fragment"],
}

_CH08_CSS_RULES: dict[str, Any] = {
    "properties": {
        "color": [],
        "background": [],
        "background-color": [],
        "font-family": [],
        "font-size": [],
        "font-weight": [],
        "line-height": [],
        "text-align": ["left", "center", "right", "justify"],
        "text-decoration": ["none", "underline"],
        "list-style": [],
        "list-style-type": ["none", "disc", "circle", "square", "decimal"],
        "display": ["none", "block", "inline", "inline-block", "flex", "inline-flex", "grid"],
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
        "border": [],
        "border-color": [],
        "border-radius": [],
        "width": [],
        "max-width": [],
        "min-height": [],
        "gap": [],
        "flex-direction": ["row", "column"],
        "flex-wrap": ["nowrap", "wrap"],
        "justify-content": ["flex-start", "center", "flex-end", "space-between", "space-around"],
        "align-items": ["stretch", "flex-start", "center", "flex-end"],
        "cursor": ["pointer", "default", "not-allowed"],
        "opacity": [],
        "outline": [],
        "box-shadow": [],
        "transition": [],
    },
    "at_rules": [],
}

_CH09_HTML_RULES: dict[str, Any] = {
    "tags": [
        "html",
        "head",
        "meta",
        "title",
        "link",
        "style",
        "body",
        "header",
        "nav",
        "main",
        "section",
        "article",
        "aside",
        "footer",
        "div",
        "span",
        "p",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "a",
        "img",
        "picture",
        "source",
        "figure",
        "figcaption",
        "ul",
        "ol",
        "li",
        "button",
        "strong",
        "em",
        "br",
        "hr",
        "table",
        "thead",
        "tbody",
        "tr",
        "th",
        "td",
    ],
    "attributes": [
        "charset",
        "name",
        "content",
        "lang",
        "id",
        "class",
        "style",
        "title",
        "href",
        "src",
        "srcset",
        "sizes",
        "media",
        "alt",
        "rel",
        "width",
        "height",
        "loading",
        "type",
        "role",
        "aria-label",
    ],
    "url_kinds": ["relative", "fragment"],
}

_CH09_BASE_CSS_PROPERTIES: dict[str, list[str]] = {
    "color": [],
    "background": [],
    "background-color": [],
    "font-family": [],
    "font-size": [],
    "font-weight": [],
    "line-height": [],
    "text-align": ["left", "center", "right", "justify"],
    "text-decoration": ["none", "underline"],
    "list-style": [],
    "list-style-type": ["none", "disc", "circle", "square", "decimal"],
    "box-sizing": ["content-box", "border-box"],
    "display": ["none", "block", "inline", "inline-block", "flex", "inline-flex", "grid", "inline-grid"],
    "width": [],
    "min-width": [],
    "max-width": [],
    "height": [],
    "min-height": [],
    "max-height": [],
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
    "border": [],
    "border-color": [],
    "border-radius": [],
    "overflow": ["visible", "hidden", "auto", "scroll"],
    "overflow-x": ["visible", "hidden", "auto", "scroll"],
    "object-fit": ["contain", "cover", "fill", "none", "scale-down"],
    "aspect-ratio": [],
    "flex": [],
    "flex-grow": [],
    "flex-shrink": [],
    "flex-basis": [],
    "flex-direction": ["row", "row-reverse", "column", "column-reverse"],
    "flex-wrap": ["nowrap", "wrap", "wrap-reverse"],
    "justify-content": ["flex-start", "center", "flex-end", "space-between", "space-around", "space-evenly"],
    "align-items": ["stretch", "flex-start", "center", "flex-end", "baseline"],
    "align-content": ["stretch", "flex-start", "center", "flex-end", "space-between"],
    "gap": [],
    "row-gap": [],
    "column-gap": [],
    "grid-template-columns": [],
    "grid-template-rows": [],
    "grid-column": [],
    "grid-row": [],
    "order": [],
}

_LOCAL_BOOTSTRAP_CSS = """\
/* 课程包固定本地 Bootstrap 栅格与响应式基础子集（离线无外链） */
*, *::before, *::after { box-sizing: border-box; }
.container { width: 100%; max-width: 1140px; margin-left: auto; margin-right: auto; padding-left: 16px; padding-right: 16px; }
.row { display: flex; flex-wrap: wrap; gap: 16px; }
.col-12 { flex: 0 0 100%; max-width: 100%; }
.img-fluid { max-width: 100%; height: auto; display: block; }
@media (min-width: 768px) {
  .col-md-6 { flex: 0 0 48%; max-width: 48%; }
}
@media (min-width: 1024px) {
  .col-lg-4 { flex: 0 0 31%; max-width: 31%; }
}
"""

_P10_BRIDGE_JS = (
    '"use strict";\n'
    "// 教材预置只读事件桥（受保护文件，学生与 AI 不得改写）。\n"
    "function flaNotifyBridge(statusText) {\n"
    "  return String(statusText || \"\");\n"
    "}\n"
)


def _dedup_list(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _merge_html_rules(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    return {
        "tags": _dedup_list([*base.get("tags", []), *extra.get("tags", [])]),
        "attributes": _dedup_list([*base.get("attributes", []), *extra.get("attributes", [])]),
        "url_kinds": _dedup_list([*base.get("url_kinds", []), *extra.get("url_kinds", [])]),
    }


def _merge_css_properties(
    base: dict[str, list[str]],
    extra: dict[str, list[str]],
) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {k: list(v) for k, v in base.items()}
    for prop, values in extra.items():
        if prop not in merged:
            merged[prop] = list(values)
            continue
        prev = merged[prop]
        # 空列表表示“该属性不限取值”，任一侧为空列表时合并后仍应不限取值。
        if not prev or not values:
            merged[prop] = []
        else:
            merged[prop] = _dedup_list([*prev, *values])
    return merged


def _merge_css_rules(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    return {
        "properties": _merge_css_properties(
            base.get("properties", {}),
            extra.get("properties", {}),
        ),
        "at_rules": _dedup_list([*base.get("at_rules", []), *extra.get("at_rules", [])]),
    }


def p5_policy_for(chapter_id: str, *, include_electives: bool = False) -> dict[str, Any]:
    """返回第 6–9 章可通过 ``compile_policy()`` 编译的策略字典（在 ch05 基础上严格累积递增）。"""
    if chapter_id == "ch06":
        base = p4_policy_for("ch05", include_electives=include_electives)
        base_js = base.get("js_rules") or {}
        return {
            "schema_version": 1,
            "id": "ch06.policy",
            "chapter_id": "ch06",
            "role_id": "logic",
            "knowledge_ids": [
                "ch06.1.js_role_intro",
                "ch06.2.variables_types",
                "ch06.3.flow_control",
                "ch06.4.functions_scope",
                "ch06.5.array_object",
            ],
            "output_types": ["patch_proposal", "design_spec", "test_report", "diagnostic_report"],
            "tool_ids": [
                "read_project",
                "retrieve_course",
                "propose_patch",
                "validate_patch",
                "run_logic_cases",
                "snapshot",
            ],
            "write_scopes": _dedup_list([*base["write_scopes"], "*.js"]),
            "html_rules": copy.deepcopy(base["html_rules"]),
            "css_rules": copy.deepcopy(base["css_rules"]),
            "js_rules": {
                "node_types": _dedup_list([*base_js.get("node_types", []), *_SAFE_JS_NODES]),
                "globals": _dedup_list([*base_js.get("globals", []), *_SAFE_JS_GLOBALS]),
                "member_access": "listed",
                "allowed_members": _dedup_list([*base_js.get("allowed_members", []), *_CH06_MEMBERS]),
            },
            "external_network": False,
            "dependency_changes": False,
            "review_state": "needs_review",
            "model_call_limit": 12,
            "tool_call_limit": 30,
        }

    if chapter_id == "ch07":
        base = p5_policy_for("ch06", include_electives=include_electives)
        base_js = base["js_rules"]
        return {
            "schema_version": 1,
            "id": "ch07.policy",
            "chapter_id": "ch07",
            "role_id": "dom",
            "knowledge_ids": [
                "ch07.1.dom_tree",
                "ch07.2.read_modify",
                "ch07.3.create_insert_remove",
            ],
            "output_types": ["patch_proposal", "design_spec", "diagnostic_report", "test_report"],
            "tool_ids": [
                "read_project",
                "retrieve_course",
                "propose_patch",
                "validate_patch",
                "capture_preview",
                "snapshot",
            ],
            "write_scopes": _dedup_list([*base["write_scopes"], "index.html", "*.html", "*.js"]),
            "html_rules": _merge_html_rules(base["html_rules"], _CH07_HTML_RULES),
            "css_rules": copy.deepcopy(base["css_rules"]),
            "js_rules": {
                "node_types": list(base_js["node_types"]),
                "globals": _dedup_list([*base_js["globals"], "document"]),
                "member_access": base_js["member_access"],
                "allowed_members": _dedup_list([*base_js["allowed_members"], *_CH07_DOM_MEMBERS]),
            },
            "external_network": False,
            "dependency_changes": False,
            "review_state": "needs_review",
            "model_call_limit": 12,
            "tool_call_limit": 30,
        }

    if chapter_id == "ch08":
        base = p5_policy_for("ch07", include_electives=include_electives)
        base_js = base["js_rules"]
        return {
            "schema_version": 1,
            "id": "ch08.policy",
            "chapter_id": "ch08",
            "role_id": "interaction",
            "knowledge_ids": [
                "ch08.1.events",
                "ch08.2.data_model",
                "ch08.3.localstorage_state",
                "ch08.4.dynamic_a11y",
            ],
            "output_types": ["patch_proposal", "design_spec", "test_report", "diagnostic_report"],
            "tool_ids": [
                "read_project",
                "retrieve_course",
                "propose_patch",
                "validate_patch",
                "capture_preview",
                "browser_action",
                "snapshot",
            ],
            "write_scopes": _dedup_list([*base["write_scopes"], "index.html", "*.html", "*.js", "*.css"]),
            "html_rules": _merge_html_rules(base["html_rules"], _CH08_HTML_RULES),
            "css_rules": _merge_css_rules(base["css_rules"], _CH08_CSS_RULES),
            "js_rules": {
                "node_types": list(base_js["node_types"]),
                "globals": _dedup_list([*base_js["globals"], "localStorage"]),
                "member_access": base_js["member_access"],
                "allowed_members": _dedup_list([*base_js["allowed_members"], *_CH08_INTERACTION_MEMBERS]),
            },
            "external_network": False,
            "dependency_changes": False,
            "review_state": "needs_review",
            "model_call_limit": 12,
            "tool_call_limit": 30,
        }

    if chapter_id == "ch09":
        base = p5_policy_for("ch08", include_electives=include_electives)
        extra_properties = {k: list(v) for k, v in _CH09_BASE_CSS_PROPERTIES.items()}
        extra_at_rules = ["media"]
        if include_electives:
            extra_properties["container-type"] = ["inline-size", "size", "normal"]
            extra_properties["container-name"] = []
            extra_properties["container"] = []
            extra_at_rules.append("container")
        return {
            "schema_version": 1,
            "id": "ch09.policy",
            "chapter_id": "ch09",
            "role_id": "responsive",
            "knowledge_ids": [
                "ch09.1.responsive_basics",
                "ch09.2.media_queries",
                "ch09.3.bootstrap",
            ],
            "output_types": ["design_spec", "patch_proposal", "diagnostic_report", "test_report"],
            "tool_ids": [
                "read_project",
                "retrieve_course",
                "propose_patch",
                "validate_patch",
                "capture_preview",
                "snapshot",
            ],
            "write_scopes": _dedup_list([*base["write_scopes"], "index.html", "*.html", "*.css"]),
            "html_rules": _merge_html_rules(base["html_rules"], _CH09_HTML_RULES),
            "css_rules": _merge_css_rules(
                base["css_rules"],
                {
                    "properties": extra_properties,
                    "at_rules": extra_at_rules,
                },
            ),
            "js_rules": copy.deepcopy(base["js_rules"]),
            "external_network": False,
            "dependency_changes": False,
            "review_state": "needs_review",
            "model_call_limit": 12,
            "tool_call_limit": 30,
        }

    raise Fault("INVALID_PARAMS", f"P5 仅支持 ch06-ch09，收到: {chapter_id}")


def compile_p5_policy(
    chapter_id: str,
    *,
    include_electives: bool = False,
    course_version: str = "0.5.0-p5",
    protected_files=(),
) -> CompiledPolicy:
    """编译第 6–9 章策略为不可变 ``CompiledPolicy``。"""
    return compile_policy(
        p5_policy_for(chapter_id, include_electives=include_electives),
        course_version=course_version,
        protected_files=protected_files,
    )


def _source_manifest_and_assets(work, source_project_id: str, snapshot_id: str | None) -> tuple[Any, Path, dict[str, str], str, list[dict[str, Any]]]:
    row, source_root, current_manifest, current_rev = work.current(source_project_id)
    if snapshot_id:
        snap_row = work.db.execute(
            "SELECT * FROM snapshots WHERE id=? AND project_id=?",
            (snapshot_id, source_project_id),
        ).fetchone()
        if not snap_row:
            raise Fault("SNAPSHOT_NOT_FOUND", "选定快照不存在或不属于源项目")
        manifest = json.loads(snap_row["manifest"])
        source_rev = snap_row["revision"]
    else:
        manifest = current_manifest
        source_rev = current_rev

    asset_rows = work.db.execute(
        "SELECT path, hash, origin_name, author, license, created_at FROM assets WHERE project_id=?",
        (source_project_id,),
    ).fetchall()
    assets = [dict(item) for item in asset_rows if item["path"] in manifest]
    return row, source_root, manifest, source_rev, assets


def derive_project_plan(
    work,
    source_project_id: str,
    *,
    target_assignment_id: str,
    snapshot_id: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """生成 P11(<-P02) / P12(<-P08) 独立项目派生方案（只读，不修改原项目）。"""
    if not isinstance(target_assignment_id, str) or not target_assignment_id:
        raise Fault("INVALID_PARAMS", "target_assignment_id 不能为空")
    row, _, manifest, source_rev, assets = _source_manifest_and_assets(work, source_project_id, snapshot_id)
    suggested_name = name or f"{row['name']}-{target_assignment_id}"
    return {
        "source_project_id": source_project_id,
        "source_project_name": row["name"],
        "source_revision": source_rev,
        "snapshot_id": snapshot_id,
        "target_assignment_id": target_assignment_id,
        "expected_source_assignment": DERIVATION_SOURCES.get(target_assignment_id),
        "suggested_name": suggested_name,
        "files": sorted(manifest),
        "file_count": len(manifest),
        "asset_count": len(assets),
        "assets": assets,
    }


def derive_project_copy(
    work,
    source_project_id: str,
    *,
    target_assignment_id: str,
    destination_parent: str | Path,
    host_nonce: str,
    name: str | None = None,
    snapshot_id: str | None = None,
) -> dict[str, Any]:
    """从源项目（或指定快照）派生独立项目副本，复制文件与资产元信息，绝不改写原项目。"""
    plan = derive_project_plan(
        work,
        source_project_id,
        target_assignment_id=target_assignment_id,
        snapshot_id=snapshot_id,
        name=name,
    )
    parent = work.grant(
        {
            "_host_nonce": host_nonce,
            "_authorized_path": str(Path(destination_parent)),
        }
    )
    if not parent.is_dir() or overlaps(parent, work.data_dir):
        raise Fault("PATH_DENIED", "派生目标父目录无效或与应用数据重叠")

    _, source_root, manifest, source_rev, assets = _source_manifest_and_assets(
        work, source_project_id, snapshot_id
    )
    if overlaps(parent, source_root):
        raise Fault("PATH_DENIED", "派生目标父目录不能与源项目目录重叠")

    derived_name = project_name(plan["suggested_name"][:70])
    new_root = parent / derived_name
    no_links(new_root)
    if new_root.exists():
        raise Fault("ALREADY_EXISTS", "派生目标目录已存在，未覆盖")

    # 先在内存中读取全部源文件内容，确认无篡改与损坏再创建目标目录。
    file_bytes: dict[str, bytes] = {}
    for rel, expected_hash in manifest.items():
        if snapshot_id:
            data = work.blob(expected_hash)
        else:
            data = inside(source_root, rel).read_bytes()
            if digest(data) != expected_hash:
                raise Fault("REVISION_CONFLICT", "读取源项目文件时检测到外部修改")
        file_bytes[rel] = data

    new_root.mkdir(parents=False, exist_ok=False)
    new_id = str(uuid.uuid4())
    for rel, data in file_bytes.items():
        work._replace(new_root, rel, data)

    new_manifest = work.scan(new_root)
    new_rev = revision(new_manifest)
    now = time.time()
    work.db.execute(
        "INSERT INTO projects(id,root,name,created_at,revision) VALUES(?,?,?,?,?)",
        (new_id, str(new_root), derived_name, now, new_rev),
    )
    for asset in assets:
        work.db.execute(
            "INSERT INTO assets VALUES(?,?,?,?,?,?,?,?)",
            (
                str(uuid.uuid4()),
                new_id,
                asset["path"],
                asset["hash"],
                asset["origin_name"],
                asset["author"],
                asset["license"],
                now,
            ),
        )
    work.db.commit()
    snap_label = f"派生自 {plan['source_project_name']} ({target_assignment_id})"
    snap = work.snapshot(new_id, snap_label, new_manifest, new_root)
    work.emit(
        new_id,
        "project.derived",
        {
            "derived_from_project_id": source_project_id,
            "source_revision": source_rev,
            "snapshot_id": snapshot_id,
            "target_assignment_id": target_assignment_id,
        },
    )
    return {
        "project_id": new_id,
        "name": derived_name,
        "root": str(new_root),
        "revision": new_rev,
        "snapshot_id": snap["snapshot_id"],
        "derived_from_project_id": source_project_id,
        "derived_from_snapshot_id": snapshot_id,
        "source_revision": source_rev,
        "target_assignment_id": target_assignment_id,
        "copied_files": sorted(new_manifest),
        "copied_assets": len(assets),
        "files": work.files(new_id)["files"],
    }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_p5_course_package(
    destination: Path,
    *,
    include_electives: bool = False,
    course_version: str | None = None,
) -> Path:
    """在 ``destination`` 生成包含第 6–9 章真实策略与起始资源的 P5 课程包，绝不修改原目录。"""
    dest = Path(destination).resolve()
    src = BASE_PACKAGE_DIR.resolve()
    if dest == src or overlaps(dest, src):
        raise Fault("PATH_DENIED", "目标路径不能与原始课程包目录重叠")
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)

    # 1. 填入 ch06-ch09 策略
    for ch in ("ch06", "ch07", "ch08", "ch09"):
        policy_path = dest / "policies" / f"{ch}.json"
        policy_path.write_text(
            json.dumps(p5_policy_for(ch, include_electives=include_electives), ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )

    # 2. 更新 P09-P12 assignment 保护边界及起始只读桥/固定 Bootstrap 资源
    p09_path = dest / "assignments" / "P09" / "assignment.json"
    p09 = json.loads(p09_path.read_text(encoding="utf-8"))
    p09["protected_files"] = []
    p09_path.write_text(json.dumps(p09, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    p10_starter = dest / "assignments" / "P10" / "starter"
    (p10_starter / "bridge.js").write_text(_P10_BRIDGE_JS, encoding="utf-8")
    p10_path = dest / "assignments" / "P10" / "assignment.json"
    p10 = json.loads(p10_path.read_text(encoding="utf-8"))
    p10["starter_files"]["bridge.js"] = "assignments/P10/starter/bridge.js"
    p10["protected_files"] = ["bridge.js"]
    p10_path.write_text(json.dumps(p10, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    p11_path = dest / "assignments" / "P11" / "assignment.json"
    p11 = json.loads(p11_path.read_text(encoding="utf-8"))
    p11["protected_files"] = []
    p11_path.write_text(json.dumps(p11, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    p12_bs = dest / "assignments" / "P12" / "starter" / "vendor" / "bootstrap"
    p12_bs.mkdir(parents=True, exist_ok=True)
    (p12_bs / "bootstrap.min.css").write_text(_LOCAL_BOOTSTRAP_CSS, encoding="utf-8")
    p12_path = dest / "assignments" / "P12" / "assignment.json"
    p12 = json.loads(p12_path.read_text(encoding="utf-8"))
    p12["starter_files"]["vendor/bootstrap/bootstrap.min.css"] = (
        "assignments/P12/starter/vendor/bootstrap/bootstrap.min.css"
    )
    p12["protected_files"] = ["vendor/bootstrap/bootstrap.min.css"]
    p12_path.write_text(json.dumps(p12, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. 重算 manifest.json 的 file_hashes（与 courses.validate_package 完全对齐）
    manifest_path = dest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["course_version"] = course_version or (
        "0.5.0-p5-electives" if include_electives else "0.5.0-p5"
    )
    file_hashes: dict[str, str] = {}
    for dirpath, _, filenames in os.walk(dest, followlinks=False):
        for fname in filenames:
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(dest).as_posix()
            if rel == "manifest.json":
                continue
            file_hashes[rel] = _sha256_bytes(fpath.read_bytes())
    manifest["file_hashes"] = dict(sorted(file_hashes.items()))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    validate_package(capture_directory(dest))
    return dest


__all__ = [
    "DERIVATION_SOURCES",
    "p5_policy_for",
    "compile_p5_policy",
    "derive_project_plan",
    "derive_project_copy",
    "build_p5_course_package",
]
