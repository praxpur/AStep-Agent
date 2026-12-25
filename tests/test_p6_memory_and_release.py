"""P6 验收测试：学习证据归因、记忆可撤销与不复活、第 10 章综合发布 P13、外部适配器诚实状态。"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import pytest

import app.main as main
from app.p6_release import (
    build_p6_course_package,
    compile_p6_policy,
    export_release_bundle,
    external_adapters_status,
    release_preflight_check,
)
from app.protocol import Fault, Request
from app.roles import ROLES
from app.roles.prompts import ROLE_PROMPTS
from app.roles.schemas import Handoff
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.storage import MIGRATIONS, SCHEMA_VERSION
from app.workspace import Workspace


def _call(work: Workspace, method: str, params: dict):
    req_id = "p6-" + method.replace(".", "_")
    return asyncio.run(main.dispatch(Request(v=1, id=req_id, method=method, params=params), {}, work))


@pytest.fixture
def desk(tmp_path):
    projects = tmp_path / "projects"
    exports = tmp_path / "exports"
    projects.mkdir()
    exports.mkdir()
    work = Workspace(tmp_path / "data", "host-p6")
    work.task_service = TaskService(work)
    project = work.create({"name": "唐代诗人专题站", "_authorized_path": str(projects), "_host_nonce": "host-p6"})
    try:
        yield work, project, exports, tmp_path
    finally:
        work.close()


def test_sqlite_v6_migrates_cleanly_to_current_with_backup(tmp_path):
    db_path = tmp_path / "app.sqlite"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        MIGRATIONS[1]
        + MIGRATIONS[2]
        + MIGRATIONS[3]
        + MIGRATIONS[4]
        + MIGRATIONS[5]
        + MIGRATIONS[6]
        + "PRAGMA user_version=6;"
    )
    conn.close()
    work = Workspace(tmp_path, "host-mig")
    try:
        assert work.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 11
        assert db_path.with_suffix(".before-v6.sqlite").exists()
        assert work.memory.is_enabled() is True
    finally:
        work.close()


def test_p6_roles_and_ch10_policy_compile(desk, tmp_path):
    assert {"release", "review"} <= set(ROLES)
    assert {"release", "review"} <= set(ROLE_PROMPTS)
    assert ROLES["review"].outputs == ("diagnostic_report",)
    assert Handoff.model_validate({"role": "release", "reason": "进入发布审查"}).role == "release"

    compiled = compile_p6_policy()
    assert compiled.chapter_id == "ch10"
    assert compiled.judge_css("p { color: #126778; display: flex; }").status == "pass"
    assert compiled.judge_js("function build() { return [1, 2]; }").status == "pass"
    assert compiled.judge_js("eval('1')").blocked is True

    pkg_dir = tmp_path / "p6-course"
    build_p6_course_package(pkg_dir)
    work, _, _, _ = desk
    installed = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": "host-p6"})
    assert installed["status"] == "installed"
    detail = work.courses.get({"course_id": "frontend.p6-full", "course_version": "0.6.0-p6"})
    assert len(detail["chapters"]) == 10
    assert len(detail["assignments"]) == 13


def test_mem01_ai_and_environment_errors_never_become_student_weakness(desk):
    work, project, _, tmp_path = desk
    pkg_dir = tmp_path / "p6-course"
    build_p6_course_package(pkg_dir)
    installed = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": "host-p6"})

    # 模型连续越界输出两次（例如第 3 章输出 grid）
    bad_grid = {
        "summary": "使用 grid",
        "changes": [{"path": "styles.css", "content": "body { display: grid; }\n", "rationale": "x"}],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([bad_grid, bad_grid]), policy=None)
    r1 = service.start(
        project["project_id"],
        installed["installation_id"],
        "P04",
        "collaborate",
        "generate",
        decisions={"p04.type_scale": "28/16", "p04.palette": "单色深浅搭配"},
    )
    r2 = service.start(
        project["project_id"],
        installed["installation_id"],
        "P04",
        "collaborate",
        "generate",
        decisions={"p04.type_scale": "28/16", "p04.palette": "单色深浅搭配"},
    )
    assert r1["reason"] == "policy_denied" and r2["reason"] == "policy_denied"

    mem = _call(work, "memory.list", {})
    assert len(mem["evidence"]) >= 2
    assert all(ev["actor"] == "agent" for ev in mem["evidence"] if ev["outcome"] == "error")
    assert all(ev["outcome"] == "observed" for ev in mem["evidence"] if ev["actor"] == "student")
    # MEM-01：AI 错误绝不能生成学生薄弱点候选，也不能把知识点标成 needs_practice
    assert mem["candidates"] == []
    assert mem["learning_state"] == []


def test_mem02_full_ai_generation_success_never_marks_independent_mastery(desk):
    work, project, _, tmp_path = desk
    pkg_dir = tmp_path / "p6-course"
    build_p6_course_package(pkg_dir)
    installed = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": "host-p6"})

    good_css = {
        "summary": "设置基础配色",
        "changes": [{"path": "styles.css", "content": "body { color: #126778; }\n", "rationale": "ok"}],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([good_css]), policy=None)
    work.task_service = service
    started = service.start(
        project["project_id"],
        installed["installation_id"],
        "P04",
        "demonstrate",
        "generate",
        decisions={"p04.type_scale": "28/16", "p04.palette": "单色深浅搭配"},
    )
    prop = service.proposal(started["run_id"])
    applied = service.apply(started["run_id"], prop["proposal_id"], prop["confirm_token"])
    assert applied["status"] == "completed"

    # 再直接用 full_generation 记录学生协作成功，也不得标为 independent
    _call(
        work,
        "memory.record",
        {
            "project_id": project["project_id"],
            "knowledge_id": "ch03.3.typography_color",
            "actor": "student",
            "assistance_level": "full_generation",
            "observation": "完整生成方案应用成功",
            "outcome": "success",
        },
    )
    mem = _call(work, "memory.list", {})
    states = {item["knowledge_id"]: item["status"] for item in mem["learning_state"]}
    assert states["ch03.3.typography_color"] == "with_hint"
    assert states["ch03.3.typography_color"] != "independent"


def test_mem03_delete_and_disable_never_resurrect_from_run_cache(desk):
    work, project, _, tmp_path = desk
    pkg_dir = tmp_path / "p6-course"
    build_p6_course_package(pkg_dir)
    installed = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": "host-p6"})

    # 两次独立任务的学生自身错误 -> 生成候选记忆
    _call(
        work,
        "memory.record",
        {
            "project_id": project["project_id"],
            "run_id": "run-a",
            "knowledge_id": "ch10.3.design_release_check",
            "actor": "student",
            "assistance_level": "independent",
            "observation": "漏检相对图片链接",
            "outcome": "error",
        },
    )
    _call(
        work,
        "memory.record",
        {
            "project_id": project["project_id"],
            "run_id": "run-b",
            "knowledge_id": "ch10.3.design_release_check",
            "actor": "student",
            "assistance_level": "independent",
            "observation": "再次遗漏静态资源检查",
            "outcome": "error",
        },
    )
    mem = _call(work, "memory.list", {})
    assert len(mem["candidates"]) == 1
    cand_id = mem["candidates"][0]["id"]
    _call(work, "memory.edit", {"candidate_id": cand_id, "claim": "发布前需重点核对相对资源链接"})
    _call(work, "memory.confirm", {"candidate_id": cand_id})

    # 提示留在本地。即使学生已确认，也不得送入模型请求。
    diag_model = FakeModel([{"summary": "已检查站点", "findings": [], "suggestions": []}])
    service = TaskService(work, model=diag_model, policy=None)
    run_with_hint = service.start(
        project["project_id"],
        installed["installation_id"],
        "P13",
        "review",
        "diagnose",
        decisions={"p13.columns": "保留诗人年表与作品两栏", "p13.release_version": "当前快照"},
    )
    assert "发布前需重点核对相对资源链接" not in str(diag_model.calls[0]["messages"])
    assert work.memory.hints_for_context(["ch10.3.design_release_check"])[0]["claim"] == "发布前需重点核对相对资源链接"
    # 模拟升级前已有的旧快照，确保清空时仍会移除旧缓存。
    saved = json.loads(work.db.execute("SELECT result FROM runs WHERE run_id=?", (run_with_hint["run_id"],)).fetchone()[0])
    saved["state"]["context"]["memory_hints"] = work.memory.hints_for_context()
    work.db.execute("UPDATE runs SET result=? WHERE run_id=?", (json.dumps(saved), run_with_hint["run_id"]))
    work.db.commit()

    # 删除并清空记忆 -> 历史 run 缓存里的 memory_hints 同步清除，且后续任务不再看到旧记忆
    reset = _call(work, "memory.reset", {})
    assert reset["purged_runs"] >= 1
    row = work.db.execute("SELECT result FROM runs WHERE run_id=?", (run_with_hint["run_id"],)).fetchone()
    assert json.loads(row["result"])["state"]["context"]["memory_hints"] == []

    # 关闭记忆开关后，即使再次记录学生错误，也不新增候选或跨任务画像
    _call(work, "memory.toggle", {"enabled": False})
    _call(
        work,
        "memory.record",
        {
            "project_id": project["project_id"],
            "run_id": "run-c",
            "knowledge_id": "ch10.3.design_release_check",
            "actor": "student",
            "assistance_level": "independent",
            "observation": "关闭后练习偏差",
            "outcome": "error",
        },
    )
    _call(
        work,
        "memory.record",
        {
            "project_id": project["project_id"],
            "run_id": "run-d",
            "knowledge_id": "ch10.3.design_release_check",
            "actor": "student",
            "assistance_level": "independent",
            "observation": "关闭后练习偏差2",
            "outcome": "error",
        },
    )
    after = _call(work, "memory.list", {})
    assert after["memory_enabled"] is False
    assert after["candidates"] == []
    assert after["learning_state"] == []


def test_cur02_progress_unlock_only_affects_new_runs_not_old_snapshots(desk, tmp_path):
    work, project, _, _ = desk
    pkg_dir = tmp_path / "p6-course"
    build_p6_course_package(pkg_dir)
    installed = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": "host-p6"})

    service = TaskService(work, model=FakeModel([{"summary": "ok", "findings": [], "suggestions": []}]), policy=None)
    old_run = service.start(
        project["project_id"],
        installed["installation_id"],
        "P04",
        "review",
        "diagnose",
        decisions={"p04.type_scale": "28/16", "p04.palette": "单色深浅搭配"},
    )
    old_hash = old_run["policy_hash"]

    # 学生解锁第 10 章新进度，并用 P13 启动新任务 -> 新任务用 ch10 策略，旧 run 快照与 hash 不变
    work.courses.index.progress_save(
        {
            "course_id": "frontend.p6-full",
            "course_version": "0.6.0-p6",
            "knowledge_ids": ["ch10.1.positioning_columns", "ch10.5.ai_collaboration"],
            "mode": "collaborate",
        }
    )
    service.model = FakeModel([{"summary": "p13 ok", "findings": [], "suggestions": []}])
    new_run = service.start(
        project["project_id"],
        installed["installation_id"],
        "P13",
        "review",
        "diagnose",
        decisions={"p13.columns": "三栏", "p13.release_version": "当前快照"},
    )
    assert new_run["policy_hash"] != old_hash
    assert service.run(old_run["run_id"])["policy_hash"] == old_hash


def test_p13_release_check_export_excludes_memory_and_reports_not_configured(desk):
    work, project, exports, _ = desk
    # 记录一条敏感学生记忆，验证绝不会进导出包
    _call(
        work,
        "memory.record",
        {
            "project_id": project["project_id"],
            "knowledge_id": "ch10.3.design_release_check",
            "actor": "student",
            "assistance_level": "independent",
            "observation": "PRIVATE_STUDENT_PROFILE_MARKER",
            "outcome": "observed",
        },
    )
    check = _call(work, "release.check", {"project_id": project["project_id"]})
    assert check["status"] == "pass"
    assert check["deployment"] == "not_configured"
    assert check["adapters"]["deployment"]["status"] == "not_configured"
    assert external_adapters_status()["image_generate"]["configured"] is False

    exported = _call(
        work,
        "release.export",
        {
            "project_id": project["project_id"],
            "expected_revision": project["revision"],
            "_authorized_path": str(exports),
            "_host_nonce": "host-p6",
        },
    )
    assert exported["status"] == "exported"
    assert exported["deployment"] == "not_configured"
    assert exported["profile_data_included"] is False
    dest = Path(exported["destination"])
    assert (dest / "index.html").exists()
    manifest_text = (dest / "SOURCE_MANIFEST.json").read_text(encoding="utf-8")
    assert '"deployment": "not_configured"' in manifest_text
    for item in dest.rglob("*"):
        if item.is_file():
            assert "PRIVATE_STUDENT_PROFILE_MARKER" not in item.read_text(encoding="utf-8", errors="ignore")


def test_release_check_warns_anchor_links_and_blocks_unsafe_external_refs(desk):
    work, project, exports, _ = desk
    pid = project["project_id"]

    # 洁净态：无外链 -> external_ref_check == "pass"
    clean_check = _call(work, "release.check", {"project_id": pid})
    assert clean_check["status"] == "pass"
    assert clean_check["external_ref_check"] == "pass"
    assert clean_check["unsafe_external_refs"] == []

    # 1) 仅含普通 <a href="https://example.com"> 外链：保持 pass 且 external_ref_check == "warn"，允许导出
    idx = work.read({"project_id": pid, "path": "index.html"})
    saved1 = work.save(
        {
            "project_id": pid,
            "path": "index.html",
            "text": '<!doctype html><html><head><meta charset="utf-8"></head><body><a href="https://example.com">参考链接</a></body></html>',
            "base_hash": idx["hash"],
            "expected_revision": idx["revision"],
            "operation_id": "op-rel-warn-1",
        }
    )
    warn_check = _call(work, "release.check", {"project_id": pid})
    assert warn_check["status"] == "pass"
    assert warn_check["external_ref_check"] == "warn"
    assert warn_check["unsafe_external_refs"] == []
    assert warn_check["external_refs"] == [{"from": "index.html", "reference": "https://example.com"}]
    warn_export = _call(
        work,
        "release.export",
        {
            "project_id": pid,
            "expected_revision": saved1["revision"],
            "_authorized_path": str(exports),
            "_host_nonce": "host-p6",
        },
    )
    assert warn_export["status"] == "exported"

    # 2) 含外部资源 <script src="https://cdn.example.com/x.js"> -> fail 且阻断导出
    idx2 = work.read({"project_id": pid, "path": "index.html"})
    saved2 = work.save(
        {
            "project_id": pid,
            "path": "index.html",
            "text": '<!doctype html><html><head><meta charset="utf-8"></head><body><script src="https://cdn.example.com/x.js"></script></body></html>',
            "base_hash": idx2["hash"],
            "expected_revision": saved1["revision"],
            "operation_id": "op-rel-script-2",
        }
    )
    script_check = _call(work, "release.check", {"project_id": pid})
    assert script_check["status"] == "fail"
    assert script_check["external_ref_check"] == "fail"
    assert script_check["unsafe_external_refs"] == [{"from": "index.html", "reference": "https://cdn.example.com/x.js"}]
    with pytest.raises(Fault) as script_err:
        _call(
            work,
            "release.export",
            {
                "project_id": pid,
                "expected_revision": saved2["revision"],
                "_authorized_path": str(exports),
                "_host_nonce": "host-p6",
            },
        )
    assert script_err.value.code == "UNSAFE_EXTERNAL_REFS"

    # 3) 含危险协议 <a href="javascript:alert(1)"> / vbscript / 外部图片 -> fail 且阻断导出
    idx3 = work.read({"project_id": pid, "path": "index.html"})
    saved3 = work.save(
        {
            "project_id": pid,
            "path": "index.html",
            "text": (
                '<!doctype html><html><head><meta charset="utf-8"></head>'
                '<body><a href="javascript:alert(1)">点我</a>'
                '<a href="vbscript:msgbox(1)">vb</a>'
                '<img src="https://cdn.example.com/a.png" alt="ext"></body></html>'
            ),
            "base_hash": idx3["hash"],
            "expected_revision": saved2["revision"],
            "operation_id": "op-rel-js-3",
        }
    )
    js_check = _call(work, "release.check", {"project_id": pid})
    assert js_check["status"] == "fail"
    assert js_check["external_ref_check"] == "fail"
    assert js_check["unsafe_external_refs"] == [
        {"from": "index.html", "reference": "javascript:alert(1)"},
        {"from": "index.html", "reference": "vbscript:msgbox(1)"},
        {"from": "index.html", "reference": "https://cdn.example.com/a.png"},
    ]
    with pytest.raises(Fault) as js_err:
        _call(
            work,
            "release.export",
            {
                "project_id": pid,
                "expected_revision": saved3["revision"],
                "_authorized_path": str(exports),
                "_host_nonce": "host-p6",
            },
        )
    assert js_err.value.code == "UNSAFE_EXTERNAL_REFS"
