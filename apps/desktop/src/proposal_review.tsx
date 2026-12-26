import { useMemo, useRef, useState } from 'react';

export type ReviewDecision = 'accept' | 'reject';

export type ReviewEdit = {
  path: string;
  kind: string;
  before_line: number;
  after_line: number;
  before: string[];
  after: string[];
};

export type ReviewUnit = {
  id: string;
  edits: ReviewEdit[];
};

export type ProposalDiffItem = {
  path: string;
  kind: string;
  before?: string;
  after?: string;
  diff: string;
};

type AnnotatedEdit = ReviewEdit & {
  unitId: string;
  unitNumber: number;
  unitSize: number;
  linkedLabel: string;
  linkedPaths: string[];
  isPrimaryForUnitInFile: boolean;
  isFirstInUnit: boolean;
};

type DiffSegment =
  | { kind: 'context'; startLine: number; lines: string[] }
  | { kind: 'hunk'; hunkKey: string; item: AnnotatedEdit };

function stripLineEnd(line: string): string {
  return line.replace(/[\r\n]+$/, '');
}

function splitLines(text?: string): string[] {
  if (!text) return [];
  const raw = text.split(/\r?\n/);
  if (raw.length > 1 && raw[raw.length - 1] === '') raw.pop();
  return raw;
}

function isSingleLineUnit(unit: ReviewUnit): boolean {
  return (
    unit.edits.length === 1 &&
    unit.edits[0].kind === 'update' &&
    Math.max(unit.edits[0].before.length, unit.edits[0].after.length) === 1
  );
}

function unitLinkedSummary(unit: ReviewUnit, currentPath: string): { label: string; otherPaths: string[] } {
  if (isSingleLineUnit(unit)) return { label: '独立代码行', otherPaths: [] };
  const otherPaths = Array.from(new Set(unit.edits.map((e) => e.path).filter((p) => p !== currentPath)));
  if (otherPaths.length > 0) {
    return { label: `关联联动 · 含 ${otherPaths.join('、')}`, otherPaths };
  }
  if (unit.edits.length > 1) {
    const lines = unit.edits.map((e) => `L${e.before_line}`).join(' / ');
    return { label: `关联代码块 · ${unit.edits.length} 处联动 (${lines})`, otherPaths: [] };
  }
  const edit = unit.edits[0];
  if (edit.kind === 'create') return { label: '新建文件', otherPaths: [] };
  if (edit.kind === 'delete') return { label: '删除文件', otherPaths: [] };
  return { label: '关联代码块', otherPaths: [] };
}

function buildSegments(baseLines: string[], edits: AnnotatedEdit[], itemKind?: string): DiffSegment[] {
  if (itemKind === 'create' && edits.length > 0) {
    return edits.map((item, idx) => ({
      kind: 'hunk',
      hunkKey: `${item.unitId}:${item.path}:${item.before_line}:${idx}`,
      item,
    }));
  }
  const sorted = [...edits].sort(
    (a, b) => a.before_line - b.before_line || a.after_line - b.after_line
  );
  const segments: DiffSegment[] = [];
  let cursor = 0;

  sorted.forEach((item, idx) => {
    const startIdx = Math.max(cursor, Math.max(0, item.before_line - 1));
    if (startIdx > cursor && cursor < baseLines.length) {
      const endSlice = Math.min(startIdx, baseLines.length);
      if (endSlice > cursor) {
        segments.push({
          kind: 'context',
          startLine: cursor + 1,
          lines: baseLines.slice(cursor, endSlice),
        });
      }
    }
    segments.push({
      kind: 'hunk',
      hunkKey: `${item.unitId}:${item.path}:${item.before_line}:${idx}`,
      item,
    });
    cursor = Math.max(cursor, startIdx + item.before.length);
  });

  if (cursor < baseLines.length) {
    segments.push({
      kind: 'context',
      startLine: cursor + 1,
      lines: baseLines.slice(cursor),
    });
  }

  return segments;
}

function buildLivePreviewLines(
  baseLines: string[],
  edits: AnnotatedEdit[],
  decisions: Record<string, ReviewDecision>,
  itemKind?: string
): { lineNum: number; text: string; state: 'base' | 'accepted' | 'rejected' }[] {
  if (itemKind === 'create') {
    const edit = edits[0];
    if (!edit) return [];
    const decision = decisions[edit.unitId];
    if (decision === 'reject') {
      return [{ lineNum: 1, text: '// （已拒绝新建此文件）', state: 'rejected' }];
    }
    return edit.after.map((line, idx) => ({
      lineNum: idx + 1,
      text: stripLineEnd(line),
      state: decision === 'accept' ? 'accepted' : 'base',
    }));
  }

  const sorted = [...edits].sort(
    (a, b) => a.before_line - b.before_line || a.after_line - b.after_line
  );
  const out: { lineNum: number; text: string; state: 'base' | 'accepted' | 'rejected' }[] = [];
  let cursor = 0;
  let lineNum = 1;

  for (const edit of sorted) {
    const startIdx = Math.max(cursor, Math.max(0, edit.before_line - 1));
    while (cursor < startIdx && cursor < baseLines.length) {
      out.push({ lineNum: lineNum++, text: baseLines[cursor], state: 'base' });
      cursor++;
    }
    const decision = decisions[edit.unitId];
    if (decision === 'accept') {
      for (const line of edit.after) {
        out.push({ lineNum: lineNum++, text: stripLineEnd(line), state: 'accepted' });
      }
    } else {
      for (const line of edit.before) {
        out.push({
          lineNum: lineNum++,
          text: stripLineEnd(line),
          state: decision === 'reject' ? 'rejected' : 'base',
        });
      }
    }
    cursor = Math.max(cursor, startIdx + edit.before.length);
  }

  while (cursor < baseLines.length) {
    out.push({ lineNum: lineNum++, text: baseLines[cursor], state: 'base' });
    cursor++;
  }
  return out;
}

export function ProposalDiffReview({
  items,
  units,
  activeIdx,
  submitButtonClass = 'primary mini-btn',
  readyHint,
  onSelectIdx,
  onApply,
  onFinished,
  onClose,
}: {
  items: ProposalDiffItem[];
  units: ReviewUnit[];
  activeIdx: number;
  submitButtonClass?: string;
  readyHint?: (acceptedCount: number, rejectedCount: number) => string;
  onSelectIdx: (idx: number) => void;
  onApply: (decisions: Record<string, ReviewDecision>) => Promise<boolean>;
  onFinished: () => void;
  onClose: () => void;
}) {
  const [decisions, setDecisions] = useState<Record<string, ReviewDecision>>({});
  const [busy, setBusy] = useState(false);
  const [showCompare, setShowCompare] = useState(false);
  const [previewMode, setPreviewMode] = useState<'original' | 'merged'>('merged');
  const [hoveredUnitId, setHoveredUnitId] = useState<string | null>(null);
  const hunkRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const activeItem = items[activeIdx] ?? items[0];

  const { editsByPath, unitNumberMap, statsByPath } = useMemo(() => {
    const byPath: Record<string, AnnotatedEdit[]> = {};
    const numMap: Record<string, number> = {};
    const stats: Record<string, { removed: number; added: number; pendingUnits: number; totalUnits: number }> = {};
    const pathUnitIds: Record<string, Set<string>> = {};

    units.forEach((unit, idx) => {
      const unitNumber = idx + 1;
      numMap[unit.id] = unitNumber;
      const seenPathsInUnit = new Set<string>();
      unit.edits.forEach((edit, editIdx) => {
        const isFirstForPath = !seenPathsInUnit.has(edit.path);
        seenPathsInUnit.add(edit.path);
        const { label, otherPaths } = unitLinkedSummary(unit, edit.path);
        const list = (byPath[edit.path] ||= []);
        list.push({
          ...edit,
          unitId: unit.id,
          unitNumber,
          unitSize: unit.edits.length,
          linkedLabel: label,
          linkedPaths: otherPaths,
          isPrimaryForUnitInFile: isFirstForPath,
          isFirstInUnit: editIdx === 0,
        });
        const s = (stats[edit.path] ||= { removed: 0, added: 0, pendingUnits: 0, totalUnits: 0 });
        s.removed += edit.before.length;
        s.added += edit.after.length;
        (pathUnitIds[edit.path] ||= new Set()).add(unit.id);
      });
    });

    for (const [path, unitSet] of Object.entries(pathUnitIds)) {
      const s = stats[path];
      s.totalUnits = unitSet.size;
      s.pendingUnits = Array.from(unitSet).filter((id) => !decisions[id]).length;
    }

    return { editsByPath: byPath, unitNumberMap: numMap, statsByPath: stats };
  }, [units, decisions]);

  const baseLines = useMemo(() => splitLines(activeItem?.before), [activeItem?.before]);
  const activeEdits = useMemo(
    () => (activeItem ? editsByPath[activeItem.path] || [] : []),
    [activeItem, editsByPath]
  );
  const segments = useMemo(
    () => buildSegments(baseLines, activeEdits, activeItem?.kind),
    [baseLines, activeEdits, activeItem?.kind]
  );
  const leftLines = useMemo(() => {
    if (previewMode === 'original') {
      return baseLines.map((text, idx) => ({ lineNum: idx + 1, text, state: 'base' as const }));
    }
    return buildLivePreviewLines(baseLines, activeEdits, decisions, activeItem?.kind);
  }, [previewMode, baseLines, activeEdits, decisions, activeItem?.kind]);

  const reviewedCount = Object.keys(decisions).length;
  const acceptedCount = Object.values(decisions).filter((d) => d === 'accept').length;
  const complete = reviewedCount === units.length;
  const activeStats = (activeItem && statsByPath[activeItem.path]) || {
    removed: 0,
    added: 0,
    pendingUnits: 0,
    totalUnits: 0,
  };

  function setUnitDecision(unitId: string, decision: ReviewDecision) {
    if (busy) return;
    setDecisions((prev) => ({ ...prev, [unitId]: decision }));
  }

  function setAllDecisions(decision: ReviewDecision) {
    if (busy) return;
    const next: Record<string, ReviewDecision> = {};
    for (const unit of units) next[unit.id] = decision;
    setDecisions(next);
  }

  function jumpToHunk(direction: -1 | 1) {
    if (!units.length) return;
    const pendingUnits = units.filter((u) => !decisions[u.id]);
    const pool = pendingUnits.length > 0 ? pendingUnits : units;
    const currentHunk = activeEdits.find((e) => !decisions[e.unitId]) ?? activeEdits[0];
    const curIdx = currentHunk ? pool.findIndex((u) => u.id === currentHunk.unitId) : -1;
    const nextIdx = curIdx === -1 ? 0 : (curIdx + direction + pool.length) % pool.length;
    const targetUnit = pool[nextIdx];
    const targetEdit = targetUnit.edits[0];
    if (!targetEdit) return;
    const targetFileIdx = items.findIndex((i) => i.path === targetEdit.path);
    if (targetFileIdx !== -1 && targetFileIdx !== activeIdx) {
      onSelectIdx(targetFileIdx);
    }
    requestAnimationFrame(() => {
      const el = hunkRefs.current[targetUnit.id];
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  }

  async function submit() {
    if (!complete || busy) return;
    setBusy(true);
    try {
      if (await onApply(decisions)) onFinished();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="vsc-review-shell" aria-label="逐项审阅代码改动">
      <div className="vsc-review-topbar">
        <div className="vsc-review-title">
          <strong>AI 修改提案 · VS Code 风格交互 Diff</strong>
          <span className="vsc-review-progress" role="status">
            已审阅 {reviewedCount} / {units.length} 处改动
          </span>
        </div>
        <div className="vsc-review-toolbar">
          <button
            type="button"
            className="mini-btn"
            onClick={() => setShowCompare((v) => !v)}
            title="切换左侧原代码/实时合并对照"
          >
            {showCompare ? '隐藏对照栏' : '显示对照栏'}
          </button>
          <button
            type="button"
            className="mini-btn"
            disabled={units.length === 0 || busy}
            onClick={() => jumpToHunk(-1)}
            title="跳至上一处改动"
          >
            ↑ 上一处
          </button>
          <button
            type="button"
            className="mini-btn"
            disabled={units.length === 0 || busy}
            onClick={() => jumpToHunk(1)}
            title="跳至下一处改动"
          >
            ↓ 下一处
          </button>
          <button
            type="button"
            className="mini-btn vsc-batch-accept"
            disabled={units.length === 0 || busy}
            onClick={() => setAllDecisions('accept')}
          >
            ✓ 全部接受
          </button>
          <button
            type="button"
            className="mini-btn vsc-batch-reject"
            disabled={units.length === 0 || busy}
            onClick={() => setAllDecisions('reject')}
          >
            ✕ 全部拒绝
          </button>
          <button type="button" className="mini-btn" onClick={onClose} disabled={busy}>
            返回编辑器
          </button>
        </div>
      </div>

      <div className="vsc-file-tabs" role="tablist" aria-label="变更文件列表">
        {items.map((item, idx) => {
          const s = statsByPath[item.path];
          const pending = s?.pendingUnits ?? 0;
          const total = s?.totalUnits ?? 0;
          return (
            <button
              key={item.path}
              type="button"
              role="tab"
              aria-selected={activeIdx === idx}
              className={`vsc-file-tab ${activeIdx === idx ? 'active' : ''}`}
              onClick={() => onSelectIdx(idx)}
            >
              <span className="vsc-file-kind">{item.kind}</span>
              <span>{item.path}</span>
              {total > 0 && (
                <span className={`vsc-file-badge ${pending === 0 ? 'done' : 'pending'}`}>
                  {pending === 0 ? '✓' : `${pending}`}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div className={`vsc-diff-workspace ${showCompare ? 'with-compare' : 'single-pane'}`}>
        {showCompare && activeItem && (
          <div className="vsc-compare-pane">
            <div className="vsc-pane-head">
              <div className="vsc-pane-title">
                <strong>{previewMode === 'merged' ? '应用后预览' : '磁盘原代码'}</strong>
                <span className="muted">
                  {activeItem.kind === 'create' && previewMode === 'original'
                    ? '新建文件'
                    : `共 ${leftLines.length} 行`}
                </span>
              </div>
              <div className="vsc-mode-switch" aria-label="对照栏视图切换">
                <button
                  type="button"
                  className={previewMode === 'merged' ? 'active' : ''}
                  onClick={() => setPreviewMode('merged')}
                >
                  合并预览
                </button>
                <button
                  type="button"
                  className={previewMode === 'original' ? 'active' : ''}
                  onClick={() => setPreviewMode('original')}
                >
                  原代码
                </button>
              </div>
            </div>
            <div className="vsc-code-scroll">
              {leftLines.length === 0 ? (
                <div className="vsc-empty-note muted">
                  {activeItem.kind === 'create' ? '原工作区尚无此文件（拟新建）' : '文件内容为空'}
                </div>
              ) : (
                leftLines.map((row, idx) => (
                  <div key={idx} className={`vsc-code-row preview-${row.state}`}>
                    <span className="vsc-gutter-num">{row.lineNum}</span>
                    <span className="vsc-gutter-sign" aria-hidden="true">
                      {row.state === 'accepted' ? '+' : ' '}
                    </span>
                    <code className="vsc-code-text">{row.text || '\u00a0'}</code>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        <div className="vsc-diff-pane">
          <div className="vsc-pane-head">
            <div className="vsc-pane-title">
              <strong>{activeItem?.path || '无变更文件'}</strong>
              <span className="muted">直接点击每处改动右上角的「✓ 接受 / ✕ 拒绝」</span>
            </div>
            <div className="vsc-stat-pills">
              <span className="diff-stat-pill diff-del">−{activeStats.removed} 原代码</span>
              <span className="diff-stat-pill diff-add">+{activeStats.added} 建议</span>
            </div>
          </div>

          <div className="vsc-code-scroll">
            {units.length === 0 && (
              <div className="vsc-empty-note muted">提案与原代码一致，没有需要审阅的改动。</div>
            )}

            {segments.map((seg, segIdx) => {
              if (seg.kind === 'context') {
                return (
                  <div key={`ctx-${segIdx}`} className="vsc-context-block">
                    {seg.lines.map((line, offset) => (
                      <div key={offset} className="vsc-code-row">
                        <span className="vsc-gutter-num">{seg.startLine + offset}</span>
                        <span className="vsc-gutter-sign" aria-hidden="true"> </span>
                        <code className="vsc-code-text">{line || '\u00a0'}</code>
                      </div>
                    ))}
                  </div>
                );
              }

              const { item } = seg;
              const decision = decisions[item.unitId];
              const isLinked = item.unitSize > 1;
              const isHovered = hoveredUnitId === item.unitId;
              const ariaLabel = `第 ${unitNumberMap[item.unitId]} 项 · ${item.linkedLabel} · ${Array.from(
                new Set([item.path, ...item.linkedPaths])
              ).join(' ')} · ${item.after.join(' ')} ${item.before.join(' ')}`;

              return (
                <div
                  key={seg.hunkKey}
                  ref={(el) => {
                    if (item.isPrimaryForUnitInFile && !hunkRefs.current[item.unitId]) {
                      hunkRefs.current[item.unitId] = el;
                    }
                  }}
                  role={item.isPrimaryForUnitInFile ? 'group' : undefined}
                  aria-label={item.isPrimaryForUnitInFile ? ariaLabel : undefined}
                  className={`vsc-hunk ${decision ? `decided-${decision}` : 'undecided'} ${
                    isLinked ? 'is-linked' : ''
                  } ${isHovered ? 'is-hovered' : ''}`}
                  onMouseEnter={() => setHoveredUnitId(item.unitId)}
                  onMouseLeave={() => setHoveredUnitId(null)}
                >
                  <div className="vsc-hunk-bar">
                    <div className="vsc-hunk-meta">
                      <span className="vsc-unit-chip">
                        #{item.unitNumber} · {item.linkedLabel}
                      </span>
                      {item.linkedPaths.map((lp) => {
                        const targetIdx = items.findIndex((x) => x.path === lp);
                        if (targetIdx === -1) return null;
                        return (
                          <button
                            key={lp}
                            type="button"
                            className="vsc-link-jump"
                            onClick={() => onSelectIdx(targetIdx)}
                          >
                            查看 {lp} →
                          </button>
                        );
                      })}
                      {decision === 'accept' && <span className="vsc-state-tag accept">✓ 已接受</span>}
                      {decision === 'reject' && <span className="vsc-state-tag reject">✕ 已拒绝</span>}
                    </div>
                    <div className="vsc-hunk-actions">
                      <button
                        type="button"
                        className={`vsc-hunk-btn accept ${decision === 'accept' ? 'active' : ''}`}
                        aria-pressed={decision === 'accept'}
                        disabled={busy}
                        onClick={() => setUnitDecision(item.unitId, 'accept')}
                      >
                        ✓ 接受
                      </button>
                      <button
                        type="button"
                        className={`vsc-hunk-btn reject ${decision === 'reject' ? 'active' : ''}`}
                        aria-pressed={decision === 'reject'}
                        disabled={busy}
                        onClick={() => setUnitDecision(item.unitId, 'reject')}
                      >
                        ✕ 拒绝
                      </button>
                    </div>
                  </div>

                  {item.before.length > 0 && (
                    <div
                      className={`vsc-hunk-del ${
                        decision === 'accept'
                          ? 'is-superseded'
                          : decision === 'reject'
                            ? 'is-kept'
                            : ''
                      }`}
                    >
                      {item.before.map((line, offset) => (
                        <div key={offset} className="vsc-code-row is-del">
                          <span className="vsc-gutter-num">{item.before_line + offset}</span>
                          <span className="vsc-gutter-sign" aria-hidden="true">
                            {decision === 'reject' ? ' ' : '−'}
                          </span>
                          <code className="vsc-code-text">{stripLineEnd(line) || '\u00a0'}</code>
                        </div>
                      ))}
                    </div>
                  )}

                  {item.after.length > 0 && (
                    <div
                      className={`vsc-hunk-add ${
                        decision === 'accept'
                          ? 'is-kept'
                          : decision === 'reject'
                            ? 'is-discarded'
                            : ''
                      }`}
                    >
                      {item.after.map((line, offset) => (
                        <div key={offset} className="vsc-code-row is-add">
                          <span className="vsc-gutter-num">{item.after_line + offset}</span>
                          <span className="vsc-gutter-sign" aria-hidden="true">
                            +
                          </span>
                          <code className="vsc-code-text">{stripLineEnd(line) || '\u00a0'}</code>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="proposal-review-submit vsc-review-footer">
        <span className="muted">
          {complete
            ? acceptedCount > 0
              ? readyHint
                ? readyHint(acceptedCount, units.length - acceptedCount)
                : `已确认接受 ${acceptedCount} 处，拒绝 ${units.length - acceptedCount} 处；写入前将再次执行章节 AST 安全复核。`
              : '已拒绝全部建议改动，提交后将原样保留磁盘代码。'
            : `请点击每处红蓝改动右上角的「✓ 接受」或「✕ 拒绝」（还剩 ${units.length - reviewedCount} 处待确认）。`}
        </span>
        <button
          className={submitButtonClass}
          type="button"
          disabled={busy || !complete}
          onClick={() => void submit()}
        >
          {busy
            ? '正在校验…'
            : acceptedCount > 0
              ? '校验并应用所选改动'
              : '完成审阅，保留原代码'}
        </button>
      </div>
    </section>
  );
}
