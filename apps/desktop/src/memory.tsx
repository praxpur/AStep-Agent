import React, { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

type EvidenceItem = {
  id: string;
  project_id: string;
  run_id: string | null;
  knowledge_id: string;
  actor: string;
  assistance_level: string;
  observation: string;
  created_at: number;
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
};

type ProjectSummary = {
  project_id: string;
  name: string;
  revision: string;
  blocked?: boolean;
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
  independent: '独立完成',
  hint: '提示辅助',
  partial_generation: '局部生成',
  full_generation: '完整生成',
};

async function rpc<T>(method: string, params: Record<string, unknown> = {}): Promise<T> {
  return invoke<T>('agent_request', { request: { v: 1, id: crypto.randomUUID(), method, params } });
}

function errMsg(error: unknown): string {
  const text = String(error);
  try {
    const parsed = JSON.parse(text);
    return `${parsed.code}: ${parsed.message}`;
  } catch {
    return text;
  }
}

export default function MemoryReleaseView({ active }: { active: boolean }) {
  const [memory, setMemory] = useState<MemoryPayload | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState('');
  const [adapters, setAdapters] = useState<Record<string, AdapterItem>>({});
  const [release, setRelease] = useState<ReleaseCheck | null>(null);
  const [exportNote, setExportNote] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editClaim, setEditClaim] = useState('');

  async function refresh() {
    setBusy(true);
    setError('');
    try {
      const [mem, proj, adp] = await Promise.all([
        rpc<MemoryPayload>('memory.list'),
        rpc<{ projects: ProjectSummary[] }>('project.list'),
        rpc<Record<string, AdapterItem>>('release.adapters'),
      ]);
      setMemory(mem);
      setProjects(proj.projects);
      setAdapters(adp);
      if (proj.projects.length && !proj.projects.some((p) => p.project_id === projectId)) {
        setProjectId(proj.projects[0].project_id);
      }
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (active) void refresh();
  }, [active]);

  async function runAction(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await fn();
      await refresh();
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="memory-view">
      <div className="course-bar">
        <div>
          <h1>学习记忆与发布审查（P6 · 第 10 章）</h1>
          <p className="muted">
            AI 或环境错误绝不记为学生薄弱点；AI 完整生成成功不直接标为独立掌握；所有记忆可查看、修改与彻底删除。
          </p>
        </div>
        <button type="button" disabled={busy} onClick={() => void refresh()}>
          刷新状态
        </button>
      </div>

      {notice && <div className="banner ok">{notice}</div>}
      {error && <div className="banner warn">{error}</div>}

      <div className="memory-grid">
        <section className="memory-card">
          <div className="panel-title">
            <div>
              <h2>学习证据与画像记忆</h2>
              <small>{memory?.retention_notice || '支持查看、修正与彻底清除'}</small>
            </div>
            <div className="row">
              <label className="check">
                <input
                  type="checkbox"
                  checked={!!memory?.memory_enabled}
                  disabled={busy || !memory}
                  onChange={(e) => {
                    const next = e.target.checked;
                    setMemory((old) => (old ? { ...old, memory_enabled: next } : old));
                    void runAction(async () => {
                      await rpc('memory.toggle', { enabled: next });
                      setNotice(
                        next
                          ? '已开启跨任务学习记忆。'
                          : '已关闭跨任务学习记忆；新任务不再积累画像候选，本地项目与快照不受影响。'
                      );
                    });
                  }}
                />
                启用学习记忆
              </label>
              <button
                type="button"
                disabled={busy || !memory}
                onClick={() => {
                  if (!window.confirm('确认清空全部学习证据、候选记忆与掌握状态？项目文件与密钥将保留。')) return;
                  void runAction(async () => {
                    const res = await rpc<{ purged_runs: number }>('memory.reset');
                    setNotice(`已彻底清空学习记忆（同步清理 ${res.purged_runs} 条运行缓存，不会复活）。`);
                  });
                }}
              >
                清空全部记忆
              </button>
            </div>
          </div>

          <h3>记忆候选（{memory?.candidates.length || 0}）</h3>
          {!memory?.candidates.length ? (
            <p className="muted">暂无画像候选（仅同一知识点在至少两次独立任务出错时才会生成候选）。</p>
          ) : (
            <ul className="memory-list">
              {memory.candidates.map((c) => (
                <li key={c.id}>
                  <div className="unit-head">
                    <span className="badge">{c.status}</span>
                    <span className="badge kind">{c.confidence}</span>
                    <code>{c.knowledge_id}</code>
                  </div>
                  {editingId === c.id ? (
                    <div className="row">
                      <input value={editClaim} onChange={(e) => setEditClaim(e.target.value)} />
                      <button
                        type="button"
                        className="primary"
                        disabled={busy || !editClaim.trim()}
                        onClick={() =>
                          void runAction(async () => {
                            await rpc('memory.edit', { candidate_id: c.id, claim: editClaim });
                            setEditingId(null);
                            setNotice('已修改学习记忆说明。');
                          })
                        }
                      >
                        保存
                      </button>
                      <button type="button" onClick={() => setEditingId(null)}>
                        取消
                      </button>
                    </div>
                  ) : (
                    <p>{c.claim}</p>
                  )}
                  <div className="row">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void runAction(async () => {
                          await rpc('memory.confirm', { candidate_id: c.id });
                          setNotice('已确认该条学习提示。');
                        })
                      }
                    >
                      确认
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        setEditingId(c.id);
                        setEditClaim(c.claim);
                      }}
                    >
                      修改
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void runAction(async () => {
                          await rpc('memory.reject', { candidate_id: c.id });
                          setNotice('已拒绝该条候选记忆。');
                        })
                      }
                    >
                      拒绝
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void runAction(async () => {
                          await rpc('memory.delete', { kind: 'candidate', id: c.id });
                          setNotice('已彻底删除该候选记忆。');
                        })
                      }
                    >
                      删除
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          <h3>知识点掌握假设（{memory?.learning_state.length || 0}）</h3>
          {!memory?.learning_state.length ? (
            <p className="muted">尚无记录的知识点状态。本状态仅供学习参考，不作为成绩评定。</p>
          ) : (
            <ul className="memory-list">
              {memory.learning_state.map((st) => (
                <li key={st.knowledge_id} className="row">
                  <code>{st.knowledge_id}</code>
                  <select
                    aria-label={`调整 ${st.knowledge_id} 状态`}
                    disabled={busy}
                    value={st.status}
                    onChange={(e) =>
                      void runAction(async () => {
                        await rpc('memory.state.set', { knowledge_id: st.knowledge_id, status: e.target.value });
                        setNotice(`已更新 ${st.knowledge_id} 状态。`);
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
                    disabled={busy}
                    onClick={() =>
                      void runAction(async () => {
                        await rpc('memory.delete', { kind: 'state', id: st.knowledge_id });
                        setNotice('已删除该知识点掌握记录。');
                      })
                    }
                  >
                    删除
                  </button>
                </li>
              ))}
            </ul>
          )}

          <h3>学习证据日志（{memory?.evidence.length || 0}）</h3>
          {!memory?.evidence.length ? (
            <p className="muted">暂无证据记录。</p>
          ) : (
            <ul className="memory-list evidence-scroll">
              {memory.evidence.map((ev) => (
                <li key={ev.id}>
                  <div className="unit-head">
                    <span className="badge">{ACTOR_LABEL[ev.actor] || ev.actor}</span>
                    <span className="badge kind">{ASSIST_LABEL[ev.assistance_level] || ev.assistance_level}</span>
                    <code>{ev.knowledge_id}</code>
                    <button
                      type="button"
                      className="text"
                      disabled={busy}
                      onClick={() =>
                        void runAction(async () => {
                          await rpc('memory.delete', { kind: 'evidence', id: ev.id });
                          setNotice('已删除该条学习证据。');
                        })
                      }
                    >
                      删除
                    </button>
                  </div>
                  <p>{ev.observation}</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="memory-card">
          <div className="panel-title">
            <div>
              <h2>第 10 章全站检查与静态导出（P13）</h2>
              <small>导出产物绝不含密钥、学习证据或个人画像；未配置远程部署时仅提供静态包与手工指引。</small>
            </div>
          </div>

          <label>
            选择检查与导出项目
            <select
              aria-label="发布检查项目"
              disabled={busy}
              value={projectId}
              onChange={(e) => {
                setProjectId(e.target.value);
                setRelease(null);
              }}
            >
              <option value="">请选择项目</option>
              {projects.map((p) => (
                <option key={p.project_id} value={p.project_id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>

          <div className="row">
            <button
              type="button"
              className="primary"
              disabled={busy || !projectId}
              onClick={() =>
                void runAction(async () => {
                  const res = await rpc<ReleaseCheck>('release.check', { project_id: projectId });
                  setRelease(res);
                  setNotice(
                    res.status === 'pass'
                      ? '发布前全站检查通过（链接与敏感扫描 pass）。'
                      : '发布前检查发现问题，请先修复后再导出。'
                  );
                })
              }
            >
              运行全站检查
            </button>
            <button
              type="button"
              disabled={busy || !projectId}
              onClick={() =>
                void runAction(async () => {
                  const selected = await invoke<{ token: string; display_path: string } | null>('select_path', {
                    kind: 'release_export',
                  });
                  if (!selected) return;
                  const proj = projects.find((p) => p.project_id === projectId);
                  const res = await rpc<{ destination: string; preflight: ReleaseCheck }>('release.export', {
                    project_id: projectId,
                    expected_revision: proj?.revision || '',
                    location_token: selected.token,
                  });
                  setRelease(res.preflight);
                  setExportNote(`已导出离线静态站点：${res.destination}（不含密钥与学习画像，远程部署未配置）。`);
                  setNotice('第 10 章静态站点已导出。');
                })
              }
            >
              检查并导出静态站点
            </button>
          </div>

          {exportNote && <div className="banner ok">{exportNote}</div>}

          {release && (
            <div className="agent-card">
              <h3>
                检查结果：{release.status === 'pass' ? '通过' : '未通过'} · 链接 {release.link_check} · 敏感扫描{' '}
                {release.sensitive_scan}
              </h3>
              <p className="muted">
                文件 {release.file_count} 个 · index.html {release.has_index ? '存在' : '缺失'} · 远程部署状态{' '}
                <code>{release.deployment}</code>
              </p>
              {release.broken_links.length > 0 && (
                <ul className="issue-list">
                  {release.broken_links.map((b, i) => (
                    <li key={i}>
                      断链 {b.from} → {b.reference}
                    </li>
                  ))}
                </ul>
              )}
              {release.external_refs.length > 0 && (
                <ul className="issue-list">
                  {release.external_refs.map((r, i) => (
                    <li key={i}>
                      外部引用 {r.from} → {r.reference}
                    </li>
                  ))}
                </ul>
              )}
              <h4>手工发布指引</h4>
              <ol className="issue-list">
                {release.manual_publish_guide.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </div>
          )}

          <h3>外部扩展服务适配器状态</h3>
          <div className="adapter-list">
            {Object.entries(adapters).map(([key, item]) => (
              <div key={key} className="adapter-row">
                <div>
                  <strong>{item.adapter}</strong>
                  <p className="muted">{item.message}</p>
                </div>
                <span className="badge warn">{item.status}</span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
