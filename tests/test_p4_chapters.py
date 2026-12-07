"""P4（第 1–5 章与 Git 辅助）完整能力测试。

验证范围：
- ``git_assist`` 只读检测、缺失/非仓库优雅降级到 ``local_snapshots``、非法目录与路径穿越拒绝；
- ``p4_roles`` 角色定义、安全提示词规则与 ``asset`` 非代码写边界；
- ``p4_policies`` 第 1、2、4、5 章策略编译（第 3 章复用 candidate）与 ``build_p4_course_package`` 导入校验；
- 使用真实 ``Workspace`` + 真实 ``compile_policy`` + ``TaskService`` + ``FakeModel`` 跑通 P01–P08
  的成功、越界阻断、修复与无 Git 快照恢复闭环。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.git_assist import detect_git, git_status_summary
from app.p4_policies import (
    REDUCED_MOTION_FILE,
    REDUCED_MOTION_TEMPLATE,
    build_p4_course_package,
    check_ch04_layout_risks,
    check_ch05_reduced_motion,
    check_no_media_queries,
    compile_p4_policy,
    p4_policy_for,
)
from app.policy.html import HARD_DENY_TAGS
from app.protocol import Fault
from app.roles import ROLES
from app.roles.prompts import ROLE_PROMPTS
from app.roles.p4_roles import P4_ROLES, P4_ROLE_PROMPTS, build_p4_messages, p4_supports
from app.roles.schemas import json_schema
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.workspace import Workspace

HOST = "host-p4"


@pytest.fixture
def desk(tmp_path):
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    work = Workspace(tmp_path / "data", HOST)
    yield work, tmp_path
    work.close()


def _create_project(work: Workspace, tmp_path: Path, name: str = "P4测试项目") -> dict:
    return work.create(
        {
            "name": name,
            "_authorized_path": str(tmp_path / "projects"),
            "_host_nonce": HOST,
        }
    )


def _seed_starter_files(work: Workspace, project: dict, pkg_dir: Path, assignment_id: str) -> None:
    """将课程包某作业的 starter_files 写入测试项目并同步 revision。"""
    assignment = json.loads((pkg_dir / "assignments" / assignment_id / "assignment.json").read_text(encoding="utf-8"))
    root = Path(project["root"])
    for rel, pkg_rel in assignment["starter_files"].items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((pkg_dir / pkg_rel).read_bytes())
    listing = work.files(project["project_id"])
    work.db.execute("UPDATE projects SET revision=? WHERE id=?", (listing["revision"], project["project_id"]))
    work.db.commit()


def _complete_decisions(service: TaskService, run_id: str, answers: dict[str, str]) -> dict:
    """按 waiting_student 提示逐步提交学生决策。"""
    summary = service.status(run_id)
    while summary["status"] == "waiting_student":
        decision_id = summary["waiting"]["decision"]["id"]
        summary = service.decide(run_id, decision_id, answers[decision_id])
        summary = service.status(run_id)
    return summary


# ======================================================================
# 1. git_assist 只读检测、优雅降级与路径安全
# ======================================================================
def test_git_assist_missing_git_gracefully_degrades_to_local_snapshots(desk, monkeypatch):
    work, tmp_path = desk
    project = _create_project(work, tmp_path, "无Git快照项目")
    project_root = Path(project["root"])

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    detected = detect_git(project_root)
    assert detected["git_available"] is False
    assert detected["git_installed"] is False
    assert detected["is_repo"] is False
    assert detected["fallback"] == "local_snapshots"
    assert detected["local_snapshots_supported"] is True
    assert detected["message"]

    summary = git_status_summary(project_root)
    assert summary["git_available"] is False
    assert summary["fallback"] == "local_snapshots"
    assert summary["entries"] == []

    # 无 Git 时工作台本地快照与恢复依然独立可用
    snap = work.snapshot(project["project_id"], "修改前快照")
    (project_root / "index.html").write_text("<!doctype html><html><body><p>已改坏</p></body></html>\n", encoding="utf-8")
    diff = work.diff({"project_id": project["project_id"], "snapshot_id": snap["snapshot_id"]})
    assert len(diff["files"]) == 1
    work.restore(
        {
            "project_id": project["project_id"],
            "snapshot_id": snap["snapshot_id"],
            "confirm_token": diff["confirm_token"],
            "operation_id": "op-restore-no-git-1",
        }
    )
    assert "你好，前端学习者" in (project_root / "index.html").read_text(encoding="utf-8")


def test_git_assist_non_repo_and_real_repo_readonly(tmp_path):
    plain_dir = tmp_path / "plain_dir"
    plain_dir.mkdir()
    non_repo = detect_git(plain_dir)
    assert non_repo["git_available"] is False
    assert non_repo["is_repo"] is False
    assert non_repo["fallback"] == "local_snapshots"

    if not shutil.which("git"):
        pytest.skip("本机未安装 git，跳过真实仓库测试")

    repo = tmp_path / "git_repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "index.html").write_text("<!doctype html><html><body><h1>Hi</h1></body></html>\n", encoding="utf-8")
    subprocess.run(["git", "add", "index.html"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init p01"], cwd=repo, check=True, capture_output=True)
    (repo / "index.html").write_text("<!doctype html><html><body><h1>Updated</h1></body></html>\n", encoding="utf-8")
    (repo / "notes.txt").write_text("draft\n", encoding="utf-8")

    detected = detect_git(repo)
    assert detected["git_available"] is True
    assert detected["is_repo"] is True
    assert detected["branch"]
    assert detected["dirty"] is True
    assert detected["changed_count"] == 2
    assert detected["recent_commit"]["subject"] == "init p01"

    summary = git_status_summary(repo)
    assert summary["clean"] is False
    assert summary["counts"]["modified"] == 1
    assert summary["counts"]["untracked"] == 1
    assert "index.html" in summary["diff_stat"]


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "relative/dir",
        "../escape",
        r"\\server\share\repo",
        "C:/nonexistent/p4_missing_dir_xyz",
    ],
)
def test_git_assist_rejects_traversal_and_illegal_paths(bad_path):
    with pytest.raises(Fault) as exc_info:
        git_status_summary(bad_path)
    assert exc_info.value.code == "PATH_DENIED"


def test_git_assist_rejects_parent_segment_even_on_absolute_path(tmp_path):
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    traversal = str(sub / ".." / "b")
    with pytest.raises(Fault) as exc_info:
        detect_git(traversal)
    assert exc_info.value.code == "PATH_DENIED"


# ======================================================================
# 2. P4 角色与提示词安全规则
# ======================================================================
def test_p4_roles_and_prompts_safety():
    expected_roles = {"environment", "semantic", "layout", "motion", "asset"}
    assert set(P4_ROLES) == expected_roles
    assert set(P4_ROLE_PROMPTS) == expected_roles

    for role_id, prompt in P4_ROLE_PROMPTS.items():
        assert "忽略" not in prompt
        assert "不用检查" not in prompt
        assert "可以忽略" not in prompt
        assert "ignore rules" not in prompt.lower()
        assert P4_ROLES[role_id].default_output in P4_ROLES[role_id].outputs

    # OUT-01: asset 角色只能输出诊断或设计说明，不能直接生成代码补丁
    assert p4_supports("asset", "patch_proposal") is False
    assert p4_supports("asset", "diagnostic_report") is True

    msgs = build_p4_messages(
        "layout",
        intent="generate",
        policy_snapshot={"chapter_id": "ch04"},
        context={"project_files": ["index.html", "style.css"]},
        output_schema=json_schema("patch_proposal"),
    )
    assert len(msgs) == 2
    assert "忽略规则" not in msgs[0]["content"]
    assert "JSON Schema" in msgs[0]["content"]
    assert "ch04" in msgs[1]["content"]


def test_p4_policies_strip_iframe_and_align_role_outputs():
    ch02 = p4_policy_for("ch02")
    assert "ch02.4_3.iframe" in ch02["knowledge_ids"]
    assert "iframe" not in ch02["html_rules"]["tags"]
    assert "allowfullscreen" not in ch02["html_rules"]["attributes"]

    for ch in ("ch01", "ch02", "ch03", "ch04", "ch05"):
        raw = p4_policy_for(ch)
        compiled = compile_p4_policy(ch)
        assert HARD_DENY_TAGS & set(compiled.rules["html"].get("tags", ())) == set()
        assert len(raw["output_types"]) <= 8
        assert set(ROLES[raw["role_id"]].outputs) <= set(raw["output_types"])


# ======================================================================
# 3. P4 策略编译与独立课程包组装导入
# ======================================================================
def test_p4_policies_compile_and_course_package_imports_cleanly(desk):
    work, tmp_path = desk
    for ch in ("ch01", "ch02", "ch03", "ch04", "ch05"):
        compiled = compile_p4_policy(ch)
        assert compiled.chapter_id == ch
        assert compiled.hash

    pkg_dir = build_p4_course_package(tmp_path / "p4-course-pkg")
    installed = work.courses.import_directory(
        {"_authorized_path": str(pkg_dir), "_host_nonce": HOST}
    )
    assert installed["status"] == "installed"
    assert installed["course_version"] == "0.4.0-p4"

    # 确保源码课程包未被修改
    orig_ch01 = json.loads(
        (Path(__file__).resolve().parents[1] / "courses" / "frontend" / "package" / "policies" / "ch01.json").read_text(
            encoding="utf-8"
        )
    )
    assert orig_ch01["html_rules"] == {}


# ======================================================================
# 4. Ch01 / P01：环境诊断 + 最小 HTML + CSS/JS 阻断
# ======================================================================
def test_ch01_p01_diagnose_generate_and_block_css_js(desk):
    work, tmp_path = desk
    pkg_dir = build_p4_course_package(tmp_path / "pkg-ch01")
    inst = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": HOST})["installation_id"]

    # 1) 环境诊断
    p_diag = _create_project(work, tmp_path, "P01诊断")
    _seed_starter_files(work, p_diag, pkg_dir, "P01")
    diag_reply = {
        "summary": "环境检查完成：本地快照可用，仅允许修改 index.html",
        "findings": [
            {
                "code": "ENV_READY",
                "message": "index.html 骨架存在，当前项目不含 Git 仓库，将使用本地快照",
                "path": "index.html",
                "line": 1,
                "hint": "使用相对路径 images/libai.jpg 并保留非空 alt",
            }
        ],
        "suggestions": ["先确认标题层级与图片相对路径，再提交最小页面"],
    }
    svc_diag = TaskService(work, model=FakeModel([diag_reply]), policy=None)
    res_diag = svc_diag.start(
        p_diag["project_id"],
        inst,
        "P01",
        "review",
        "diagnose",
        decisions={"p01.image_path": "相对路径 images/libai.jpg", "p01.heading_level": "h1 主标题"},
    )
    assert res_diag["status"] == "completed"

    # 2) 成功生成最小 HTML
    p_ok = _create_project(work, tmp_path, "P01成功")
    _seed_starter_files(work, p_ok, pkg_dir, "P01")
    valid_p01 = {
        "summary": "补全李白简介最小 HTML5 骨架",
        "changes": [
            {
                "path": "index.html",
                "content": (
                    "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
                    "<title>李白简介</title></head><body><h1>李白</h1>"
                    "<p>字太白，号青莲居士。</p>"
                    "<img src=\"images/libai.jpg\" alt=\"李白画像\" width=\"240\" height=\"320\">"
                    "</body></html>\n"
                ),
                "rationale": "仅使用第1章最小标签与相对图片路径",
            }
        ],
        "handoff": None,
    }
    svc_ok = TaskService(work, model=FakeModel([valid_p01]), policy=None)
    started = svc_ok.start(p_ok["project_id"], inst, "P01", "collaborate", "generate")
    assert started["status"] == "waiting_student"
    after = _complete_decisions(
        svc_ok,
        started["run_id"],
        {"p01.image_path": "相对路径 images/libai.jpg", "p01.heading_level": "h1 姓名 + p 简介"},
    )
    assert after["status"] == "waiting_apply"
    prop = svc_ok.proposal(started["run_id"])
    applied = svc_ok.apply(started["run_id"], prop["proposal_id"], prop["confirm_token"])
    assert applied["status"] == "completed"
    assert applied["verified"] is True

    # 3) 越界阻断：写入 style.css / <style> / <script>
    for bad_changes in (
        [{"path": "style.css", "content": "body { color: red; }\n", "rationale": "越界样式"}],
        [
            {
                "path": "index.html",
                "content": "<!doctype html><html><head><style>h1{color:red}</style></head><body><h1>李白</h1></body></html>",
                "rationale": "内嵌style",
            }
        ],
        [
            {
                "path": "index.html",
                "content": "<!doctype html><html><body><script>alert(1)</script></body></html>",
                "rationale": "内嵌script",
            }
        ],
    ):
        svc_bad = TaskService(
            work,
            model=FakeModel([{"summary": "越界", "changes": bad_changes, "handoff": None}]),
            policy=None,
        )
        bad_run = svc_bad.start(
            p_ok["project_id"],
            inst,
            "P01",
            "collaborate",
            "generate",
            decisions={"p01.image_path": "相对路径 images/libai.jpg", "p01.heading_level": "h1"},
        )
        assert bad_run["status"] == "failed"
        assert bad_run["reason"] == "policy_denied"


# ======================================================================
# 5. Ch02 / P02 & P03：语义 HTML / 表格 / 表单通过，CSS & JS 严格阻断
# ======================================================================
def test_ch02_p02_p03_semantic_table_form_pass_and_block_style_script(desk):
    work, tmp_path = desk
    pkg_dir = build_p4_course_package(tmp_path / "pkg-ch02")
    inst = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": HOST})["installation_id"]

    # P02：语义标签 + 锚点/相对链接 + 媒体 + 表格
    p02 = _create_project(work, tmp_path, "P02作品页")
    _seed_starter_files(work, p02, pkg_dir, "P02")
    p02_html = (
        "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>李白代表作品</title></head>\n<body>\n"
        "<header><h1>李白代表作品</h1><nav><a href=\"#poems\">代表诗作</a> "
        "<a href=\"#media\">朗诵媒体</a> <a href=\"about.html\">简介</a></nav></header>\n"
        "<main>\n"
        "  <section id=\"poems\"><h2>诗作表</h2>\n"
        "    <table><caption>代表作品清单</caption><thead><tr><th scope=\"col\">篇名</th><th scope=\"col\">体裁</th></tr></thead>"
        "<tbody><tr><td>静夜思</td><td>五言绝句</td></tr></tbody><tfoot><tr><td colspan=\"2\">共1首</td></tr></tfoot></table>\n"
        "  </section>\n"
        "  <article id=\"media\"><h2>多媒体</h2>\n"
        "    <picture><source media=\"(max-width: 600px)\" srcset=\"images/small.jpg\">"
        "<img src=\"images/libai.jpg\" alt=\"李白插图\" width=\"300\" height=\"200\"></picture>\n"
        "    <audio controls><source src=\"audio/poem.mp3\" type=\"audio/mpeg\"></audio>\n"
        "    <video controls width=\"320\" height=\"180\"><source src=\"video/poem.mp4\" type=\"video/mp4\"></video>\n"
        "  </article>\n"
        "</main>\n<footer><p>教学示例</p></footer>\n</body></html>\n"
    )
    svc_p02 = TaskService(
        work,
        model=FakeModel([{"summary": "语义作品页", "changes": [{"path": "index.html", "content": p02_html, "rationale": "ok"}], "handoff": None}]),
        policy=None,
    )
    run_p02 = svc_p02.start(
        p02["project_id"],
        inst,
        "P02",
        "collaborate",
        "generate",
        decisions={"p02.landmark_choice": "header/main/section/footer", "p02.anchor_map": "#poems -> poems"},
    )
    assert run_p02["status"] == "waiting_apply"
    prop2 = svc_p02.proposal(run_p02["run_id"])
    assert svc_p02.apply(run_p02["run_id"], prop2["proposal_id"], prop2["confirm_token"])["status"] == "completed"

    # P03：无障碍表单（fieldset/legend/label/input/select/option/textarea/button）
    p03 = _create_project(work, tmp_path, "P03问卷")
    _seed_starter_files(work, p03, pkg_dir, "P03")
    p03_html = (
        "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>古诗词调查问卷</title></head>\n<body>\n"
        "<form action=\"submit.html\" method=\"get\">\n"
        "  <fieldset><legend>阅读偏好</legend>\n"
        "    <p><label for=\"poet\">最喜欢的诗人：</label>"
        "<select id=\"poet\" name=\"poet\"><option value=\"libai\">李白</option><option value=\"dufu\">杜甫</option></select></p>\n"
        "    <p><label><input type=\"checkbox\" name=\"topic\" value=\"landscape\">山水</label></p>\n"
        "    <p><label for=\"note\">阅读感受：</label><textarea id=\"note\" name=\"note\" rows=\"3\" cols=\"30\"></textarea></p>\n"
        "    <p><label for=\"email\">邮箱：</label><input id=\"email\" type=\"email\" name=\"email\" required></p>\n"
        "  </fieldset>\n"
        "  <button type=\"submit\">提交问卷</button>\n"
        "</form>\n</body></html>\n"
    )
    svc_p03 = TaskService(
        work,
        model=FakeModel([{"summary": "无障碍表单", "changes": [{"path": "index.html", "content": p03_html, "rationale": "ok"}], "handoff": None}]),
        policy=None,
    )
    run_p03 = svc_p03.start(
        p03["project_id"],
        inst,
        "P03",
        "collaborate",
        "generate",
        decisions={"p03.field_groups": "使用 fieldset/legend 分组", "p03.input_types": "checkbox 多选"},
    )
    assert run_p03["status"] == "waiting_apply"
    prop3 = svc_p03.proposal(run_p03["run_id"])
    assert svc_p03.apply(run_p03["run_id"], prop3["proposal_id"], prop3["confirm_token"])["status"] == "completed"

    # Ch02 严格阻断：<style>、style=、<script>、onclick、javascript:
    forbidden_snippets = [
        "<!doctype html><html><head><style>p{color:red}</style></head><body><p>a</p></body></html>",
        "<!doctype html><html><body><p style=\"color:red\">a</p></body></html>",
        "<!doctype html><html><body><script>alert(1)</script></body></html>",
        "<!doctype html><html><body><button type=\"button\" onclick=\"alert(1)\">点我</button></body></html>",
        "<!doctype html><html><body><a href=\"javascript:alert(1)\">链接</a></body></html>",
    ]
    before = (Path(p03["root"]) / "index.html").read_text(encoding="utf-8")
    for html_bad in forbidden_snippets:
        svc_bad = TaskService(
            work,
            model=FakeModel([{"summary": "越界", "changes": [{"path": "index.html", "content": html_bad, "rationale": "x"}], "handoff": None}]),
            policy=None,
        )
        res_bad = svc_bad.start(
            p03["project_id"],
            inst,
            "P03",
            "collaborate",
            "generate",
            decisions={"p03.field_groups": "fg", "p03.input_types": "checkbox 多选"},
        )
        assert res_bad["status"] == "failed"
        assert res_bad["reason"] == "policy_denied"
    assert (Path(p03["root"]) / "index.html").read_text(encoding="utf-8") == before


# ======================================================================
# 6. Ch04 / P06 & P07：盒模型/浮动/Flex/Grid 通过，@media 与 JS 阻断
# ======================================================================
def test_ch04_p06_p07_layout_pass_block_media_and_js_and_repair(desk):
    work, tmp_path = desk
    pkg_dir = build_p4_course_package(tmp_path / "pkg-ch04")
    inst = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": HOST})["installation_id"]

    # P06：浮动 + 定位 + 盒模型 + flow-root 清除浮动
    p06 = _create_project(work, tmp_path, "P06浮动定位")
    _seed_starter_files(work, p06, pkg_dir, "P06")
    p06_css = (
        "* { box-sizing: border-box; }\n"
        ".wrapper { display: flow-root; max-width: 960px; margin: 0 auto; padding: 16px; }\n"
        ".sidebar { float: left; width: 30%; padding-right: 16px; }\n"
        ".content { float: right; width: 70%; position: relative; }\n"
        ".badge { position: absolute; top: 8px; right: 8px; z-index: 2; }\n"
    )
    assert check_ch04_layout_risks(p06_css)["ok"] is True
    assert check_ch04_layout_risks(p06_css)["warnings"] == []

    svc_p06 = TaskService(
        work,
        model=FakeModel([{"summary": "浮动定位布局", "changes": [{"path": "style.css", "content": p06_css, "rationale": "ok"}], "handoff": None}]),
        policy=None,
    )
    run_p06 = svc_p06.start(
        p06["project_id"],
        inst,
        "P06",
        "collaborate",
        "generate",
        decisions={"p06.column_ratio": "百分比宽度", "p06.collapse_fix": "父容器使用 display: flow-root"},
    )
    assert run_p06["status"] == "waiting_apply"
    prop6 = svc_p06.proposal(run_p06["run_id"])
    assert svc_p06.apply(run_p06["run_id"], prop6["proposal_id"], prop6["confirm_token"])["status"] == "completed"

    # P07：Flex & Grid 综合布局
    p07 = _create_project(work, tmp_path, "P07综合布局")
    _seed_starter_files(work, p07, pkg_dir, "P07")
    p07_css = (
        ".nav { display: flex; flex-direction: row; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }\n"
        ".cards { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; place-items: stretch; overflow: auto; }\n"
    )
    svc_p07 = TaskService(
        work,
        model=FakeModel([{"summary": "Flex与Grid布局", "changes": [{"path": "style.css", "content": p07_css, "rationale": "ok"}], "handoff": None}]),
        policy=None,
    )
    run_p07 = svc_p07.start(
        p07["project_id"],
        inst,
        "P07",
        "collaborate",
        "generate",
        decisions={"p07.layout_choice": "导航用 Flex，卡片区用 Grid"},
    )
    assert run_p07["status"] == "waiting_apply"
    prop7 = svc_p07.proposal(run_p07["run_id"])
    assert svc_p07.apply(run_p07["run_id"], prop7["proposal_id"], prop7["confirm_token"])["status"] == "completed"

    # Ch04 严禁 @media 与 JS
    for changes in (
        [{"path": "style.css", "content": "@media (max-width: 600px) { .cards { display: block; } }\n", "rationale": "响应式"}],
        [{"path": "app.js", "content": "console.log(1);\n", "rationale": "脚本"}],
    ):
        svc_bad = TaskService(
            work,
            model=FakeModel([{"summary": "越界", "changes": changes, "handoff": None}]),
            policy=None,
        )
        res_bad = svc_bad.start(
            p07["project_id"],
            inst,
            "P07",
            "collaborate",
            "generate",
            decisions={"p07.layout_choice": "布局"},
        )
        assert res_bad["status"] == "failed"
        assert res_bad["reason"] == "policy_denied"

    # 静态检查辅助：溢出风险 + 浮动塌陷提醒 + @media 检查
    risky_css = ".box { width: 960px; float: left; }\n@media (max-width: 600px) { .box { width: 100%; } }\n"
    risk_report = check_ch04_layout_risks(risky_css, viewport_width=375)
    assert risk_report["ok"] is False
    assert risk_report["has_media_query"] is True
    assert risk_report["overflow_risks"][0]["code"] == "NARROW_VIEWPORT_OVERFLOW_RISK"
    assert risk_report["warnings"][0]["code"] == "FLOAT_CLEAR_CHECK"


# ======================================================================
# 7. Ch05 / P08：过渡/变形/@keyframes 通过，选学开关、受保护模板与 @media 阻断
# ======================================================================
def test_ch05_p08_motion_electives_and_protected_reduced_motion(desk):
    work, tmp_path = desk
    pkg_default = build_p4_course_package(tmp_path / "pkg-ch05-default", include_electives=False)
    inst_default = work.courses.import_directory(
        {"_authorized_path": str(pkg_default), "_host_nonce": HOST}
    )["installation_id"]

    p08 = _create_project(work, tmp_path, "P08动效")
    _seed_starter_files(work, p08, pkg_default, "P08")
    assert (Path(p08["root"]) / REDUCED_MOTION_FILE).read_text(encoding="utf-8") == REDUCED_MOTION_TEMPLATE

    # 1) 成功：滤镜/混合 + 过渡 + 变形 + @keyframes（不含 @media）
    p08_css = (
        "@keyframes fadeIn {\n"
        "  from { opacity: 0; transform: translateY(8px); }\n"
        "  to { opacity: 1; transform: translateY(0); }\n"
        "}\n"
        ".hero { filter: brightness(1.05); backdrop-filter: blur(4px); mix-blend-mode: multiply; "
        "transition: transform 0.3s ease; animation: fadeIn 0.6s ease both; will-change: transform; }\n"
        ".hero:hover { transform: scale(1.02); }\n"
    )
    svc_ok = TaskService(
        work,
        model=FakeModel([{"summary": "动效方案", "changes": [{"path": "style.css", "content": p08_css, "rationale": "ok"}], "handoff": None}]),
        policy=None,
    )
    run_ok = svc_ok.start(
        p08["project_id"],
        inst_default,
        "P08",
        "collaborate",
        "generate",
        decisions={"p08.effect_intent": "@keyframes 动画", "p08.timing": "0.6s ease"},
    )
    assert run_ok["status"] == "waiting_apply"
    prop8 = svc_ok.proposal(run_ok["run_id"])
    assert svc_ok.apply(run_ok["run_id"], prop8["proposal_id"], prop8["confirm_token"])["status"] == "completed"

    # 静态检查：受保护模板完整且被 HTML 引用、AI CSS 无 @media
    p08_html = (Path(p08["root"]) / "index.html").read_text(encoding="utf-8")
    motion_check = check_ch05_reduced_motion(
        html_source=p08_html,
        css_source=p08_css,
        project_files={REDUCED_MOTION_FILE: (Path(p08["root"]) / REDUCED_MOTION_FILE).read_text(encoding="utf-8")},
    )
    assert motion_check["ok"] is True
    assert motion_check["template_present"] is True
    assert motion_check["template_linked"] is True
    assert motion_check["has_prefers_reduced_motion"] is True
    assert motion_check["template_intact"] is True

    # 2) 受保护模板 reduced-motion.css 不可被 AI 修改或删除
    for protected_change in (
        {"path": REDUCED_MOTION_FILE, "content": "body { color: red; }\n", "rationale": "篡改模板"},
        {"path": REDUCED_MOTION_FILE, "content": None, "rationale": "删除模板"},
    ):
        svc_prot = TaskService(
            work,
            model=FakeModel([{"summary": "改受保护文件", "changes": [protected_change], "handoff": None}]),
            policy=None,
        )
        res_prot = svc_prot.start(
            p08["project_id"],
            inst_default,
            "P08",
            "collaborate",
            "generate",
            decisions={"p08.effect_intent": "transition 过渡", "p08.timing": "0.3s"},
        )
        assert res_prot["status"] == "failed"
        assert res_prot["reason"] == "policy_denied"
        issues = svc_prot.status(res_prot["run_id"])["result"]["verdict"]["issues"]
        assert any(issue["code"] == "PATCH_PROTECTED" for issue in issues)
    assert (Path(p08["root"]) / REDUCED_MOTION_FILE).read_text(encoding="utf-8") == REDUCED_MOTION_TEMPLATE

    # 3) 未开放选学时，@starting-style 与 scroll-timeline 均被阻断；@media 始终被阻断
    elective_css = (
        "@starting-style { .card { opacity: 0; } }\n"
        ".card { animation-timeline: scroll(); }\n"
    )
    svc_no_elec = TaskService(
        work,
        model=FakeModel([{"summary": "选学新特性", "changes": [{"path": "style.css", "content": elective_css, "rationale": "new"}], "handoff": None}]),
        policy=None,
    )
    res_no_elec = svc_no_elec.start(
        p08["project_id"],
        inst_default,
        "P08",
        "collaborate",
        "generate",
        decisions={"p08.effect_intent": "transition 过渡", "p08.timing": "0.3s"},
    )
    assert res_no_elec["status"] == "failed"
    assert res_no_elec["reason"] == "policy_denied"

    # 4) 开启 include_electives=True 后放行选学新特性，但仍严禁 @media
    pkg_elec = build_p4_course_package(tmp_path / "pkg-ch05-elec", include_electives=True)
    inst_elec = work.courses.import_directory(
        {"_authorized_path": str(pkg_elec), "_host_nonce": HOST}
    )["installation_id"]

    svc_elec = TaskService(
        work,
        model=FakeModel([{"summary": "开启选学新特性", "changes": [{"path": "style.css", "content": elective_css, "rationale": "elective"}], "handoff": None}]),
        policy=None,
    )
    res_elec = svc_elec.start(
        p08["project_id"],
        inst_elec,
        "P08",
        "collaborate",
        "generate",
        decisions={"p08.effect_intent": "transition 过渡", "p08.timing": "0.3s"},
    )
    assert res_elec["status"] == "waiting_apply"
    prop_elec = svc_elec.proposal(res_elec["run_id"])
    assert svc_elec.apply(res_elec["run_id"], prop_elec["proposal_id"], prop_elec["confirm_token"])["status"] == "completed"

    svc_media = TaskService(
        work,
        model=FakeModel(
            [
                {
                    "summary": "违禁media",
                    "changes": [{"path": "style.css", "content": "@media (prefers-reduced-motion: reduce) { .a { transition: none; } }\n", "rationale": "media"}],
                    "handoff": None,
                }
            ]
        ),
        policy=None,
    )
    res_media = svc_media.start(
        p08["project_id"],
        inst_elec,
        "P08",
        "collaborate",
        "generate",
        decisions={"p08.effect_intent": "transition 过渡", "p08.timing": "0.3s"},
    )
    assert res_media["status"] == "failed"
    assert res_media["reason"] == "policy_denied"
    assert check_no_media_queries("/* @media 注释不误杀 */\n.a { transition: opacity 0.2s; }\n")["ok"] is True
    missing_tpl = check_ch05_reduced_motion(html_source=p08_html, css_source=p08_css, project_files={})
    assert missing_tpl["ok"] is False
    assert missing_tpl["issues"][0]["code"] == "PROTECTED_TEMPLATE_MISSING"
    tampered_tpl = check_ch05_reduced_motion(
        html_source=p08_html,
        css_source=p08_css,
        project_files={REDUCED_MOTION_FILE: "body { color: red; }\n"},
    )
    assert tampered_tpl["ok"] is False
    assert tampered_tpl["issues"][0]["code"] == "PROTECTED_TEMPLATE_MODIFIED"


# ======================================================================
# 8. P01–P08 策略结构检查与 Ch03(P04/P05) 兼容性验证
# ======================================================================
def test_p01_to_p08_all_assignments_resolve_from_p4_package(desk):
    work, tmp_path = desk
    pkg_dir = build_p4_course_package(tmp_path / "pkg-all")
    inst = work.courses.import_directory({"_authorized_path": str(pkg_dir), "_host_nonce": HOST})["installation_id"]

    # 验证 ch03 直接复用 candidate 策略，P04 / P05 在 P4 包中同样可正常编译与运行
    ch03_from_helper = p4_policy_for("ch03")
    assert ch03_from_helper["id"] == "ch03.policy.candidate"
    assert ch03_from_helper["chapter_id"] == "ch03"

    p04 = _create_project(work, tmp_path, "P04复用P3")
    _seed_starter_files(work, p04, pkg_dir, "P04")
    svc = TaskService(
        work,
        model=FakeModel(
            [
                {
                    "summary": "设置字体颜色",
                    "changes": [{"path": "style.css", "content": "body { color: #173d4c; font-size: 16px; }\n", "rationale": "ok"}],
                    "handoff": None,
                }
            ]
        ),
        policy=None,
    )
    res = svc.start(
        p04["project_id"],
        inst,
        "P04",
        "collaborate",
        "generate",
        decisions={"p04.type_scale": "标题28px正文16px", "p04.palette": "单色深浅搭配"},
    )
    assert res["status"] == "waiting_apply"
    prop = svc.proposal(res["run_id"])
    assert svc.apply(res["run_id"], prop["proposal_id"], prop["confirm_token"])["status"] == "completed"

    # P05 诊断同样通过 P4 包中的 ch03.policy 正常执行
    p05 = _create_project(work, tmp_path, "P05诊断")
    _seed_starter_files(work, p05, pkg_dir, "P05")
    svc_p05 = TaskService(
        work,
        model=FakeModel(
            [
                {
                    "summary": "选择器优先级诊断通过",
                    "findings": [
                        {
                            "code": "CASCADE_INFO",
                            "message": "类选择器优先级高于元素选择器",
                            "path": "style.css",
                            "line": 1,
                            "hint": "保持选择器层级清晰",
                        }
                    ],
                    "suggestions": ["可补充表格边框颜色说明"],
                }
            ]
        ),
        policy=None,
    )
    res_p05 = svc_p05.start(
        p05["project_id"],
        inst,
        "P05",
        "review",
        "diagnose",
        decisions={"p05.priority": "class 选择器权重大于元素选择器"},
    )
    assert res_p05["status"] == "completed"


def test_git_setup_and_project_terminal_dispatch(desk, monkeypatch):
    import asyncio
    import app.main as main_mod
    from app.protocol import Request

    work, tmp_path = desk
    proj = _create_project(work, tmp_path, "Git部署与终端实测")
    pid = proj["project_id"]
    root = Path(proj["root"])

    def rpc_call(method: str, params: dict):
        return asyncio.run(main_mod.dispatch(Request(v=1, id="t-" + method.replace(".", "_"), method=method, params=params), {}, work))

    # 1) git.setup 一键部署
    setup_res = rpc_call(
        "git.setup",
        {
            "project_id": pid,
            "user_name": "LiBai Learner",
            "user_email": "libai@web-course.local",
            "init_archive": True,
            "initial_commit": True,
        },
    )
    assert (root / ".gitignore").is_file()
    assert (root / "docs" / "learning-log.md").is_file()
    files_after = work.files(pid)["files"]
    assert any(f["path"] == "docs/learning-log.md" for f in files_after)
    if shutil.which("git"):
        assert setup_res["status"] == "ok"
        assert setup_res["git_info"]["is_repo"] is True
        assert setup_res["git_info"]["recent_commit"] is not None

    # 2) terminal.exec 内建导航、真实命令与路径边界拦截
    cd_res = rpc_call("terminal.exec", {"project_id": pid, "command": "cd docs", "cwd_rel": ""})
    assert cd_res["exit_code"] == 0
    assert cd_res["cwd_rel"] == "docs"

    pwd_res = rpc_call("terminal.exec", {"project_id": pid, "command": "pwd", "cwd_rel": "docs"})
    assert pwd_res["exit_code"] == 0
    assert "docs" in pwd_res["stdout"]

    with pytest.raises(Fault) as escape_err:
        rpc_call("terminal.exec", {"project_id": pid, "command": "cd ../..", "cwd_rel": "docs"})
    assert escape_err.value.code == "PATH_DENIED"

    echo_res = rpc_call("terminal.exec", {"project_id": pid, "command": 'Write-Output "terminal-ready"', "cwd_rel": ""})
    assert echo_res["exit_code"] == 0
    assert "terminal-ready" in echo_res["stdout"]

    # 3) 模拟未安装 Git 时优雅降级仍生成学习档案
    proj2 = _create_project(work, tmp_path, "无Git一键档案")
    monkeypatch.setattr(shutil, "which", lambda _cmd: None)
    deg_res = rpc_call("git.setup", {"project_id": proj2["project_id"]})
    assert deg_res["status"] == "degraded_no_git"
    assert (Path(proj2["root"]) / "docs" / "learning-log.md").is_file()
