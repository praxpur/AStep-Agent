import React, { useState } from 'react';
import './learning_profile.css';

type Activity = {
  id: string;
  activity_type: string;
  label: string;
  score: number;
  observation: string;
  created_at: number;
  run_id: string | null;
};

type Dimension = {
  id: string;
  name: string;
  score: number;
  max_score: number;
  attempted: number;
  latest: number | null;
  latest_activity: string;
  status: string;
  activity_counts: Record<string, number>;
  activities: Activity[];
};

export type Portrait = {
  assignment: string;
  knowledge_id: string;
  title: string;
  dimensions: Dimension[];
  course: Dimension[];
  strategy: { action: string; phase: string; focus: string; reason: string; item_id: string | null };
};

type Props = { projectId: string; disabled: boolean; data: Portrait; refresh: () => Promise<void> };

function scoreText(row: Dimension) {
  return `${row.score} / ${row.max_score}`;
}

export function LearningProfile({ data }: Props & { enabled: boolean }) {
  const [selected, setSelected] = useState('');
  const selectedDimension = data.dimensions.find(d => d.id === selected);
  return (
    <div className="lp-profile lp-stack">
      <div className="lp-label">
        <strong>{data.assignment} · {data.title}</strong>
        <span>学习行为画像</span>
      </div>
      <p className="lp-behavior-note">画像分数来自学生实际学习行为。提问答疑、问题诊断、方案设计、AI 生成和 AI 结果审查分别记录，AI 生成本身不计入独立掌握。</p>
      <div className="lp-rows" aria-label="学习行为画像">
        {data.dimensions.map(d => (
          <button key={d.id} type="button" className="lp-row" aria-pressed={selected === d.id}
            onClick={() => setSelected(selected === d.id ? '' : d.id)}>
            <span>{d.name}</span>
            <span data-points={d.latest ?? ''}>{d.status}</span>
            <b>{scoreText(d)}</b>
          </button>
        ))}
      </div>
      <p className="lp-behavior-note">累计行为 {data.dimensions.reduce((sum, d) => sum + d.attempted, 0)} 次。分数用于描述学习投入与审查行为，不代表考试成绩。</p>
      {selectedDimension && (
        <div className="lp-stack lp-activity-detail">
          <div className="lp-label">
            <strong>{selectedDimension.name}</strong>
            <span>{selectedDimension.attempted} 次行为 · 最近 {selectedDimension.latest_activity || '暂无'}</span>
          </div>
          {!selectedDimension.activities.length ? (
            <p className="muted">暂无该维度的学习行为记录。</p>
          ) : selectedDimension.activities.map(activity => (
            <div className="lp-activity" key={activity.id}>
              <div className="lp-label">
                <strong>{activity.label}</strong>
                <span>{activity.score} 分 · {new Date(activity.created_at * 1000).toLocaleString()}</span>
              </div>
              <p>{activity.observation}</p>
            </div>
          ))}
        </div>
      )}
      <details>
        <summary>全课程行为汇总</summary>
        {data.course.map(row => (
          <div className="lp-course" key={row.id}>
            <div className="lp-label"><strong>{row.name}</strong><span>{row.attempted} 次行为</span></div>
            <small>{scoreText(row)} · 最近 {row.latest_activity || '暂无'}</small>
          </div>
        ))}
      </details>
      <details>
        <summary>评分规则</summary>
        <p>提问答疑、问题诊断和方案设计各记录 1 分。AI 生成记录为 0 分，用来标识使用过生成工具。学生逐项审阅生成结果并作出接受或拒绝决定记录 2 分。</p>
      </details>
    </div>
  );
}
