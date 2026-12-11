"""P6 第 10 章站点整合、发布前全站检查、外部适配器边界与 P13 课程包构建。

严格遵守 REL-01 / REL-02 / SEC-01：
- 全站检查覆盖站内 HTML 相对链接、外部网络引用阻断、敏感信息扫描、素材来源清单；
- 静态导出复用 ``Workspace.export``，绝不含密钥、学习证据或个人画像；
- 外部适配器（AssetSearch / ImageGenerate / Deployment）默认全部返回 ``not_configured``，绝不伪造成功。
"""
from __future__ import annotations

import copy
import hashlib
import json
import posixpath
import shutil
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import html5lib

from .courses import validate_package
from .p4_policies import p4_policy_for
from .p5_policies import p5_policy_for
from .paths import TEXT_EXT, inside, sensitive_kinds
from .policy import CompiledPolicy, compile_policy
from .protocol import Fault

ROOT = Path(__file__).resolve().parents[3]
SOURCE_PACKAGE = ROOT / "courses" / "frontend" / "package"


def resolve_source_package() -> Path | None:
    """按源码目录、可执行文件旁资源与当前工作目录依次查找原始课程包。"""
    candidates = [
        SOURCE_PACKAGE,
        Path(sys.executable).resolve().parent / "courses" / "frontend" / "package",
        Path(sys.executable).resolve().parent.parent / "courses" / "frontend" / "package",
        Path.cwd() / "courses" / "frontend" / "package",
    ]
    for candidate in candidates:
        if (candidate / "manifest.json").is_file():
            return candidate
    return None

MANUAL_PUBLISH_GUIDE = [
    "1. 确认静态导出目录中的 index.html、样式表、脚本与媒体资源齐全，且 SOURCE_MANIFEST.json 状态为 pass。",
    "2. 在提交或上传前复核 SOURCE_MANIFEST.json 中的 asset_sources，补齐或替换标为 unknown 的素材许可信息。",
    "3. 首版未接入远程自动部署；请将导出目录整体上传至你选择的静态托管服务（如 GitHub Pages / 学校空间）并手工核对访问路径。",
]


def external_adapters_status(work=None) -> dict[str, Any]:
    """REL-02：外部扩展服务默认未接通，一律诚实返回 not_configured。"""
    image_ready = work is not None and work.provider_get().get("status") == "configured"
    return {
        "asset_search": {
            "adapter": "AssetSearch.search",
            "status": "not_configured",
            "configured": False,
            "message": "在线素材检索未配置；请使用本地素材导入并如实记录来源。",
        },
        "image_generate": {
            "adapter": "ImageGenerate.generate",
            "status": "available_on_request" if image_ready else "not_configured",
            "configured": image_ready,
            "message": "素材助手可尝试通过当前网关生成图片；支持情况以实际模型发现为准。" if image_ready else "请先配置模型网关和凭据，再使用素材助手生图。",
        },
        "deployment": {
            "adapter": "Deployment.publish",
            "status": "not_configured",
            "configured": False,
            "message": "远程部署服务未配置；首版支持本地静态导出与手工发布指引。",
        },
    }


def p6_policy_for(chapter_id: str = "ch10", *, include_electives: bool = False) -> dict[str, Any]:
    """构建第 10 章综合发布策略（基于已累积的 ch09 整合 ch01–ch09 前端规则，仍禁止外网与危险 JS）。"""
    if chapter_id != "ch10":
        raise Fault("INVALID_PARAMS", f"P6 仅负责第 10 章策略，收到: {chapter_id}")
    ch09 = p5_policy_for("ch09", include_electives=include_electives)
    write_scopes = list(dict.fromkeys([*ch09["write_scopes"], "index.html", "*.html", "*.css", "*.js"]))
    html_rules = {
        "tags": list(dict.fromkeys(ch09["html_rules"]["tags"])),
        "attributes": list(dict.fromkeys(ch09["html_rules"]["attributes"])),
        "url_kinds": list(dict.fromkeys(ch09["html_rules"]["url_kinds"])),
    }
    css_rules = {
        "properties": {k: list(v) for k, v in ch09["css_rules"]["properties"].items()},
        "at_rules": list(dict.fromkeys(ch09["css_rules"]["at_rules"])),
    }
    js_rules = copy.deepcopy(ch09["js_rules"])

    return {
        "schema_version": 1,
        "id": "ch10.policy",
        "chapter_id": "ch10",
        "role_id": "release",
        "knowledge_ids": [
            "ch10.1.positioning_columns",
            "ch10.2.content_assets",
            "ch10.3.design_release_check",
            "ch10.4.collaboration",
            "ch10.5.ai_collaboration",
        ],
        "output_types": ["design_spec", "patch_proposal", "diagnostic_report"],
        "tool_ids": [
            "read_project",
            "retrieve_course",
            "propose_patch",
            "validate_patch",
            "capture_preview",
            "import_asset",
            "snapshot",
            "export_site",
        ],
        "write_scopes": write_scopes,
        "html_rules": html_rules,
        "css_rules": css_rules,
        "js_rules": js_rules,
        "external_network": False,
        "dependency_changes": False,
        "review_state": "needs_review",
        "model_call_limit": 12,
        "tool_call_limit": 30,
    }


def compile_p6_policy(
    *,
    include_electives: bool = False,
    course_version: str = "0.6.0-p6",
    protected_files: tuple[str, ...] = (),
) -> CompiledPolicy:
    return compile_policy(
        p6_policy_for("ch10", include_electives=include_electives),
        course_version=course_version,
        protected_files=protected_files,
    )


def release_preflight_check(work, project_id: str) -> dict[str, Any]:
    """REL-01 / SEC-01：执行第 10 章导出前全站检查（不写入、不导出）。"""
    _, root, manifest, rev = work.current(project_id, allow_blocked=True)
    broken_links: list[dict[str, str]] = []
    external_refs: list[dict[str, str]] = []
    unsafe_external_refs: list[dict[str, str]] = []
    sensitive_files: list[dict[str, Any]] = []
    encoding_errors: list[str] = []
    resource_tags = {"script", "link", "iframe", "object", "embed", "img", "audio", "video", "source"}

    has_index = "index.html" in manifest
    for name in sorted(manifest):
        data = inside(root, name).read_bytes()
        suffix = Path(name).suffix.lower()
        if suffix in TEXT_EXT:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                encoding_errors.append(name)
                continue
            kinds = sensitive_kinds(text)
            if kinds:
                sensitive_files.append({"path": name, "kinds": kinds})
            if suffix in {".html", ".htm"}:
                doc = html5lib.parse(text, namespaceHTMLElements=False)
                for node in doc.iter():
                    tag_name = node.tag.lower() if isinstance(node.tag, str) else ""
                    for attr in ("href", "src"):
                        value = (node.attrib.get(attr) or "").strip()
                        if not value or value.startswith("#"):
                            continue
                        parsed = urlparse(value)
                        if parsed.scheme or parsed.netloc:
                            ref = {"from": name, "reference": value[:240]}
                            if parsed.scheme in {"http", "https"}:
                                external_refs.append(ref)
                                if tag_name in resource_tags:
                                    unsafe_external_refs.append(ref)
                            elif parsed.scheme in {"javascript", "data", "vbscript"}:
                                external_refs.append(ref)
                                if parsed.scheme in {"javascript", "vbscript"}:
                                    unsafe_external_refs.append(ref)
                            continue
                        target = unquote(parsed.path)
                        if not target:
                            continue
                        candidate = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                        if (
                            target.startswith(("/", "\\"))
                            or "\\" in target
                            or candidate == ".."
                            or candidate.startswith("../")
                            or candidate not in manifest
                        ):
                            broken_links.append({"from": name, "reference": value[:240]})

    assets = [
        {
            "path": row["path"],
            "hash": row["hash"],
            "origin_name": row["origin_name"],
            "author": row["author"],
            "license": row["license"],
            "review_state": "unknown" if row["license"] == "unknown" else "recorded",
        }
        for row in work.db.execute("SELECT * FROM assets WHERE project_id=?", (project_id,)).fetchall()
        if row["path"] in manifest
    ]
    for asset in assets:
        generated = work.db.execute(
            "SELECT model,prompt,created_at FROM generated_asset_sources WHERE project_id=? AND path=? AND hash=?",
            (project_id, asset["path"], asset["hash"]),
        ).fetchone()
        if generated:
            asset["generated"] = dict(generated)
    unknown_assets = [item["path"] for item in assets if item["license"] == "unknown"]

    passed = has_index and not broken_links and not sensitive_files and not encoding_errors and not unsafe_external_refs
    return {
        "status": "pass" if passed else "fail",
        "project_id": project_id,
        "revision": rev,
        "file_count": len(manifest),
        "has_index": has_index,
        "link_check": "pass" if not broken_links else "fail",
        "broken_links": broken_links,
        "external_refs": external_refs,
        "unsafe_external_refs": unsafe_external_refs,
        "external_ref_check": "fail" if unsafe_external_refs else ("warn" if external_refs else "pass"),
        "sensitive_scan": "pass" if not sensitive_files else "fail",
        "sensitive_files": sensitive_files,
        "encoding_errors": encoding_errors,
        "assets": assets,
        "unknown_license_assets": unknown_assets,
        "deployment": "not_configured",
        "adapters": external_adapters_status(work),
        "manual_publish_guide": MANUAL_PUBLISH_GUIDE,
    }


def export_release_bundle(
    work,
    project_id: str,
    *,
    expected_revision: str,
    authorized_path: str | Path,
    host_nonce: str,
) -> dict[str, Any]:
    """先执行全站检查，再调用 Workspace.export 产出纯静态导出目录（绝不含密钥或学习画像）。"""
    preflight = release_preflight_check(work, project_id)
    if preflight["unsafe_external_refs"]:
        raise Fault(
            "UNSAFE_EXTERNAL_REFS",
            "检测到外部资源或危险协议引用，离线导出已停止",
            {"references": preflight["unsafe_external_refs"][:30]},
        )
    exported = work.export(
        {
            "project_id": project_id,
            "expected_revision": expected_revision,
            "_authorized_path": str(authorized_path),
            "_host_nonce": host_nonce,
        }
    )
    exported["preflight"] = preflight
    exported["adapters"] = external_adapters_status(work)
    exported["manual_publish_guide"] = MANUAL_PUBLISH_GUIDE
    exported["profile_data_included"] = False
    exported["secrets_included"] = False
    return exported


def build_p6_course_package(
    destination: Path | str,
    *,
    include_electives: bool = False,
    course_version: str = "0.6.0-p6",
) -> Path:
    """构建完整第 1–10 章（P01–P13）试行课程目录包，不改写 ``courses/frontend/package/`` 原稿。"""
    dest = Path(destination)
    if dest.exists():
        shutil.rmtree(dest)
    src = resolve_source_package() or SOURCE_PACKAGE
    shutil.copytree(src, dest)

    for ch in ("ch01", "ch02", "ch03", "ch04", "ch05"):
        pol = p4_policy_for(ch, include_electives=include_electives)
        if ch == "ch03":
            pol["id"] = "ch03.policy"
        (dest / "policies" / f"{ch}.json").write_text(
            json.dumps(pol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    for ch in ("ch06", "ch07", "ch08", "ch09"):
        pol = p5_policy_for(ch, include_electives=include_electives)
        (dest / "policies" / f"{ch}.json").write_text(
            json.dumps(pol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    (dest / "policies" / "ch10.json").write_text(
        json.dumps(p6_policy_for("ch10", include_electives=include_electives), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # P13 开放 index.html / style.css 整合编辑，保留 diagnostic_report / patch_proposal / design_spec
    p13_path = dest / "assignments" / "P13" / "assignment.json"
    p13 = json.loads(p13_path.read_text(encoding="utf-8"))
    p13["protected_files"] = []
    p13["allowed_outputs"] = ["design_spec", "patch_proposal", "diagnostic_report", "release_bundle"]
    p13_path.write_text(json.dumps(p13, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    manifest["course_id"] = "frontend.p6-full"
    manifest["course_version"] = course_version
    manifest["title"] = "Web前端全十章试行课程包（P1–P6 整合版）"
    manifest["content_kind"] = "textbook_draft"
    manifest["disclaimer"] = (
        "用于 P1–P6 第 1–10 章与 P01–P13 全流程集成验证；原稿 courses/frontend/package 未被修改。"
    )

    files_for_validate: dict[str, bytes] = {}
    hashes: dict[str, str] = {}
    for item in sorted(dest.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(dest).as_posix()
        data = item.read_bytes()
        files_for_validate[rel] = data
        if rel != "manifest.json":
            hashes[rel] = hashlib.sha256(data).hexdigest()

    manifest["file_hashes"] = hashes
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (dest / "manifest.json").write_bytes(manifest_bytes)
    files_for_validate["manifest.json"] = manifest_bytes
    validate_package(files_for_validate)
    return dest
