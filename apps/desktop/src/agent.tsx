import React, { useEffect, useMemo, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

type CourseSummary = {
  installation_id: string;
  course_id: string;
  course_version: string;
  title: string;
  content_kind: string;
  policy_approval: string;
};

type Assignment = {
  id: string;
  chapter_id: string;
  title: string;
  allowed_outputs?: string[];
  required_decisions?: { id: string; prompt: string; kind?: string; options?: string[] }[];
};

type PolicyItem = {
  id: string;
  chapter_id: string;
  role_id: string;
  review_state?: string;
};

type CourseDetail = {
  installation_id: string;
  policy_approval: string;
  assignments: Assignment[];
  policies: PolicyItem[];
};

type BudgetInfo = {
  limits?: { model_calls?: number; tool_calls?: number; repairs?: number };
  used?: { model_calls?: number; tool_calls?: number; repairs?: number };
  elapsed_seconds?: number;
};

type VerdictIssue = {
  code: string;
  message: string;
  path?: string;
  line?: number;
  column?: number;
};

type TaskStatus = {
  run_id: string;
  project_id: string;
  installation_id: string;
  assignment_id: string;
  intent: string;
  status: string;
  step: string;
  node?: string;
  reason?: string | null;
  error_code?: string | null;
  policy_hash: string;
  base_revision: string;
  budget?: BudgetInfo;
  waiting?: {
    kind?: string;
    decision?: { id: string; prompt: string; kind?: string; options?: string[] };
    remaining?: string[];
  } | null;
  error?: { code?: string; reason?: string; message?: string; details?: Record<string, unknown> } | null;
  proposal_id?: string | null;
  repairs?: number;
  handoffs?: number;
  result?: Record<string, unknown> | null;
  finished_at?: number | null;
};

type TaskProposal = {
  proposal_id: string;
  run_id: string;
  base_revision: string;
  policy_hash: string;
  verdict: { status: string; issues?: VerdictIssue[] };
  changes: { path: string; kind: string; bytes: number }[];
  diff: { path: string; kind: string; diff: string }[];
  applied: boolean;
  applied_revision?: string | null;
  confirm_token: string;
};

type TaskRunItem = {
  run_id: string;
  assignment_id: string;
  mode: string;
  intent: string;
  status: string;
  step: string;
  reason?: string | null;
  error_code?: string | null;
  policy_hash: string;
  created_at: number;
};

type TaskRunDetail = {
  run_id: string;
  events?: { node: string; kind: string; data: Record<string, unknown>; created_at: number }[];
};

type Props = {
  active?: boolean;
  project: { project_id: string; name: string; revision: string; blocked?: boolean } | null;
  ready: boolean;
  busy: boolean;
  providerConfigured: boolean;
  onNotice: (text: string, error?: boolean) => void;
  onApplied: (paths: string[]) => Promise<void>;
  onOpenSettings: () => void;
};

const STATUS_LABEL: Record<string, string> = {
  queued: '排队中',
  running: '运行中',
  waiting_student: '等待学生选择',
  waiting_apply: '待确认应用',
  validating: '校验中',
  applying: '应用中',
  completed: '已完成',
  failed: '已阻断 / 失败',
  cancelled: '已取消',
  interrupted: '已中断',
};

const INTENT_LABEL: Record<string, string> = {
  generate: '生成代码提案',
  diagnose: '只读诊断',
  design: '设计方案',
};

const MODE_LABEL: Record<string, string> = {
  demonstrate: '演示',
  collaborate: '协作',
  review: '审阅',
};

const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'interrupted']);

async function rpc<T>(method: string, params: Record<string, unknown> = {}): Promise<T> {
  return invoke<T>('agent_request', { request: { v: 1, id: crypto.randomUUID(), method, params } });
}

function formatError(error: unknown): string {
  const text = String(error);
  if (text.includes('PROVIDER_NOT_CONFIGURED')) {
    return '尚未保存模型 API 密钥；请先打开“模型与设置”填写 HTTPS 地址、模型 ID 与密钥。';
  }
  try {
    const parsed = JSON.parse(text);
    return `${parsed.code}: ${parsed.message}`;
  } catch {
    return text;
  }
}

export default function AgentPanel({
  active = true,
  project,
  ready,
  busy,
  providerConfigured,
  onNotice,
  onApplied,
  onOpenSettings,
}: Props) {
  const [courses, setCourses] = useState<CourseSummary[]>([]);
  const [installationId, setInstallationId] = useState('');
  const [detail, setDetail] = useState<CourseDetail | null>(null);
  const [assignmentId, setAssignmentId] = useState('');
  const [mode, setMode] = useState('collaborate');
  const [intent, setIntent] = useState('generate');
  const [note, setNote] = useState('');

  const [taskBusy, setTaskBusy] = useState(false);
  const [runs, setRuns] = useState<TaskRunItem[]>([]);
  const [activeStatus, setActiveStatus] = useState<TaskStatus | null>(null);
  const [proposal, setProposal] = useState<TaskProposal | null>(null);
  const [runDetail, setRunDetail] = useState<TaskRunDetail | null>(null);
  const [decisionValue, setDecisionValue] = useState('');

  const selectedAssignment = useMemo(
    () => detail?.assignments.find((item) => item.id === assignmentId) || null,
    [detail, assignmentId]
  );

  async function loadCourses() {
    if (!ready) return;
    try {
      const list = await rpc<{ courses: CourseSummary[] }>('course.list');
      setCourses(list.courses);
      if (list.courses.length && !list.courses.some((c) => c.installation_id === installationId)) {
        setInstallationId(list.courses[0].installation_id);
      }
    } catch {
      /* 课程列表失败时不阻塞本地编辑 */
    }
  }

  async function loadRuns(projectId: string) {
    if (!ready || !projectId) {
      setRuns([]);
      return;
    }
    try {
      const res = await rpc<{ runs: TaskRunItem[] }>('task.runs', { project_id: projectId });
      setRuns(res.runs || []);
    } catch {
      setRuns([]);
    }
  }

  async function inspectRun(runId: string) {
    const [status, detailRes] = await Promise.all([
      rpc<TaskStatus>('task.status', { run_id: runId }),
      rpc<TaskRunDetail>('task.run', { run_id: runId }),
    ]);
    setActiveStatus(status);
    setRunDetail(detailRes);
    if (status.status === 'waiting_student') {
      const dec = status.waiting?.decision;
      setDecisionValue(dec?.kind === 'choice' && dec.options?.length ? dec.options[0] : '');
    }
    if (status.status === 'waiting_apply' && status.proposal_id) {
      try {
        const prop = await rpc<TaskProposal>('task.proposal', { run_id: runId });
        setProposal(prop);
      } catch {
        setProposal(null);
      }
    } else {
      setProposal(null);
    }
    return status;
  }

  useEffect(() => {
    if (active) {
      void loadCourses();
    }
  }, [ready, active]);

  useEffect(() => {
    const course = courses.find((item) => item.installation_id === installationId);
    if (!course) {
      setDetail(null);
      return;
    }
    let alive = true;
    void (async () => {
      try {
        const data = await rpc<CourseDetail>('course.get', {
          course_id: course.course_id,
          course_version: course.course_version,
        });
        if (!alive) return;
        setDetail(data);
        const preferred =
          data.assignments.find((a) => a.id === assignmentId)?.id ||
          data.assignments.find((a) => a.id === 'P04')?.id ||
          data.assignments[0]?.id ||
          '';
        setAssignmentId(preferred);
      } catch {
        if (alive) setDetail(null);
      }
    })();
    return () => {
      alive = false;
    };
  }, [installationId, courses]);

  useEffect(() => {
    setActiveStatus(null);
    setProposal(null);
    setRunDetail(null);
    if (project?.project_id) {
      void loadRuns(project.project_id);
    } else {
      setRuns([]);
    }
  }, [project?.project_id, ready]);

  async function startTask() {
    if (!project || !installationId || !assignmentId) return;
    setTaskBusy(true);
    setProposal(null);
    try {
      const decisions: Record<string, string> = {};
      if (note.trim()) {
        decisions.student_request = note.trim().slice(0, 1800);
      }
      const started = await invoke<{ run_id: string; status: string }>('task_start', {
        config: {
          project_id: project.project_id,
          installation_id: installationId,
          assignment_id: assignmentId,
          mode,
          intent,
          decisions,
        },
      });
      const current = await inspectRun(started.run_id);
      await loadRuns(project.project_id);
      if (current.status === 'waiting_student') {
        onNotice('智能体需要你先回答项目选择问题，然后继续生成。');
      } else if (current.status === 'waiting_apply') {
        onNotice('提案已通过策略与预览复核，请查看差异并确认是否应用。');
      } else if (current.status === 'completed') {
        onNotice('智能体只读任务已完成，未修改项目文件。');
      } else if (current.status === 'failed') {
        onNotice(current.error?.message || '任务未通过策略或运行检查，已停止且未写入文件。', true);
      }
    } catch (error) {
      onNotice(formatError(error), true);
    } finally {
      setTaskBusy(false);
    }
  }

  async function submitDecision() {
    if (!activeStatus?.waiting?.decision || !project) return;
    setTaskBusy(true);
    try {
      await rpc('task.decide', {
        run_id: activeStatus.run_id,
        decision_id: activeStatus.waiting.decision.id,
        value: decisionValue,
      });
      const current = await inspectRun(activeStatus.run_id);
      await loadRuns(project.project_id);
      if (current.status === 'waiting_student') {
        onNotice('智能体还需要你继续回答下一项选择。');
      } else if (current.status === 'waiting_apply') {
        onNotice('决定已记录，提案已通过策略复核，请查看差异并确认应用。');
      } else if (current.status === 'completed') {
        onNotice('智能体任务已完成（只读诊断/设计，未修改项目文件）。');
      } else if (current.status === 'failed') {
        onNotice(current.error?.message || '任务未通过策略检查，未修改文件。', true);
      }
    } catch (error) {
      onNotice(formatError(error), true);
    } finally {
      setTaskBusy(false);
    }
  }

  async function applyProposal() {
    if (!activeStatus || !proposal || !project) return;
    setTaskBusy(true);
    try {
      const applied = await rpc<{ status: string; paths?: string[]; revision?: string }>('task.apply', {
        run_id: activeStatus.run_id,
        proposal_id: proposal.proposal_id,
        confirm_token: proposal.confirm_token,
      });
      await inspectRun(activeStatus.run_id);
      await loadRuns(project.project_id);
      if (applied.status === 'completed') {
        await onApplied(applied.paths || []);
        onNotice('已确认并原子应用提案，同时保存了修改前安全快照。');
      } else {
        onNotice('应用未完成，未覆盖项目文件。', true);
      }
    } catch (error) {
      onNotice(formatError(error), true);
    } finally {
      setTaskBusy(false);
    }
  }

  async function cancelRun() {
    if (!activeStatus || !project) return;
    setTaskBusy(true);
    try {
      await rpc('task.cancel', { run_id: activeStatus.run_id });
      await inspectRun(activeStatus.run_id);
      await loadRuns(project.project_id);
      onNotice('已取消本次任务，暂存提案已作废，项目文件保持不变。');
    } catch (error) {
      onNotice(formatError(error), true);
    } finally {
      setTaskBusy(false);
    }
  }

  const verdict = (activeStatus?.result?.verdict as { status?: string; issues?: VerdictIssue[] } | undefined) || null;
  const diagnostic = (activeStatus?.result?.diagnostic as Record<string, unknown> | undefined) || null;
  const evidence = (activeStatus?.result?.evidence as { checks?: string[] } | undefined) || null;
  const disabled = busy || taskBusy || !ready;

  return (
    <section className="agent-panel" aria-label="P3 教学智能体工作区">
      <div className="panel-title">
        <div>
          <h2>教学智能体 · 第 1–9 章策略闭环（P3–P5）</h2>
          <small>所有代码提案须先经课程策略 AST 裁决与人工 diff 确认，才会原子写入项目。</small>
        </div>
        <div className="row">
          {!providerConfigured && (
            <button type="button" onClick={onOpenSettings}>
              配置模型 API
            </button>
          )}
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              void loadCourses();
              if (project?.project_id) void loadRuns(project.project_id);
            }}
          >
            刷新课程与任务
          </button>
        </div>
      </div>

      {!project ? (
        <p className="muted agent-empty">先在上方打开或创建一个本地项目，再绑定课程作业启动智能体任务。</p>
      ) : !courses.length ? (
        <p className="muted agent-empty">
          尚未导入课程包。请先切换到顶部「课程」标签页导入课程目录包（例如 <code>courses/frontend/package</code> 或 P3 试行课程包）。
        </p>
      ) : (
        <div className="agent-grid">
          <div className="agent-controls">
            <label>
              已安装课程
              <select
                aria-label="选择任务课程"
                disabled={disabled}
                value={installationId}
                onChange={(e) => setInstallationId(e.target.value)}
              >
                {courses.map((c) => (
                  <option key={c.installation_id} value={c.installation_id}>
                    {c.title} (v{c.course_version})
                  </option>
                ))}
              </select>
            </label>

            <label>
              课程作业
              <select
                aria-label="选择课程作业"
                disabled={disabled || !detail?.assignments.length}
                value={assignmentId}
                onChange={(e) => setAssignmentId(e.target.value)}
              >
                {(detail?.assignments || []).map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.id} · {a.title}
                  </option>
                ))}
              </select>
            </label>

            <div className="agent-pair">
              <label>
                学习模式
                <select aria-label="任务学习模式" disabled={disabled} value={mode} onChange={(e) => setMode(e.target.value)}>
                  {(['collaborate', 'demonstrate', 'review'] as const).map((m) => (
                    <option key={m} value={m}>
                      {MODE_LABEL[m]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                任务意图
                <select aria-label="任务意图" disabled={disabled} value={intent} onChange={(e) => setIntent(e.target.value)}>
                  {(['generate', 'diagnose', 'design'] as const).map((i) => (
                    <option key={i} value={i}>
                      {INTENT_LABEL[i]}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <label>
              任务说明（可选）
              <textarea
                aria-label="任务补充说明"
                rows={2}
                disabled={disabled}
                placeholder="例如：为标题和段落设置字体与配色；或诊断选择器优先级冲突"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>

            {selectedAssignment && (
              <p className="muted">
                允许产出：{(selectedAssignment.allowed_outputs || []).join('、') || '默认'} · 必答选择：
                {(selectedAssignment.required_decisions || []).length} 项
              </p>
            )}

            <button
              type="button"
              className="primary wide"
              disabled={disabled || project.blocked || !installationId || !assignmentId}
              onClick={() => void startTask()}
            >
              {taskBusy ? '运行中…' : '启动智能体任务'}
            </button>

            <div className="agent-history">
              <h3>本项目运行记录（{runs.length}）</h3>
              {!runs.length ? (
                <p className="muted">暂无智能体运行记录。</p>
              ) : (
                <div className="run-list">
                  {runs.map((item) => (
                    <button
                      type="button"
                      key={item.run_id}
                      disabled={disabled}
                      className={activeStatus?.run_id === item.run_id ? 'selected' : ''}
                      onClick={() => void inspectRun(item.run_id)}
                    >
                      <strong>
                        {item.assignment_id} · {INTENT_LABEL[item.intent] || item.intent} ·{' '}
                        {STATUS_LABEL[item.status] || item.status}
                      </strong>
                      <small>
                        {item.run_id.slice(0, 8)} · 节点 {item.step} · 策略 {item.policy_hash.slice(0, 8) || '无'}
                      </small>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="agent-detail">
            {!activeStatus ? (
              <p className="muted">启动一次任务或点击左侧运行记录，在这里查看状态、等待选择、提案差异与策略裁决。</p>
            ) : (
              <>
                <div className="agent-status-bar">
                  <div>
                    <strong>状态：{STATUS_LABEL[activeStatus.status] || activeStatus.status}</strong>
                    <small>
                      运行 {activeStatus.run_id.slice(0, 10)} · 节点 {activeStatus.step} · 策略{' '}
                      <code>{activeStatus.policy_hash.slice(0, 12) || '未编译'}</code>
                    </small>
                  </div>
                  <div className="row">
                    <button type="button" disabled={disabled} onClick={() => void inspectRun(activeStatus.run_id)}>
                      刷新
                    </button>
                    {!TERMINAL.has(activeStatus.status) && (
                      <button type="button" disabled={disabled} onClick={() => void cancelRun()}>
                        取消任务
                      </button>
                    )}
                  </div>
                </div>

                {activeStatus.budget?.used && (
                  <p className="muted">
                    预算：模型 {activeStatus.budget.used.model_calls ?? 0}/
                    {activeStatus.budget.limits?.model_calls ?? 12} · 工具{' '}
                    {activeStatus.budget.used.tool_calls ?? 0}/{activeStatus.budget.limits?.tool_calls ?? 30} · 自修复{' '}
                    {activeStatus.repairs ?? 0} 轮 · 转交 {activeStatus.handoffs ?? 0} 次
                  </p>
                )}

                {activeStatus.status === 'waiting_student' && activeStatus.waiting?.decision && (
                  <div className="agent-card warn">
                    <h3>需要你的选择：{activeStatus.waiting.decision.prompt}</h3>
                    {activeStatus.waiting.decision.kind === 'choice' &&
                    activeStatus.waiting.decision.options?.length ? (
                      <div className="choice-group">
                        {activeStatus.waiting.decision.options.map((opt) => (
                          <label key={opt}>
                            <input
                              type="radio"
                              name="student-decision"
                              value={opt}
                              checked={decisionValue === opt}
                              disabled={disabled}
                              onChange={() => setDecisionValue(opt)}
                            />
                            {opt}
                          </label>
                        ))}
                      </div>
                    ) : (
                      <input
                        aria-label="学生决定输入"
                        value={decisionValue}
                        disabled={disabled}
                        placeholder="请输入你的选择理由或方案"
                        onChange={(e) => setDecisionValue(e.target.value)}
                      />
                    )}
                    <button
                      type="button"
                      className="primary"
                      disabled={disabled || !decisionValue.trim()}
                      onClick={() => void submitDecision()}
                    >
                      提交决定并继续
                    </button>
                  </div>
                )}

                {activeStatus.status === 'waiting_apply' && proposal && (
                  <div className="agent-card">
                    <div className="panel-title">
                      <div>
                        <h3>待确认修改提案（{proposal.changes.length} 个文件）</h3>
                        <small>
                          基线 {proposal.base_revision.slice(0, 12)} · 裁决 {proposal.verdict.status}
                        </small>
                      </div>
                      <button type="button" className="primary" disabled={disabled} onClick={() => void applyProposal()}>
                        确认应用提案
                      </button>
                    </div>
                    {proposal.diff.map((entry) => (
                      <article key={entry.path} className="proposal-diff">
                        <strong>
                          {entry.kind} · {entry.path}
                        </strong>
                        <pre>{entry.diff || '（内容无文本差异）'}</pre>
                      </article>
                    ))}
                  </div>
                )}

                {activeStatus.status === 'failed' && activeStatus.error && (
                  <div className="agent-card error-card">
                    <h3>
                      {activeStatus.error.code || activeStatus.reason} · {activeStatus.error.message}
                    </h3>
                    {verdict?.issues?.length ? (
                      <ul className="issue-list">
                        {verdict.issues.map((issue, idx) => (
                          <li key={idx}>
                            <code>{issue.code}</code> {issue.path ? `${issue.path}:${issue.line || 1}` : ''} —{' '}
                            {issue.message}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                )}

                {diagnostic && (
                  <div className="agent-card">
                    <h3>{activeStatus.intent === 'design' ? '设计方案' : '只读诊断报告'}</h3>
                    <p>{String(diagnostic.summary || '')}</p>
                    {Array.isArray(diagnostic.findings) && diagnostic.findings.length > 0 && (
                      <ul className="issue-list">
                        {(diagnostic.findings as Record<string, unknown>[]).map((f, idx) => (
                          <li key={idx}>
                            <code>{String(f.code || '')}</code>{' '}
                            {f.path ? `${String(f.path)}:${String(f.line || 1)}` : ''} — {String(f.message || '')}
                            {f.hint ? <span className="muted">（建议：{String(f.hint)}）</span> : null}
                          </li>
                        ))}
                      </ul>
                    )}
                    {Array.isArray(diagnostic.suggestions) && diagnostic.suggestions.length > 0 && (
                      <p className="muted">建议：{(diagnostic.suggestions as string[]).join('；')}</p>
                    )}
                    {Array.isArray(diagnostic.constraints) && diagnostic.constraints.length > 0 && (
                      <p className="muted">约束：{(diagnostic.constraints as string[]).join('；')}</p>
                    )}
                  </div>
                )}

                {evidence?.checks?.length ? (
                  <p className="muted">已记录验证证据：{evidence.checks.join(' → ')}</p>
                ) : null}

                {runDetail?.events?.length ? (
                  <details className="run-events">
                    <summary>节点执行轨迹（{runDetail.events.length} 条）</summary>
                    <div>
                      {runDetail.events.map((ev, idx) => (
                        <p key={idx}>
                          <code>{ev.node || '-'}</code> <span>{ev.kind}</span>
                        </p>
                      ))}
                    </div>
                  </details>
                ) : null}
              </>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
