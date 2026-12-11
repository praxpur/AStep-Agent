"""Deterministic review items built from staged bytes and the verified baseline."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import posixpath
import re
from typing import Any

from ..protocol import Fault
from ..workspace import digest, inside

_TAG = re.compile(r"<(/?)([A-Za-z][\w:-]*)\b[^>]*>")
_BINDING = re.compile(r"\b(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)")
_LOCAL_REF = re.compile(r'''(?:href|src)\s*=\s*["']([^"'#?]+)|url\(["']?([^\s"')#?]+)''', re.I)
_VOID_TAGS = frozenset('area base br col embed hr img input link meta param source track wbr'.split())


@dataclass(frozen=True)
class Edit:
    path: str
    start: int
    end: int
    new_start: int
    before: tuple[str, ...]
    after: tuple[str, ...]
    kind: str = 'update'

    def public(self) -> dict[str, Any]:
        return {
            'path': self.path, 'kind': self.kind, 'before_line': self.start + 1,
            'after_line': self.new_start + 1, 'before': list(self.before), 'after': list(self.after),
        }


def _edits(path: str, old: bytes | None, new: bytes | None) -> list[Edit]:
    before = tuple(old.decode('utf-8').splitlines(keepends=True)) if old is not None else ()
    after = tuple(new.decode('utf-8').splitlines(keepends=True)) if new is not None else ()
    if old is None or new is None:
        return [Edit(path, 0, len(before), 0, before, after, 'create' if old is None else 'delete')]
    result = []
    for action, a, b, c, d in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if action == 'equal':
            continue
        if action == 'insert':
            result.extend(Edit(path, a, a, i, (), after[i:i + 1]) for i in range(c, d))
        elif action == 'delete':
            result.extend(Edit(path, i, i + 1, c, before[i:i + 1], ()) for i in range(a, b))
        elif b - a == d - c:
            result.extend(Edit(path, i, i + 1, j, before[i:i + 1], after[j:j + 1]) for i, j in zip(range(a, b), range(c, d)))
        else:
            result.append(Edit(path, a, b, c, before[a:b], after[c:d]))
    return result


class Review:
    def __init__(self, originals: dict[str, bytes | None], groups: list[list[Edit]]):
        self.originals = originals
        self.groups = {str(index): group for index, group in enumerate(groups, 1)}

    def public(self) -> list[dict[str, Any]]:
        return [{'id': key, 'edits': [edit.public() for edit in group]} for key, group in self.groups.items()]

    def select(self, decisions: dict[str, str]) -> dict[str, bytes | None]:
        if not isinstance(decisions, dict) or decisions.keys() != self.groups.keys() or any(
            decision not in ('accept', 'reject') for decision in decisions.values()
        ):
            raise Fault('REVIEW_REQUIRED', '请逐项接受或拒绝全部 Diff 改动后再提交')
        return _assemble(self.originals, [edit for key, group in self.groups.items() if decisions[key] == 'accept' for edit in group])


def _assemble(originals: dict[str, bytes | None], edits: list[Edit]) -> dict[str, bytes | None]:
    by_path: dict[str, list[Edit]] = {}
    for edit in edits:
        by_path.setdefault(edit.path, []).append(edit)
    changes = {}
    for path, path_edits in by_path.items():
        old = originals[path]
        if path_edits[0].kind == 'delete':
            changes[path] = None
            continue
        base = old.decode('utf-8').splitlines(keepends=True) if old is not None else []
        cursor = 0
        lines = []
        for edit in sorted(path_edits, key=lambda item: (item.start, item.new_start, item.end)):
            lines.extend(base[cursor:edit.start])
            lines.extend(edit.after)
            cursor = edit.end
        lines.extend(base[cursor:])
        new = ''.join(lines).encode('utf-8')
        if new != old:
            changes[path] = new
    return changes


def _tag_pairs(edit: Edit) -> tuple[set[str], set[str]]:
    openings, closings = set(), set()
    old = set(_TAG.findall(''.join(edit.before)))
    new = set(_TAG.findall(''.join(edit.after)))
    for closing, tag in old ^ new:
        tag = tag.casefold()
        if tag not in _VOID_TAGS:
            (closings if closing else openings).add(tag)
    return openings - closings, closings - openings


def _references(edit: Edit) -> set[str]:
    return {
        posixpath.normpath(posixpath.join(posixpath.dirname(edit.path), href or css))
        for href, css in _LOCAL_REF.findall(''.join((*edit.before, *edit.after)))
    }


def _dependent_groups(edits: list[Edit]) -> list[list[Edit]]:
    """Join nearest unmatched tag changes, changed bindings and linked new files."""
    parents = list(range(len(edits)))

    def find(index: int) -> int:
        while parents[index] != index:
            index = parents[index]
        return index

    def join(left: int, right: int) -> None:
        a, b = find(left), find(right)
        if a != b:
            parents[max(a, b)] = min(a, b)

    tag_stacks: dict[tuple[str, str], list[int]] = {}
    lifecycle = {edit.path: index for index, edit in enumerate(edits) if edit.kind in ('create', 'delete')}
    changed_words = [set(re.findall(r'[A-Za-z_$][\w$]*', ''.join((*edit.before, *edit.after)))) for edit in edits]
    for index, edit in enumerate(edits):
        if edit.path.endswith(('.html', '.htm')):
            opened, closed = _tag_pairs(edit)
            for tag in closed:
                stack = tag_stacks.get((edit.path, tag), [])
                if stack:
                    join(index, stack.pop())
            for tag in opened:
                tag_stacks.setdefault((edit.path, tag), []).append(index)
        if edit.path.endswith(('.js', '.mjs', '.ts', '.html', '.htm')):
            bindings = set(_BINDING.findall(''.join(edit.before))) ^ set(_BINDING.findall(''.join(edit.after)))
            if bindings:
                for other, words in enumerate(changed_words):
                    if edits[other].path == edit.path and bindings & words:
                        join(index, other)
        for path in _references(edit) & lifecycle.keys():
            join(index, lifecycle[path])

    groups: dict[int, list[Edit]] = {}
    for index, edit in enumerate(edits):
        groups.setdefault(find(index), []).append(edit)
    return list(groups.values())


def build_review(work, project_id: str, proposal, policy) -> Review:
    _, root, manifest, revision = work.current(project_id)
    if revision != proposal.base_revision:
        raise Fault('REVISION_CONFLICT', '项目已变更，请重新提问并生成新的修改提案')
    originals = {}
    edits = []
    for path, new in sorted(proposal.changes.items()):
        old = inside(root, path).read_bytes() if path in manifest else None
        if old is not None and digest(old) != manifest[path]:
            raise Fault('REVISION_CONFLICT', '审阅期间项目文件发生变化')
        originals[path] = old
        edits.extend(_edits(path, old, new))

    groups = _dependent_groups(edits)
    # When a fragment cannot pass the chapter parser by itself (for example a
    # CSS rule whose closing brace is on another line), extend it only until
    # the candidate and its complement can each be applied to the baseline.
    reviewed = []
    cursor = 0
    while cursor < len(groups):
        end = cursor + 1
        while end < len(groups):
            candidate = [edit for group in groups[cursor:end] for edit in group]
            remainder = [edit for group in groups[:cursor] + groups[end:] for edit in group]
            if all(not policy.judge_change_set(_assemble(originals, part)).blocked for part in (candidate, remainder)):
                break
            end += 1
        reviewed.append([edit for group in groups[cursor:end] for edit in group])
        cursor = end
    return Review(originals, reviewed)
