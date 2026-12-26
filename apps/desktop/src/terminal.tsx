import React, { useEffect, useMemo, useRef, useState } from 'react';
import { invoke, listen, requestId, isWeb } from './transport';
import { formatRpcError } from './errors';
import { rpc, type GitInfo, type Project, type TerminalExecResult } from './types';
import './terminal.css';

export type ShellKind = 'powershell' | 'cmd';

type TerminalSessionInfo = {
  session_id: string;
  shell: string;
  cwd: string;
};

type FallbackEntry = {
  id: string;
  command: string;
  stdout: string;
  stderr: string;
  exitCode: number;
  durationMs?: number;
};

type TerminalTab = {
  id: string;
  sessionId: string | null;
  shell: ShellKind;
  title: string;
  cwd: string;
  cwdRel: string;
  output: string;
  exited: boolean;
  exitCode?: number;
  fallbackEntries: FallbackEntry[];
  history: string[];
};

type Props = {
  open: boolean;
  ready: boolean;
  project: Project | null;
  height: number;
  maxHeight: number;
  initialCommand?: string;
  onConsumeInitialCommand?: () => void;
  onToggleExpand: () => void;
  onClosePanel: () => void;
  onDeployGit: () => Promise<void>;
  onGitInfo?: (info: GitInfo) => void;
  onProjectMutated?: () => Promise<void>;
  onNotice: (msg: string, isError?: boolean) => void;
};

type StyledSpan = {
  text: string;
  fg?: string;
  bg?: string;
  bold?: boolean;
  dim?: boolean;
  underline?: boolean;
};

const ANSI_16 = [
  '#1e1e1e', '#cd3131', '#0dbc79', '#e5e510', '#2472c8', '#bc3fbc', '#11a8cd', '#e5e5e5',
  '#666666', '#f14c4c', '#23d18b', '#f5f543', '#3b8eea', '#d670d6', '#29b8db', '#ffffff',
];

function xterm256Color(n: number): string {
  if (n < 16) return ANSI_16[n] || '#e5e5e5';
  if (n < 232) {
    const idx = n - 16;
    const r = Math.floor(idx / 36);
    const g = Math.floor((idx % 36) / 6);
    const b = idx % 6;
    const conv = (v: number) => (v === 0 ? 0 : 55 + v * 40);
    return `rgb(${conv(r)},${conv(g)},${conv(b)})`;
  }
  const gray = 8 + (n - 232) * 10;
  return `rgb(${gray},${gray},${gray})`;
}

type AnsiLine = StyledSpan[];

function parseAnsiScreen(raw: string): AnsiLine[] {
  const lines: string[] = [''];
  let curLine = 0;
  let curCol = 0;

  const ensureLine = (idx: number) => {
    while (lines.length <= idx) lines.push('');
  };

  const putChar = (ch: string) => {
    ensureLine(curLine);
    const line = lines[curLine];
    if (curCol >= line.length) {
      lines[curLine] = line + ' '.repeat(curCol - line.length) + ch;
    } else {
      lines[curLine] = line.slice(0, curCol) + ch + line.slice(curCol + 1);
    }
    curCol += 1;
  };

  // Keep SGR codes intact in a parallel pass or render per-line SGR directly:
  // First normalize OSC/CSI cursor movements while preserving SGR (\x1b[...m).
  let i = 0;
  while (i < raw.length) {
    const ch = raw[i];
    if (ch === '\x1b') {
      const next = raw[i + 1];
      if (next === ']') {
        // OSC sequence: \x1b] ... (\x07 or \x1b\\)
        let j = i + 2;
        while (j < raw.length) {
          if (raw[j] === '\x07') { j += 1; break; }
          if (raw[j] === '\x1b' && raw[j + 1] === '\\') { j += 2; break; }
          j += 1;
        }
        i = j;
        continue;
      }
      if (next === '[') {
        let j = i + 2;
        while (j < raw.length && !((raw.charCodeAt(j) >= 0x40 && raw.charCodeAt(j) <= 0x7e))) {
          j += 1;
        }
        const cmd = raw[j] || '';
        const params = raw.slice(i + 2, j);
        if (cmd === 'm') {
          // Preserve SGR sequence inline by keeping it in the line? No, for clean column tracking,
          // strip non-SGR CSI and handle clear/erase/cursor; for SGR we do a clean token pass below.
          i = j + 1;
          continue;
        }
        if (cmd === 'J') {
          if (params === '2' || params === '3' || params === '') {
            lines.length = 0;
            lines.push('');
            curLine = 0;
            curCol = 0;
          }
        } else if (cmd === 'K') {
          ensureLine(curLine);
          if (params === '' || params === '0') {
            lines[curLine] = lines[curLine].slice(0, curCol);
          } else if (params === '2') {
            lines[curLine] = '';
            curCol = 0;
          }
        } else if (cmd === 'H' || cmd === 'f') {
          if (!params || params === ';' || params === '1;1') {
            curLine = 0;
            curCol = 0;
          } else {
            const parts = params.split(';');
            const r = Math.max(1, parseInt(parts[0] || '1', 10) || 1);
            const c = Math.max(1, parseInt(parts[1] || '1', 10) || 1);
            curLine = Math.min(r - 1, lines.length + 20);
            curCol = c - 1;
            ensureLine(curLine);
          }
        } else if (cmd === 'G') {
          const c = Math.max(1, parseInt(params || '1', 10) || 1);
          curCol = c - 1;
        } else if (cmd === 'C') {
          const n = Math.max(1, parseInt(params || '1', 10) || 1);
          curCol += n;
        } else if (cmd === 'D') {
          const n = Math.max(1, parseInt(params || '1', 10) || 1);
          curCol = Math.max(0, curCol - n);
        }
        i = j + 1;
        continue;
      }
      i += 2;
      continue;
    }
    if (ch === '\r') {
      curCol = 0;
      i += 1;
      continue;
    }
    if (ch === '\n') {
      curLine += 1;
      curCol = 0;
      ensureLine(curLine);
      i += 1;
      continue;
    }
    if (ch === '\x08') {
      curCol = Math.max(0, curCol - 1);
      i += 1;
      continue;
    }
    if (ch === '\x07') {
      i += 1;
      continue;
    }
    putChar(ch);
    i += 1;
  }

  // Keep last 600 lines for snappy rendering
  const sliced = lines.length > 600 ? lines.slice(lines.length - 600) : lines;
  return sliced.map((l) => [{ text: l }]);
}

const isTauriRuntime = () =>
  typeof window !== 'undefined' &&
  '__TAURI_INTERNALS__' in window &&
  typeof (window as unknown as { __TAURI_INTERNALS__?: { convertFileSrc?: unknown } }).__TAURI_INTERNALS__?.convertFileSrc === 'function';

export default function TerminalDrawer({
  open,
  ready,
  project,
  height,
  maxHeight,
  initialCommand,
  onConsumeInitialCommand,
  onToggleExpand,
  onClosePanel,
  onDeployGit,
  onGitInfo,
  onProjectMutated,
  onNotice,
}: Props) {
  const [tabs, setTabs] = useState<TerminalTab[]>([]);
  const [activeTabId, setActiveTabId] = useState<string>('');
  const [newShell, setNewShell] = useState<ShellKind>('powershell');
  const [fallbackInput, setFallbackInput] = useState('');
  const [fallbackBusy, setFallbackBusy] = useState(false);
  const [historyIdx, setHistoryIdx] = useState(-1);

  const tabsRef = useRef<TerminalTab[]>([]);
  tabsRef.current = tabs;
  const activeTabIdRef = useRef<string>('');
  activeTabIdRef.current = activeTabId;

  const viewportRef = useRef<HTMLDivElement>(null);
  const fallbackInputRef = useRef<HTMLInputElement>(null);
  const shellCountersRef = useRef<{ powershell: number; cmd: number }>({ powershell: 0, cmd: 0 });
  const tauriMode = useMemo(() => isTauriRuntime(), []);

  const activeTab = tabs.find((t) => t.id === activeTabId) || tabs[0] || null;

  function calcGridSize(): { cols: number; rows: number } {
    const el = viewportRef.current;
    if (!el) return { cols: 100, rows: 14 };
    const cols = Math.max(40, Math.floor((el.clientWidth - 20) / 7.8));
    const rows = Math.max(6, Math.floor((el.clientHeight - 12) / 19));
    return { cols, rows };
  }

  async function spawnTerminal(shell: ShellKind) {
    shellCountersRef.current[shell] += 1;
    const num = shellCountersRef.current[shell];
    const title = isWeb ? `项目终端 ${num}` : shell === 'cmd' ? `CMD ${num}` : `PowerShell ${num}`;
    const cwd = project?.root || '';
    const tabId = requestId();

    if (tauriMode) {
      try {
        const { cols, rows } = calcGridSize();
        const info = await invoke<TerminalSessionInfo>('terminal_create', {
          shell,
          cwd: cwd || null,
          cols,
          rows,
        });
        const newTab: TerminalTab = {
          id: tabId,
          sessionId: info.session_id,
          shell,
          title,
          cwd: info.cwd,
          cwdRel: '',
          output: '',
          exited: false,
          fallbackEntries: [],
          history: [],
        };
        setTabs((prev) => [...prev, newTab]);
        setActiveTabId(tabId);
        setTimeout(() => viewportRef.current?.focus(), 0);
      } catch (err) {
        onNotice(formatRpcError(err), true);
      }
      return;
    }

    // Browser / Playwright fallback mode
    const newTab: TerminalTab = {
      id: tabId,
      sessionId: null,
      shell,
      title,
      cwd: cwd || '默认沙盒目录',
      cwdRel: '',
      output: '',
      exited: false,
      fallbackEntries: [],
      history: [],
    };
    setTabs((prev) => [...prev, newTab]);
    setActiveTabId(tabId);
    setTimeout(() => fallbackInputRef.current?.focus(), 0);
  }

  async function closeTab(tabId: string) {
    const target = tabsRef.current.find((t) => t.id === tabId);
    if (target?.sessionId && tauriMode) {
      void invoke('terminal_close', { sessionId: target.sessionId }).catch(() => {});
    }
    setTabs((prev) => {
      const next = prev.filter((t) => t.id !== tabId);
      if (activeTabIdRef.current === tabId) {
        setActiveTabId(next[next.length - 1]?.id || '');
      }
      return next;
    });
  }

  // Subscribe to real-time ConPTY events in Tauri
  useEffect(() => {
    if (!tauriMode) return;
    let disposed = false;
    const unlisteners: Array<() => void> = [];

    void listen<{ session_id: string; data: string }>('terminal-data', (ev) => {
      if (disposed) return;
      const { session_id, data } = ev.payload;
      setTabs((prev) =>
        prev.map((tab) => {
          if (tab.sessionId !== session_id) return tab;
          const combined = tab.output + data;
          const trimmed = combined.length > 120000 ? combined.slice(combined.length - 100000) : combined;
          return { ...tab, output: trimmed };
        })
      );
    }).then((u) => {
      if (disposed) u();
      else unlisteners.push(u);
    });

    void listen<{ session_id: string; exit_code: number }>('terminal-exit', (ev) => {
      if (disposed) return;
      const { session_id, exit_code } = ev.payload;
      setTabs((prev) =>
        prev.map((tab) =>
          tab.sessionId === session_id
            ? {
                ...tab,
                exited: true,
                exitCode: exit_code,
                output: `${tab.output}\r\n[进程已退出，代码 ${exit_code}]`,
              }
            : tab
        )
      );
    }).then((u) => {
      if (disposed) u();
      else unlisteners.push(u);
    });

    return () => {
      disposed = true;
      unlisteners.forEach((u) => u());
    };
  }, [tauriMode]);

  // Auto-create first terminal when drawer opens with no tabs
  useEffect(() => {
    if (open && tabsRef.current.length === 0) {
      void spawnTerminal(newShell);
    }
  }, [open]);

  // Handle initialCommand passed from AgentPanel (e.g. "git status")
  useEffect(() => {
    if (!open || !initialCommand) return;
    if (!tauriMode) {
      setFallbackInput(initialCommand);
      onConsumeInitialCommand?.();
      setTimeout(() => fallbackInputRef.current?.focus(), 0);
      return;
    }
    if (activeTab?.sessionId && !activeTab.exited) {
      void invoke('terminal_write', {
        sessionId: activeTab.sessionId,
        data: initialCommand,
      }).catch(() => {});
      onConsumeInitialCommand?.();
      setTimeout(() => viewportRef.current?.focus(), 0);
    }
  }, [open, initialCommand, activeTab?.sessionId]);

  // Resize active ConPTY when container resizes
  useEffect(() => {
    if (!open || !tauriMode || !activeTab?.sessionId) return;
    const el = viewportRef.current;
    if (!el) return;
    const syncSize = () => {
      const { cols, rows } = calcGridSize();
      void invoke('terminal_resize', {
        sessionId: activeTab.sessionId,
        cols,
        rows,
      }).catch(() => {});
    };
    syncSize();
    const obs = new ResizeObserver(syncSize);
    obs.observe(el);
    return () => obs.disconnect();
  }, [open, tauriMode, activeTab?.sessionId]);

  // Auto-scroll to bottom on output
  useEffect(() => {
    const el = viewportRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [activeTab?.output, activeTab?.fallbackEntries.length, activeTabId]);

  async function sendPtyData(data: string) {
    if (!activeTab?.sessionId || activeTab.exited) return;
    try {
      await invoke('terminal_write', { sessionId: activeTab.sessionId, data });
    } catch (err) {
      onNotice(formatRpcError(err), true);
    }
  }

  async function runQuickCommand(cmd: string, executeImmediately = true) {
    if (!activeTab) {
      await spawnTerminal(newShell);
      return;
    }
    if (tauriMode && activeTab.sessionId && !activeTab.exited) {
      await sendPtyData(executeImmediately ? `${cmd}\r` : cmd);
      viewportRef.current?.focus();
      return;
    }
    if (executeImmediately) {
      await execFallback(cmd);
    } else {
      setFallbackInput(cmd);
      fallbackInputRef.current?.focus();
    }
  }

  async function execFallback(cmdOverride?: string) {
    const raw = (cmdOverride ?? fallbackInput).trim();
    if (!raw || fallbackBusy || !ready || !activeTab) return;
    setFallbackBusy(true);
    if (cmdOverride === undefined) setFallbackInput('');
    setHistoryIdx(-1);

    const targetTabId = activeTab.id;
    setTabs((prev) =>
      prev.map((t) =>
        t.id === targetTabId
          ? {
              ...t,
              history: t.history[t.history.length - 1] === raw ? t.history : [...t.history.slice(-49), raw],
            }
          : t
      )
    );

    try {
      const res = await rpc<TerminalExecResult>('terminal.exec', {
        project_id: project?.project_id || '',
        command: raw,
        cwd_rel: activeTab.cwdRel,
      });
      if (res.cleared) {
        setTabs((prev) => prev.map((t) => (t.id === targetTabId ? { ...t, fallbackEntries: [] } : t)));
        return;
      }
      if (res.git_info && onGitInfo) onGitInfo(res.git_info);
      setTabs((prev) =>
        prev.map((t) =>
          t.id === targetTabId
            ? {
                ...t,
                cwd: res.cwd,
                cwdRel: res.cwd_rel || '',
                fallbackEntries: [
                  ...t.fallbackEntries.slice(-79),
                  {
                    id: requestId(),
                    command: raw,
                    stdout: res.stdout,
                    stderr: res.stderr,
                    exitCode: res.exit_code,
                    durationMs: res.duration_ms,
                  },
                ],
              }
            : t
        )
      );
      if (project && res.revision && res.revision !== project.revision && onProjectMutated) {
        await onProjectMutated();
      }
    } catch (error) {
      const msg = formatRpcError(error);
      setTabs((prev) =>
        prev.map((t) =>
          t.id === targetTabId
            ? {
                ...t,
                fallbackEntries: [
                  ...t.fallbackEntries.slice(-79),
                  {
                    id: requestId(),
                    command: raw,
                    stdout: '',
                    stderr: msg,
                    exitCode: 1,
                  },
                ],
              }
            : t
        )
      );
      onNotice(msg, true);
    } finally {
      setFallbackBusy(false);
      setTimeout(() => fallbackInputRef.current?.focus(), 0);
    }
  }

  function handleClear() {
    if (!activeTab) return;
    if (tauriMode && activeTab.sessionId && !activeTab.exited) {
      setTabs((prev) => prev.map((t) => (t.id === activeTab.id ? { ...t, output: '' } : t)));
      void sendPtyData(activeTab.shell === 'cmd' ? 'cls\r' : 'Clear-Host\r');
    } else {
      setTabs((prev) =>
        prev.map((t) => (t.id === activeTab.id ? { ...t, fallbackEntries: [], output: '' } : t))
      );
    }
  }

  function handlePtyKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    if (!tauriMode || !activeTab?.sessionId || activeTab.exited) return;
    if (e.nativeEvent.isComposing) return;

    if (e.ctrlKey && !e.altKey) {
      const k = e.key.toLowerCase();
      if (k === 'c') {
        const sel = window.getSelection()?.toString();
        if (sel) return; // Allow Ctrl+C copy when text is selected
        e.preventDefault();
        void sendPtyData('\x03');
        return;
      }
      if (k === 'd') {
        e.preventDefault();
        void sendPtyData('\x04');
        return;
      }
      if (k === 'l') {
        e.preventDefault();
        handleClear();
        return;
      }
      if (k === 'v') {
        return; // Let onPaste handle Ctrl+V
      }
    }

    const keyMap: Record<string, string> = {
      Enter: '\r',
      Backspace: '\x7f',
      Tab: '\t',
      Escape: '\x1b',
      ArrowUp: '\x1b[A',
      ArrowDown: '\x1b[B',
      ArrowRight: '\x1b[C',
      ArrowLeft: '\x1b[D',
      Home: '\x1b[H',
      End: '\x1b[F',
      Delete: '\x1b[3~',
    };
    const mapped = keyMap[e.key];
    if (mapped) {
      e.preventDefault();
      void sendPtyData(mapped);
      return;
    }

    if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      void sendPtyData(e.key);
    }
  }

  const parsedLines = useMemo(() => {
    if (!tauriMode || !activeTab) return [];
    return parseAnsiScreen(activeTab.output);
  }, [tauriMode, activeTab?.output]);

  if (!open) return null;

  return (
    <section
      className="terminal-drawer"
      aria-label="项目内置终端"
      style={{ height: `${height}px`, flex: `0 0 ${height}px` }}
    >
      <div className="terminal-bar">
        <div className="terminal-bar-row terminal-bar-row-1">
          <div className="terminal-tabs-group">
            <div className="terminal-tabs" role="tablist" aria-label="终端会话列表">
              {tabs.map((tab) => {
                const isActive = tab.id === activeTab?.id;
                return (
                  <div
                    key={tab.id}
                    className={`terminal-tab${isActive ? ' active' : ''}`}
                    role="tab"
                    aria-selected={isActive}
                  >
                    <button
                      type="button"
                      className="terminal-tab-btn"
                      onClick={() => {
                        setActiveTabId(tab.id);
                        setTimeout(() => {
                          if (tauriMode) viewportRef.current?.focus();
                          else fallbackInputRef.current?.focus();
                        }, 0);
                      }}
                    >
                      <span className={`shell-tag ${tab.shell}`}>
                        {isWeb ? 'WEB' : tab.shell === 'cmd' ? 'CMD' : 'PS'}
                      </span>
                      <span>{tab.title}</span>
                    </button>
                    <button
                      type="button"
                      className="terminal-tab-close"
                      aria-label={`关闭 ${tab.title}`}
                      title={`关闭 ${tab.title}`}
                      onClick={() => void closeTab(tab.id)}
                    >
                      ×
                    </button>
                  </div>
                );
              })}
            </div>
            <div className="terminal-new-group">
              {!isWeb && <select
                aria-label="选择终端类型"
                className="terminal-shell-select"
                value={newShell}
                onChange={(e) => setNewShell(e.target.value as ShellKind)}
              >
                <option value="powershell">PowerShell</option>
                <option value="cmd">CMD</option>
              </select>}
              <button
                type="button"
                className="terminal-ghost-btn tonal"
                title={isWeb ? '新建项目终端' : `新建 ${newShell === 'cmd' ? 'CMD' : 'PowerShell'} 终端`}
                onClick={() => void spawnTerminal(newShell)}
              >
                <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                </svg>
                <span>＋新建终端</span>
              </button>
            </div>
            <span className="terminal-cwd" title={activeTab?.cwd || project?.root || '默认目录'}>
              <svg width="11" height="11" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M2 4.5h4.2l1.3 1.5H14v6.5a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-8z" stroke="currentColor" strokeWidth="1.35" strokeLinejoin="round" />
              </svg>
              <span className="terminal-cwd-text">{activeTab?.cwd || project?.root || '默认目录'}</span>
            </span>
          </div>

          <div className="terminal-window-actions">
            <button
              type="button"
              className="terminal-ghost-btn"
              title="在最大高度与默认高度之间切换"
              onClick={onToggleExpand}
            >
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                {height >= maxHeight - 16 ? (
                  <path d="M4.5 10l3.5-3.5L11.5 10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                ) : (
                  <path d="M4.5 6L8 9.5 11.5 6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                )}
              </svg>
              <span>{height >= maxHeight - 16 ? '还原' : '展开'}</span>
            </button>
            <button type="button" className="terminal-ghost-btn" onClick={handleClear}>
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M3 4.5h10M6 4.5V3h4v1.5M5 4.5l.6 8.5h4.8l.6-8.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span>清空</span>
            </button>
            <button type="button" className="terminal-ghost-btn" onClick={onClosePanel}>
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
              <span>收起</span>
            </button>
          </div>
        </div>

        <div className="terminal-bar-row terminal-bar-row-2">
          <div className="terminal-quick-cmds">
            <button
              type="button"
              className="terminal-ghost-btn tonal"
              disabled={!project || !ready}
              onClick={() => void onDeployGit()}
            >
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M8 11V3.5M5 6.5L8 3.5l3 3M3 12.5h10" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span>一键部署Git</span>
            </button>
            <button
              type="button"
              className="terminal-cmd-pill"
              disabled={!ready}
              onClick={() => void runQuickCommand('git status')}
            >
              git status
            </button>
            <button
              type="button"
              className="terminal-cmd-pill"
              disabled={!ready}
              onClick={() => void runQuickCommand('git add .')}
            >
              git add .
            </button>
            <button
              type="button"
              className="terminal-cmd-pill"
              disabled={!ready}
              onClick={() => void runQuickCommand('git commit -m "chore: update"', false)}
            >
              git commit
            </button>
            <button
              type="button"
              className="terminal-cmd-pill"
              disabled={!ready}
              onClick={() => void runQuickCommand('git log --oneline -n 5')}
            >
              git log
            </button>
            <button
              type="button"
              className="terminal-cmd-pill"
              disabled={!ready}
              onClick={() => void runQuickCommand('git diff')}
            >
              git diff
            </button>
          </div>
          <span
            className="terminal-hint"
            title={isWeb ? '支持项目目录浏览和常用本地 Git 命令。' : '这是你本机的系统终端，由你自己操作；智能体不会在此执行命令，其文件修改必须经 Diff 确认。'}
          >
            <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 2L3 4.2v3.6c0 3.2 2.1 5.6 5 6.4 2.9-.8 5-3.2 5-6.4V4.2L8 2z" stroke="currentColor" strokeWidth="1.35" strokeLinejoin="round" />
              <path d="M5.8 8.1l1.5 1.5 3-3.1" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span>{isWeb ? '项目终端 · 支持常用 Git 指令' : '系统终端 · AI 不会在此执行命令'}</span>
          </span>
        </div>
      </div>

      {tauriMode ? (
        <div
          ref={viewportRef}
          className="terminal-output terminal-pty-viewport"
          tabIndex={0}
          aria-label="实时交互终端"
          onClick={() => viewportRef.current?.focus()}
          onKeyDown={handlePtyKeyDown}
          onPaste={(e) => {
            if (!activeTab?.sessionId || activeTab.exited) return;
            const text = e.clipboardData.getData('text');
            if (text) {
              e.preventDefault();
              void sendPtyData(text);
            }
          }}
          onCompositionEnd={(e) => {
            if (e.data) void sendPtyData(e.data);
          }}
        >
          {!activeTab ? (
            <div className="terminal-welcome">点击「＋新建终端」启动 PowerShell 或 CMD（系统终端，AI 不会在此执行命令）</div>
          ) : parsedLines.length === 0 ? (
            <div className="terminal-welcome">正在启动 {activeTab.title}…</div>
          ) : (
            <pre className="terminal-pty-lines">
              {parsedLines.map((spans, idx) => (
                <div key={idx} className="terminal-pty-line">
                  {spans.map((s, si) => (
                    <span key={si}>{s.text || '\u00a0'}</span>
                  ))}
                </div>
              ))}
            </pre>
          )}
        </div>
      ) : (
        <>
          <div ref={viewportRef} className="terminal-output">
            {!activeTab || activeTab.fallbackEntries.length === 0 ? (
              <div className="terminal-welcome">
                {activeTab ? `${activeTab.title} 已就绪` : '终端已就绪'}
              </div>
            ) : (
              activeTab.fallbackEntries.map((entry) => (
                <div key={entry.id} className="terminal-entry">
                  <div className="terminal-cmd-line">
                    <span className="terminal-prompt">
                      {isWeb ? 'WEB>' : activeTab.shell === 'cmd' ? 'CMD>' : 'PS>'}
                    </span>
                    <code>{entry.command}</code>
                    <span className={`terminal-rc ${entry.exitCode === 0 ? 'ok' : 'err'}`}>
                      exit {entry.exitCode}
                      {entry.durationMs !== undefined ? ` · ${entry.durationMs}ms` : ''}
                    </span>
                  </div>
                  {entry.stdout && <pre className="terminal-stdout">{entry.stdout}</pre>}
                  {entry.stderr && <pre className="terminal-stderr">{entry.stderr}</pre>}
                </div>
              ))
            )}
          </div>
          <div className="terminal-input-row">
            <span className="terminal-prompt">
              {isWeb ? `${activeTab?.cwdRel || 'WEB'}>` : activeTab?.shell === 'cmd'
                ? `${activeTab.cwdRel || 'CMD'}>`
                : activeTab?.cwdRel
                ? `PS ${activeTab.cwdRel}>`
                : 'PS>'}
            </span>
            <input
              ref={fallbackInputRef}
              aria-label="终端命令输入"
              disabled={fallbackBusy || !ready || !activeTab}
              value={fallbackInput}
              placeholder="输入命令后按 Enter 执行"
              onChange={(e) => setFallbackInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  void execFallback();
                } else if (e.key === 'ArrowUp' && activeTab && activeTab.history.length > 0) {
                  e.preventDefault();
                  const nextIdx =
                    historyIdx < 0 ? activeTab.history.length - 1 : Math.max(0, historyIdx - 1);
                  setHistoryIdx(nextIdx);
                  setFallbackInput(activeTab.history[nextIdx]);
                } else if (e.key === 'ArrowDown' && activeTab && historyIdx >= 0) {
                  e.preventDefault();
                  const nextIdx = historyIdx + 1;
                  if (nextIdx >= activeTab.history.length) {
                    setHistoryIdx(-1);
                    setFallbackInput('');
                  } else {
                    setHistoryIdx(nextIdx);
                    setFallbackInput(activeTab.history[nextIdx]);
                  }
                }
              }}
            />
            <button
              type="button"
              className="mini-btn primary"
              disabled={fallbackBusy || !ready || !fallbackInput.trim() || !activeTab}
              onClick={() => void execFallback()}
            >
              {fallbackBusy ? '运行中…' : '运行'}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
