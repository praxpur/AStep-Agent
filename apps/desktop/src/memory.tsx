import React, { useCallback, useEffect, useRef, useState } from 'react';
import { invoke } from './transport';
import { ActivityDetails, LearningProfile, processEvidenceLabel, type ActivityMetadata, type Portrait } from './learning_profile';
import { formatRpcError } from './errors';
import { RoleAvatar, getRoleTheme } from './role_icons';
import { rpc, type Project } from './types';

export type TaskRunSummary = {
  run_id: string;
  assignment_id: string;
  mode: string;
  intent: string;
  status: string;
  step: string;
  reason?: string | null;
  error_code?: string | null;
  role_id?: string;
  role_title?: string;
  handoff_log?: { from: string; to: string; reason: string }[];
  created_at: number;
};

type EvidenceItem = {
  id: string;
  project_id: string;
  run_id: string | null;
  knowledge_id: string;
  actor: string;
  assistance_level: string;
  observation: string;
  item_id?: string;
  outcome?: string;
  activity_type?: string;
  score?: number;
  created_at: number;
  metadata?: ActivityMetadata;
};

type CandidateItem = {
  id: string;
  knowledge_id: string;
  claim: string;
  confidence: string;
  status: string;
  evidence_ids: string[];
};

type StateItem = {
  origin?: string;
  knowledge_id: string;
  status: string;
  evidence_ids: string[];
};

type MemoryPayload = {
  profile_id: string;
  memory_enabled: boolean;
  retention_notice: string;
  evidence: EvidenceItem[];
  candidates: CandidateItem[];
  learning_state: StateItem[];
  portrait?: Portrait;
};

type AdapterItem = {
  adapter: string;
  status: string;
  configured: boolean;
  message: string;
};

type ReleaseCheck = {
  status: string;
  project_id: string;
  revision: string;
  file_count: number;
  has_index: boolean;
  link_check: string;
  broken_links: { from: string; reference: string }[];
  external_refs: { from: string; reference: string }[];
  sensitive_scan: string;
  sensitive_files: { path: string; kinds: string[] }[];
  assets: { path: string; origin_name: string; author: string; license: string; review_state: string }[];
  unknown_license_assets: string[];
  deployment: string;
  adapters: Record<string, AdapterItem>;
  manual_publish_guide: string[];
};

const STATE_LABEL: Record<string, string> = {
  unobserved: '未观察',
  needs_practice: '需要练习',
  with_hint: '有提示可完成',
  independent: '独立完成过',
  transfer_verified: '迁移验证过',
};

const ACTOR_LABEL: Record<string, string> = {
  student: '学生',
  agent: 'AI 智能体',
  template: '教材模板',
  environment: '运行环境',
};

const ASSIST_LABEL: Record<string, string> = {
  unclassified: '辅助程度未判定',
  independent: '独立完成',
  hint: '提示辅助',
  partial_generation: '局部生成',
  full_generation: '完整生成',
};

const ACTIVITY_LABEL: Record<string, string> = {
  question_answering: '提问答疑',
  diagnosis: '问题诊断',
  design: '方案设计',
  ai_generation: 'AI 生成请求',
  ai_proposal: 'AI 提案已生成',
  ai_review: 'AI 结果审查',
  code_edit: '编辑器保存代码',
  coding_session: '活跃编码记录',
  preview_refresh: '主动刷新预览',
  release_check: '运行发布检查',
};

const STATUS_LABEL: Record<string, string> = {
  queued: '排队中',
  running: '运行中',
  waiting_student: '待决策',
  waiting_apply: '待确认',
  validating: '校验中',
  applying: '应用中',
  completed: '已完成',
  failed: '已阻断',
  cancelled: '已取消',
  interrupted: '已中断',
};

const INTENT_LABEL: Record<string, string> = {
  generate: '代码提案',
  diagnose: '只读诊断',
  design: '设计方案',
  explain: '答疑解释',
};

type Props = {
  assignmentId: string;
  active: boolean;
  project: Project | null;
  runs: TaskRunSummary[];
  activeRunId: string | null;
  disabled: boolean;
  onSelectRun: (runId: string) => void;
  onNotice: (text: string, error?: boolean) => void;
  renderProfileExtra?: (portrait: Record<string, unknown>) => React.ReactNode;
};

function Pager({
  page,
  totalPages,
  onChange,
}: {
  page: number;
  totalPages: number;
  onChange: (next: number) => void;
}) {
  if (totalPages <= 1) return null;
  return (
    <div className="compact-pager">
      <button type="button" className="mini-btn" disabled={page <= 0} onClick={() => onChange(Math.max(0, page - 1))}>
        ‹
      </button>
      <span>
        {page + 1}/{totalPages}
      </span>
      <button
        type="button"
        className="mini-btn"
        disabled={page >= totalPages - 1}
        onClick={() => onChange(Math.min(totalPages - 1, page + 1))}
      >
        ›
      </button>
    </div>
  );
}

export default function RecordsMemoryRelease({
  assignmentId,
  active,
  project,
  runs,
  activeRunId,
  disabled,
  onSelectRun,
  onNotice,
  renderProfileExtra,
}: Props) {
  const [subTab, setSubTab] = useState<'runs' | 'memory' | 'release'>('runs');
  const [memSection, setMemSection] = useState<'profile' | 'candidates' | 'state' | 'evidence'>('profile');
  const [runPage, setRunPage] = useState(0);
  const [memPage, setMemPage] = useState(0);
  const [issuePage, setIssuePage] = useState(0);

  const [memory, setMemory] = useState<MemoryPayload | null>(null);
  const [adapters, setAdapters] = useState<Record<string, AdapterItem>>({});
  const [release, setRelease] = useState<ReleaseCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [lastRefresh, setLastRefresh] = useState<{assignment: string; time: number} | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editClaim, setEditClaim] = useState('');

  const notice = useRef(onNotice);
  notice.current = onNotice;
  const currentAssignment = useRef(assignmentId);
  currentAssignment.current = assignmentId;
  const requests = useRef({sequence:0, pending:false});
  const refresh = useCallback(async (background = false) => {
    if (background && requests.current.pending) return;
    const sequence = ++requests.current.sequence;
    requests.current.pending = true;
    if (!background) setRefreshing(true);
    const current = () => currentAssignment.current === assignmentId && requests.current.sequence === sequence;
    try {
      const snapshot = await rpc<MemoryPayload>('memory.list', { assignment_id: assignmentId });
      if (current()) {
        setMemory(snapshot);
        setLastRefresh({assignment:assignmentId, time:Date.now()});
      }
    } catch (e) {
      if (!background && current()) notice.current(formatRpcError(e), true);
    } finally {
      if (requests.current.sequence === sequence) {
        requests.current.pending = false;
        setRefreshing(false);
      }
    }
  }, [assignmentId]);

  useEffect(() => {
    if (active) void refresh();
  }, [active, refresh, project?.revision, runs[0]?.status, runs[0]?.run_id]);

  useEffect(() => {
    if (!active || subTab !== 'memory') return;
    void refresh(true);
    const update = () => { if (!document.hidden) void refresh(true); };
    const timer = window.setInterval(update, 8000);
    document.addEventListener('visibilitychange', update);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, [active, subTab, refresh]);

  useEffect(() => {
    if (!active || subTab !== 'release') return;
    let live = true;
    void rpc<Record<string, AdapterItem>>('release.adapters')
      .then(value => { if (live) setAdapters(value); })
      .catch(error => { if (live) notice.current(formatRpcError(error), true); });
    return () => { live = false; };
  }, [active, subTab]);

  useEffect(() => {
    setRunPage(0);
    setRelease(null);
    setIssuePage(0);
  }, [project?.project_id]);

  useEffect(() => {
    setMemPage(0);
  }, [memSection]);

  async function runAction(fn: () => Promise<void>) {
    setBusy(true);
    try {
      await fn();
      await refresh();
    } catch (e) {
      onNotice(formatRpcError(e), true);
    } finally {
      setBusy(false);
    }
  }

  const RUN_PAGE_SIZE = 4;
  const runTotalPages = Math.max(1, Math.ceil(runs.length / RUN_PAGE_SIZE));
  const safeRunPage = Math.min(runPage, runTotalPages - 1);
  const pagedRuns = runs.slice(safeRunPage * RUN_PAGE_SIZE, (safeRunPage + 1) * RUN_PAGE_SIZE);

  const candidates = memory?.candidates || [];
  const states = [...(memory?.learning_state || [])];
  const portrait = memory?.portrait?.assignment === assignmentId ? memory.portrait : undefined;
  if (portrait && !states.some(s => s.knowledge_id === portrait.knowledge_id)) {
    states.unshift({ knowledge_id: portrait.knowledge_id, status: 'unobserved', evidence_ids: [], origin: 'empty' });
  }
  const evidence = memory?.evidence || [];

  const memItems = memSection === 'profile' ? [] : memSection === 'candidates' ? candidates : memSection === 'state' ? states : evidence;
  const MEM_PAGE_SIZE = memSection === 'state' ? 4 : 2;
  const memTotalPages = Math.max(1, Math.ceil(memItems.length / MEM_PAGE_SIZE));
  const safeMemPage = Math.min(memPage, memTotalPages - 1);

  const releaseIssues = release
    ? [
        ...release.broken_links.map((b) => `断链 ${b.from} → ${b.reference}`),
        ...release.external_refs.map((r) => `外网引用 ${r.from} → ${r.reference}`),
        ...release.sensitive_files.map((s) => `敏感内容 ${s.path} (${s.kinds.join(',')})`),
        ...release.unknown_license_assets.map((a) => `未知许可素材 ${a}`),
      ]
    : [];
  const ISSUE_PAGE_SIZE = 2;
  const issueTotalPages = Math.max(1, Math.ceil(releaseIssues.length / ISSUE_PAGE_SIZE));
  const safeIssuePage = Math.min(issuePage, issueTotalPages - 1);

  const allBusy = busy || disabled;

  return (
    <div className="records-pane">
      <div className="sub-pills" role="tablist" aria-label="记录与发布子视图">
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'runs'}
          className={subTab === 'runs' ? 'active' : ''}
          onClick={() => setSubTab('runs')}
        >
          协同记录 ({runs.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'memory'}
          className={subTab === 'memory' ? 'active' : ''}
          onClick={() => setSubTab('memory')}
        >
          学习画像
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === 'release'}
          className={subTab === 'release' ? 'active' : ''}
          onClick={() => setSubTab('release')}
        >
          全站发布
        </button>
      </div>

      {subTab === 'runs' && (
        <div className="sub-body">
          <div className="sub-head">
            <span className="muted">点击记录在「当前响应」查看多角色细节</span>
            <Pager page={safeRunPage} totalPages={runTotalPages} onChange={setRunPage} />
          </div>
          {!runs.length ? (
            <div className="compact-empty">暂无运行记录。在「角色协同」发起任务后显示于此。</div>
          ) : (
            <div className="compact-list">
              {pagedRuns.map((item) => (
                <button
                  key={item.run_id}
                  type="button"
                  disabled={allBusy}
                  className={`run-card${activeRunId === item.run_id ? ' selected' : ''}`}
                  onClick={() => onSelectRun(item.run_id)}
                >
                  <div className="run-card-top">
                    <span
                      className="role-pill-sm"
                      style={{
                        background: getRoleTheme(item.role_id).bg,
                        color: getRoleTheme(item.role_id).color,
                        borderColor: getRoleTheme(item.role_id).border,
                      }}
                    >
                      <RoleAvatar roleId={item.role_id} size="xs" />
                      <span>{item.role_title || item.role_id || '智能体'}</span>
                    </span>
                    <strong>
                      {item.assignment_id} · {INTENT_LABEL[item.intent] || item.intent}
                    </strong>
                    <span className={`status-tag st-${item.status}`}>{STATUS_LABEL[item.status] || item.status}</span>
                  </div>
                  <small className="muted">
                    节点：{item.step}
                    {item.handoff_log?.length ? ` · 接力 ${item.handoff_log.length} 次` : ''}
                  </small>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {subTab === 'memory' && (
        <div className="sub-body">
          <div className="mem-header-card">
          <div className="mem-toolbar">
            <label className="check-inline">
              <input
                type="checkbox"
                checked={!!memory?.memory_enabled}
                disabled={allBusy || !memory}
                onChange={(e) => {
                  const next = e.target.checked;
                  const previous = memory;
                  setMemory(old => old && { ...old, memory_enabled: next });
                  void runAction(async () => {
                    try {
                      await rpc('memory.toggle', { enabled: next });
                    } catch (error) {
                      setMemory(previous);
                      throw error;
                    }
                    onNotice(next ? '已开启跨任务学习画像。' : '已关闭跨任务学习画像，新任务不再积累候选。');
                  });
                }}
              />
              <span>启用画像记忆</span>
            </label>
            <button
              type="button"
              className="mini-btn danger"
              disabled={allBusy || !memory}
              onClick={() => {
                if (!window.confirm('确认清空全部学习证据、候选记忆与掌握状态？项目文件与密钥保留。')) return;
                void runAction(async () => {
                  const res = await rpc<{ purged_runs: number }>('memory.reset');
                  onNotice(`已彻底清空学习记忆（同步清理 ${res.purged_runs} 条运行缓存）。`);
                });
              }}
            >
              清空全部
            </button>
          </div>

          <div className="lp-label">
            <small>{lastRefresh?.assignment === assignmentId ? `更新于 ${new Date(lastRefresh.time).toLocaleTimeString()}` : '等待读取画像'}</small>
            <button type="button" className="mini-btn" disabled={allBusy || refreshing}
              onClick={() => void refresh()}>{refreshing ? '刷新中…' : '刷新画像'}</button>
          </div>
          </div>
          <div className="sub-head">
            <div className="tiny-tabs">
              <button type="button" className={memSection === 'profile' ? 'active' : ''}
                onClick={() => setMemSection('profile')}>学习行为</button>
              <button
                type="button"
                className={memSection === 'candidates' ? 'active' : ''}
                onClick={() => setMemSection('candidates')}
              >
                提示({candidates.length})
              </button>
              <button type="button" className={memSection === 'state' ? 'active' : ''} onClick={() => setMemSection('state')}>
                自评与旧记录
              </button>
              <button
                type="button"
                className={memSection === 'evidence' ? 'active' : ''}
                onClick={() => setMemSection('evidence')}
              >
                证据({evidence.length})
              </button>
            </div>
            <Pager page={safeMemPage} totalPages={memTotalPages} onChange={setMemPage} />
          </div>

          {memSection === 'profile' && portrait && (
            <LearningProfile data={portrait} extraSection={renderProfileExtra?.(portrait as unknown as Record<string, unknown>) ?? null} />
          )}
          {memSection === 'profile' && !portrait && (
            <div className="compact-empty">{refreshing ? '正在读取画像…' : '请选择内置课程项目查看评价。'}</div>
          )}
          {memSection === 'candidates' && (
            <div className="compact-list">
              {!candidates.length ? (
                <div className="compact-empty">暂无待确认候选（AI 错误绝不会记为学生薄弱点）。</div>
              ) : (
                candidates.slice(safeMemPage * MEM_PAGE_SIZE, (safeMemPage + 1) * MEM_PAGE_SIZE).map((c) => (
                  <div key={c.id} className="mem-item">
                    <div className="mem-item-head">
                      <span className="badge">{{ pending: '待确认', confirmed: '已确认', rejected: '已拒绝' }[c.status] || c.status}</span>
                      {c.confidence === 'attenuated' && <span className="badge">已停用</span>}
                      <code>{c.knowledge_id}</code>
                    </div>
                    {editingId === c.id ? (
                      <div className="row-tight">
                        <input
                          aria-label="编辑学习提示"
                          value={editClaim}
                          onChange={(e) => setEditClaim(e.target.value)}
                        />
                        <button
                          type="button"
                          className="mini-btn primary"
                          disabled={allBusy || !editClaim.trim()}
                          onClick={() =>
                            void runAction(async () => {
                              await rpc('memory.edit', { candidate_id: c.id, claim: editClaim });
                              setEditingId(null);
                              onNotice('已修改学习提示说明。');
                            })
                          }
                        >
                          保存
                        </button>
                        <button type="button" className="mini-btn" onClick={() => setEditingId(null)}>
                          取消
                        </button>
                      </div>
                    ) : (
                      <p className="mem-claim">{c.claim}</p>
                    )}
                    <div className="row-tight">
                      <button
                        type="button"
                        className="mini-btn"
                        disabled={allBusy}
                        onClick={() =>
                          void runAction(async () => {
                            await rpc('memory.confirm', { candidate_id: c.id });
                            onNotice('已确认学习提示。');
                          })
                        }
                      >
                        确认
                      </button>
                      <button
                        type="button"
                        className="mini-btn"
                        disabled={allBusy}
                        onClick={() => {
                          setEditingId(c.id);
                          setEditClaim(c.claim);
                        }}
                      >
                        修改
                      </button>
                      <button
                        type="button"
                        className="mini-btn"
                        disabled={allBusy}
                        onClick={() =>
                          void runAction(async () => {
                            await rpc('memory.reject', { candidate_id: c.id });
                            onNotice('已拒绝该候选。');
                          })
                        }
                      >
                        拒绝
                      </button>
                      <button
                        type="button"
                        className="mini-btn"
                        disabled={allBusy}
                        onClick={() =>
                          void runAction(async () => {
                            await rpc('memory.delete', { kind: 'candidate', id: c.id });
                            onNotice('已彻底删除该候选。');
                          })
                        }
                      >
                        删除
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {memSection === 'state' && (
            <div className="compact-list">
              <p className="mem-claim">以下为自评或历史记录。自行调整仅更新自评，不改变四维实测结果。</p>
              {!states.length ? (
                <div className="compact-empty">暂无掌握记录（AI 完整生成不会直接标为独立掌握）。</div>
              ) : (
                states.slice(safeMemPage * MEM_PAGE_SIZE, (safeMemPage + 1) * MEM_PAGE_SIZE).map((st) => (
                  <div key={st.knowledge_id} className="mem-state-row">
                    <code title={st.knowledge_id}>{st.origin === 'self' || st.origin === 'empty' ? '自评' : '历史'} · {st.knowledge_id}</code>
                    <select
                      aria-label={`调整 ${st.knowledge_id} 状态`}
                      disabled={allBusy || !memory?.memory_enabled}
                      value={st.status}
                      onChange={(e) =>
                        void runAction(async () => {
                          await rpc('memory.state.set', { knowledge_id: st.knowledge_id, status: e.target.value });
                          onNotice('已更新知识点状态。');
                        })
                      }
                    >
                      {Object.entries(STATE_LABEL).map(([k, label]) => (
                        <option key={k} value={k}>
                          {label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={allBusy || st.origin === 'empty'}
                      onClick={() =>
                        void runAction(async () => {
                          await rpc('memory.delete', { kind: 'state', id: st.knowledge_id });
                          onNotice('已删除该记录。');
                        })
                      }
                    >
                      删除
                    </button>
                  </div>
                ))
              )}
            </div>
          )}

          {memSection === 'evidence' && (
            <div className="compact-list">
              {!evidence.length ? (
                <div className="compact-empty">暂无学习证据记录。</div>
              ) : (
                evidence.slice(safeMemPage * MEM_PAGE_SIZE, (safeMemPage + 1) * MEM_PAGE_SIZE).map((ev) => (
                  <div key={ev.id} className="mem-item">
                    <div className="mem-item-head">
                      <span className="badge">{ACTOR_LABEL[ev.actor] || ev.actor}</span>
                      {ev.activity_type && <span className="badge">{ACTIVITY_LABEL[ev.activity_type] || ev.activity_type}</span>}
                      <span className="badge kind">{ASSIST_LABEL[ev.assistance_level] || ev.assistance_level}</span>
                      <code>{ev.knowledge_id}</code>
                      <button
                        type="button"
                        className="mini-btn"
                        disabled={allBusy}
                        onClick={() =>
                          void runAction(async () => {
                            await rpc('memory.delete', { kind: 'evidence', id: ev.id });
                            onNotice('已删除证据条目。');
                          })
                        }
                      >
                        删除
                      </button>
                    </div>
                    <p className="mem-claim">{ev.observation}</p>
                    <ActivityDetails activity={ev.activity_type} metadata={ev.metadata}/>
                    <div><small>{ev.item_id || processEvidenceLabel(ev.activity_type) || '过程记录，不直接计分'} · {new Date(ev.created_at * 1000).toLocaleString()}</small></div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {subTab === 'release' && (
        <div className="sub-body">
          <div className="row-tight">
            <button
              type="button"
              className="primary mini-wide"
              disabled={allBusy || !project}
              onClick={() =>
                void runAction(async () => {
                  const res = await rpc<ReleaseCheck>('release.check', { project_id: project!.project_id, assignment_id: assignmentId });
                  setRelease(res);
                  setIssuePage(0);
                  onNotice(
                    res.status === 'pass'
                      ? '第 10 章全站检查通过（链接与敏感扫描均 pass）。'
                      : '发布前检查发现问题，请先按提示修复。',
                    res.status !== 'pass'
                  );
                })
              }
            >
              运行全站发布检查
            </button>
            <button
              type="button"
              className="mini-wide"
              disabled={allBusy || !project}
              onClick={() =>
                void runAction(async () => {
                  const selected = await invoke<{ token: string; display_path: string } | null>('select_path', {
                    kind: 'release_export',
                  });
                  if (!selected) return;
                  const res = await rpc<{ destination: string; preflight: ReleaseCheck }>('release.export', {
                    project_id: project!.project_id,
                    expected_revision: project!.revision,
                    location_token: selected.token,
                  });
                  setRelease(res.preflight);
                  onNotice(`静态站点已导出：${res.destination}（绝不含密钥与画像数据）。`);
                })
              }
            >
              检查并导出静态站点
            </button>
          </div>

          {release ? (
            <div className="agent-card compact-card">
              <div className="sub-head">
                <strong>
                  全站状态：{release.status === 'pass' ? '通过' : '需修复'} · 链接 {release.link_check} · 敏感{' '}
                  {release.sensitive_scan}
                </strong>
                <Pager page={safeIssuePage} totalPages={issueTotalPages} onChange={setIssuePage} />
              </div>
              <small className="muted">
                文件 {release.file_count} 个 · index.html {release.has_index ? '存在' : '缺失'} · 远程部署{' '}
                {release.deployment}
              </small>
              {releaseIssues.length > 0 ? (
                <ul className="compact-issues">
                  {releaseIssues.slice(safeIssuePage * ISSUE_PAGE_SIZE, (safeIssuePage + 1) * ISSUE_PAGE_SIZE).map((txt, idx) => (
                    <li key={idx}>{txt}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted">全部站内链接与敏感检查项均通过，可安全导出并按手工指引上线。</p>
              )}
            </div>
          ) : (
            <div className="compact-empty">先运行全站检查或直接导出静态包（绝不含密钥与学习画像）。</div>
          )}

          <div className="adapter-compact-list">
            {Object.entries(adapters).map(([key, item]) => (
              <div key={key} className="adapter-pill">
                <span>{item.adapter}</span>
                <span className="badge warn">{item.status}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
