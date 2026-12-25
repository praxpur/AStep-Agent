import { useEffect, useState } from 'react';
import Workbench from './main';
import { QuickClass } from './classroom_bridge';
import { isClassroomRoute, webRequest } from './transport';
import { formatRpcError } from './errors';
import './web_entry.css';

export default function WebEntry() {
  const [authenticated, setAuthenticated] = useState(false);
  const [checking, setChecking] = useState(true);
  const [needsAccessCode, setNeedsAccessCode] = useState(false);
  const [accessCode, setAccessCode] = useState('');
  const [error, setError] = useState('');

  async function login(code: string) {
    setChecking(true);
    setError('');
    try {
      await webRequest('api/login', { access_code: code });
      setAuthenticated(true);
      setAccessCode('');
    } catch (err) {
      setError(formatRpcError(err));
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    document.documentElement.dataset.theme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    void webRequest<{ authenticated: boolean; access_required: boolean }>('api/session').then(session => {
      if (session.authenticated) setAuthenticated(true);
      else if (!session.access_required) return login('');
      else setNeedsAccessCode(true);
      setChecking(false);
    }).catch(err => {
      setError(formatRpcError(err));
      setChecking(false);
    });
  }, []);

  if (authenticated) return isClassroomRoute
    ? <QuickClass workbench={<Workbench />} /> : <Workbench />;

  if (!needsAccessCode) {
    return (
      <main className="web-sign-in">
        <div className="web-sign-in-card" role="status" aria-live="polite">
          <div className="web-sign-in-brand">
            <img src="./logo-light.svg" alt="" width="42" height="42" />
            <h1>astep-agent</h1>
          </div>
          <h2>前端开发智能助学工作台</h2>
          <p>{error ? '连接工作台失败，请重试。' : '正在准备你的独立学习工作区…'}</p>
          {error && (
            <>
              <p className="web-sign-in-error" role="alert">{error}</p>
              <button className="primary" type="button" onClick={() => void login('')}>重试进入</button>
            </>
          )}
        </div>
      </main>
    );
  }

  return (
    <main className="web-sign-in">
      <form className="web-sign-in-card" onSubmit={event => { event.preventDefault(); void login(accessCode); }}>
        <div className="web-sign-in-brand">
          <img src="./logo-light.svg" alt="" width="42" height="42" />
          <h1>astep-agent</h1>
        </div>
        <h2>前端开发智能助学工作台</h2>
        <p>输入部署管理员提供的访问码，进入你的独立学习工作区。</p>
        <label htmlFor="web-access-code">访问码</label>
        <input id="web-access-code" type="password" autoComplete="current-password" value={accessCode}
          onChange={event => setAccessCode(event.target.value)} disabled={checking} required />
        <button className="primary" type="submit" disabled={checking}>{checking ? '连接中…' : '进入工作台'}</button>
        {error && <p className="web-sign-in-error" role="alert">{error}</p>}
      </form>
    </main>
  );
}
