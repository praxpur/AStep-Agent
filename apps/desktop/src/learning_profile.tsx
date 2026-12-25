import React, { useState } from 'react';
import './learning_profile.css';
import { AbilityProfile, type Ability } from './ability_profile';

export type ActivityMetadata = Record<string, number | boolean | string>;

type Activity = {
  id: string;
  activity_type: string;
  label: string;
  score: number;
  observation: string;
  created_at: number;
  run_id: string | null;
  metadata?: ActivityMetadata;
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

type Metrics = {
  counts: Record<string, number>;
  active_projects: number;
  coding_seconds: number;
  editor_chars: number;
  pasted_chars: number;
  ai_chars: number;
  ai_code_share: number | null;
  editor_code_share: number | null;
  pasted_code_share: number | null;
  generation_request_share: number | null;
  reviewed_proposals: number;
  proposals: number;
  review_completion_rate: number | null;
  accepted_units: number;
  rejected_units: number;
  acceptance_rate: number | null;
  added_lines: number;
  removed_lines: number;
  checks_passed: number;
  checks_failed: number;
};

export type Portrait = {
  assignment: string;
  knowledge_id: string;
  title: string;
  dimensions: Dimension[];
  course: Dimension[];
  metrics: Metrics;
  course_metrics: Metrics;
  ability?: Ability | null;
  strategy: { action: string; phase: string; focus: string; reason: string; item_id: string | null };
};

const PROXY_LABEL: Record<string, string> = {
  coding_session: '编辑贡献的过程证据',
  code_edit: '编辑贡献的过程证据',
  ai_proposal: '审阅完成率的过程证据',
  ai_review: '审阅完成率与 AI 写入的过程证据',
};

export function processEvidenceLabel(activity: string | undefined) {
  return activity && PROXY_LABEL[activity];
}

export function ActivityDetails({activity, metadata}: {activity?: string; metadata?: ActivityMetadata}) {
  if (!metadata) return null;
  if (activity === 'ai_review' && metadata.accepted_units !== undefined) {
    return <small>接受 {metadata.accepted_units} 项 · 拒绝 {metadata.rejected_units} 项</small>;
  }
  if (activity === 'code_edit' && metadata.added_lines !== undefined) {
    return <small>新增 {metadata.added_lines} 行 · 删除 {metadata.removed_lines} 行</small>;
  }
  if (activity === 'coding_session' && typeof metadata.active_ms === 'number') {
    return <small>活跃编辑 {(metadata.active_ms / 1000).toFixed(1)} 秒 · 输入 {metadata.editor_chars ?? 0} · 粘贴 {metadata.pasted_chars ?? 0} 字符</small>;
  }
  if (activity === 'release_check' && typeof metadata.status === 'string') {
    return <small>检查结果：{metadata.status === 'pass' ? '通过' : metadata.status === 'fail' ? '发现问题' : metadata.status}
      {typeof metadata.broken_links === 'number' && ` · 断链 ${metadata.broken_links} 条`}</small>;
  }
  return null;
}

function percent(value: number | null) {
  return value === null ? '暂无数据' : `${Math.round(value * 100)}%`;
}

function ProcessMetrics({ data, scope }: { data: Metrics; scope: string }) {
  const count = (key: string) => data.counts[key] ?? 0;
  return <div className="lp-stack">
    <div className="lp-label"><strong>参与与协作指标</strong><span>{scope}</span></div>
    <div className="lp-label"><span>活跃编码时长</span><b>{Math.floor(data.coding_seconds / 60)} 分 {Math.floor(data.coding_seconds % 60)} 秒</b></div>
    <div className="lp-label"><span>编辑输入 / 粘贴 / AI</span><b>{data.editor_chars} / {data.pasted_chars} / {data.ai_chars} 字符</b></div>
    <div className="lp-label"><span>编辑输入 / 粘贴 / AI 占比</span><b>{percent(data.editor_code_share)} / {percent(data.pasted_code_share)} / {percent(data.ai_code_share)}</b></div>
    <div className="lp-label"><span>编辑器保存</span><b>{count('code_edit')} 次 · +{data.added_lines} / −{data.removed_lines} 行</b></div>
    <div className="lp-label"><span>主动预览 / 发布检查</span><b>{count('preview_refresh')} / {count('release_check')} 次</b></div>
    <div className="lp-label"><span>AI 生成请求 / 提案</span><b>{count('ai_generation')} / {count('ai_proposal')} 次</b></div>
    <div className="lp-label"><span>生成请求占全部 AI 请求</span><b>{percent(data.generation_request_share)}</b></div>
    <div className="lp-label"><span>提案审阅完成率</span><b>{percent(data.review_completion_rate)}（{data.reviewed_proposals}/{data.proposals}）</b></div>
    <div className="lp-label"><span>Diff 接受 / 拒绝</span><b>{data.accepted_units} / {data.rejected_units} 项</b></div>
    <div className="lp-label"><span>改动接受率</span><b>{percent(data.acceptance_rate)}</b></div>
  </div>;
}

export function LearningProfile({ data }: {data: Portrait}) {
  const [selected, setSelected] = useState('');
  const selectedDimension = data.dimensions.find(d => d.id === selected);
  return (
    <div className="lp-profile lp-stack">
      <div className="lp-label">
        <strong>{data.assignment} · {data.title}</strong>
        <span>学习行为画像</span>
      </div>
      {data.ability && <AbilityProfile data={data.ability}/>}
      <p className="lp-behavior-note">根据提问、设计、编辑保存、诊断、主动预览和 AI 提案审阅记录学习过程。各维度显示活动次数。</p>
      <div className="lp-rows" aria-label="学习行为画像">
        {data.dimensions.map(d => (
          <button key={d.id} type="button" className="lp-row" aria-pressed={selected === d.id}
            onClick={() => setSelected(selected === d.id ? '' : d.id)}>
            <span>{d.name}</span>
            <span data-points={d.latest ?? ''}>{d.status}</span>
            <b>{d.attempted} 次</b>
          </button>
        ))}
      </div>
      <p className="lp-behavior-note">累计行为 {data.dimensions.reduce((sum, d) => sum + d.attempted, 0)} 次。行为次数用于描述参与过程，能力掌握需要结合独立任务验证。</p>
      {data.metrics && <ProcessMetrics data={data.metrics} scope="本课程项目" />}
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
                <span>{new Date(activity.created_at * 1000).toLocaleString()}</span>
              </div>
              <p>{activity.observation}</p>
              <ActivityDetails activity={activity.activity_type} metadata={activity.metadata}/>
            </div>
          ))}
        </div>
      )}
      <details>
        <summary>全课程行为汇总</summary>
        {data.course_metrics && <ProcessMetrics data={data.course_metrics} scope="全课程" />}
        {data.course.map(row => (
          <div className="lp-course" key={row.id}>
            <div className="lp-label"><strong>{row.name}</strong><span>{row.attempted} 次行为</span></div>
            <small>最近 {row.latest_activity || '暂无'}</small>
          </div>
        ))}
      </details>
      <details>
        <summary>指标说明</summary>
        <p>编辑保存代表编辑器内的内容变更，主动预览表示学生点击刷新。审阅完成率按照已生成提案和完成审阅的任务 ID 计算，接受率按实际 Diff 审阅单元计算。活动次数及接受率均描述过程行为。</p>
      </details>
    </div>
  );
}
