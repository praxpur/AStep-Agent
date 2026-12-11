import { useState } from 'react';

export type ReviewDecision = 'accept' | 'reject';

export type ReviewUnit = {
  id: string;
  edits: {
    path: string;
    kind: string;
    before_line: number;
    after_line: number;
    before: string[];
    after: string[];
  }[];
};

export function ProposalReviewList({ units, onApply, onFinished }: {
  units: ReviewUnit[];
  onApply: (decisions: Record<string, ReviewDecision>) => Promise<boolean>;
  onFinished: () => void;
}) {
  const [decisions, setDecisions] = useState<Record<string, ReviewDecision>>({});
  const [busy, setBusy] = useState(false);
  const reviewed = Object.keys(decisions).length;
  const acceptsAny = Object.values(decisions).includes('accept');

  async function submit() {
    setBusy(true);
    try {
      if (await onApply(decisions)) onFinished();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="proposal-review" aria-label="逐项审阅代码改动">
      <div className="proposal-review-units">
        {units.map(({ id, edits }, index) => (
          <fieldset className="proposal-review-unit" key={id} disabled={busy}>
            <legend>第 {index + 1} 项 · {edits.length === 1 && edits[0].kind === 'update' && Math.max(edits[0].before.length, edits[0].after.length) === 1 ? '独立代码行' : '关联改动'}</legend>
            {edits.map((edit, number) => (
              <div className="proposal-review-edit" key={number}>
                <code>{edit.path}</code>
                <div className="proposal-review-lines">
                  {[{ lines: edit.before, start: edit.before_line, name: '原代码' }, { lines: edit.after, start: edit.after_line, name: '建议代码' }].map(({ lines, start, name }) => (
                    <div key={name} aria-label={name} className="proposal-review-side">
                      {lines.length ? lines.map((line, offset) => <code key={offset}><span>{start + offset}</span>{line.replace(/[\r\n]+$/, '') || '\u00a0'}</code>) : <span className="muted">{name === '原代码' ? '无原代码' : '移除此段'}</span>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
            <div className="proposal-review-choices">
              {(['accept', 'reject'] as const).map((choice) => (
                <label key={choice}>
                  <input type="radio" name={`review-unit-${id}`} checked={decisions[id] === choice}
                    onChange={() => setDecisions((previous) => ({ ...previous, [id]: choice }))} />
                  {choice === 'accept' ? '接受' : '拒绝'}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        {units.length === 0 && <p className="muted">提案与原代码相同，没有需要审阅的改动。</p>}
      </div>
      <div className="proposal-review-submit">
        <span role="status">已审阅 {reviewed} / {units.length} 项</span>
        <button className="primary mini-btn" type="button" disabled={busy || reviewed !== units.length} onClick={() => void submit()}>
          {busy ? '正在校验…' : acceptsAny ? '校验并应用所选改动' : '完成审阅，保留原代码'}
        </button>
      </div>
    </section>
  );
}
