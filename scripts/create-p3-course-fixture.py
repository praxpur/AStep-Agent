"""生成可供桌面端直接导入并体验 P3 第 3 章策略闭环的试行课程目录包。

不修改 `courses/frontend/package/` 原稿草稿（其第 3 章保持 outline_only 与空规则）。
本脚本仅将 `tests/fixtures/p3-corpus/ch03.policy.candidate.json` 装入一个独立试行课程目录
（默认输出到 `artifacts/fixtures/p3-ch03-trial-course`），保留真实 10 章/13 项目结构并重算 `file_hashes`。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PACKAGE = ROOT / "courses" / "frontend" / "package"
CANDIDATE_POLICY = ROOT / "tests" / "fixtures" / "p3-corpus" / "ch03.policy.candidate.json"


def build_p3_trial_course(destination: Path) -> Path:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(SOURCE_PACKAGE, destination)

    policy = json.loads(CANDIDATE_POLICY.read_text(encoding="utf-8"))
    policy["id"] = "ch03.policy"
    (destination / "policies" / "ch03.json").write_text(
        json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    manifest = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))
    manifest["course_id"] = "frontend.p3-trial"
    manifest["course_version"] = "0.3.0-p3"
    manifest["title"] = "Web前端第3章 P3 试行课程包（73项CSS白名单）"
    manifest["content_kind"] = "textbook_draft"
    manifest["disclaimer"] = (
        "仅用于 P3 第3章 P04/P05 智能体闭环验证：ch03.policy 采用语料线提取的 73 项 CSS 候选规则，"
        "其余章节保持 outline_only；课程包原稿 courses/frontend/package 未被修改。"
    )

    file_hashes: dict[str, str] = {}
    for item in sorted(destination.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(destination).as_posix()
        if rel == "manifest.json":
            continue
        file_hashes[rel] = hashlib.sha256(item.read_bytes()).hexdigest()
    manifest["file_hashes"] = file_hashes
    (destination / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return destination


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "artifacts" / "fixtures" / "p3-ch03-trial-course"
    print(build_p3_trial_course(out))
