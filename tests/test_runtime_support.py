"""P3 运行测试共用的假策略、假工作区与脚本文本。

这些测试完全不访问网络：模型一律使用 ``FakeModel``；策略直接构造
``CompiledPolicy`` 子类，不依赖尚未完成的 ``compile_policy``。
"""
from __future__ import annotations

import json
from pathlib import Path

from app.policy import FAIL, PASS, CompiledPolicy, Issue, Verdict
from app.text_extract import EXTRACTOR_VERSION
from app.workspace import Workspace

HOST = "host-runtime"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "p3-corpus"


def load_candidate_policy() -> dict:
    return json.loads((FIXTURES / "ch03.policy.candidate.json").read_text(encoding="utf-8"))


def candidate_with_scopes(scopes) -> dict:
    policy = load_candidate_policy()
    policy["write_scopes"] = list(scopes)
    return policy


def install_course(
    work: Workspace,
    policy: dict,
    *,
    installation_id: str = "inst-1",
    course_id: str = "demo",
    course_version: str = "0.3.0",
    assignment_id: str = "P03",
    chapter_id: str = "ch03",
    required_decisions=(),
    prerequisites=None,
):
    db = work.db
    db.execute(
        "INSERT INTO courses VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            installation_id,
            course_id,
            course_version,
            1,
            "示例课程",
            "0" * 64,
            "maintainer_fixture",
            f"store-{installation_id}",
            0.0,
            "not_approved",
            "{}",
        ),
    )
    db.execute(
        "INSERT INTO course_chapters VALUES(?,?,?,?)",
        (installation_id, chapter_id, 3, "{}"),
    )
    db.execute(
        "INSERT INTO course_policies VALUES(?,?,?)",
        (installation_id, policy["id"], json.dumps(policy, ensure_ascii=False)),
    )
    assignment = {
        "id": assignment_id,
        "title": "颜色练习",
        "required_decisions": list(required_decisions),
        "allowed_outputs": ["patch_proposal", "diagnostic_report", "design_spec"],
        "protected_files": [],
        "prerequisites": list(prerequisites if prerequisites is not None else policy.get("knowledge_ids", [])),
        "policy_ids": [policy["id"]],
    }
    db.execute(
        "INSERT INTO course_assignments VALUES(?,?,?,?)",
        (installation_id, assignment_id, chapter_id, json.dumps(assignment, ensure_ascii=False)),
    )
    db.commit()
    return assignment


def seed_index(
    work: Workspace,
    *,
    installation_id: str = "inst-1",
    course_id: str = "demo",
    course_version: str = "0.3.0",
    unit_id: str = "ch03.3.typography_color",
):
    """写入一个可检索单元并调用真实 CourseIndex.build（FTS5）。"""
    db = work.db
    source = {
        "id": "src-1",
        "title": "第三章",
        "format": "txt",
        "path": "sources/ch03.txt",
        "material_state": "available",
        "origin": "test",
        "license_note": "test",
    }
    db.execute(
        "INSERT INTO course_sources VALUES(?,?,?)",
        (installation_id, "src-1", json.dumps(source, ensure_ascii=False)),
    )
    db.execute(
        "INSERT INTO source_extractions VALUES(?,?,?,?,?,?)",
        (installation_id, "src-1", EXTRACTOR_VERSION, "0" * 64, "test", 0.0),
    )
    text = f"{unit_id} color 颜色"
    db.execute(
        "INSERT INTO source_chunks VALUES(?,?,?,?,?,?,?,?,?)",
        (
            "chunk-1",
            installation_id,
            "src-1",
            EXTRACTOR_VERSION,
            0,
            "paragraph",
            text,
            json.dumps({"kind": "lines", "start": 1, "end": 2}),
            "1" * 64,
        ),
    )
    unit = {
        "id": unit_id,
        "chapter_id": "ch03",
        "title": "文字与颜色",
        "kind": "required",
        "prerequisites": [],
        "material_state": "available",
        "source_refs": [{"source_id": "src-1", "locator": {"kind": "lines", "start": 1, "end": 2}}],
        "summary": text,
    }
    db.execute(
        "INSERT INTO course_units VALUES(?,?,?,?,?,?)",
        (installation_id, unit_id, "ch03", "required", "available", json.dumps(unit, ensure_ascii=False)),
    )
    db.commit()
    return work.courses.index.build({"course_id": course_id, "course_version": course_version})


class FakePolicy(CompiledPolicy):
    """可预测的假策略：拦住指定 CSS 片段，其余放行。"""

    forbid: tuple[str, ...] = ("display:grid", "display:flex")

    def _judge(self, changes):
        issues = []
        for path, data in sorted(changes.items()):
            if data is None:
                continue
            text = data.decode("utf-8", "replace").lower().replace(" ", "").replace("\n", "")
            for snippet in self.forbid:
                if snippet in text:
                    issues.append(
                        Issue(
                            "CSS_PROPERTY_DENIED",
                            f"当前章节未开放 {snippet}",
                            path,
                        )
                    )
        status = FAIL if issues else PASS
        return Verdict(status, tuple(issues), self.hash)

    def judge_change_set(self, changes):
        return self._judge(changes)

    def judge_paths(self, paths):
        return Verdict(PASS, (), self.hash)


def make_policy(*, limits=None, scopes=("**",), forbid=None):
    policy_cls = FakePolicy
    if forbid is not None:
        policy_cls = type("ConfiguredFakePolicy", (FakePolicy,), {"forbid": tuple(forbid)})
    return policy_cls(
        policy_id="ch03-visual",
        chapter_id="ch03",
        role_id="visual",
        course_version="0.3.0",
        hash="a" * 64,
        rules={
            "html": {"tags": frozenset({"html", "body", "main", "h1", "p"}), "attributes": frozenset({"class"}), "url_kinds": frozenset({"relative"})},
            "css": {"properties": {"color": None, "display": frozenset({"block", "inline"})}, "at_rules": frozenset()},
            "js": {"node_types": frozenset(), "globals": frozenset(), "member_access": "deny", "allowed_members": frozenset()},
        },
        write_scopes=tuple(scopes),
        protected_files=frozenset(),
        limits=limits if limits is not None else {"model_calls": 12, "tool_calls": 30},
    )


def make_desk(tmp_path: Path):
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "exports").mkdir(parents=True, exist_ok=True)
    return Workspace(tmp_path / "data", HOST)


def create_project(work: Workspace, tmp_path: Path):
    return work.create(
        {
            "name": "运行时测试项目",
            "_authorized_path": str(tmp_path / "projects"),
            "_host_nonce": HOST,
        }
    )


def css_proposal(content: str = "body { color: #173d4c; }\n", path: str = "styles.css"):
    return {
        "summary": "调整页面文字颜色",
        "changes": [
            {"path": path, "content": content, "rationale": "提高可读性"},
        ],
        "handoff": None,
    }


def two_file_proposal():
    return {
        "summary": "同时调整样式与标题",
        "changes": [
            {
                "path": "styles.css",
                "content": "body { color: #173d4c; }\n",
                "rationale": "文字颜色",
            },
            {
                "path": "index.html",
                "content": "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><title>改后</title></head>\n<body><main><h1>你好</h1></main></body></html>\n",
                "rationale": "标题文本",
            },
        ],
        "handoff": None,
    }


def diagnostic_report():
    return {
        "summary": "页面结构基本完整",
        "findings": [
            {
                "code": "MISSING_ALT",
                "message": "图片缺少替代文本",
                "path": "index.html",
                "line": 5,
                "hint": "为 img 添加 alt",
            }
        ],
        "suggestions": ["先补齐 alt，再检查标题层级"],
    }


def run_start(service, project):
    return service.start(
        project_id=project["project_id"],
        installation_id="",
        assignment_id="P03",
        mode="collaborate",
        intent="generate",
    )


def file_text(project, path: str) -> str:
    return (Path(project["root"]) / path).read_text(encoding="utf-8")


def operations_count(work: Workspace) -> int:
    return work.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0]


def run_events(work: Workspace, run_id: str):
    return work.db.execute(
        "SELECT node,kind,data FROM run_events WHERE run_id=? ORDER BY seq", (run_id,)
    ).fetchall()


def json_dump(value) -> str:
    return json.dumps(value, ensure_ascii=False)
