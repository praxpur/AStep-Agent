import { useState } from 'react';
import { invoke, isWeb, requestId } from './transport';
import { rpc, type Provider, type ProviderCollection } from './types';

type Props = {
  collection: ProviderCollection;
  onCollection: (next: ProviderCollection) => void;
  busy: boolean;
  operation: (action: () => Promise<void>, allowCancel?: boolean) => Promise<void>;
  report: (message: string, error?: boolean) => void;
  setPendingId: (id: string) => void;
};

function blank(id: string): Provider {
  return { id, model: '', base_url: '', native_schema: true, secret_configured: false, capabilities: {} };
}

export default function ModelSettings({ collection, onCollection, busy, operation, report, setPendingId }: Props) {
  const [draft, setDraft] = useState(collection.active);
  const [secret, setSecret] = useState('');
  const [clear, setClear] = useState(false);
  const [result, setResult] = useState('');
  const adding = draft.id !== collection.active.id;
  const valid = !!draft.base_url.trim() && !!draft.model.trim();

  function edit(profile: Provider) {
    setDraft(profile);
    setSecret('');
    setClear(false);
    setResult('');
  }

  async function save() {
    const { id, native_schema } = draft;
    try {
      const saved = await invoke<Provider>('provider_save_config', {
        config: { id, base_url: draft.base_url.trim(), model: draft.model.trim(), native_schema },
        secret: clear ? null : secret || null, clearSecret: clear,
      });
      const item = { id: saved.id, model: saved.model, base_url: saved.base_url };
      const profiles = collection.profiles.some(p => p.id === saved.id)
        ? collection.profiles.map(p => p.id === saved.id ? item : p) : [...collection.profiles, item];
      onCollection({ active: saved, profiles });
      edit(saved);
      return saved;
    } finally {
      setSecret('');
    }
  }

  return (
    <div className="settings-stack">
      {!!collection.profiles.length && (
        <div className="settings-section">
          <div className="settings-section-title">模型配置方案</div>
          <label>当前模型
            <select aria-label="当前模型" value={collection.active.id} disabled={busy}
              onChange={e => {
                const id = e.currentTarget.value;
                void operation(async () => {
                  const next = await rpc<ProviderCollection>('provider.select', { id });
                  onCollection(next);
                  edit(next.active);
                  report(`已切换到 ${next.active.model}；项目文件不变。`);
                });
              }}>
              {collection.profiles.map(p => <option key={p.id} value={p.id}>{p.model} · {p.base_url}</option>)}
            </select>
          </label>
          <div className="actions">
            <button type="button" className="btn-tonal" disabled={busy} onClick={() => edit(adding ? collection.active : blank(requestId()))}>
              {adding ? '取消添加' : '添加模型'}
            </button>
          </div>
        </div>
      )}
      <div className="settings-section">
        <div className="settings-section-title">接口与凭据</div>
        <p className="muted">{adding ? '正在添加新模型，保存后启用。' : isWeb ? '每个模型单独保存地址、模型 ID 和 API 密钥，仅保存在你当前的独立工作区中。' : '每个模型单独保存地址、模型 ID 和 Windows 凭据。'} 切换模型不会清空项目或沙盒。</p>
        <label>API 地址
          <input aria-label="API地址" placeholder="https://example.com/v1 或 http://127.0.0.1:8045/v1"
            value={draft.base_url} disabled={busy} onChange={e => setDraft({ ...draft, base_url: e.target.value })} />
        </label>
        <label>模型 ID
          <input aria-label="模型ID" value={draft.model} disabled={busy} onChange={e => setDraft({ ...draft, model: e.target.value })} />
        </label>
        <label>API 密钥
          <input aria-label="API密钥" type="password" autoComplete="new-password" disabled={busy || clear}
            placeholder={draft.secret_configured ? '留空保留当前模型密钥' : '尚未配置'}
            value={secret} onChange={e => setSecret(e.target.value)} />
        </label>
        {draft.secret_configured && <label className="check">
          <input type="checkbox" checked={clear} disabled={busy} onChange={e => { setClear(e.target.checked); setSecret(''); }} />
          删除此模型已保存的密钥
        </label>}
        <label className="check">
          <input type="checkbox" checked={draft.native_schema} disabled={busy} onChange={e => setDraft({ ...draft, native_schema: e.target.checked })} />
          请求原生 JSON Schema
        </label>
      </div>
      <div className="actions">
        <button type="button" className="primary" disabled={busy || !valid}
          onClick={() => void operation(async () => {
            const saved = await save();
            report(`已保存并启用 ${saved.model}${saved.secret_configured ? '。' : '，密钥尚未配置。'}`);
          })}>{adding ? '保存并启用' : '保存模型设置'}</button>
        <button type="button" disabled={busy || !valid} onClick={() => void operation(async () => {
          const saved = await save();
          const id = requestId();
          setPendingId(id);
          const probe = await rpc<{ status?: string; latency_ms?: number; result?: { message?: string } }>('provider.probe', { id: saved.id }, id);
          setResult(`状态: ${probe.status || ''} · 延迟: ${probe.latency_ms ?? '-'}ms${probe.result?.message ? ' · 响应: ' + probe.result.message : ''}`);
          report(probe.status === 'ok' ? '连接与结构化输出探测通过。' : '模型尚未配置完整。', probe.status !== 'ok');
        }, true)}>保存并测试连接</button>
      </div>
      {result && <div className="banner" role="status">{result}</div>}
    </div>
  );
}
