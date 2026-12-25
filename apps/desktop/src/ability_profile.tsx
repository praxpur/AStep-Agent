import React from 'react';
import './learning_profile.css';

type Point = {
  stage: string; label: string; score: number; stage_score: number; delta: number | null;
  alpha: number | null; coverage: number; sufficiency: number; count: number;
  indicators?: Record<string, {score: number; n: number; weight?: number; contribution?: number}>;
};
type Track = {current: Point | null; count: number; history: Point[]};
export type Ability = {version: string; dimensions: Record<string, Track>; memory_interrupted?: boolean};
const indicatorLabels: Record<string, string> = {
  question_quality: '提问质量', knowledge_check: '知识理解验证', independent_correctness: '独立任务正确率',
  editor_contribution: '编辑器输入贡献', coding_effort: '有效编码投入', diagnosis_correctness: '问题定位正确率',
  repair_success: '修复成功率', retest: '复测行为', review_quality: '审阅质量',
  review_completion: '审阅完成率（结合质量）', appropriate_ai_use: 'AI 建议合理使用',
};

const dimensions = [
  ['concept', '概念理解', '#4c7df0'], ['implementation', '代码实现', '#149479'],
  ['debug', '调试验证', '#c27628'], ['review', 'AI 协作与审查', '#a658ce'],
] as const;
const stages = [['pre', '前测'], ['assist', '辅助'], ['post', '后测'], ['review', '审阅']];
const vectors = [[0,-1],[1,0],[0,1],[-1,0]];
const fmt = (score: number) => score.toFixed(1);
const level = (n: number) => n >= 75 ? '充分' : n >= 40 ? '中等' : '有限';

function radarPoint(i: number, score: number) {
  return [150 + vectors[i][0] * .75 * score, 109 + vectors[i][1] * .75 * score];
}

function Radar({data}: {data: Ability}) {
  const scores = dimensions.map(([id]) => data.dimensions[id]?.current?.score ?? null);
  const complete = scores.every(n => n !== null);
  const captions = [[150,18],[256,103],[150,198],[43,103]];
  return <svg viewBox="0 0 300 219" role="img" aria-label="四维能力雷达图，缺失维度不绘制" className="lp-ability-chart">
    {[25,50,75,100].map(n => <polygon key={n} points={vectors.map((_,i) => radarPoint(i,n).join(',')).join(' ')}
      fill="none" stroke="var(--border-default)"/>)}
    {vectors.map((_,i) => {
      const [x,y] = radarPoint(i,100);
      return <line key={i} x1="150" y1="109" x2={x} y2={y} stroke="var(--border-default)"/>;
    })}
    {complete && <polygon points={scores.map((n,i) => radarPoint(i,n!).join(',')).join(' ')}
      fill="var(--accent)" fillOpacity=".16" stroke="var(--accent)" strokeWidth="2"/>}
    {scores.map((n,i) => {
      const [x,y] = captions[i];
      const [cx,cy] = radarPoint(i,n ?? 0);
      const color = dimensions[i][2];
      return <g key={i}>
        {n !== null && <>
          {!complete && <line x1="150" y1="109" x2={cx} y2={cy} stroke={color} strokeWidth="4"/>}
          <circle cx={cx} cy={cy} r="4" fill={color}/>
        </>}
        <text x={x} y={y} textAnchor="middle" fontSize="11" fill="var(--text-primary)">
          {i === 3 ? 'AI 审查' : dimensions[i][1]}
          <tspan x={x} dy="13" fill={n === null ? 'var(--text-secondary)' : color}>{n === null ? '待核验' : fmt(n)}</tspan>
        </text>
      </g>;
    })}
  </svg>;
}

function Trend({data}: {data: Ability}) {
  const x = (i: number) => 44 + 72 * i;
  const y = (n: number) => 122 - n;
  return <svg viewBox="0 0 296 154" role="img" aria-label="各阶段能力估计变化" className="lp-ability-chart">
    {[0,25,50,75,100].map(n => <g key={n}>
      <text x="15" y={y(n)+4} fontSize="10" textAnchor="middle" fill="var(--text-secondary)">{n}</text>
      <line x1="31" x2="270" y1={y(n)} y2={y(n)} stroke="var(--border-default)"/>
    </g>)}
    {stages.map(([id,label],i) => <text key={id} x={x(i)} y="143" textAnchor="middle"
      fill="var(--text-primary)" fontSize="11">{label}</text>)}
    {dimensions.map(([id,label,color]) => {
      const history = data.dimensions[id]?.history ?? [];
      const points = history.map(p => [x(stages.findIndex(([s]) => s === p.stage)),y(p.score)]);
      return <g key={id} aria-label={label}>
        <polyline points={points.map(p => p.join(',')).join(' ')} fill="none" stroke={color} strokeWidth="2"/>
        {points.map(([cx,cy],i) => <circle key={cx} cx={cx} cy={cy} r="3.5" fill={color}>
          <title>{label} · {history[i].label}：{fmt(history[i].score)}</title>
        </circle>)}
      </g>;
    })}
  </svg>;
}

export function AbilityProfile({data}: {data: Ability}) {
  const measured = Object.values(data.dimensions).some(v => v.current);
  return <section className="lp-ability">
    <div className="lp-label"><strong>动态能力估计</strong><small>0–100 · {data.version}</small></div>
    {data.memory_interrupted && <p className="lp-ability-warning" role="status">
      本次辅助调试期间关闭过画像采集或删除过学习记录，过程数据可能不完整。此次评分不使用编辑器输入贡献与审阅完成率，已核验的质量证据仍有效。
    </p>}
    <div className="lp-ability-list">
      {dimensions.map(([id,label,color]) => {
        const track = data.dimensions[id];
        const p = track?.current;
        return <div className="lp-ability-item" key={id} style={{borderLeftColor:color}}>
          <b>{label}</b>{p ? <>
            <strong>{fmt(p.score)}</strong>
            <small>{p.delta === null ? '首次估计' : `较上次 ${p.delta > 0 ? '+' : ''}${fmt(p.delta)}`}</small>
            <small>证据{level(p.sufficiency)} · 本阶段充分度 {p.sufficiency}% · 累计 {track.count} 项</small>
          </> : <small>待核验，暂无评分</small>}
        </div>;
      })}
    </div>
    {!measured ? <p>答卷、代码和审阅经量规核验后更新。行为次数不会直接换算成能力分。</p> : <>
      <div className="lp-ability-charts"><Radar data={data}/><Trend data={data}/></div>
      <details><summary>阶段证据与更新记录</summary>
        {dimensions.map(([id,label]) => <div key={id}>
          {data.dimensions[id]?.history.map(p => <div className="lp-ability-stage" key={p.stage}>
            <p>{label} · {p.label}：{fmt(p.score)}（阶段分 {fmt(p.stage_score)}，证据 {p.count} 项，
              指标覆盖 {p.coverage}%，{p.alpha === null ? '首次估计' : `α=${p.alpha}`}）</p>
            {p.indicators && <ul aria-label={`${label} · ${p.label} 指标明细`}>
              {Object.entries(p.indicators).map(([name, item]) => <li key={name}>
                {indicatorLabels[name] ?? name}：{fmt(item.score)} 分 · {item.n} 项证据
                {item.weight !== undefined && item.contribution !== undefined &&
                  ` · 有效权重 ${item.weight}% · 计入阶段分 ${fmt(item.contribution)} 分`}
              </li>)}
            </ul>}
          </div>)}
        </div>)}
        <p>变化相对上一次有证据的阶段。充分度是量规覆盖与样本数的提示，不是统计置信区间。</p>
      </details>
    </>}
  </section>;
}
