"""Git 辅助、第 1 章受控环境部署与项目隔离终端模块（含本地快照降级）。

分层与安全边界：
1. 只读检测层（``detect_git`` / ``git_status_summary``）：
   - 仅使用 ``shutil.which("git")`` 与 ``subprocess.run(..., shell=False, timeout=5)`` 执行白名单只读子命令
     （``--version`` / ``rev-parse`` / ``symbolic-ref`` / ``status`` / ``log`` / ``diff``）；
   - 当本机缺失 Git 或目标目录不是 Git 仓库时，优雅降级为 ``local_snapshots``，保证本地工作台快照与恢复独立运行。
2. 第 1 章受控 Git 部署层（``setup_git_environment``）：
   - 仅在已授权项目目录内执行受控初始化流程（``git init``、仓库级 ``user.name`` / ``user.email`` 配置、
     生成 ``.gitignore`` 与 ``docs/learning-log.md`` 及可选首次提交，禁止交互提示并设 10 秒超时）；
   - 本机无 Git 时降级生成 ``.gitignore`` 与学习档案并启用 ``local_snapshots``（``status="degraded_no_git"``）。
3. 项目根目录隔离终端层（``exec_project_terminal``）：
   - 严格限定在当前授权项目根目录（无项目时限定于 ``data_dir/sandboxes``）内执行非交互命令，
     内建处理 ``cd`` / ``pwd`` / ``cls`` / ``clear`` 并阻止目录逃逸，强制 ``timeout=30`` 秒与输出截断；
   - 公共路径校验（``_validate_project_root`` / ``_resolve_terminal_cwd`` / ``no_links``）拒绝路径穿越、
     UNC/设备路径、控制字符以及符号链接与目录联接。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .paths import no_links
from .protocol import Fault

_READONLY_SUBCOMMANDS = frozenset({"--version", "rev-parse", "symbolic-ref", "status", "log", "diff"})
_GIT_TIMEOUT_SECONDS = 5
_MAX_STATUS_ENTRIES = 200


def _validate_project_root(project_root: Path | str) -> Path:
    """校验项目目录合法性，拒绝路径穿越、非法前缀与符号链接/联接。"""
    if isinstance(project_root, Path):
        raw = str(project_root)
    elif isinstance(project_root, str):
        raw = project_root
    else:
        raise Fault("PATH_DENIED", "项目目录路径类型非法")

    if not raw or not raw.strip() or "\x00" in raw:
        raise Fault("PATH_DENIED", "项目目录路径为空或含非法控制字符")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise Fault("PATH_DENIED", "项目目录路径包含控制字符")
    if raw.startswith(("\\\\", "//", "\\\\?\\", "\\\\.\\")):
        raise Fault("PATH_DENIED", "仅支持本机普通目录，不接受 UNC 或设备路径")

    parts = [part for part in raw.replace("\\", "/").split("/") if part]
    if any(part == ".." for part in parts):
        raise Fault("PATH_DENIED", "项目目录路径不允许包含上级目录穿越 ..")

    candidate = Path(raw)
    if not candidate.is_absolute():
        raise Fault("PATH_DENIED", "项目目录路径必须是绝对路径")

    no_links(candidate)
    resolved = candidate.resolve()
    no_links(resolved)
    if not resolved.exists() or not resolved.is_dir():
        raise Fault("PATH_DENIED", "项目目录不存在或不是有效目录")
    return resolved


def _extract_subcommand(args: list[str]) -> str:
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg in {"-C", "-c"}:
            idx += 2
            continue
        if arg == "--version" or not arg.startswith("-"):
            return arg
        idx += 1
    return ""


def _run_git(
    args: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = _GIT_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    """仅执行白名单内的只读 Git 子命令，禁用 shell。"""
    subcommand = _extract_subcommand(args)
    if subcommand not in _READONLY_SUBCOMMANDS:
        raise Fault("GIT_COMMAND_DENIED", f"拒绝执行非只读 Git 子命令: {subcommand or '(empty)'}")

    cmd = ["git", "--no-optional-locks", *args]
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd is not None else None,
        shell=False,
        timeout=timeout,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _fallback_payload(
    *,
    git_installed: bool,
    git_path: str | None = None,
    version: str | None = None,
    message: str,
) -> dict[str, Any]:
    return {
        "git_available": False,
        "git_installed": git_installed,
        "git_path": git_path,
        "version": version,
        "is_repo": False,
        "repo_root": None,
        "branch": None,
        "dirty": None,
        "changed_count": 0,
        "status_summary": "local_snapshots_only",
        "recent_commit": None,
        "fallback": "local_snapshots",
        "local_snapshots_supported": True,
        "message": message,
    }


def _parse_porcelain_lines(output: str) -> tuple[list[dict[str, str]], dict[str, int]]:
    entries: list[dict[str, str]] = []
    counts = {"modified": 0, "added": 0, "deleted": 0, "untracked": 0, "renamed": 0, "other": 0}
    for raw_line in output.splitlines():
        if len(raw_line) < 4:
            continue
        xy = raw_line[:2]
        path_text = raw_line[3:].strip()
        if xy == "??":
            kind = "untracked"
        elif "R" in xy or "C" in xy:
            kind = "renamed"
        elif "D" in xy:
            kind = "deleted"
        elif "A" in xy:
            kind = "added"
        elif "M" in xy:
            kind = "modified"
        else:
            kind = "other"
        counts[kind] += 1
        if len(entries) < _MAX_STATUS_ENTRIES:
            entries.append({"code": xy, "kind": kind, "path": path_text})
    return entries, counts


def _read_branch(root: Path) -> str | None:
    proc = _run_git(["-C", str(root), "rev-parse", "--abbrev-ref", "HEAD"])
    branch = proc.stdout.strip()
    if proc.returncode == 0 and branch and branch != "HEAD":
        return branch
    sym = _run_git(["-C", str(root), "symbolic-ref", "--short", "HEAD"])
    if sym.returncode == 0 and sym.stdout.strip():
        return sym.stdout.strip()
    if proc.returncode == 0 and branch == "HEAD":
        return "HEAD (detached)"
    return None


def _read_recent_commit(root: Path) -> dict[str, str] | None:
    proc = _run_git(["-C", str(root), "log", "-1", "--format=%H%x00%h%x00%s%x00%ci"])
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    parts = proc.stdout.strip().split("\x00")
    if len(parts) < 4:
        return None
    return {
        "hash": parts[0],
        "short_hash": parts[1],
        "subject": parts[2],
        "date": parts[3],
    }


def detect_git(project_root: Path | str | None = None) -> dict[str, Any]:
    """只读检测本机 Git 与当前目录仓库状态；缺失或非 Git 仓库时降级到本地快照。"""
    validated_root = _validate_project_root(project_root) if project_root is not None else None

    git_path = shutil.which("git")
    if not git_path:
        return _fallback_payload(
            git_installed=False,
            message="未检测到本机 Git，已降级为本地工作台快照与恢复。",
        )

    try:
        ver_proc = _run_git(["--version"])
    except (OSError, subprocess.SubprocessError):
        return _fallback_payload(
            git_installed=False,
            git_path=git_path,
            message="Git 检测超时或无法执行，已降级为本地工作台快照与恢复。",
        )

    if ver_proc.returncode != 0:
        return _fallback_payload(
            git_installed=False,
            git_path=git_path,
            message="本机 Git 不可用，已降级为本地工作台快照与恢复。",
        )

    version = ver_proc.stdout.strip()
    if validated_root is None:
        return {
            "git_available": True,
            "git_installed": True,
            "git_path": git_path,
            "version": version,
            "is_repo": False,
            "repo_root": None,
            "branch": None,
            "dirty": None,
            "changed_count": 0,
            "status_summary": "git_ready_no_project",
            "recent_commit": None,
            "fallback": "local_snapshots",
            "local_snapshots_supported": True,
            "message": "本机 Git 可用；未指定项目目录。",
        }

    try:
        inside_proc = _run_git(["-C", str(validated_root), "rev-parse", "--is-inside-work-tree"])
        if inside_proc.returncode != 0 or inside_proc.stdout.strip().lower() != "true":
            return _fallback_payload(
                git_installed=True,
                git_path=git_path,
                version=version,
                message="当前项目目录不是 Git 仓库，已降级为本地工作台快照与恢复。",
            )

        top_proc = _run_git(["-C", str(validated_root), "rev-parse", "--show-toplevel"])
        repo_root = top_proc.stdout.strip() if top_proc.returncode == 0 else ""
        if not repo_root or Path(repo_root).resolve() != validated_root:
            return _fallback_payload(
                git_installed=True,
                git_path=git_path,
                version=version,
                message="当前项目目录本身不是 Git 仓库，已降级为本地工作台快照与恢复。",
            )
        branch = _read_branch(validated_root)
        status_proc = _run_git(["-C", str(validated_root), "-c", "core.quotePath=false", "status", "--porcelain=v1"])
        entries, counts = _parse_porcelain_lines(status_proc.stdout if status_proc.returncode == 0 else "")
        changed_count = sum(counts.values())
        dirty = changed_count > 0
        recent_commit = _read_recent_commit(validated_root)
    except (OSError, subprocess.SubprocessError):
        return _fallback_payload(
            git_installed=True,
            git_path=git_path,
            version=version,
            message="读取 Git 仓库信息超时或失败，已降级为本地工作台快照与恢复。",
        )

    summary_text = f"工作区共 {changed_count} 项变更" if dirty else "工作区干净"
    return {
        "git_available": True,
        "git_installed": True,
        "git_path": git_path,
        "version": version,
        "is_repo": True,
        "repo_root": repo_root,
        "branch": branch,
        "dirty": dirty,
        "changed_count": changed_count,
        "counts": counts,
        "entries": entries,
        "status_summary": summary_text,
        "recent_commit": recent_commit,
        "fallback": "local_snapshots",
        "local_snapshots_supported": True,
        "message": f"已检测到 Git 仓库（分支：{branch or '未知'}），{summary_text}。",
    }


def git_status_summary(project_root: Path | str) -> dict[str, Any]:
    """返回指定项目目录的只读 Git 状态与差异摘要；非法目录或路径穿越直接拒绝。"""
    validated_root = _validate_project_root(project_root)
    info = detect_git(validated_root)
    if not info["git_available"] or not info["is_repo"]:
        return {
            "git_available": False,
            "git_installed": info["git_installed"],
            "is_repo": False,
            "branch": None,
            "clean": None,
            "changed_count": 0,
            "counts": {"modified": 0, "added": 0, "deleted": 0, "untracked": 0, "renamed": 0, "other": 0},
            "entries": [],
            "diff_stat": "",
            "recent_commit": None,
            "fallback": "local_snapshots",
            "local_snapshots_supported": True,
            "message": info["message"],
        }

    try:
        diff_proc = _run_git(["-C", str(validated_root), "diff", "--stat", "--no-color"])
        diff_stat = diff_proc.stdout.strip() if diff_proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        diff_stat = ""

    return {
        "git_available": True,
        "git_installed": True,
        "is_repo": True,
        "repo_root": info["repo_root"],
        "branch": info["branch"],
        "clean": not info["dirty"],
        "changed_count": info["changed_count"],
        "counts": info["counts"],
        "entries": info["entries"],
        "diff_stat": diff_stat,
        "status_summary": info["status_summary"],
        "recent_commit": info["recent_commit"],
        "fallback": "local_snapshots",
        "local_snapshots_supported": True,
        "message": info["message"],
    }


_GITIGNORE_TEMPLATE = """# 敏感凭据与环境变量
.env
.env.*
*.key
*.pem
*.pfx

# 构建与依赖产物
node_modules/
dist/
build/

# 系统临时文件
.DS_Store
Thumbs.db
"""

_LEARNING_LOG_TEMPLATE = """# 第 1 章 Web 前端学习档案（web-course）

## 仓库目录约定
- `index.html`：项目入口页面骨架
- `docs/learning-log.md`：第 1 章 Git 与人机协作学习记录
- `.gitignore`：忽略密钥、环境变量与临时构建产物

## 核心工作区概念对照
| 区域 | 说明 | 对应常用命令 |
|---|---|---|
| 工作区（Working Tree） | 当前磁盘正在编辑的项目文件 | `git status`、`git diff` |
| 暂存区（Staging Area） | 准备纳入下一次提交的变更快照 | `git add <file>` / `git add .` |
| 本地仓库（Commit History） | 已永久记录的版本历史节点 | `git commit -m "..."`、`git log` |

## 实训记录
- [ ] 完成 `git init` 与 `user.name` / `user.email` 身份配置
- [ ] 完成 `.gitignore` 保密规则检查
- [ ] 使用 `git status` / `git add` / `git commit` 记录首个版本
"""


def _exec_git_write(root: Path, args: list[str], *, timeout: int = 10) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    kwargs: dict[str, Any] = {
        "cwd": str(root),
        "shell": False,
        "timeout": timeout,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "env": env,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    return subprocess.run(["git", *args], **kwargs)


def _clean_git_identity(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise Fault("INVALID_PARAMS", f"{field_name} 必须是文本")
    cleaned = value.strip()
    if len(cleaned) > 120 or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise Fault("INVALID_PARAMS", f"{field_name} 长度或字符不合法")
    return cleaned


def setup_git_environment(
    work,
    project_id: str,
    *,
    user_name: str = "",
    user_email: str = "",
    init_archive: bool = True,
    initial_commit: bool = True,
) -> dict[str, Any]:
    """在指定项目目录部署第 1 章 Git 环境（init、身份配置、.gitignore、docs 学习档案与首次提交）。"""
    if not isinstance(project_id, str) or not project_id:
        raise Fault("INVALID_PARAMS", "project_id 不能为空")
    _, root = work.project(project_id, True)
    validated_root = _validate_project_root(root)
    req_name = _clean_git_identity(user_name, "user_name")
    req_email = _clean_git_identity(user_email, "user_email")

    steps: list[dict[str, Any]] = []
    created_files: list[str] = []

    def ensure_support_files() -> None:
        gitignore_path = validated_root / ".gitignore"
        no_links(gitignore_path)
        if not gitignore_path.exists():
            gitignore_path.write_text(_GITIGNORE_TEMPLATE, encoding="utf-8")
            created_files.append(".gitignore")
            steps.append({"step": "create .gitignore", "ok": True, "output": "已创建 .gitignore 保密规则模板"})
        else:
            steps.append({"step": "check .gitignore", "ok": True, "output": "已保留现有 .gitignore"})

        if init_archive:
            docs_dir = validated_root / "docs"
            no_links(docs_dir)
            docs_dir.mkdir(parents=True, exist_ok=True)
            log_path = docs_dir / "learning-log.md"
            no_links(log_path)
            if not log_path.exists():
                log_path.write_text(_LEARNING_LOG_TEMPLATE, encoding="utf-8")
                created_files.append("docs/learning-log.md")
                steps.append({"step": "create docs/learning-log.md", "ok": True, "output": "已创建 docs/learning-log.md 学习档案"})
            else:
                steps.append({"step": "check docs/learning-log.md", "ok": True, "output": "已保留现有 docs/learning-log.md"})

    git_path = shutil.which("git")
    if not git_path:
        ensure_support_files()
        _, _, _, rev = work.current(project_id, True)
        work.emit(project_id, "git.setup.completed", {"revision": rev, "git_installed": False})
        return {
            "status": "degraded_no_git",
            "git_installed": False,
            "user_name": req_name,
            "user_email": req_email,
            "created_files": created_files,
            "steps": steps,
            "revision": rev,
            "git_info": detect_git(validated_root),
            "message": "未检测到本机 Git 程序，已为你生成 .gitignore 与 docs/learning-log.md 学习档案并启用本地快照。",
        }

    # 1) git init（确保项目目录自身是仓库根）
    already_repo = False
    try:
        top_proc = _exec_git_write(validated_root, ["rev-parse", "--show-toplevel"])
        if top_proc.returncode == 0 and top_proc.stdout.strip():
            already_repo = Path(top_proc.stdout.strip()).resolve() == validated_root
    except (OSError, subprocess.SubprocessError):
        already_repo = False

    if not already_repo:
        init_proc = _exec_git_write(validated_root, ["init"])
        steps.append({
            "step": "git init",
            "ok": init_proc.returncode == 0,
            "output": (init_proc.stdout or init_proc.stderr).strip() or "Initialized Git repository",
        })
        if init_proc.returncode != 0:
            raise Fault("GIT_SETUP_FAILED", f"git init 失败: {(init_proc.stderr or init_proc.stdout).strip()}")
    else:
        steps.append({"step": "git init", "ok": True, "output": "当前目录已是 Git 仓库，跳过重复初始化"})

    # 2) 配置 user.name / user.email
    cur_name_proc = _exec_git_write(validated_root, ["config", "user.name"])
    cur_email_proc = _exec_git_write(validated_root, ["config", "user.email"])
    current_name = cur_name_proc.stdout.strip() if cur_name_proc.returncode == 0 else ""
    current_email = cur_email_proc.stdout.strip() if cur_email_proc.returncode == 0 else ""

    final_name = req_name or current_name or "Frontend Learner"
    final_email = req_email or current_email or "learner@web-course.local"
    if req_name or not current_name:
        p_name = _exec_git_write(validated_root, ["config", "user.name", final_name])
        steps.append({
            "step": f'git config user.name "{final_name}"',
            "ok": p_name.returncode == 0,
            "output": (p_name.stderr or "已写入仓库级 user.name").strip(),
        })
    else:
        steps.append({"step": "git config user.name", "ok": True, "output": f"沿用已有配置：{final_name}"})

    if req_email or not current_email:
        p_email = _exec_git_write(validated_root, ["config", "user.email", final_email])
        steps.append({
            "step": f'git config user.email "{final_email}"',
            "ok": p_email.returncode == 0,
            "output": (p_email.stderr or "已写入仓库级 user.email").strip(),
        })
    else:
        steps.append({"step": "git config user.email", "ok": True, "output": f"沿用已有配置：{final_email}"})

    # 3) 创建 .gitignore 与 docs/learning-log.md
    ensure_support_files()

    # 4) 可选初始提交
    if initial_commit:
        status_proc = _exec_git_write(validated_root, ["status", "--porcelain=v1"])
        if status_proc.returncode == 0 and status_proc.stdout.strip():
            add_proc = _exec_git_write(validated_root, ["add", "."])
            steps.append({
                "step": "git add .",
                "ok": add_proc.returncode == 0,
                "output": (add_proc.stderr or "已暂存工作区文件").strip(),
            })
            if add_proc.returncode == 0:
                cached_diff = _exec_git_write(validated_root, ["diff", "--cached", "--quiet"])
                if cached_diff.returncode != 0:
                    commit_proc = _exec_git_write(
                        validated_root,
                        ["commit", "-m", "chore: 初始化 web-course 仓库与 docs 学习档案"],
                    )
                    steps.append({
                        "step": 'git commit -m "chore: 初始化 web-course 仓库与 docs 学习档案"',
                        "ok": commit_proc.returncode == 0,
                        "output": (commit_proc.stdout or commit_proc.stderr).strip(),
                    })
                else:
                    steps.append({"step": "git commit", "ok": True, "output": "暂存区无待提交变更，已跳过"})
        else:
            steps.append({"step": "git commit", "ok": True, "output": "工作区已干净，无需重复提交"})

    _, _, _, rev = work.current(project_id, True)
    git_info = detect_git(validated_root)
    work.emit(project_id, "git.setup.completed", {"revision": rev, "git_installed": True})
    return {
        "status": "ok",
        "git_installed": True,
        "user_name": final_name,
        "user_email": final_email,
        "created_files": created_files,
        "steps": steps,
        "revision": rev,
        "git_info": git_info,
        "message": f"已完成 Git 环境部署（分支：{git_info.get('branch') or '已初始化'}，身份：{final_name} <{final_email}>）。",
    }


def _resolve_terminal_cwd(base_root: Path, cwd_rel: str) -> tuple[Path, str]:
    if not isinstance(cwd_rel, str):
        raise Fault("PATH_DENIED", "工作目录必须是文本")
    rel = cwd_rel.strip().replace("\\", "/")
    if "\x00" in rel or any(ord(ch) < 32 or ord(ch) == 127 for ch in rel):
        raise Fault("PATH_DENIED", "工作目录包含非法控制字符")
    if not rel or rel == ".":
        return base_root, ""
    if rel.startswith("/") or ":" in rel:
        raise Fault("PATH_DENIED", "终端相对目录不能使用绝对路径或盘符")
    parts = [p for p in rel.split("/") if p]
    if any(p == ".." for p in parts):
        raise Fault("PATH_DENIED", "终端目录不允许包含 ..")
    candidate = base_root.joinpath(*parts)
    no_links(candidate)
    resolved = candidate.resolve()
    no_links(resolved)
    if not resolved.is_relative_to(base_root) or not resolved.is_dir():
        raise Fault("PATH_DENIED", "目标子目录不存在或超出当前项目范围")
    norm_rel = "" if resolved == base_root else resolved.relative_to(base_root).as_posix()
    return resolved, norm_rel


def exec_project_terminal(
    work,
    project_id: str,
    command: str,
    cwd_rel: str = "",
) -> dict[str, Any]:
    """在当前项目根目录下执行终端命令（支持内建 cd/pwd/cls 并刷新项目文件与 Git 状态）。"""
    if not isinstance(command, str) or not command.strip() or len(command) > 2000 or "\x00" in command:
        raise Fault("INVALID_PARAMS", "command 必须是非空且不超过 2000 字符的文本")

    if project_id:
        _, root = work.project(project_id, True)
        base_root = _validate_project_root(root)
    else:
        base_root = (work.data_dir / "sandboxes").resolve()
        base_root.mkdir(parents=True, exist_ok=True)
        no_links(base_root)

    target_cwd, norm_cwd_rel = _resolve_terminal_cwd(base_root, cwd_rel)
    stripped = command.strip()
    lower = stripped.lower()

    # 处理常见内建导航与清屏指令
    if lower in {"cls", "clear"}:
        return {
            "command": command,
            "cwd": str(target_cwd),
            "cwd_rel": norm_cwd_rel,
            "exit_code": 0,
            "stdout": "",
            "stderr": "",
            "duration_ms": 0,
            "cleared": True,
            "revision": None,
            "git_info": detect_git(base_root) if project_id else None,
        }

    if lower == "pwd":
        return {
            "command": command,
            "cwd": str(target_cwd),
            "cwd_rel": norm_cwd_rel,
            "exit_code": 0,
            "stdout": f"{target_cwd}\n",
            "stderr": "",
            "duration_ms": 0,
            "cleared": False,
            "revision": None,
            "git_info": detect_git(base_root) if project_id else None,
        }

    if lower == "cd":
        return {
            "command": command,
            "cwd": str(base_root),
            "cwd_rel": "",
            "exit_code": 0,
            "stdout": f"{base_root}\n",
            "stderr": "",
            "duration_ms": 0,
            "cleared": False,
            "revision": None,
            "git_info": detect_git(base_root) if project_id else None,
        }

    if (lower.startswith("cd ") or lower.startswith("set-location ")) and not any(sep in stripped for sep in (";", "&&", "|", "\n")):
        raw_arg = stripped.split(None, 1)[1].strip().strip('"').strip("'")
        if raw_arg in {"", "~", "/"}:
            next_dir = base_root
        else:
            candidate = (target_cwd / raw_arg)
            no_links(candidate)
            next_dir = candidate.resolve()
            no_links(next_dir)
        if not next_dir.is_relative_to(base_root):
            raise Fault("PATH_DENIED", "终端目录不能超出当前项目根目录")
        if not next_dir.is_dir():
            return {
                "command": command,
                "cwd": str(target_cwd),
                "cwd_rel": norm_cwd_rel,
                "exit_code": 1,
                "stdout": "",
                "stderr": f"目录不存在：{raw_arg}\n",
                "duration_ms": 0,
                "cleared": False,
                "revision": None,
                "git_info": detect_git(base_root) if project_id else None,
            }
        new_rel = "" if next_dir == base_root else next_dir.relative_to(base_root).as_posix()
        return {
            "command": command,
            "cwd": str(next_dir),
            "cwd_rel": new_rel,
            "exit_code": 0,
            "stdout": "",
            "stderr": "",
            "duration_ms": 0,
            "cleared": False,
            "revision": None,
            "git_info": detect_git(base_root) if project_id else None,
        }

    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    if os.name == "nt":
        ps_exe = shutil.which("powershell.exe") or shutil.which("pwsh") or "powershell.exe"
        ps_script = (
            "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            + command
        )
        cmd = [ps_exe, "-NoProfile", "-NonInteractive", "-Command", ps_script]
    else:
        cmd = ["sh", "-lc", command]

    t0 = time.monotonic()
    kwargs: dict[str, Any] = {
        "cwd": str(target_cwd),
        "shell": False,
        "timeout": 30,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "env": env,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000

    try:
        proc = subprocess.run(cmd, **kwargs)
        rc = int(proc.returncode)
        stdout = (proc.stdout or "")[:32000]
        stderr = (proc.stderr or "")[:32000]
    except subprocess.TimeoutExpired as exc:
        rc = 124
        stdout = (exc.stdout or "")[:32000] if isinstance(exc.stdout, str) else ""
        err_part = (exc.stderr or "")[:30000] if isinstance(exc.stderr, str) else ""
        stderr = f"{err_part}\n命令执行超时（超过 30 秒已中止）。".strip()
    except OSError as exc:
        rc = 127
        stdout = ""
        stderr = f"无法启动终端进程：{exc}"

    duration_ms = int((time.monotonic() - t0) * 1000)
    rev = None
    git_info = None
    if project_id:
        _, _, _, rev = work.current(project_id, True)
        git_info = detect_git(base_root)

    return {
        "command": command,
        "cwd": str(target_cwd),
        "cwd_rel": norm_cwd_rel,
        "exit_code": rc,
        "stdout": stdout,
        "stderr": stderr,
        "duration_ms": duration_ms,
        "cleared": False,
        "revision": rev,
        "git_info": git_info,
    }


__all__ = ["detect_git", "git_status_summary", "setup_git_environment", "exec_project_terminal"]
