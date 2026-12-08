# -*- coding: utf-8 -*-
r"""起始项目策略巡检（只读）。

校验 courses/starters 下 P01–P13 起始项目在其所属章节 AST 策略下是否 100% 通过
``app.policy.CompiledPolicy.judge_change_set``，并逐条核对受保护文件契约。

判定完全基于**已安装课程包里的真实数据**：脚本在 %TEMP% 下创建临时 Workspace，
调用 ``app.curriculum.ensure_builtin_curriculum`` 装配内置课程，再从
``course_assignments`` 表读取每个项目的 chapter_id / protected_files / starter_files，
用 ``app.policy.compile_policy`` 编译对应章节策略后逐文件裁决。

本脚本只读：不修改仓库任何文件，临时数据一律落在 %TEMP% 并在结束时清理，
不依赖 Playwright 与网络。

用法::

    .\.venv\Scripts\python.exe scripts\verify-starter-policies.py
    .\.venv\Scripts\python.exe scripts\verify-starter-policies.py --starters <起始项目根目录>
    .\.venv\Scripts\python.exe scripts\verify-starter-policies.py --json
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_ROOT = REPO_ROOT / "services" / "agent"
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

# 只读脚本：不向仓库写入 .pyc 字节码。
sys.dont_write_bytecode = True

from app.curriculum import (  # noqa: E402
    _scan_starter_dir,
    ensure_builtin_curriculum,
    resolve_starters_root,
)
from app.policy import compile_policy  # noqa: E402
from app.workspace import Workspace  # noqa: E402

# 需要逐文件裁决的前端源码扩展名。
JUDGE_EXT = frozenset({".html", ".htm", ".css", ".js"})
# 必须只读保护的媒体素材扩展名（与 app.curriculum.MEDIA_PROTECTED_EXT 对齐）。
MEDIA_EXT = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".mp3", ".wav", ".mp4", ".woff2"})
# 各项目必须被保护的只读模板。
REQUIRED_PROTECTED: dict[str, tuple[str, ...]] = {
    "P08": ("reduced-motion.css",),
    "P10": ("bridge.js",),
    "P12": ("vendor/bootstrap/bootstrap.min.css",),
}
CONTRACT_TITLES = (
    ("protected_in_starter", "受保护文件必须存在于 starter_files"),
    ("media_min_protected", "媒体素材与 .min. 压缩库必须列入 protected_files"),
    ("required_templates", "关键只读模板必须被保护"),
)


def _problem(project: str, chapter: str, code: str, message: str, file: str = "", line: int = 0, column: int = 0) -> dict:
    return {
        "project": project,
        "chapter_id": chapter,
        "file": file,
        "code": code,
        "line": line,
        "column": column,
        "message": message,
    }


def _load_assignments(work: Workspace, installation_id: str) -> list[dict]:
    """从 course_assignments 表读取 P01–P13 的章节与起始文件声明。"""
    rows = work.db.execute(
        "SELECT id, chapter_id, data FROM course_assignments WHERE installation_id=? ORDER BY id",
        (installation_id,),
    ).fetchall()
    assignments: list[dict] = []
    for row in rows:
        data = json.loads(row["data"])
        assignments.append(
            {
                "id": row["id"],
                "chapter_id": row["chapter_id"],
                "policy_ids": list(data.get("policy_ids") or []),
                "starter_files": dict(data.get("starter_files") or {}),
                "protected_files": list(data.get("protected_files") or []),
            }
        )
    return assignments


def _compile_chapter_policy(work: Workspace, installation_id: str, assignment: dict):
    """按作业绑定的策略条目编译章节策略，protected_files 取自该 assignment。"""
    policy_ids = assignment["policy_ids"]
    if not policy_ids:
        raise LookupError("作业没有绑定策略条目")
    row = work.db.execute(
        "SELECT data FROM course_policies WHERE installation_id=? AND id=?",
        (installation_id, policy_ids[0]),
    ).fetchone()
    if row is None:
        raise LookupError(f"课程包中不存在策略条目 {policy_ids[0]}")
    course_row = work.db.execute(
        "SELECT course_version FROM courses WHERE installation_id=?",
        (installation_id,),
    ).fetchone()
    return compile_policy(
        json.loads(row["data"]),
        course_version=course_row["course_version"] if course_row else "",
        protected_files=assignment["protected_files"] or (),
    )


def _verify_project(
    work: Workspace,
    installation_id: str,
    assignment: dict,
    starters_root: Path,
) -> tuple[dict, list[dict]]:
    """校验单个项目的三条契约与逐文件 AST 裁决。"""
    project = assignment["id"]
    chapter = assignment["chapter_id"]
    protected = set(assignment["protected_files"])
    declared = set(assignment["starter_files"])
    problems: list[dict] = []

    # 起始文件清单与字节内容取自与智能体载入起始项目完全一致的扫描逻辑。
    problems_dir = starters_root / project
    try:
        files = _scan_starter_dir(starters_root, project)
    except Exception as exc:
        files = {}
        problems.append(_problem(project, chapter, "STARTER_SCAN_FAILED", f"起始目录扫描失败：{exc}"))
    if not files:
        code = "STARTER_DIR_MISSING" if not problems_dir.is_dir() else "STARTER_EMPTY"
        problems.append(_problem(project, chapter, code, f"起始目录不可用：{problems_dir}"))

    contracts: dict[str, str] = {}

    # 契约 1：受保护文件必须存在于 starter_files。
    missing = sorted(item for item in protected if item not in declared)
    contracts["protected_in_starter"] = "pass" if not missing else "fail"
    for item in missing:
        problems.append(
            _problem(project, chapter, "PROTECTED_NOT_IN_STARTER", f"受保护文件 {item} 未出现在 starter_files 中", file=item)
        )

    # 契约 2：媒体素材与第三方 .min. 压缩库必须只读保护。
    unprotected: list[str] = []
    for rel in sorted(files):
        base = rel.rsplit("/", 1)[-1].lower()
        if Path(rel).suffix.lower() in MEDIA_EXT or ".min." in base:
            if rel not in protected:
                unprotected.append(rel)
    contracts["media_min_protected"] = "pass" if not unprotected else "fail"
    for item in unprotected:
        problems.append(
            _problem(project, chapter, "MEDIA_NOT_PROTECTED", f"{item} 属于媒体素材或第三方压缩库，必须列入 protected_files", file=item)
        )

    # 契约 3：关键只读模板必须被保护。
    absent = [item for item in REQUIRED_PROTECTED.get(project, ()) if item not in protected]
    contracts["required_templates"] = "pass" if not absent else "fail"
    for item in absent:
        problems.append(
            _problem(project, chapter, "PROTECTED_TEMPLATE_MISSING", f"{item} 必须列入 protected_files", file=item)
        )

    # 逐文件 AST 裁决：受保护文件跳过，其余 .html/.htm/.css/.js 必须 status == 'pass'。
    checked = 0
    try:
        compiled = _compile_chapter_policy(work, installation_id, assignment)
    except Exception as exc:  # 策略缺失或不可编译：记为问题而不是静默跳过
        problems.append(_problem(project, chapter, "POLICY_NOT_COMPILED", f"章节策略编译失败：{exc}"))
        compiled = None
    if compiled is not None:
        for rel in sorted(files):
            if rel in protected or Path(rel).suffix.lower() not in JUDGE_EXT:
                continue
            checked += 1
            verdict = compiled.judge_change_set({rel: files[rel]})
            if verdict.status == "pass":
                continue
            if not verdict.issues:
                problems.append(
                    _problem(project, chapter, f"VERDICT_{verdict.status.upper()}", "裁决未通过", file=rel)
                )
                continue
            for issue in verdict.issues:
                problems.append(
                    _problem(
                        project,
                        chapter,
                        issue.code,
                        issue.message,
                        file=issue.path or rel,
                        line=issue.line,
                        column=issue.column,
                    )
                )

    summary = {
        "id": project,
        "chapter_id": chapter,
        "files": len(files),
        "protected": len(protected),
        "checked": checked,
        "result": "fail" if problems else "pass",
        "contracts": contracts,
    }
    return summary, problems


def _report(projects: list[dict], problems: list[dict]) -> None:
    for item in projects:
        print(
            f"{item['id']}  chapter={item['chapter_id']}  files={item['files']}  "
            f"protected={item['protected']}  checked={item['checked']}  result={item['result'].upper()}"
        )
        for key, title in CONTRACT_TITLES:
            state = item["contracts"].get(key, "pass")
            print(f"  CONTRACT {key}={state.upper()}  {title}")
    if problems:
        print("")
        print("发现问题：")
        for item in problems:
            location = f"{item['file']}:{item['line']}" if item["file"] else "-"
            print(
                f"PROBLEM {item['project']}  chapter={item['chapter_id']}  file={location}  "
                f"code={item['code']}  message={item['message']}"
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verify-starter-policies.py",
        description="只读巡检 P01–P13 起始项目在其章节 AST 策略下的通过情况与受保护文件契约。",
    )
    parser.add_argument(
        "--starters",
        default=None,
        help="起始项目根目录（包含 P01–P13 子目录）；默认使用 app.curriculum.resolve_starters_root()。",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 输出摘要。")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    starters_root = Path(args.starters).expanduser() if args.starters else resolve_starters_root()
    if starters_root is None or not Path(starters_root).is_dir():
        print(f"起始项目根目录不可用：{starters_root}", file=sys.stderr)
        return 2

    tmp_root = Path(tempfile.mkdtemp(prefix="fla-starter-policies-"))
    work: Workspace | None = None
    try:
        work = Workspace(tmp_root / "workspace")
        curriculum = ensure_builtin_curriculum(work)
        installation_id = curriculum["installation_id"]
        assignments = _load_assignments(work, installation_id)

        projects: list[dict] = []
        problems: list[dict] = []
        for assignment in assignments:
            summary, found = _verify_project(work, installation_id, assignment, Path(starters_root))
            projects.append(summary)
            problems.extend(found)

        checked_files = sum(item["checked"] for item in projects)
        summary_line = f"SUMMARY projects={len(projects)} checked_files={checked_files} problems={len(problems)}"

        if args.as_json:
            payload = {
                "starters_root": str(Path(starters_root)),
                "course_id": curriculum["course_id"],
                "course_version": curriculum["course_version"],
                "installation_id": installation_id,
                "projects": projects,
                "problems": problems,
                "summary": {
                    "projects": len(projects),
                    "checked_files": checked_files,
                    "problems": len(problems),
                },
                "summary_line": summary_line,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("起始项目策略巡检（只读）")
            print(f"starters_root : {Path(starters_root)}")
            print(f"course        : {curriculum['course_id']} {curriculum['course_version']}")
            print(f"installation  : {installation_id}")
            print("")
            _report(projects, problems)
            print("")
            print(summary_line)

        return 1 if problems else 0
    finally:
        if work is not None:
            try:
                work.close()
            except Exception:
                pass
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
