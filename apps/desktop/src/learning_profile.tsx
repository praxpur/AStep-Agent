import React, { useEffect, useState } from 'react';
import { rpc } from './types';
import { formatRpcError } from './errors';
import './learning_profile.css';

type Item = {
  id: string;
  dimension: string;
  label: string;
  kind: 'blank' | 'choice' | 'code';
  prompt: string;
  options: string[];
  locked: boolean;
  helped?: boolean;
  attempts?: number;
  points?: number;
  first?: number;
  date?: number;
};
type Score = {
  id: string;
  name: string;
  available: number;
  attempted: number;
  points: number | null;
  first: number | null;
  independent: number;
  assisted: number;
};
type Dimension = Score & { items: Item[]; status: string; latest: number | null };
export type Portrait = {
  assignment: string;
  knowledge_id: string;
  title: string;
  dimensions: Dimension[];
  course: Score[];
  strategy: { action: string; phase: string; focus: string; reason: string; item_id: string | null };
};
type Props = { projectId: string; disabled: boolean; data: Portrait; refresh: () => Promise<void> };
type PracticeResult = { feedback: string; assistance_level?: string; outcome?: string };

function Exercise({ projectId, item, disabled, refresh }: Omit<Props, 'data'> & { item: Item }) {
  const [answer, setAnswer] = useState('');
  const [external, setExternal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PracticeResult>();
  const [error, setError] = useState('');
  const blocked = disabled || busy || !projectId;
  async function run(action: 'hint' | 'submit') {
    if (blocked) return;
    setBusy(true);
    setError('');
    setResult(undefined);
    try {
      const response = await rpc<PracticeResult>('memory.practice', {
        project_id: projectId, item_id: item.id, action,
        answer: action === 'submit' ? answer : '', external_help: external,
      });
      setResult(response);
      await refresh();
    } catch (e) {
      setError(formatRpcError(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="lp-exercise">
      <div className="lp-label">
        <span>{item.label} · {item.kind === 'code' ? '隔离测试' : item.kind === 'choice' ? '单选' : '填空'}</span>
        <span>{item.attempts ? `首答 ${item.first} → 最近 ${item.points} / 2` : '还未提交'}</span>
      </div>
      <p>{item.prompt}</p>
      {item.kind === 'choice' ? (
        <div className="lp-options" role="group" aria-label="选择答案">
          {item.options.map(option => (
            <button key={option} type="button" aria-pressed={answer === option} disabled={blocked}
              onClick={() => { setAnswer(option); setResult(undefined); }}>{option}</button>
          ))}
        </div>
      ) : item.kind === 'code' ? (
        <textarea aria-label="JavaScript 函数" spellCheck={false} rows={7} maxLength={6000}
          placeholder="在此独立编写函数，不改动项目文件" value={answer} disabled={blocked}
          onChange={e => setAnswer(e.target.value)} />
      ) : (
        <input aria-label="填空答案" placeholder="填写空缺内容" maxLength={150} value={answer}
          disabled={blocked} onChange={e => setAnswer(e.target.value)} />
      )}
      {item.helped ? <small>本题已有提示或纠错记录，再次通过按辅助练习记录。</small> :
        <label className="check-inline">
          <input type="checkbox" checked={external} disabled={blocked} onChange={e => setExternal(e.target.checked)} />
          我参考了外部提示
        </label>}
      <div className="lp-actions">
        <button type="button" className="mini-btn primary" disabled={blocked || !answer.trim()} onClick={() => void run('submit')}>
          {busy ? '处理中…' : '提交作答'}
        </button>
        <button type="button" className="mini-btn" disabled={blocked} onClick={() => void run('hint')}>查看提示</button>
      </div>
      {result && <p className="lp-feedback" data-outcome={result.outcome} role="status">
        {result.outcome === 'success' ? (result.assistance_level === 'independent' ? '独立达成 · ' : '提示后达成 · ') :
          result.outcome === 'error' ? '待练习 · ' : '提示 · '}{result.feedback}
      </p>}
      {error && <p className="lp-feedback" data-outcome="error" role="alert">{error}</p>}
      <small>只提交自己完成的答案。查看提示后通过得 1 分，独立通过得 2 分。仅在本机保留判定结果。</small>
    </div>
  );
}

function Suggestion({ data, open, current }: { data: Portrait; open: (id: string) => void; current?: string }) {
  const s = data.strategy;
  return (
    <div className="lp-advice">
      <div className="lp-label"><strong>{s.phase}</strong><span>{s.reason}</span></div>
      <p>{s.action}</p>
      {s.item_id && current !== s.item_id && <button type="button" className="mini-btn"
        onClick={() => s.item_id && open(s.item_id)}>练一题</button>}
    </div>
  );
}

// 练习、提示与判分单独走本地 RPC，不拼入对话或下一轮提问。
export function LocalCoach({ assignment, projectId, disabled }: {
  assignment: string; projectId: string; disabled: boolean;
}) {
  const [payload, setPayload] = useState<{ portrait: Portrait | null; hints?: { claim: string }[] }>();
  const [current, setCurrent] = useState('');
  const [error, setError] = useState('');
  const refresh = React.useCallback(async () => {
    try {
      setPayload(await rpc('memory.list', { assignment_id: assignment, coach_only: true }));
      setError('');
    } catch (e) {
      setError(formatRpcError(e));
    }
  }, [assignment]);
  useEffect(() => { void refresh(); }, [refresh]);
  const data = payload?.portrait;
  const item = data?.dimensions.flatMap(d => d.items).find(i => i.id === current && !i.locked);
  if (!data && !error) return null;
  return (
    <details className="lp-coach">
      <summary>本地助教 · {data?.strategy.reason || '暂时无法获取练习'}</summary>
      {error && <p role="alert">{error}</p>}
      {data && <div className="lp-stack">
        <Suggestion data={data} open={setCurrent} current={current} />
        {payload?.hints?.map((h, i) => <p key={i}>已确认的提醒 · {h.claim}</p>)}
        {item && <Exercise key={item.id} {...{ projectId, disabled, refresh, item }} />}
      </div>}
    </details>
  );
}

function scoreText(row: Score) {
  return row.points === null ? '—' : `${row.points} / ${row.attempted * 2}`;
}

export function LearningProfile({ data, projectId, disabled, refresh, enabled }: Props & { enabled: boolean }) {
  const [selected, setSelected] = useState('');
  const group = data.dimensions.find(d => d.items.some(i => i.id === selected));
  const item = group?.items.find(i => i.id === selected);
  const canPractice = enabled && !!projectId;
  return (
    <div className="lp-profile lp-stack">
      <div className="lp-label"><strong>{data.assignment} · {data.title}</strong><span>最近表现 / 得分</span></div>
      <div className="lp-rows" aria-label="四维评价">
        {data.dimensions.map(d => (
          <button key={d.id} type="button" className="lp-row" aria-pressed={group?.id === d.id}
            onClick={() => setSelected(group?.id === d.id ? '' : d.items[0].id)}>
            <span>{d.name}</span>
            <span data-points={d.latest}>{d.status}</span>
            <b>{scoreText(d)}</b>
          </button>
        ))}
      </div>
      <small>点选能力查看练习。每题只取最近一次，未作答不计入分母。</small>
      {canPractice ? <Suggestion data={data} open={setSelected} current={selected} /> :
        <p>{enabled ? '打开项目后即可练习。' : '已暂停采集和个性化教学，保留已有记录。'}</p>}
      {group && item && (
        <div className="lp-stack">
          <div className="lp-label"><strong>{group.name}</strong><span>已测 {group.attempted} / {group.available} 题</span></div>
          {group.items.length > 1 && <div className="lp-actions">
            {group.items.map(i => <button className="mini-btn" key={i.id} type="button"
              aria-pressed={selected === i.id} onClick={() => setSelected(i.id)}>{i.label}{i.locked ? ' · 未解锁' : ''}</button>)}
          </div>}
          {item.locked ? <p>先独立通过这个维度的基础题或同类新题，再进行换题复测。</p> :
            canPractice && <Exercise key={item.id} {...{ projectId, disabled, refresh, item }} />}
          {item.date && <small>最近一次 · {new Date(item.date * 1000).toLocaleString()} · {item.attempts} 次作答</small>}
        </div>
      )}
      <details>
        <summary>全课程 · 同一批题的首答与最近得分</summary>
        {data.course.map(row => (
          <div className="lp-course" key={row.id}>
            <div className="lp-label"><strong>{row.name}</strong><span>{row.first ?? '—'} → {scoreText(row)}</span></div>
            <small>已测 {row.attempted}/{row.available} 题 · 独立 {row.independent} · 辅助 {row.assisted} · 待练 {row.attempted - row.independent - row.assisted}</small>
          </div>
        ))}
      </details>
      <details>
        <summary>评价依据与局限</summary>
        <p>未通过 0 分，提示后达成 1 分，独立达成 2 分。只看提示不计分，错题重做按有反馈处理。换题复测单独验证迁移。每题只代表这一项表现。</p>
        <p>独立指系统内未提供帮助且未勾选外部提示。智能体生成、提问次数和自评不计分。四维得分只用于调整练习，不用于排名。</p>
      </details>
    </div>
  );
}
