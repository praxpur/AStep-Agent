"""P4 只读 Git 辅助与优雅降级模块。

安全边界：
- 仅使用 ``shutil.which("git")`` 与 ``subprocess.run(..., shell=False, timeout=5)`` 执行只读命令；
- 绝不执行写操作（add/commit/checkout/reset/clean/push 等）或任意终端命令；
- 拒绝路径穿越、UNC/设备路径、符号链接与目录联接；
- 当本机缺失 Git 或目标目录不是 Git 仓库时，优雅降级为 ``local_snapshots``，
  保证本地工作台快照与恢复可独立运行。
"""
from __future__ import annotations

import shutil
import subprocess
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


__all__ = ["detect_git", "git_status_summary"]
