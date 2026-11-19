import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import * as monaco from 'monaco-editor';
import editorWorker from 'monaco-editor/editor/editor.worker.js?worker';
import htmlWorker from 'monaco-editor/language/html/html.worker.js?worker';
import cssWorker from 'monaco-editor/language/css/css.worker.js?worker';
import jsonWorker from 'monaco-editor/language/json/json.worker.js?worker';
import tsWorker from 'monaco-editor/language/typescript/ts.worker.js?worker';
import './style.css';
import AgentPanel, { type ProposalDiffItem } from './agent';
import ProjectExplorer from './explorer';
import { formatRpcError } from './errors';
import { RoleAvatar, getRoleTheme } from './role_icons';
import {
  rpc,
  type CurriculumInfo,
  type Draft,
  type ExternalToolsConfig,
  type FileData,
  type FileItem,
  type GitInfo,
  type GitSetupResult,
  type HistoryEvent,
  type LivePreviewInfo,
  type Project,
  type Provider,
  type RestoreDiff,
  type Snapshot,
  type TerminalExecResult,
} from './types';

type TerminalEntry = {
  id: string;
  cwd: string;
  command: string;
  stdout: string;
  stderr: string;
  exitCode: number;
  durationMs?: number;
};

type ThemeMode = 'system' | 'light' | 'dark';
const THEME_KEY = 'fla.theme';

function readThemeMode(): ThemeMode {
  try {
    const v = localStorage.getItem(THEME_KEY);
    if (v === 'light' || v === 'dark' || v === 'system') return v;
  } catch {}
  return 'system';
}

let monacoThemesDefined = false;
function ensureMonacoThemes() {
  if (monacoThemesDefined) return;
  monacoThemesDefined = true;
  monaco.editor.defineTheme('fla-light', {
    base: 'vs',
    inherit: true,
    rules: [],
    colors: {
      'editor.background': '#ffffff',
      'editor.lineHighlightBackground': '#f5f7ff',
      'editorCursor.foreground': '#335cff',
      'editor.selectionBackground': '#335cff26',
      'editorLineNumber.foreground': '#8b95b5',
      'editorLineNumber.activeForeground': '#335cff',
      'diffEditor.removedLineBackground': '#ef444420',
      'diffEditor.removedTextBackground': '#dc26263d',
      'diffEditor.removedTextBorder': '#ef444466',
      'diffEditorGutter.removedLineBackground': '#ef444433',
      'diffEditorOverview.removedForeground': '#dc2626cc',
      'diffEditor.insertedLineBackground': '#2563eb1e',
      'diffEditor.insertedTextBackground': '#2563eb42',
      'diffEditor.insertedTextBorder': '#2563eb66',
      'diffEditorGutter.insertedLineBackground': '#2563eb30',
      'diffEditorOverview.insertedForeground': '#2563ebcc',
    },
  });
  monaco.editor.defineTheme('fla-dark', {
    base: 'vs-dark',
    inherit: true,
    rules: [],
    colors: {
      'editor.background': '#171421',
      'editor.foreground': '#efebfc',
      'editor.lineHighlightBackground': '#221d30',
      'editorCursor.foreground': '#b5a3ff',
      'editor.selectionBackground': '#b5a3ff33',
      'editorLineNumber.foreground': '#726991',
      'editorLineNumber.activeForeground': '#b5a3ff',
      'diffEditor.removedLineBackground': '#f8717126',
      'diffEditor.removedTextBackground': '#ef444454',
      'diffEditor.removedTextBorder': '#f8717170',
      'diffEditorGutter.removedLineBackground': '#f871713b',
      'diffEditorOverview.removedForeground': '#f87171cc',
      'diffEditor.insertedLineBackground': '#3b82f62b',
      'diffEditor.insertedTextBackground': '#60a5fa57',
      'diffEditor.insertedTextBorder': '#60a5fa75',
      'diffEditorGutter.insertedLineBackground': '#3b82f645',
      'diffEditorOverview.insertedForeground': '#60a5facc',
    },
  });
}

function AppLogo({ dark }: { dark: boolean }) {
  const bg = dark ? '#171421' : '#F5F7FF';
  const fg = dark ? '#B5A3FF' : '#335CFF';
  const clipId = dark ? 'fla_logo_dark' : 'fla_logo_light';
  return (
    <svg width="26" height="26" viewBox="0 0 512 512" fill="none" xmlns="http://www.w3.org/2000/svg">
      <g clipPath={`url(#${clipId})`}>
        <path
          d="M432 0H80C35.8172 0 0 35.8172 0 80V432C0 476.183 35.8172 512 80 512H432C476.183 512 512 476.183 512 432V80C512 35.8172 476.183 0 432 0Z"
          fill={bg}
        />
        <path
          d="M41 256H71L128 346H98L41 256ZM41 256L98 166H111L54 256H41ZM58 256L115 166H128L71 256H58Z"
          fill={fg}
        />
        <path d="M212 166H239L165 346H138L212 166Z" fill={fg} />
        <path d="M363 166H395L471 256L395 346H363L439 256L363 166Z" fill={fg} />
      </g>
      <path
        d="M289 330C277.533 330 268.467 327.067 261.8 321.2C255.267 315.2 252 307.067 252 296.8C252 286.4 255.467 278.267 262.4 272.4C269.467 266.4 279.133 263.4 291.4 263.4H322V253.2C322 247.2 320.133 242.533 316.4 239.2C312.667 235.867 307.4 234.2 300.6 234.2C294.6 234.2 289.6 235.533 285.6 238.2C281.6 240.733 279.267 244.133 278.6 248.4H257.4C258.6 238.533 263.133 230.667 271 224.8C279 218.933 289.067 216 301.2 216C314.267 216 324.6 219.333 332.2 226C339.8 232.533 343.6 241.467 343.6 252.8V328H322.6V307.8H319L322.6 303.8C322.6 311.8 319.533 318.2 313.4 323C307.267 327.667 299.133 330 289 330ZM295.4 313.4C303.133 313.4 309.467 311.467 314.4 307.6C319.467 303.6 322 298.533 322 292.4V278H291.8C286.2 278 281.733 279.533 278.4 282.6C275.2 285.667 273.6 289.867 273.6 295.2C273.6 300.8 275.533 305.267 279.4 308.6C283.267 311.8 288.6 313.4 295.4 313.4Z"
        fill={fg}
      />
      <defs>
        <clipPath id={clipId}>
          <rect width="512" height="512" fill="white" />
        </clipPath>
      </defs>
    </svg>
  );
}

self.MonacoEnvironment = {
  getWorker(_id: string, label: string) {
    if (label === 'html') return new htmlWorker();
    if (label === 'css') return new cssWorker();
    if (label === 'json') return new jsonWorker();
    if (['typescript', 'javascript'].includes(label)) return new tsWorker();
    return new editorWorker();
  },
};

function eventLabel(kind: string) {
  return (
    ({
      'backend.started': '本地后台已启动',
      'project.created': '项目已创建',
      'project.opened': '项目已打开',
      'project.closed': '项目已关闭',
      'project.derived': '已派生独立项目副本',
      'project.changed': '项目修改已保存',
      'snapshot.created': '快照已创建',
      'operation.recovered': '已恢复未完成的写入',
      'preview.captured': '浏览器检查已完成',
      'project.exported': '静态站点已导出',
      'provider.configured': '模型设置已保存',
      'run.evidence': '已记录智能体证据',
      'run.completed': '智能体任务已完成',
      'run.failed': '智能体任务已阻断/失败',
      'run.cancelled': '智能体任务已取消',
    } as Record<string, string>)[kind] || '操作已记录'
  );
}

function language(path: string) {
  const ext = path.split('.').pop()?.toLowerCase();
  return (
    ({
      html: 'html',
      htm: 'html',
      css: 'css',
      js: 'javascript',
      json: 'json',
      md: 'markdown',
    } as Record<string, string>)[ext || ''] || 'plaintext'
  );
}

function resolveDiffPair(input: { before?: string; after?: string; diff?: string }): { before: string; after: string } {
  if (input.before !== undefined || input.after !== undefined) {
    return { before: input.before ?? '', after: input.after ?? '' };
  }
  const raw = input.diff || '';
  if (!raw.trim()) return { before: '', after: '' };
  const beforeLines: string[] = [];
  const afterLines: string[] = [];
  let inHunk = false;
  for (const line of raw.split(/\r?\n/)) {
    if (line.startsWith('@@')) {
      inHunk = true;
      continue;
    }
    if (!inHunk) continue;
    if (line.startsWith('\\')) continue;
    if (line.startsWith('-')) {
      beforeLines.push(line.slice(1));
    } else if (line.startsWith('+')) {
      afterLines.push(line.slice(1));
    } else if (line.startsWith(' ')) {
      beforeLines.push(line.slice(1));
      afterLines.push(line.slice(1));
    }
  }
  return { before: beforeLines.join('\n'), after: afterLines.join('\n') };
}

function DiffViewer({
  before,
  after,
  diffFallback,
  path = '',
  kind,
  binary = false,
  leftTitle = '原代码',
  rightTitle = 'Diff 差异',
}: {
  before?: string;
  after?: string;
  diffFallback?: string;
  path?: string;
  kind?: string;
  binary?: boolean;
  leftTitle?: string;
  rightTitle?: string;
}) {
  const leftRef = useRef<HTMLDivElement>(null);
  const rightRef = useRef<HTMLDivElement>(null);
  const resolved = useMemo(
    () => resolveDiffPair({ before, after, diff: diffFallback }),
    [before, after, diffFallback]
  );
  const lang = useMemo(() => language(path), [path]);
  const [stats, setStats] = useState<{ removed: number; added: number }>({ removed: 0, added: 0 });

  const beforeLineCount = useMemo(
    () => (resolved.before ? resolved.before.replace(/\n$/, '').split('\n').length : 0),
    [resolved.before]
  );

  useEffect(() => {
    if (binary) {
      setStats({ removed: 0, added: 0 });
      return;
    }
    ensureMonacoThemes();
    let leftView: monaco.editor.IStandaloneCodeEditor | null = null;
    let leftModel: monaco.editor.ITextModel | null = null;
    let diffView: monaco.editor.IStandaloneDiffEditor | null = null;
    let originalModel: monaco.editor.ITextModel | null = null;
    let modifiedModel: monaco.editor.ITextModel | null = null;
    const disposables: monaco.IDisposable[] = [];
    let syncingScroll = false;

    if (leftRef.current && !(kind === 'create' && !resolved.before)) {
      leftModel = monaco.editor.createModel(resolved.before, lang);
      leftView = monaco.editor.create(leftRef.current, {
        model: leftModel,
        automaticLayout: true,
        readOnly: true,
        minimap: { enabled: false },
        fontSize: 13,
        wordWrap: 'on',
        scrollBeyondLastLine: false,
      });
    }

    if (rightRef.current) {
      diffView = monaco.editor.createDiffEditor(rightRef.current, {
        automaticLayout: true,
        readOnly: true,
        originalEditable: false,
        renderSideBySide: false,
        useInlineViewWhenSpaceIsLimited: true,
        renderIndicators: true,
        renderMarginRevertIcon: false,
        minimap: { enabled: false },
        fontSize: 13,
        diffWordWrap: 'on',
        scrollBeyondLastLine: false,
        hideUnchangedRegions: { enabled: false },
      });
      originalModel = monaco.editor.createModel(resolved.before, lang);
      modifiedModel = monaco.editor.createModel(resolved.after, lang);
      diffView.setModel({ original: originalModel, modified: modifiedModel });

      const syncStats = () => {
        const changes = diffView?.getLineChanges() || [];
        let removed = 0;
        let added = 0;
        for (const ch of changes) {
          if (ch.originalEndLineNumber > 0) {
            removed += ch.originalEndLineNumber - ch.originalStartLineNumber + 1;
          }
          if (ch.modifiedEndLineNumber > 0) {
            added += ch.modifiedEndLineNumber - ch.modifiedStartLineNumber + 1;
          }
        }
        setStats({ removed, added });
      };
      syncStats();
      disposables.push(diffView.onDidUpdateDiff(syncStats));

      const modEditor = diffView.getModifiedEditor();
      if (leftView) {
        const lv = leftView;
        disposables.push(
          lv.onDidScrollChange((e) => {
            if (!e.scrollTopChanged || syncingScroll) return;
            syncingScroll = true;
            try {
              modEditor.setScrollTop(e.scrollTop);
            } finally {
              syncingScroll = false;
            }
          })
        );
        disposables.push(
          modEditor.onDidScrollChange((e) => {
            if (!e.scrollTopChanged || syncingScroll) return;
            syncingScroll = true;
            try {
              lv.setScrollTop(e.scrollTop);
            } finally {
              syncingScroll = false;
            }
          })
        );
      }
    }

    return () => {
      for (const d of disposables) d.dispose();
      diffView?.dispose();
      originalModel?.dispose();
      modifiedModel?.dispose();
      leftView?.dispose();
      leftModel?.dispose();
    };
  }, [resolved.before, resolved.after, lang, kind, binary]);

  return (
    <div className="sbs-diff-shell" role="region" aria-label="原代码与Diff差异左右对比">
      <div className="sbs-diff-col">
        <div className="sbs-diff-head">
          <div className="sbs-diff-head-left">
            <strong>{leftTitle}</strong>
            <span className="muted">
              {kind === 'create' && !resolved.before ? '新建文件' : `共 ${beforeLineCount} 行`}
            </span>
          </div>
          {path && <code className="sbs-diff-path">{path}</code>}
        </div>
        <div className="sbs-diff-body">
          {binary ? (
            <div className="compact-empty">二进制媒体资源，不支持文本原代码展示。</div>
          ) : kind === 'create' && !resolved.before ? (
            <div className="compact-empty">（新建文件，原项目中尚无此文件代码）</div>
          ) : (
            <div ref={leftRef} className="sbs-monaco-pane" />
          )}
        </div>
      </div>

      <div className="sbs-diff-col sbs-diff-right">
        <div className="sbs-diff-head">
          <div className="sbs-diff-head-left">
            <strong>{rightTitle}</strong>
            {!binary && (
              <>
                <span className="diff-stat-pill diff-del" title="红色高亮显示删除或修改前的原行">
                  -{stats.removed} 删除（红）
                </span>
                <span className="diff-stat-pill diff-add" title="蓝色高亮显示新增或修改后的新行">
                  +{stats.added} 新增（蓝）
                </span>
              </>
            )}
          </div>
          {!binary && resolved.before === resolved.after && <span className="badge">内容无差异</span>}
        </div>
        <div className="sbs-diff-body">
          {binary ? (
            <div className="compact-empty">二进制媒体资源，已按哈希比对变更。</div>
          ) : (
            <div ref={rightRef} className="sbs-monaco-pane sbs-diff-monaco" />
          )}
        </div>
      </div>
    </div>
  );
}

const LEFT_WIDTH_KEY = 'workbench:left_width';
const RIGHT_WIDTH_KEY = 'workbench:right_width';
const LEFT_VISIBLE_KEY = 'workbench:left_visible';
const RIGHT_VISIBLE_KEY = 'workbench:right_visible';
const CODE_RATIO_KEY = 'workbench:code_ratio';
const TERMINAL_HEIGHT_KEY = 'workbench:terminal_height';

const DEFAULT_LEFT_WIDTH = 236;
const MIN_LEFT_WIDTH = 180;
const MAX_LEFT_WIDTH = 520;
const DEFAULT_RIGHT_WIDTH = 416;
const MIN_RIGHT_WIDTH = 280;
const MAX_RIGHT_WIDTH = 640;
const MIN_CENTER_WIDTH = 280;
const DEFAULT_CODE_RATIO = 52;
const MIN_CODE_RATIO = 25;
const MAX_CODE_RATIO = 75;
const DEFAULT_TERMINAL_HEIGHT = 220;
const MIN_TERMINAL_HEIGHT = 120;
const MAX_TERMINAL_HEIGHT = 560;
const MIN_CENTER_TOP_HEIGHT = 150;
const GRID_FIXED_CHROME = 32; // 16px horizontal padding + two 8px resizers

function clampNumber(value: number, min: number, max: number): number {
  if (max < min) return min;
  return Math.min(max, Math.max(min, value));
}

function readStoredNumber(key: string, fallback: number, min: number, max: number): number {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return fallback;
    const num = Number(raw);
    if (!Number.isFinite(num)) return fallback;
    return clampNumber(Math.round(num), min, max);
  } catch {
    return fallback;
  }
}

function writeStoredNumber(key: string, value: number) {
  try {
    localStorage.setItem(key, String(Math.round(value)));
  } catch {}
}

function readStoredBool(key: string, fallback: boolean): boolean {
  try {
    const raw = localStorage.getItem(key);
    if (raw === '1' || raw === 'true') return true;
    if (raw === '0' || raw === 'false') return false;
    return fallback;
  } catch {
    return fallback;
  }
}

function writeStoredBool(key: string, value: boolean) {
  try {
    localStorage.setItem(key, value ? '1' : '0');
  } catch {}
}

function maxPaneWidth(kind: 'left' | 'right', otherWidth: number, gridWidth: number): number {
  const cap = kind === 'left' ? MAX_LEFT_WIDTH : MAX_RIGHT_WIDTH;
  return Math.min(cap, gridWidth - otherWidth - MIN_CENTER_WIDTH - GRID_FIXED_CHROME);
}

function clampPanePair(left: number, right: number, gridWidth: number): { left: number; right: number } {
  if (gridWidth <= 0) return { left, right };
  const maxTotalSides = gridWidth - MIN_CENTER_WIDTH - GRID_FIXED_CHROME;
  const excess = left + right - maxTotalSides;
  if (excess <= 0) return { left, right };
  const leftSlack = Math.max(0, left - MIN_LEFT_WIDTH);
  const rightSlack = Math.max(0, right - MIN_RIGHT_WIDTH);
  const totalSlack = leftSlack + rightSlack;
  if (totalSlack <= 0) return { left, right };
  const take = Math.min(excess, totalSlack);
  const takeRight = Math.min(rightSlack, Math.round((take * rightSlack) / totalSlack));
  const takeLeft = Math.min(leftSlack, take - takeRight);
  const rem = take - takeRight - takeLeft;
  const extraRight = Math.min(rightSlack - takeRight, rem);
  const extraLeft = rem - extraRight;
  return {
    left: left - takeLeft - extraLeft,
    right: right - takeRight - extraRight,
  };
}

function maxTerminalHeight(centerHeight: number): number {
  if (centerHeight <= 0) return MAX_TERMINAL_HEIGHT;
  return Math.max(MIN_TERMINAL_HEIGHT, Math.min(MAX_TERMINAL_HEIGHT, centerHeight - MIN_CENTER_TOP_HEIGHT));
}

type DragSession =
  | { kind: 'left'; startX: number; startVal: number; fixedOther: number; latest: number }
  | { kind: 'right'; startX: number; startVal: number; fixedOther: number; latest: number }
  | { kind: 'center'; startX: number; startVal: number; splitWidth: number; latest: number }
  | { kind: 'terminal'; startY: number; startVal: number; maxVal: number; latest: number };

function Workbench() {
  const editBox = useRef<HTMLDivElement>(null);
  const ideGridRef = useRef<HTMLDivElement>(null);
  const centerPaneRef = useRef<HTMLElement>(null);
  const centerSplitRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<DragSession | null>(null);
  const terminalPrevHeightRef = useRef<number>(DEFAULT_TERMINAL_HEIGHT);
  const editor = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);
  const fileRef = useRef<FileData | null>(null);
  const projectRef = useRef<Project | null>(null);
  const busyRef = useRef(false);
  const baseRef = useRef('');
  const pending = useRef('');
  const modalRef = useRef<HTMLElement | null>(null);
  const lastFocusedRef = useRef<HTMLElement | null>(null);
  const cursor = useRef(0);
  const databaseId = useRef('');
  const syncing = useRef(false);
  const syncAgain = useRef(false);
  const syncFn = useRef<() => Promise<void>>(async () => {});

  const [project, setProject] = useState<Project | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [file, setFile] = useState<FileData | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [notice, setNotice] = useState('正在连接本地智能体后台并装配知识库…');
  const [failure, setFailure] = useState(false);

  const [curriculum, setCurriculum] = useState<CurriculumInfo | null>(null);
  const [selectedAssignmentId, setSelectedAssignmentId] = useState('P01');
  const [selectedRoleId, setSelectedRoleId] = useState('environment');

  const [viewMode, setViewMode] = useState<'code' | 'split' | 'preview'>('split');
  const [themeMode, setThemeMode] = useState<ThemeMode>(readThemeMode);
  const [systemDark, setSystemDark] = useState<boolean>(
    () => typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-color-scheme: dark)').matches)
  );
  const effectiveTheme: 'light' | 'dark' =
    themeMode === 'system' ? (systemDark ? 'dark' : 'light') : themeMode;
  const [isMaximized, setIsMaximized] = useState(false);
  const [showExplorer, setShowExplorer] = useState<boolean>(() => readStoredBool(LEFT_VISIBLE_KEY, true));
  const [showAgent, setShowAgent] = useState<boolean>(() => readStoredBool(RIGHT_VISIBLE_KEY, true));
  const [paneWidths, setPaneWidths] = useState<{ left: number; right: number }>(() => ({
    left: readStoredNumber(LEFT_WIDTH_KEY, DEFAULT_LEFT_WIDTH, MIN_LEFT_WIDTH, MAX_LEFT_WIDTH),
    right: readStoredNumber(RIGHT_WIDTH_KEY, DEFAULT_RIGHT_WIDTH, MIN_RIGHT_WIDTH, MAX_RIGHT_WIDTH),
  }));
  const [codeRatio, setCodeRatio] = useState(() =>
    readStoredNumber(CODE_RATIO_KEY, DEFAULT_CODE_RATIO, MIN_CODE_RATIO, MAX_CODE_RATIO)
  );
  const [terminalHeight, setTerminalHeight] = useState(() =>
    readStoredNumber(TERMINAL_HEIGHT_KEY, DEFAULT_TERMINAL_HEIGHT, MIN_TERMINAL_HEIGHT, MAX_TERMINAL_HEIGHT)
  );
  const [resizing, setResizing] = useState<'left' | 'right' | 'center' | 'terminal' | null>(null);
  const [livePreview, setLivePreview] = useState<LivePreviewInfo | null>(null);
  const [previewEntry, setPreviewEntry] = useState('index.html');
  const [previewNonce, setPreviewNonce] = useState(1);
  const [vpWidth, setVpWidth] = useState<number>(0);

  const [toolsCfg, setToolsCfg] = useState<ExternalToolsConfig>({
    editor_preset: 'auto',
    editor_path: '',
    preview_mode: 'split',
    browser_path: '',
    sandbox_root: '',
    effective_sandbox_root: '',
    detected: { vscode: '', cursor: '', notepad: '' },
  });

  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [events, setEvents] = useState<HistoryEvent[]>([]);
  const [conflict, setConflict] = useState(false);
  const [externalDiff, setExternalDiff] = useState<{ before: string; after: string; path?: string } | null>(null);
  const [restore, setRestore] = useState<RestoreDiff | null>(null);
  const [restoreIdx, setRestoreIdx] = useState(0);
  const [proposalDiff, setProposalDiff] = useState<{ items: ProposalDiffItem[]; idx: number } | null>(null);

  const [dialog, setDialog] = useState<'create' | 'file' | 'settings' | 'derive' | 'snapshots' | 'roles' | null>(null);
  const [settingsTab, setSettingsTab] = useState<'model' | 'tools' | 'appearance'>('model');
  const [snapshotTab, setSnapshotTab] = useState<'snaps' | 'events'>('snaps');
  const [snapPage, setSnapPage] = useState(0);
  const [eventPage, setEventPage] = useState(0);
  const [roleFilter, setRoleFilter] = useState<'all' | 'chapter_lead' | 'collaborator'>('all');
  const [rolePage, setRolePage] = useState(0);

  const [projectName, setProjectName] = useState('我的前端项目');
  const [parent, setParent] = useState<{ token: string; display_path: string } | null>(null);
  const [newPath, setNewPath] = useState('new-page.html');
  const [provider, setProvider] = useState<Provider>({
    base_url: '',
    model: '',
    native_schema: true,
    secret_configured: false,
    capabilities: {},
  });
  const [secret, setSecret] = useState('');
  const [clearSecret, setClearSecret] = useState(false);
  const [providerResult, setProviderResult] = useState('');
  const [cancelable, setCancelable] = useState(false);
  const [gitInfo, setGitInfo] = useState<GitInfo | null>(null);
  const [deriveTarget, setDeriveTarget] = useState('P11');
  const [deriveName, setDeriveName] = useState('');

  const [terminalOpen, setTerminalOpen] = useState(false);
  const [terminalBusy, setTerminalBusy] = useState(false);
  const [terminalCwdRel, setTerminalCwdRel] = useState('');
  const [terminalInput, setTerminalInput] = useState('');
  const [terminalEntries, setTerminalEntries] = useState<TerminalEntry[]>([]);
  const [terminalHistory, setTerminalHistory] = useState<string[]>([]);
  const [historyIdx, setHistoryIdx] = useState(-1);
  const terminalScrollRef = useRef<HTMLDivElement>(null);
  const terminalInputRef = useRef<HTMLInputElement>(null);

  const activeAssignmentMeta = useMemo(
    () => curriculum?.assignments.find((a) => a.id === selectedAssignmentId) || null,
    [curriculum, selectedAssignmentId]
  );

  const currentSandboxId = useMemo(() => {
    const match = /[\\/]sandboxes[\\/](P(?:0[1-9]|1[0-3]))$/i.exec(project?.root || '');
    return match ? match[1].toUpperCase() : null;
  }, [project?.root]);

  function report(text: string, error = false) {
    setNotice(text);
    setFailure(error);
    if (error && /(SIDECAR|HANDSHAKE|REQUEST_TIMEOUT)/.test(text)) setReady(false);
  }

  function markBusy(value: boolean) {
    busyRef.current = value;
    setBusy(value);
    editor.current?.updateOptions({ readOnly: value || !fileRef.current });
  }

  function draftKey(id: string, path: string) {
    return `draft:${id}:${path}`;
  }

  function rememberDraft() {
    const f = fileRef.current;
    const e = editor.current;
    if (!f || !e) return;
    const text = e.getValue();
    if (text !== baseRef.current) {
      const draft: Draft = {
        project_id: f.project_id,
        path: f.path,
        text,
        base_hash: f.hash,
        baseText: baseRef.current,
        revision: f.revision,
        encoding: f.encoding,
      };
      localStorage.setItem(draftKey(f.project_id, f.path), JSON.stringify(draft));
    } else {
      localStorage.removeItem(draftKey(f.project_id, f.path));
    }
  }

  function canLeave() {
    if (!fileRef.current || editor.current?.getValue() === baseRef.current) return true;
    rememberDraft();
    return window.confirm('当前文件有未保存修改。继续切换时会保留本地草稿，稍后打开此文件可恢复。');
  }

  const modalOpen = Boolean(dialog || externalDiff || restore || proposalDiff);
  useEffect(() => {
    if (modalOpen) {
      if (!lastFocusedRef.current && document.activeElement instanceof HTMLElement) {
        lastFocusedRef.current = document.activeElement;
      }
      requestAnimationFrame(() => {
        const target = modalRef.current?.querySelector<HTMLElement>(
          'input:not([disabled]), select:not([disabled]), button:not([disabled])'
        );
        target?.focus();
      });
    } else if (lastFocusedRef.current) {
      const previous = lastFocusedRef.current;
      lastFocusedRef.current = null;
      if (previous.isConnected) previous.focus();
    }
  }, [modalOpen, dialog, externalDiff, restore, proposalDiff]);

  function closeModal() {
    if (busyRef.current) return;
    if (dialog) {
      setSecret('');
      setDialog(null);
    } else if (externalDiff) {
      setExternalDiff(null);
    } else if (restore) {
      setRestore(null);
    } else if (proposalDiff) {
      setProposalDiff(null);
    }
  }

  useEffect(() => {
    if (!modalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeModal();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [modalOpen, dialog, externalDiff, restore, proposalDiff]);

  async function syncEvents() {
    if (!databaseId.current) return;
    if (syncing.current) {
      syncAgain.current = true;
      return;
    }
    syncing.current = true;
    try {
      for (let page = 0; page < 20; page++) {
        const result = await rpc<{ events: HistoryEvent[] }>('workspace.events', {
          after_seq: cursor.current,
          limit: 100,
        });
        const fresh = result.events.filter((e) => e.seq > cursor.current).sort((a, b) => a.seq - b.seq);
        if (!fresh.length) break;
        cursor.current = fresh[fresh.length - 1].seq;
        localStorage.setItem(`event_cursor:${databaseId.current}`, String(cursor.current));
        setEvents((old) => [...old, ...fresh].slice(-60));
        if (fresh.length < 100) break;
      }
    } catch {
      /* 显式重连，保留游标和草稿 */
    } finally {
      syncing.current = false;
      if (syncAgain.current) {
        syncAgain.current = false;
        void syncEvents();
      }
    }
  }
  syncFn.current = syncEvents;

  async function refreshLivePreview(projectId: string, preferredEntry?: string) {
    try {
      const info = await rpc<LivePreviewInfo>('preview.live', {
        project_id: projectId,
        entry: preferredEntry || previewEntry || 'index.html',
      });
      setLivePreview(info);
      setPreviewEntry(info.entry);
      setPreviewNonce((n) => n + 1);
    } catch {
      setLivePreview(null);
    }
  }

  async function loadFile(id: string, path: string, keepDraft = true) {
    const data = await rpc<FileData>('file.read', { project_id: id, path });
    let value = data.text;
    let base = data.text;
    let active = data;
    let changed = false;
    if (keepDraft) {
      try {
        const draft = JSON.parse(localStorage.getItem(draftKey(id, path)) || 'null') as Draft | null;
        if (draft && typeof draft.text === 'string' && draft.text.length <= 300000) {
          value = draft.text;
          if (draft.base_hash !== data.hash) {
            active = { ...data, hash: draft.base_hash, revision: draft.revision, encoding: draft.encoding };
            base = draft.baseText;
            changed = true;
            report('磁盘内容已变化；保留了你的草稿，请比较后处理冲突。', true);
          }
        }
      } catch {}
    }
    fileRef.current = active;
    baseRef.current = base;
    setFile(active);
    setConflict(changed);
    const old = editor.current?.getModel();
    editor.current?.setModel(null);
    old?.dispose();
    const model = monaco.editor.createModel(
      value,
      language(path),
      monaco.Uri.from({ scheme: 'inmemory', path: `/${id}/${path}` })
    );
    editor.current?.setModel(model);
    editor.current?.updateOptions({ readOnly: busyRef.current });
    setDirty(value !== base);
    if (/\.html?$/i.test(path) && projectRef.current) {
      void refreshLivePreview(projectRef.current.project_id, path);
    }
  }

  async function refreshProject(id: string) {
    const current = await rpc<Project>('project.files', { project_id: id });
    projectRef.current = current;
    setProject(current);
    const recent = await rpc<{ projects: Project[] }>('project.list');
    setProjects(recent.projects);
    const list = await rpc<{ snapshots: Snapshot[] }>('snapshot.list', { project_id: id });
    setSnapshots(list.snapshots);
    return current;
  }

  async function openRecent(id: string, path?: string, checkLeave = true, currOverride?: CurriculumInfo) {
    if (checkLeave && !canLeave()) return;
    setTerminalCwdRel('');
    const current = await refreshProject(id);
    const sbMatch = /[\\/]sandboxes[\\/](P(?:0[1-9]|1[0-3]))$/i.exec(current.root || '');
    if (sbMatch) {
      syncAssignmentSelection(sbMatch[1].toUpperCase(), currOverride || curriculum);
    }
    try {
      setGitInfo(await rpc('git.detect', { project_id: id }));
    } catch {
      setGitInfo(null);
    }
    const chosen =
      current.files.find((f) => f.path === path && f.editable)?.path ||
      current.files.find((f) => f.path === 'index.html')?.path ||
      current.files.find((f) => f.editable)?.path;
    if (chosen) await loadFile(id, chosen);
    else {
      fileRef.current = null;
      baseRef.current = '';
      setFile(null);
      const old = editor.current?.getModel();
      editor.current?.setModel(null);
      old?.dispose();
      setDirty(false);
    }
    await refreshLivePreview(id, chosen && /\.html?$/i.test(chosen) ? chosen : 'index.html');
    report(
      current.blocked ? '项目因未知外部修改暂停写入；文件和快照已保留。' : `已打开 ${current.name}`,
      !!current.blocked
    );
  }

  function syncAssignmentSelection(assignmentId: string, currData: CurriculumInfo | null) {
    setSelectedAssignmentId(assignmentId);
    const assign = currData?.assignments.find((a) => a.id === assignmentId);
    if (assign) {
      const ch = currData?.chapters.find((c) => c.chapter_id === assign.chapter_id);
      if (ch) setSelectedRoleId(ch.lead_role);
    }
  }

  async function initialize() {
    await rpc('system.health');
    setReady(true);
    const [initial, prov, curr, tCfg] = await Promise.all([
      rpc<{ workspace: { project_id: string; path: string } | null; projects: Project[]; database_id: string }>(
        'workspace.get'
      ),
      rpc<Provider>('provider.get'),
      rpc<CurriculumInfo>('curriculum.bootstrap'),
      rpc<ExternalToolsConfig>('workspace.tools.get'),
    ]);
    databaseId.current = initial.database_id;
    cursor.current = Number(localStorage.getItem(`event_cursor:${initial.database_id}`) || 0);
    setProjects(initial.projects);
    setProvider(prov);
    setCurriculum(curr);
    setToolsCfg(tCfg);
    if (tCfg.preview_mode === 'browser_tab') setViewMode('preview');
    else if (tCfg.preview_mode === 'split') setViewMode('split');

    if (curr.chapters.length) {
      const ch01 = curr.chapters[0];
      setSelectedRoleId(ch01.lead_role);
      setSelectedAssignmentId(ch01.assignment_ids[0] || 'P01');
    }

    await syncEvents();
    if (initial.workspace && initial.projects.some((p) => p.project_id === initial.workspace!.project_id)) {
      await openRecent(initial.workspace.project_id, initial.workspace.path, false, curr);
    } else {
      try {
        setGitInfo(await rpc('git.detect', {}));
      } catch {}
      report('独立项目沙盒与 13 位专业角色已就绪；可载入项目沙盒，或新建/打开本地目录。');
    }
  }

  async function operation(action: () => Promise<void>, allowCancel = false) {
    if (busyRef.current) return;
    markBusy(true);
    setCancelable(allowCancel);
    try {
      await action();
      await syncEvents();
    } catch (e) {
      const text = formatRpcError(e);
      if (text.includes('REVISION_CONFLICT')) setConflict(true);
      report(text, true);
    } finally {
      pending.current = '';
      setCancelable(false);
      markBusy(false);
    }
  }

  async function saveFile() {
    const f = fileRef.current;
    const p = projectRef.current;
    if (!f || !p || !editor.current) return;
    const text = editor.current.getValue();
    const result = await rpc<{ revision: string; warnings: string[] }>('file.save', {
      project_id: p.project_id,
      path: f.path,
      text,
      base_hash: f.hash,
      expected_revision: f.revision,
      encoding: f.encoding,
      operation_id: crypto.randomUUID(),
    });
    localStorage.removeItem(draftKey(p.project_id, f.path));
    await refreshProject(p.project_id);
    await loadFile(p.project_id, f.path, false);
    await refreshLivePreview(p.project_id);
    report(
      result.warnings.length
        ? '已保存；检测到疑似敏感信息，导出前请移除。'
        : '已保存并创建安全快照，实时预览已刷新。',
      result.warnings.length > 0
    );
  }

  async function select(kind: string) {
    return invoke<{ token: string; display_path: string } | null>('select_path', { kind });
  }

  async function chooseOpen() {
    if (!canLeave()) return;
    const chosen = await select('project_open');
    if (!chosen) return;
    const current = await rpc<Project>('project.open', { location_token: chosen.token });
    await openRecent(current.project_id, undefined, false);
  }

  async function createProject() {
    if (!parent) return;
    const current = await rpc<Project>('project.create', {
      name: projectName,
      location_token: parent.token,
    });
    setParent(null);
    setDialog(null);
    await openRecent(current.project_id, undefined, false);
  }

  async function closeProject() {
    if (!projectRef.current || !canLeave()) return;
    await operation(async () => {
      await rpc('project.close', {});
      projectRef.current = null;
      setProject(null);
      fileRef.current = null;
      baseRef.current = '';
      setFile(null);
      const old = editor.current?.getModel();
      editor.current?.setModel(null);
      old?.dispose();
      setDirty(false);
      setConflict(false);
      setSnapshots([]);
      setLivePreview(null);
      setPreviewEntry('index.html');
      setExternalDiff(null);
      setProposalDiff(null);
      setTerminalCwdRel('');
      try {
        setGitInfo(await rpc('git.detect', {}));
      } catch {
        setGitInfo(null);
      }
      report('已关闭当前项目；可新建、打开本地目录或载入独立项目沙盒。');
    });
  }

  async function handleOpenSandbox(assignmentId: string) {
    if (!canLeave()) return;
    const isReset = currentSandboxId === assignmentId;
    if (
      isReset &&
      !window.confirm(`确定将 ${assignmentId} 独立沙盒重置为初始模板吗？系统会在重置前自动保存安全快照。`)
    ) {
      return;
    }
    await operation(async () => {
      const res = await rpc<{
        status: string;
        assignment_id: string;
        paths: string[];
        title: string;
        project: Project;
      }>('curriculum.open_sandbox', {
        assignment_id: assignmentId,
        reset: isReset,
      });
      if (isReset && res.project?.project_id) {
        const prefix = draftKey(res.project.project_id, '');
        for (const k of Object.keys(localStorage)) {
          if (k.startsWith(prefix)) localStorage.removeItem(k);
        }
      }
      syncAssignmentSelection(assignmentId, curriculum);
      await openRecent(res.project.project_id, undefined, false);
      report(
        isReset
          ? `已重置 ${assignmentId} 独立沙盒（${res.paths.join('、')}），重置前安全快照已保存。`
          : `已进入 ${assignmentId} 独立项目沙盒（${res.paths.join('、')}）。`
      );
    });
  }

  async function handleOpenExternal(target: 'editor' | 'explorer' | 'browser', relPath?: string) {
    const p = projectRef.current;
    if (!p) return;
    await operation(async () => {
      const res = await rpc<{ opened: boolean; target: string; executable?: string; url?: string }>(
        'workspace.open_external',
        {
          target,
          project_id: p.project_id,
          path: relPath || '',
          entry: previewEntry || 'index.html',
        }
      );
      if (target === 'explorer') report('已在系统文件资源管理器中打开项目目录。');
      else if (target === 'editor') report(`已调用外部编辑器打开：${res.executable || '编辑器'}`);
      else report(`已在外置浏览器中打开实时预览：${res.url || ''}`);
    });
  }

  function openTerminalPanel(initialCmd?: string) {
    setTerminalOpen(true);
    if (initialCmd !== undefined) setTerminalInput(initialCmd);
    setTimeout(() => terminalInputRef.current?.focus(), 0);
  }

  async function handleDeployGit(opts?: { userName?: string; userEmail?: string; initialCommit?: boolean }) {
    const p = projectRef.current;
    if (!p) {
      report('请先打开或载入一个本地项目，再部署 Git 环境。', true);
      return;
    }
    setTerminalOpen(true);
    setTerminalBusy(true);
    try {
      const res = await rpc<GitSetupResult>('git.setup', {
        project_id: p.project_id,
        user_name: opts?.userName || '',
        user_email: opts?.userEmail || '',
        init_archive: true,
        initial_commit: opts?.initialCommit ?? true,
      });
      setGitInfo(res.git_info);
      const stepLines = res.steps
        .map((s) => `${s.ok ? '✓' : '✗'} ${s.step} — ${s.output}`)
        .join('\n');
      setTerminalEntries((prev) => [
        ...prev.slice(-79),
        {
          id: crypto.randomUUID(),
          cwd: p.root,
          command: 'git.setup (一键部署 Git 环境)',
          stdout: `${stepLines}\n${res.message}`,
          stderr: '',
          exitCode: res.status === 'ok' ? 0 : 0,
        },
      ]);
      await refreshProject(p.project_id);
      await refreshLivePreview(p.project_id);
      await syncEvents();
      report(res.message);
    } catch (error) {
      const msg = formatRpcError(error);
      setTerminalEntries((prev) => [
        ...prev.slice(-79),
        {
          id: crypto.randomUUID(),
          cwd: p.root,
          command: 'git.setup (一键部署 Git 环境)',
          stdout: '',
          stderr: msg,
          exitCode: 1,
        },
      ]);
      report(msg, true);
    } finally {
      setTerminalBusy(false);
    }
  }

  async function handleExecTerminal(cmdOverride?: string) {
    const raw = (cmdOverride ?? terminalInput).trim();
    if (!raw || terminalBusy || !ready) return;
    setTerminalOpen(true);
    setTerminalBusy(true);
    if (cmdOverride === undefined) setTerminalInput('');
    setHistoryIdx(-1);
    setTerminalHistory((prev) => (prev[prev.length - 1] === raw ? prev : [...prev.slice(-49), raw]));
    try {
      const p = projectRef.current;
      const res = await rpc<TerminalExecResult>('terminal.exec', {
        project_id: p?.project_id || '',
        command: raw,
        cwd_rel: terminalCwdRel,
      });
      if (res.cleared) {
        setTerminalEntries([]);
        return;
      }
      setTerminalCwdRel(res.cwd_rel || '');
      if (res.git_info) setGitInfo(res.git_info);
      setTerminalEntries((prev) => [
        ...prev.slice(-79),
        {
          id: crypto.randomUUID(),
          cwd: res.cwd,
          command: raw,
          stdout: res.stdout,
          stderr: res.stderr,
          exitCode: res.exit_code,
          durationMs: res.duration_ms,
        },
      ]);
      if (p && res.revision && res.revision !== p.revision) {
        await refreshProject(p.project_id);
        await refreshLivePreview(p.project_id);
      }
      await syncEvents();
    } catch (error) {
      const msg = formatRpcError(error);
      setTerminalEntries((prev) => [
        ...prev.slice(-79),
        {
          id: crypto.randomUUID(),
          cwd: projectRef.current?.root || '',
          command: raw,
          stdout: '',
          stderr: msg,
          exitCode: 1,
        },
      ]);
      report(msg, true);
    } finally {
      setTerminalBusy(false);
      setTimeout(() => terminalInputRef.current?.focus(), 0);
    }
  }

  useEffect(() => {
    if (!terminalOpen) return;
    const el = terminalScrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [terminalOpen, terminalEntries.length]);

  async function checkExternal() {
    if (busyRef.current || !fileRef.current || !projectRef.current) return;
    const f = fileRef.current;
    const p = projectRef.current;
    try {
      const disk = await rpc<FileData>('file.read', { project_id: f.project_id, path: f.path });
      if (fileRef.current !== f) return;
      if (disk.hash !== f.hash) {
        const hasLocalEdits = editor.current?.getValue() !== baseRef.current;
        if (!hasLocalEdits) {
          await refreshProject(p.project_id);
          await loadFile(f.project_id, f.path, false);
          await refreshLivePreview(p.project_id);
          report('检测到外部编辑器保存的修改，已自动同步最新内容与预览。');
        } else {
          setConflict(true);
          report('检测到外部编辑且当前有未保存草稿；请对比差异或重新载入。', true);
        }
      } else {
        fileRef.current = { ...f, revision: disk.revision };
        setFile(fileRef.current);
        if (projectRef.current) {
          projectRef.current = { ...projectRef.current, revision: disk.revision };
          setProject(projectRef.current);
        }
      }
    } catch (e) {
      report(formatRpcError(e), true);
    }
  }

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
    if (!mq) return;
    const onChange = (ev: MediaQueryListEvent) => setSystemDark(ev.matches);
    setSystemDark(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(THEME_KEY, themeMode);
    } catch {}
  }, [themeMode]);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', effectiveTheme);
    document.documentElement.style.colorScheme = effectiveTheme;
    ensureMonacoThemes();
    monaco.editor.setTheme(effectiveTheme === 'dark' ? 'fla-dark' : 'fla-light');
    void invoke<boolean>('window_control', {
      action: themeMode === 'system' ? 'theme_system' : effectiveTheme === 'dark' ? 'theme_dark' : 'theme_light',
    }).catch(() => {});
  }, [effectiveTheme, themeMode]);

  useEffect(() => {
    const syncMax = () => {
      void invoke<boolean>('window_control', { action: 'is_maximized' })
        .then((v) => setIsMaximized(Boolean(v)))
        .catch(() => {});
    };
    syncMax();
    window.addEventListener('resize', syncMax);
    return () => window.removeEventListener('resize', syncMax);
  }, []);

  useEffect(() => {
    if (!editBox.current) return;
    ensureMonacoThemes();
    editor.current = monaco.editor.create(editBox.current, {
      value: '',
      language: 'html',
      theme: effectiveTheme === 'dark' ? 'fla-dark' : 'fla-light',
      automaticLayout: true,
      minimap: { enabled: false },
      fontSize: 14,
      wordWrap: 'on',
      unicodeHighlight: { ambiguousCharacters: false },
      ariaLabel: '项目文件编辑器',
      readOnly: true,
    });
    const change = editor.current.onDidChangeModelContent(() => {
      setDirty(editor.current!.getValue() !== baseRef.current);
      rememberDraft();
    });
    editor.current.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
      document.getElementById('save-file')?.click();
    });
    void operation(initialize);
    const timer = setInterval(() => void checkExternal(), 3000);
    const focus = () => void checkExternal();
    window.addEventListener('focus', focus);
    let dispose: (() => void) | undefined;
    void listen('agent-event', () => void syncFn.current())
      .then((fn) => {
        dispose = fn;
      })
      .catch(() => {});
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', focus);
      dispose?.();
      change.dispose();
      editor.current?.getModel()?.dispose();
      editor.current?.dispose();
    };
  }, []);

  useEffect(() => {
    writeStoredBool(LEFT_VISIBLE_KEY, showExplorer);
  }, [showExplorer]);

  useEffect(() => {
    writeStoredBool(RIGHT_VISIBLE_KEY, showAgent);
  }, [showAgent]);

  useEffect(() => {
    const grid = ideGridRef.current;
    const center = centerPaneRef.current;
    const adjust = () => {
      if (grid) {
        const width = grid.clientWidth;
        setPaneWidths((prev) => {
          const next = clampPanePair(
            showExplorer ? prev.left : 0,
            showAgent ? prev.right : 0,
            width
          );
          const left = showExplorer ? next.left : prev.left;
          const right = showAgent ? next.right : prev.right;
          return left === prev.left && right === prev.right ? prev : { left, right };
        });
      }
      if (center) {
        const maxH = maxTerminalHeight(center.clientHeight);
        setTerminalHeight((prev) => (prev > maxH ? maxH : prev));
      }
    };
    adjust();
    const observer = new ResizeObserver(adjust);
    if (grid) observer.observe(grid);
    if (center) observer.observe(center);
    return () => observer.disconnect();
  }, [showExplorer, showAgent]);

  useEffect(() => {
    if (!resizing) return;
    const onPointerMove = (ev: PointerEvent) => {
      const session = dragRef.current;
      if (!session) return;
      if (session.kind === 'terminal') {
        const dy = ev.clientY - session.startY;
        const next = clampNumber(Math.round(session.startVal - dy), MIN_TERMINAL_HEIGHT, session.maxVal);
        session.latest = next;
        setTerminalHeight(next);
        return;
      }
      const dx = ev.clientX - session.startX;
      if (session.kind === 'center') {
        const next = clampNumber(
          Math.round(session.startVal + (dx / session.splitWidth) * 100),
          MIN_CODE_RATIO,
          MAX_CODE_RATIO
        );
        session.latest = next;
        setCodeRatio(next);
        return;
      }
      const gridWidth = ideGridRef.current?.clientWidth || window.innerWidth;
      const maxSide = maxPaneWidth(session.kind, session.fixedOther, gridWidth);
      if (session.kind === 'left') {
        const next = clampNumber(Math.round(session.startVal + dx), MIN_LEFT_WIDTH, maxSide);
        session.latest = next;
        setPaneWidths((prev) => (prev.left === next ? prev : { ...prev, left: next }));
      } else {
        const next = clampNumber(Math.round(session.startVal - dx), MIN_RIGHT_WIDTH, maxSide);
        session.latest = next;
        setPaneWidths((prev) => (prev.right === next ? prev : { ...prev, right: next }));
      }
    };
    const finish = () => {
      const session = dragRef.current;
      if (session) {
        const key =
          session.kind === 'left'
            ? LEFT_WIDTH_KEY
            : session.kind === 'right'
            ? RIGHT_WIDTH_KEY
            : session.kind === 'center'
            ? CODE_RATIO_KEY
            : TERMINAL_HEIGHT_KEY;
        writeStoredNumber(key, session.latest);
        dragRef.current = null;
      }
      setResizing(null);
    };
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', finish);
    window.addEventListener('pointercancel', finish);
    window.addEventListener('blur', finish);
    return () => {
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', finish);
      window.removeEventListener('pointercancel', finish);
      window.removeEventListener('blur', finish);
    };
  }, [resizing]);

  function startResize(kind: 'left' | 'right' | 'center' | 'terminal', e: React.PointerEvent<HTMLDivElement>) {
    if (e.button !== 0) return;
    e.preventDefault();
    if (kind === 'terminal') {
      const centerH = centerPaneRef.current?.getBoundingClientRect().height || window.innerHeight;
      const maxVal = maxTerminalHeight(centerH);
      const startVal = clampNumber(terminalHeight, MIN_TERMINAL_HEIGHT, maxVal);
      dragRef.current = { kind, startY: e.clientY, startVal, maxVal, latest: startVal };
    } else if (kind === 'center') {
      const splitWidth = centerSplitRef.current?.getBoundingClientRect().width || 0;
      if (splitWidth <= 0) return;
      dragRef.current = { kind, startX: e.clientX, startVal: codeRatio, splitWidth, latest: codeRatio };
    } else {
      const startVal = kind === 'left' ? paneWidths.left : paneWidths.right;
      const fixedOther = kind === 'left' ? (showAgent ? paneWidths.right : 0) : (showExplorer ? paneWidths.left : 0);
      dragRef.current = { kind, startX: e.clientX, startVal, fixedOther, latest: startVal };
    }
    setResizing(kind);
  }

  function applySideChange(kind: 'left' | 'right', targetValue: number) {
    const gridWidth = ideGridRef.current?.clientWidth || window.innerWidth;
    const min = kind === 'left' ? MIN_LEFT_WIDTH : MIN_RIGHT_WIDTH;
    const other = kind === 'left' ? (showAgent ? paneWidths.right : 0) : (showExplorer ? paneWidths.left : 0);
    const next = clampNumber(targetValue, min, maxPaneWidth(kind, other, gridWidth));
    setPaneWidths((prev) => ({ ...prev, [kind]: next }));
    writeStoredNumber(kind === 'left' ? LEFT_WIDTH_KEY : RIGHT_WIDTH_KEY, next);
  }

  function resetResize(kind: 'left' | 'right' | 'center' | 'terminal') {
    if (kind === 'terminal') {
      const maxVal = maxTerminalHeight(centerPaneRef.current?.clientHeight || 0);
      const next = clampNumber(DEFAULT_TERMINAL_HEIGHT, MIN_TERMINAL_HEIGHT, maxVal);
      setTerminalHeight(next);
      writeStoredNumber(TERMINAL_HEIGHT_KEY, next);
      return;
    }
    if (kind === 'center') {
      setCodeRatio(DEFAULT_CODE_RATIO);
      writeStoredNumber(CODE_RATIO_KEY, DEFAULT_CODE_RATIO);
      return;
    }
    applySideChange(kind, kind === 'left' ? DEFAULT_LEFT_WIDTH : DEFAULT_RIGHT_WIDTH);
  }

  function toggleTerminalExpand() {
    const maxVal = maxTerminalHeight(centerPaneRef.current?.clientHeight || 0);
    if (terminalHeight >= maxVal - 16) {
      const restore = clampNumber(terminalPrevHeightRef.current || DEFAULT_TERMINAL_HEIGHT, MIN_TERMINAL_HEIGHT, maxVal - 32);
      setTerminalHeight(restore);
      writeStoredNumber(TERMINAL_HEIGHT_KEY, restore);
    } else {
      terminalPrevHeightRef.current = terminalHeight;
      setTerminalHeight(maxVal);
      writeStoredNumber(TERMINAL_HEIGHT_KEY, maxVal);
    }
  }

  function handleResizerKeyDown(kind: 'left' | 'right' | 'center' | 'terminal', e: React.KeyboardEvent<HTMLDivElement>) {
    if (kind === 'terminal') {
      if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
      e.preventDefault();
      const dir = e.key === 'ArrowUp' ? 1 : -1;
      const maxVal = maxTerminalHeight(centerPaneRef.current?.clientHeight || 0);
      const next = clampNumber(terminalHeight + dir * 16, MIN_TERMINAL_HEIGHT, maxVal);
      setTerminalHeight(next);
      writeStoredNumber(TERMINAL_HEIGHT_KEY, next);
      return;
    }
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const dir = e.key === 'ArrowRight' ? 1 : -1;
    if (kind === 'center') {
      const next = clampNumber(codeRatio + dir * 3, MIN_CODE_RATIO, MAX_CODE_RATIO);
      setCodeRatio(next);
      writeStoredNumber(CODE_RATIO_KEY, next);
      return;
    }
    if (kind === 'left') {
      applySideChange('left', paneWidths.left + dir * 16);
    } else {
      applySideChange('right', paneWidths.right - dir * 16);
    }
  }

  function handleSelectAssignment(assignmentId: string) {
    syncAssignmentSelection(assignmentId, curriculum);
  }

  function handleSelectFile(f: FileItem) {
    if (!project) return;
    if (f.editable) {
      if (!canLeave()) return;
      if (viewMode === 'preview') setViewMode('split');
      void operation(() => loadFile(project.project_id, f.path));
    } else {
      report(`媒体/字体资源：${f.path}。可在 HTML/CSS 中通过此相对路径引用。`);
    }
  }

  const SNAP_PAGE = 4;
  const snapTotalPages = Math.max(1, Math.ceil(snapshots.length / SNAP_PAGE));
  const safeSnapPage = Math.min(snapPage, snapTotalPages - 1);

  const EVENT_PAGE = 5;
  const reversedEvents = useMemo(() => events.slice().reverse(), [events]);
  const eventTotalPages = Math.max(1, Math.ceil(reversedEvents.length / EVENT_PAGE));
  const safeEventPage = Math.min(eventPage, eventTotalPages - 1);

  const filteredRoles = useMemo(() => {
    const all = curriculum?.roles || [];
    if (roleFilter === 'all') return all;
    return all.filter((r) => r.category === roleFilter);
  }, [curriculum, roleFilter]);
  const ROLE_PAGE = 9;
  const roleTotalPages = Math.max(1, Math.ceil(filteredRoles.length / ROLE_PAGE));
  const safeRolePage = Math.min(rolePage, roleTotalPages - 1);

  function resizerProps(
    kind: 'left' | 'right' | 'center' | 'terminal',
    label: string,
    value: number,
    min: number,
    max: number,
    baseClass: string
  ): React.HTMLAttributes<HTMLDivElement> {
    return {
      role: 'separator',
      'aria-orientation': kind === 'terminal' ? 'horizontal' : 'vertical',
      'aria-label': label,
      'aria-valuenow': value,
      'aria-valuemin': min,
      'aria-valuemax': max,
      tabIndex: 0,
      title: '拖动调整大小，双击恢复默认',
      className: `${baseClass}${resizing === kind ? ' active' : ''}`,
      onPointerDown: (e) => startResize(kind, e),
      onDoubleClick: () => resetResize(kind),
      onKeyDown: (e) => handleResizerKeyDown(kind, e),
    };
  }

  return (
    <div
      className={`workbench-shell${
        resizing ? ` is-resizing ${resizing === 'terminal' ? 'is-resizing-row' : 'is-resizing-col'}` : ''
      }`}
    >
      <header
        className="topbar"
        onMouseDown={(e) => {
          if (e.button !== 0) return;
          if ((e.target as HTMLElement).closest('button, input, select, a, .no-drag')) return;
          void invoke<boolean>('window_control', { action: 'drag' }).catch(() => {});
        }}
        onDoubleClick={(e) => {
          if ((e.target as HTMLElement).closest('button, input, select, a, .no-drag')) return;
          void invoke<boolean>('window_control', { action: 'toggle_maximize' })
            .then((v) => setIsMaximized(Boolean(v)))
            .catch(() => {});
        }}
      >
        <div className="brand">
          <span className="logo" aria-hidden="true">
            <AppLogo dark={effectiveTheme === 'dark'} />
          </span>
          <h1>前端学习智能体</h1>
          <span className={`topbar-project-pill${project ? ' active' : ''}`} title={project?.root || '未打开项目'}>
            {project ? project.name : '未打开项目'}
          </span>
        </div>

        <div
          className={`topbar-status${failure ? ' error' : ''}`}
          role="status"
          aria-live={failure ? 'assertive' : 'polite'}
        >
          <span className="status-dot" aria-hidden="true" />
          <span className="notice-text" title={notice}>
            {notice}
          </span>
          {cancelable && (
            <button
              type="button"
              className="mini-btn danger"
              onClick={() => {
                if (pending.current) void rpc('probe.cancel', { request_id: pending.current });
              }}
            >
              取消探测
            </button>
          )}
        </div>

        <nav aria-label="工作台主操作">
          <div className="view-toggles" role="group" aria-label="视图面板开关">
            <button
              type="button"
              className={showExplorer ? 'active' : ''}
              aria-label={showExplorer ? '隐藏左文件栏' : '显示左文件栏'}
              aria-pressed={showExplorer}
              title={showExplorer ? '隐藏左文件栏' : '显示左文件栏'}
              onClick={() => setShowExplorer((v) => !v)}
            >
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
                {showExplorer ? (
                  <path d="M1.5 4a1.5 1.5 0 0 1 1.5-1.5h3v11H3A1.5 1.5 0 0 1 1.5 12V4z" fill="currentColor" />
                ) : (
                  <path d="M6 2.5v11" stroke="currentColor" strokeWidth="1.2" />
                )}
              </svg>
            </button>
            <button
              type="button"
              className={showAgent ? 'active' : ''}
              aria-label={showAgent ? '隐藏右智能体栏' : '显示右智能体栏'}
              aria-pressed={showAgent}
              title={showAgent ? '隐藏右智能体栏' : '显示右智能体栏'}
              onClick={() => setShowAgent((v) => !v)}
            >
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
                {showAgent ? (
                  <path d="M10 2.5h3A1.5 1.5 0 0 1 14.5 4v8a1.5 1.5 0 0 1-1.5 1.5h-3v-11z" fill="currentColor" />
                ) : (
                  <path d="M10 2.5v11" stroke="currentColor" strokeWidth="1.2" />
                )}
              </svg>
            </button>
            <button
              type="button"
              className={terminalOpen ? 'active' : ''}
              disabled={!ready}
              aria-label={terminalOpen ? '隐藏下终端栏' : '显示下终端栏'}
              aria-pressed={terminalOpen}
              title={terminalOpen ? '隐藏下终端栏' : '显示下终端栏'}
              onClick={() => {
                setTerminalOpen((open) => {
                  const next = !open;
                  if (next) setTimeout(() => terminalInputRef.current?.focus(), 0);
                  return next;
                });
              }}
            >
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
                {terminalOpen ? (
                  <path d="M1.5 9.5h13V12a1.5 1.5 0 0 1-1.5 1.5H3A1.5 1.5 0 0 1 1.5 12V9.5z" fill="currentColor" />
                ) : (
                  <path d="M1.5 9.5h13" stroke="currentColor" strokeWidth="1.2" />
                )}
              </svg>
            </button>
          </div>
          <button
            type="button"
            disabled={!project}
            onClick={() => {
              setSnapshotTab('snaps');
              setSnapPage(0);
              setEventPage(0);
              setDialog('snapshots');
            }}
          >
            快照与导出
          </button>
          <button
            type="button"
            onClick={() => {
              setSettingsTab('model');
              setDialog('settings');
            }}
          >
            模型与系统设置
          </button>
          <div className="conn-group">
            <span className={`connection ${ready ? 'ok' : ''}`}>{ready ? '已连接' : '连接中'}</span>
            <button
              type="button"
              className="conn-reconnect"
              disabled={busy}
              onClick={() =>
                void operation(async () => {
                  rememberDraft();
                  await invoke('agent_restart');
                  await initialize();
                  report('后台已重连，事件游标与工作区已恢复。');
                })
              }
            >
              重连后台
            </button>
          </div>
        </nav>

        <div className="win-controls" aria-label="窗口控制">
          <button
            type="button"
            className="win-btn"
            aria-label="最小化窗口"
            title="最小化"
            onClick={() => void invoke<boolean>('window_control', { action: 'minimize' }).catch(() => {})}
          >
            <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
              <path d="M1 5h8" stroke="currentColor" strokeWidth="1.15" />
            </svg>
          </button>
          <button
            type="button"
            className="win-btn"
            aria-label={isMaximized ? '还原窗口' : '最大化窗口'}
            title={isMaximized ? '向下还原' : '最大化'}
            onClick={() =>
              void invoke<boolean>('window_control', { action: 'toggle_maximize' })
                .then((v) => setIsMaximized(Boolean(v)))
                .catch(() => {})
            }
          >
            {isMaximized ? (
              <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
                <path d="M3 2.5h5.5v5.5M1.5 4h5v5h-5z" stroke="currentColor" strokeWidth="1.05" />
              </svg>
            ) : (
              <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
                <rect x="1.5" y="1.5" width="7" height="7" stroke="currentColor" strokeWidth="1.1" />
              </svg>
            )}
          </button>
          <button
            type="button"
            className="win-btn win-close"
            aria-label="关闭窗口"
            title="关闭"
            onClick={() => {
              if (!canLeave()) return;
              void invoke<boolean>('window_control', { action: 'close' }).catch(() => {});
            }}
          >
            <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
              <path d="M1.5 1.5l7 7M8.5 1.5l-7 7" stroke="currentColor" strokeWidth="1.2" />
            </svg>
          </button>
        </div>
      </header>

      <div
        ref={ideGridRef}
        className={`ide-grid${showExplorer ? '' : ' hide-left'}${showAgent ? '' : ' hide-right'}`}
        style={
          {
            '--left-pane-width': `${paneWidths.left}px`,
            '--right-pane-width': `${paneWidths.right}px`,
          } as React.CSSProperties
        }
      >
        <ProjectExplorer
          project={project}
          projects={projects}
          activePath={file?.path || null}
          dirty={dirty}
          busy={busy}
          ready={ready}
          gitInfo={gitInfo}
          protectedFiles={activeAssignmentMeta?.protected_files || []}
          activeAssignmentId={selectedAssignmentId}
          currentSandboxId={currentSandboxId}
          onSelectProject={(id) => void operation(() => openRecent(id))}
          onCreateProject={() => {
            if (canLeave()) {
              setParent(null);
              setDialog('create');
            }
          }}
          onOpenProject={() => void operation(chooseOpen)}
          onDeriveProject={() => {
            if (project && canLeave()) {
              setParent(null);
              setDeriveName(`${project.name}-${deriveTarget}`);
              setDialog('derive');
            }
          }}
          onCloseProject={() => void closeProject()}
          onSelectFile={handleSelectFile}
          onNewFile={() => {
            if (canLeave()) setDialog('file');
          }}
          onImportAsset={() =>
            void operation(async () => {
              const p = projectRef.current!;
              const selected = await select('asset');
              if (!selected) return;
              const imported = await rpc<{ path: string }>('asset.import', {
                project_id: p.project_id,
                expected_revision: p.revision,
                operation_id: crypto.randomUUID(),
                location_token: selected.token,
                author: 'unknown',
                license: 'unknown',
              });
              await refreshProject(p.project_id);
              if (fileRef.current) fileRef.current.revision = projectRef.current!.revision;
              await refreshLivePreview(p.project_id);
              report(`已导入 ${imported.path}（许可状态：unknown）。`);
            })
          }
          onInitStarter={() => void handleOpenSandbox(selectedAssignmentId)}
          onOpenExternal={(t, rel) => void handleOpenExternal(t, rel)}
        />

        <div
          {...resizerProps(
            'left',
            '调整左栏与中央栏宽度',
            paneWidths.left,
            MIN_LEFT_WIDTH,
            MAX_LEFT_WIDTH,
            'pane-resizer pane-resizer-left'
          )}
        />

        <main ref={centerPaneRef} className="center-pane" aria-label="代码编辑器与实时浏览器预览">
          <div className="center-toolbar">
            <div className="file-title-group">
              <strong>
                {file?.path || '尚未打开文件'}
                {dirty ? ' ●' : ''}
              </strong>
              <small>{file?.encoding || 'UTF-8'}</small>
              {file && activeAssignmentMeta?.protected_files.includes(file.path) && (
                <span className="lock-pill">受保护模板</span>
              )}
            </div>

            <div className="center-actions">
              <div className="segmented" role="group" aria-label="代码与预览视图">
                <button
                  type="button"
                  className={viewMode === 'code' ? 'active' : ''}
                  onClick={() => setViewMode('code')}
                >
                  仅代码
                </button>
                <button
                  type="button"
                  className={viewMode === 'split' ? 'active' : ''}
                  onClick={() => setViewMode('split')}
                >
                  代码+预览
                </button>
                <button
                  type="button"
                  className={viewMode === 'preview' ? 'active' : ''}
                  onClick={() => setViewMode('preview')}
                >
                  全屏预览
                </button>
              </div>
              <button
                type="button"
                className="mini-btn"
                disabled={busy || !project}
                title="使用配置的外部编辑器打开"
                onClick={() => void handleOpenExternal('editor', file?.path)}
              >
                外置编辑器
              </button>
              <button
                type="button"
                className="mini-btn"
                disabled={busy || !project}
                title="在外置浏览器打开实时预览"
                onClick={() => void handleOpenExternal('browser')}
              >
                外置预览
              </button>
              <button
                type="button"
                className={`mini-btn${terminalOpen ? ' active' : ''}`}
                disabled={!ready}
                title="显示或隐藏内置项目终端"
                onClick={() => {
                  setTerminalOpen((open) => {
                    const next = !open;
                    if (next) setTimeout(() => terminalInputRef.current?.focus(), 0);
                    return next;
                  });
                }}
              >
                终端
              </button>
              <button
                type="button"
                id="save-file"
                className="primary mini-save"
                disabled={busy || !file || !dirty || project?.blocked}
                onClick={() => void operation(saveFile)}
              >
                保存 Ctrl+S
              </button>
            </div>
          </div>

          {conflict && (
            <div className="conflict-bar" role="alert">
              <span>磁盘文件与当前草稿存在差异。</span>
              <div className="mini-actions">
                <button
                  type="button"
                  className="mini-btn"
                  disabled={busy}
                  onClick={() =>
                    void operation(async () => {
                      const f = fileRef.current!;
                      const disk = await rpc<FileData>('file.read', { project_id: f.project_id, path: f.path });
                      setExternalDiff({ before: disk.text, after: editor.current!.getValue(), path: f.path });
                    })
                  }
                >
                  对比差异
                </button>
                <button
                  type="button"
                  className="mini-btn"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm('以磁盘文件重新载入？当前草稿将被清除。')) {
                      void operation(async () => {
                        const f = fileRef.current!;
                        localStorage.removeItem(draftKey(f.project_id, f.path));
                        await refreshProject(f.project_id);
                        await loadFile(f.project_id, f.path, false);
                        report('已重新载入磁盘内容。');
                      });
                    }
                  }}
                >
                  放弃草稿重载
                </button>
              </div>
            </div>
          )}

          <div ref={centerSplitRef} className={`center-split mode-${viewMode}`}>
            <div className="code-column" style={viewMode === 'split' ? { flex: `0 0 ${codeRatio}%` } : undefined}>
              <div ref={editBox} className="monaco-host" />
              {!project && (
                <div className="start-hint">
                  新建或打开一个本地前端项目即可开始。
                  <br />
                  支持内置分栏实时预览、外置浏览器热刷新与自定义外部编辑器联动。
                </div>
              )}
            </div>

            {viewMode === 'split' && (
              <div
                {...resizerProps(
                  'center',
                  '调整代码与预览分栏比例',
                  codeRatio,
                  MIN_CODE_RATIO,
                  MAX_CODE_RATIO,
                  'split-resizer'
                )}
              />
            )}

            {viewMode !== 'code' && (
              <section className="live-preview-pane" aria-label="内置浏览器实时预览">
                <div className="preview-bar">
                  <div className="preview-bar-left">
                    <span className={`live-dot ${livePreview ? 'on' : ''}`} aria-hidden="true" />
                    <select
                      aria-label="选择预览入口页"
                      disabled={!project || !livePreview?.entries.length}
                      value={previewEntry}
                      onChange={(e) => {
                        const next = e.target.value;
                        setPreviewEntry(next);
                        if (project) void refreshLivePreview(project.project_id, next);
                      }}
                    >
                      {(livePreview?.entries || ['index.html']).map((en) => (
                        <option key={en} value={en}>
                          {en}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="preview-bar-right">
                    <div className="vp-group" role="group" aria-label="视口宽度">
                      {[
                        { w: 0, label: '自适应' },
                        { w: 1280, label: '1280' },
                        { w: 768, label: '768' },
                        { w: 375, label: '375' },
                      ].map((vp) => (
                        <button
                          key={vp.w}
                          type="button"
                          className={vpWidth === vp.w ? 'active' : ''}
                          onClick={() => setVpWidth(vp.w)}
                        >
                          {vp.label}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={!project}
                      onClick={() => {
                        if (project) void refreshLivePreview(project.project_id, previewEntry);
                      }}
                    >
                      刷新
                    </button>
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={!project}
                      onClick={() => void handleOpenExternal('browser')}
                    >
                      外置打开
                    </button>
                  </div>
                </div>

                <div className="preview-stage">
                  {project && livePreview ? (
                    <iframe
                      key={`${livePreview.url}#${previewNonce}`}
                      src={livePreview.url}
                      title="实时本地预览"
                      className="live-iframe"
                      style={vpWidth > 0 ? { width: `${vpWidth}px`, maxWidth: '100%' } : { width: '100%' }}
                    />
                  ) : (
                    <div className="preview-empty">
                      <p>实时浏览器预览就绪</p>
                      <small>打开含 HTML 文件的项目后自动启动本地实时预览（保存即自动刷新）</small>
                    </div>
                  )}
                </div>
              </section>
            )}
          </div>

          {terminalOpen && (
            <>
              <div
                {...resizerProps(
                  'terminal',
                  '调整终端面板高度',
                  terminalHeight,
                  MIN_TERMINAL_HEIGHT,
                  maxTerminalHeight(centerPaneRef.current?.clientHeight || 0),
                  'terminal-resizer'
                )}
              />
              <section
                className="terminal-drawer"
                aria-label="项目内置终端"
                style={{ height: `${terminalHeight}px`, flex: `0 0 ${terminalHeight}px` }}
              >
                <div className="terminal-bar">
                <div className="terminal-bar-left">
                  <strong>项目终端</strong>
                  <span className="terminal-cwd" title={project?.root || '沙盒目录'}>
                    {project
                      ? `${project.root}${terminalCwdRel ? `/${terminalCwdRel}` : ''}`
                      : '未打开项目（默认沙盒目录）'}
                  </span>
                </div>
                <div className="terminal-quick-cmds">
                  <button
                    type="button"
                    className="mini-btn primary"
                    disabled={terminalBusy || !project || !ready}
                    onClick={() => void handleDeployGit()}
                  >
                    一键部署Git
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={terminalBusy || !ready}
                    onClick={() => void handleExecTerminal('git status')}
                  >
                    git status
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={terminalBusy || !ready}
                    onClick={() => void handleExecTerminal('git add .')}
                  >
                    git add .
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={terminalBusy || !ready}
                    onClick={() => setTerminalInput('git commit -m "chore: update"')}
                  >
                    git commit
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={terminalBusy || !ready}
                    onClick={() => void handleExecTerminal('git log --oneline -n 5')}
                  >
                    git log
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={terminalBusy || !ready}
                    onClick={() => void handleExecTerminal('git diff')}
                  >
                    git diff
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    title="在最大高度与默认高度之间切换"
                    onClick={toggleTerminalExpand}
                  >
                    {terminalHeight >= maxTerminalHeight(centerPaneRef.current?.clientHeight || 0) - 16 ? '还原' : '展开'}
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    onClick={() => setTerminalEntries([])}
                  >
                    清空
                  </button>
                  <button
                    type="button"
                    className="mini-btn"
                    onClick={() => setTerminalOpen(false)}
                  >
                    收起
                  </button>
                </div>
              </div>
              <div ref={terminalScrollRef} className="terminal-output">
                {terminalEntries.length === 0 ? (
                  <div className="terminal-welcome">
                    已就绪：可直接运行 <code>git --version</code>、<code>git init</code>、<code>git status</code>、<code>git log</code> 等项目命令，或点击上方「一键部署Git」。
                  </div>
                ) : (
                  terminalEntries.map((entry) => (
                    <div key={entry.id} className="terminal-entry">
                      <div className="terminal-cmd-line">
                        <span className="terminal-prompt">PS&gt;</span>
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
                  {terminalCwdRel ? `PS ${terminalCwdRel}>` : 'PS>'}
                </span>
                <input
                  ref={terminalInputRef}
                  aria-label="终端命令输入"
                  disabled={terminalBusy || !ready}
                  value={terminalInput}
                  placeholder="输入 PowerShell / Git 命令后按 Enter 执行（支持 ↑/↓ 历史、cls 清屏）"
                  onChange={(e) => setTerminalInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      void handleExecTerminal();
                    } else if (e.key === 'ArrowUp' && terminalHistory.length > 0) {
                      e.preventDefault();
                      const nextIdx = historyIdx < 0 ? terminalHistory.length - 1 : Math.max(0, historyIdx - 1);
                      setHistoryIdx(nextIdx);
                      setTerminalInput(terminalHistory[nextIdx]);
                    } else if (e.key === 'ArrowDown' && historyIdx >= 0) {
                      e.preventDefault();
                      const nextIdx = historyIdx + 1;
                      if (nextIdx >= terminalHistory.length) {
                        setHistoryIdx(-1);
                        setTerminalInput('');
                      } else {
                        setHistoryIdx(nextIdx);
                        setTerminalInput(terminalHistory[nextIdx]);
                      }
                    }
                  }}
                />
                <button
                  type="button"
                  className="mini-btn primary"
                  disabled={terminalBusy || !ready || !terminalInput.trim()}
                  onClick={() => void handleExecTerminal()}
                >
                  {terminalBusy ? '运行中…' : '运行'}
                </button>
              </div>
            </section>
            </>
          )}

          <div className="center-footer">
            <span>{dirty ? '未保存修改已暂存为本地草稿' : '代码与磁盘保持同步'}</span>
            <span>{livePreview ? `实时预览 ${livePreview.origin}` : '实时预览待机'}</span>
          </div>
        </main>

        <div
          {...resizerProps(
            'right',
            '调整中央栏与右栏宽度',
            paneWidths.right,
            MIN_RIGHT_WIDTH,
            MAX_RIGHT_WIDTH,
            'pane-resizer pane-resizer-right'
          )}
        />

        <AgentPanel
          project={project}
          ready={ready}
          busy={busy}
          gitInfo={gitInfo}
          curriculum={curriculum}
          selectedAssignmentId={selectedAssignmentId}
          selectedRoleId={selectedRoleId}
          currentSandboxId={currentSandboxId}
          onSelectAssignment={handleSelectAssignment}
          onSelectRole={setSelectedRoleId}
          onOpenRoleMap={() => {
            setRoleFilter('all');
            setRolePage(0);
            setDialog('roles');
          }}
          onInitStarter={(aid) => void handleOpenSandbox(aid)}
          onDeployGit={handleDeployGit}
          onOpenTerminal={openTerminalPanel}
          onViewProposalDiff={(items, focusPath) => {
            const idx = focusPath ? Math.max(0, items.findIndex((i) => i.path === focusPath)) : 0;
            setProposalDiff({ items, idx });
          }}
          onNotice={report}
          onApplied={async (changedPaths) => {
            const p = projectRef.current;
            if (!p) return;
            const updated = await refreshProject(p.project_id);
            const currentPath = fileRef.current?.path;
            const target =
              currentPath && updated.files.some((f) => f.path === currentPath && f.editable)
                ? currentPath
                : changedPaths.find((cp) => updated.files.some((f) => f.path === cp && f.editable));
            if (target) {
              if (!dirty) await loadFile(p.project_id, target, false);
              else if (fileRef.current) fileRef.current.revision = updated.revision;
            }
            await refreshLivePreview(p.project_id);
            await syncEvents();
          }}
        />
      </div>

      {dialog && (
        <div
          className="modal-backdrop"
          onKeyDown={(e) => {
            if (e.key === 'Escape') closeModal();
          }}
        >
          <section
            ref={modalRef}
            className={`modal${dialog === 'roles' ? ' roles-modal' : dialog === 'snapshots' ? ' wide-modal' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="dialog-title"
          >
            <div className="panel-title">
              <h2 id="dialog-title">
                {dialog === 'create'
                  ? '创建本地项目'
                  : dialog === 'derive'
                  ? '派生独立项目副本'
                  : dialog === 'file'
                  ? '新建项目文件'
                  : dialog === 'snapshots'
                  ? '项目快照、导出与操作记录'
                  : dialog === 'roles'
                  ? '13 位专业智能体角色图谱'
                  : '模型、工具与外观设置'}
              </h2>
              <button type="button" disabled={busy} onClick={closeModal}>
                关闭
              </button>
            </div>

            {dialog === 'create' && (
              <div className="modal-body-fixed">
                <label>
                  项目名称
                  <input value={projectName} onChange={(e) => setProjectName(e.target.value)} />
                </label>
                <div className="modal-field">
                  <span className="modal-field-label">存放目录</span>
                  <div className="path-picker">
                    <span>{parent?.display_path || '尚未选择'}</span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void operation(async () => setParent(await select('project_parent')))}
                    >
                      选择目录
                    </button>
                  </div>
                </div>
                <p className="muted">创建独立子目录，包含 index.html、styles.css 和 main.js。同名目录不会被覆盖。</p>
                <button
                  type="button"
                  className="primary"
                  disabled={busy || !parent || !projectName}
                  onClick={() => void operation(createProject)}
                >
                  创建项目
                </button>
              </div>
            )}

            {dialog === 'derive' && (
              <div className="modal-body-fixed">
                <label>
                  目标作业
                  <select
                    value={deriveTarget}
                    onChange={(e) => {
                      setDeriveTarget(e.target.value);
                      if (project) setDeriveName(`${project.name}-${e.target.value}`);
                    }}
                  >
                    <option value="P11">P11（从 P02 派生交互项目）</option>
                    <option value="P12">P12（从 P08 派生响应式项目）</option>
                  </select>
                </label>
                <label>
                  新副本名称
                  <input value={deriveName} onChange={(e) => setDeriveName(e.target.value)} />
                </label>
                <div className="modal-field">
                  <span className="modal-field-label">存放目录</span>
                  <div className="path-picker">
                    <span>{parent?.display_path || '尚未选择'}</span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void operation(async () => setParent(await select('project_derive')))}
                    >
                      选择派生目录
                    </button>
                  </div>
                </div>
                <p className="muted">复制当前项目文件与素材来源记录到新目录，原项目不会被修改。</p>
                <button
                  type="button"
                  className="primary"
                  disabled={busy || !parent || !deriveName || !project}
                  onClick={() =>
                    void operation(async () => {
                      const derived = await rpc<Project>('project.derive', {
                        source_project_id: project!.project_id,
                        target_assignment_id: deriveTarget,
                        name: deriveName,
                        location_token: parent!.token,
                      });
                      setParent(null);
                      setDialog(null);
                      await openRecent(derived.project_id, undefined, false);
                      report(`已派生独立项目：${derived.name}`);
                    })
                  }
                >
                  确认派生副本
                </button>
              </div>
            )}

            {dialog === 'file' && (
              <div className="modal-body-fixed">
                <label>
                  项目内相对路径
                  <input
                    value={newPath}
                    onChange={(e) => setNewPath(e.target.value)}
                    placeholder="pages/about.html"
                  />
                </label>
                <button
                  type="button"
                  className="primary"
                  disabled={busy || !project}
                  onClick={() =>
                    void operation(async () => {
                      const p = projectRef.current!;
                      await rpc('file.save', {
                        project_id: p.project_id,
                        path: newPath,
                        text: '',
                        base_hash: null,
                        expected_revision: p.revision,
                        operation_id: crypto.randomUUID(),
                        encoding: 'utf-8',
                      });
                      setDialog(null);
                      await refreshProject(p.project_id);
                      await loadFile(p.project_id, newPath, false);
                      report('文件已创建。');
                    })
                  }
                >
                  创建文件
                </button>
              </div>
            )}

            {dialog === 'settings' && (
              <div className="modal-body-fixed">
                <div className="sub-pills">
                  <button
                    type="button"
                    className={settingsTab === 'model' ? 'active' : ''}
                    onClick={() => setSettingsTab('model')}
                  >
                    模型 API 设置
                  </button>
                  <button
                    type="button"
                    className={settingsTab === 'tools' ? 'active' : ''}
                    onClick={() => setSettingsTab('tools')}
                  >
                    自定义编辑器与预览浏览器
                  </button>
                  <button
                    type="button"
                    className={settingsTab === 'appearance' ? 'active' : ''}
                    onClick={() => setSettingsTab('appearance')}
                  >
                    外观与主题
                  </button>
                </div>

                {settingsTab === 'model' ? (
                  <div className="settings-stack">
                    <p className="muted">
                      支持标准 HTTPS Chat Completions 接口及本机回环地址（如 127.0.0.1 / localhost）。密钥保存于 Windows 系统凭据。
                    </p>
                    <label>
                      API 地址
                      <input
                        aria-label="API地址"
                        placeholder="https://example.com/v1 或 http://127.0.0.1:8045/v1"
                        value={provider.base_url}
                        onChange={(e) => setProvider({ ...provider, base_url: e.target.value })}
                      />
                    </label>
                    <label>
                      模型 ID
                      <input
                        aria-label="模型ID"
                        value={provider.model}
                        onChange={(e) => setProvider({ ...provider, model: e.target.value })}
                      />
                    </label>
                    <label>
                      API 密钥
                      <input
                        aria-label="API密钥"
                        type="password"
                        autoComplete="new-password"
                        placeholder={provider.secret_configured ? '已保存系统凭据；留空保留' : '尚未配置'}
                        value={secret}
                        onChange={(e) => setSecret(e.target.value)}
                      />
                    </label>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={clearSecret}
                        onChange={(e) => setClearSecret(e.target.checked)}
                      />
                      删除已保存的密钥
                    </label>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={provider.native_schema}
                        onChange={(e) => setProvider({ ...provider, native_schema: e.target.checked })}
                      />
                      请求原生 JSON Schema
                    </label>
                    <div className="actions">
                      <button
                        type="button"
                        className="primary"
                        disabled={busy}
                        onClick={() =>
                          void operation(async () => {
                            try {
                              const saved = await invoke<Provider>('provider_save_config', {
                                config: {
                                  base_url: provider.base_url.trim(),
                                  model: provider.model.trim(),
                                  native_schema: provider.native_schema,
                                },
                                secret: secret || null,
                                clearSecret,
                              });
                              setProvider(saved);
                              setClearSecret(false);
                              report(
                                saved.secret_configured
                                  ? '模型设置已保存，密钥位于 Windows 凭据中。'
                                  : '模型设置已保存，密钥尚未配置。'
                              );
                            } finally {
                              setSecret('');
                            }
                          })
                        }
                      >
                        保存模型设置
                      </button>
                      <button
                        type="button"
                        disabled={busy || !provider.base_url.trim() || !provider.model.trim()}
                        onClick={() =>
                          void operation(async () => {
                            if (provider.base_url.trim() && provider.model.trim()) {
                              try {
                                const saved = await invoke<Provider>('provider_save_config', {
                                  config: {
                                    base_url: provider.base_url.trim(),
                                    model: provider.model.trim(),
                                    native_schema: provider.native_schema,
                                  },
                                  secret: secret || null,
                                  clearSecret,
                                });
                                setProvider(saved);
                                setClearSecret(false);
                              } finally {
                                setSecret('');
                              }
                            }
                            const id = crypto.randomUUID();
                            pending.current = id;
                            const result = await rpc<{
                              status?: string;
                              latency_ms?: number;
                              result?: { message?: string };
                            }>('provider.probe', {}, id);
                            const msgPart = result.result?.message ? ` · 响应: ${result.result.message}` : '';
                            setProviderResult(
                              `状态: ${String(result.status || '')} · 延迟: ${String(result.latency_ms ?? '-')}ms${msgPart}`
                            );
                            report(
                              result.status === 'ok' ? '模型连接与结构化输出探测通过。' : '模型尚未配置完整。',
                              result.status !== 'ok'
                            );
                          }, true)
                        }
                      >
                        测试连接
                      </button>
                    </div>
                    {providerResult && <div className="banner ok">{providerResult}</div>}
                  </div>
                ) : settingsTab === 'tools' ? (
                  <div className="settings-stack">
                    <label>
                      外部编辑器预设
                      <select
                        value={toolsCfg.editor_preset}
                        onChange={(e) =>
                          setToolsCfg({
                            ...toolsCfg,
                            editor_preset: e.target.value as ExternalToolsConfig['editor_preset'],
                          })
                        }
                      >
                        <option value="auto">自动选择（优先 VS Code / Cursor / 记事本）</option>
                        <option value="vscode">
                          VS Code {toolsCfg.detected.vscode ? '（已检测到）' : '（未检测到）'}
                        </option>
                        <option value="cursor">
                          Cursor {toolsCfg.detected.cursor ? '（已检测到）' : '（未检测到）'}
                        </option>
                        <option value="notepad">系统记事本 (Notepad)</option>
                        <option value="custom">自定义本地编辑器程序</option>
                      </select>
                    </label>
                    <div className="modal-field">
                      <label htmlFor="custom-editor-path">自定义编辑器路径（.exe / .cmd）</label>
                      <div className="path-picker">
                        <input
                          id="custom-editor-path"
                          value={toolsCfg.editor_path}
                          placeholder="留空或点击右侧选择本机编辑器程序…"
                          onChange={(e) => setToolsCfg({ ...toolsCfg, editor_path: e.target.value })}
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void operation(async () => {
                              const picked = await select('custom_editor');
                              if (picked) {
                                setToolsCfg((old) => ({
                                  ...old,
                                  editor_preset: 'custom',
                                  editor_path: picked.display_path,
                                }));
                              }
                            })
                          }
                        >
                          选择程序
                        </button>
                      </div>
                    </div>
                    <label>
                      默认实时预览方式
                      <select
                        value={toolsCfg.preview_mode}
                        onChange={(e) =>
                          setToolsCfg({
                            ...toolsCfg,
                            preview_mode: e.target.value as ExternalToolsConfig['preview_mode'],
                          })
                        }
                      >
                        <option value="split">内置分栏实时预览（代码 + 浏览器并排）</option>
                        <option value="browser_tab">内置全屏实时预览</option>
                        <option value="external_default">外置系统默认浏览器实时预览</option>
                        <option value="external_custom">自定义外置浏览器实时预览</option>
                      </select>
                    </label>
                    <div className="modal-field">
                      <label htmlFor="custom-browser-path">自定义浏览器路径（仅外置自定义模式使用）</label>
                      <div className="path-picker">
                        <input
                          id="custom-browser-path"
                          value={toolsCfg.browser_path}
                          placeholder="例如 msedge.exe / chrome.exe / firefox.exe…"
                          onChange={(e) => setToolsCfg({ ...toolsCfg, browser_path: e.target.value })}
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void operation(async () => {
                              const picked = await select('custom_browser');
                              if (picked) {
                                setToolsCfg((old) => ({
                                  ...old,
                                  preview_mode: 'external_custom',
                                  browser_path: picked.display_path,
                                }));
                              }
                            })
                          }
                        >
                          选择程序
                        </button>
                      </div>
                    </div>
                    <div className="modal-field">
                      <label htmlFor="sandbox-root-path">内置项目沙盒存放目录（P01–P13，可改到 D 盘等非系统盘）</label>
                      <div className="path-picker">
                        <input
                          id="sandbox-root-path"
                          aria-label="沙盒存放目录"
                          value={toolsCfg.sandbox_root || ''}
                          placeholder="留空使用默认目录，或点击右侧选择文件夹（如 D:\\学习\\前端沙盒）…"
                          onChange={(e) => setToolsCfg({ ...toolsCfg, sandbox_root: e.target.value })}
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void operation(async () => {
                              const picked = await select('sandbox_root');
                              if (picked) {
                                setToolsCfg((old) => ({
                                  ...old,
                                  sandbox_root: picked.display_path,
                                }));
                              }
                            })
                          }
                        >
                          选择目录
                        </button>
                        {toolsCfg.sandbox_root && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => setToolsCfg((old) => ({ ...old, sandbox_root: '' }))}
                          >
                            恢复默认
                          </button>
                        )}
                      </div>
                      {toolsCfg.effective_sandbox_root && (
                        <small className="muted">当前生效目录：{toolsCfg.effective_sandbox_root}</small>
                      )}
                    </div>
                    <div className="actions">
                      <button
                        type="button"
                        className="primary"
                        disabled={busy}
                        onClick={() =>
                          void operation(async () => {
                            const saved = await rpc<ExternalToolsConfig>('workspace.tools.save', {
                              editor_preset: toolsCfg.editor_preset,
                              editor_path: toolsCfg.editor_path,
                              preview_mode: toolsCfg.preview_mode,
                              browser_path: toolsCfg.browser_path,
                              sandbox_root: toolsCfg.sandbox_root || '',
                            });
                            setToolsCfg(saved);
                            if (saved.preview_mode === 'browser_tab') setViewMode('preview');
                            else if (saved.preview_mode === 'split') setViewMode('split');
                            report('外部编辑器、预览浏览器与沙盒目录设置已保存。');
                          })
                        }
                      >
                        保存工具设置
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="settings-stack">
                    <p className="muted">
                      选择工作台与代码编辑器的颜色主题，切换后立即生效并自动保存。
                    </p>
                    <div className="modal-field">
                      <span className="settings-field-label">界面颜色主题</span>
                      <div className="theme-switch settings-theme-switch" role="group" aria-label="界面主题模式">
                        {(
                          [
                            { id: 'system', label: '跟随系统' },
                            { id: 'light', label: '亮色模式' },
                            { id: 'dark', label: '暗色模式' },
                          ] as const
                        ).map((opt) => (
                          <button
                            key={opt.id}
                            type="button"
                            className={themeMode === opt.id ? 'active' : ''}
                            onClick={() => setThemeMode(opt.id)}
                          >
                            {opt.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}

            {dialog === 'snapshots' && (
              <div className="modal-body-fixed">
                <div className="sub-head">
                  <div className="sub-pills">
                    <button
                      type="button"
                      className={snapshotTab === 'snaps' ? 'active' : ''}
                      onClick={() => setSnapshotTab('snaps')}
                    >
                      安全快照 ({snapshots.length})
                    </button>
                    <button
                      type="button"
                      className={snapshotTab === 'events' ? 'active' : ''}
                      onClick={() => setSnapshotTab('events')}
                    >
                      操作记录 ({reversedEvents.length})
                    </button>
                  </div>
                  <div className="mini-actions">
                    <button
                      type="button"
                      className="mini-btn primary"
                      disabled={busy || !project}
                      onClick={() =>
                        void operation(async () => {
                          const id = projectRef.current!.project_id;
                          await rpc('snapshot.create', { project_id: id, label: '手动快照' });
                          await refreshProject(id);
                          report('快照已保存。');
                        })
                      }
                    >
                      ＋新建快照
                    </button>
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={busy || !project}
                      onClick={() =>
                        void operation(async () => {
                          if (dirty) {
                            report('先保存当前修改，再导出项目。', true);
                            return;
                          }
                          const p = projectRef.current!;
                          const selected = await select('export');
                          if (!selected) return;
                          const result = await rpc<{ destination: string }>('export.site', {
                            project_id: p.project_id,
                            expected_revision: p.revision,
                            location_token: selected.token,
                          });
                          report(`静态站点已导出：${result.destination}`);
                        })
                      }
                    >
                      导出静态站点
                    </button>
                  </div>
                </div>

                {snapshotTab === 'snaps' ? (
                  <>
                    <div className="compact-list">
                      {!snapshots.length ? (
                        <div className="compact-empty">暂无项目快照。</div>
                      ) : (
                        snapshots.slice(safeSnapPage * SNAP_PAGE, (safeSnapPage + 1) * SNAP_PAGE).map((s) => (
                          <button
                            key={s.snapshot_id}
                            type="button"
                            className="run-card"
                            disabled={busy}
                            onClick={() =>
                              void operation(async () => {
                                const diff = await rpc<RestoreDiff>('snapshot.diff', {
                                  project_id: projectRef.current!.project_id,
                                  snapshot_id: s.snapshot_id,
                                });
                                setDialog(null);
                                setRestoreIdx(0);
                                setRestore(diff);
                              })
                            }
                          >
                            <div className="run-card-top">
                              <strong>{s.label}</strong>
                              <span className="badge">对比与恢复</span>
                            </div>
                            <small className="muted">
                              {new Date(s.created_at * 1000).toLocaleString()} · {s.revision.slice(0, 12)}
                            </small>
                          </button>
                        ))
                      )}
                    </div>
                    {snapTotalPages > 1 && (
                      <div className="modal-pager">
                        <button type="button" className="mini-btn" disabled={safeSnapPage <= 0} onClick={() => setSnapPage((p) => p - 1)}>
                          ‹ 上一页
                        </button>
                        <span>
                          {safeSnapPage + 1} / {snapTotalPages}
                        </span>
                        <button
                          type="button"
                          className="mini-btn"
                          disabled={safeSnapPage >= snapTotalPages - 1}
                          onClick={() => setSnapPage((p) => p + 1)}
                        >
                          下一页 ›
                        </button>
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <div className="compact-list">
                      {!reversedEvents.length ? (
                        <div className="compact-empty">暂无操作记录。</div>
                      ) : (
                        reversedEvents.slice(safeEventPage * EVENT_PAGE, (safeEventPage + 1) * EVENT_PAGE).map((ev) => (
                          <div key={ev.seq} className="event-row">
                            <code>#{ev.seq}</code>
                            <span>{eventLabel(ev.kind)}</span>
                            <time>{new Date(ev.created_at * 1000).toLocaleTimeString()}</time>
                          </div>
                        ))
                      )}
                    </div>
                    {eventTotalPages > 1 && (
                      <div className="modal-pager">
                        <button type="button" className="mini-btn" disabled={safeEventPage <= 0} onClick={() => setEventPage((p) => p - 1)}>
                          ‹ 上一页
                        </button>
                        <span>
                          {safeEventPage + 1} / {eventTotalPages}
                        </span>
                        <button
                          type="button"
                          className="mini-btn"
                          disabled={safeEventPage >= eventTotalPages - 1}
                          onClick={() => setEventPage((p) => p + 1)}
                        >
                          下一页 ›
                        </button>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {dialog === 'roles' && curriculum && (
              <div className="modal-body-fixed">
                <div className="sub-head roles-sub-head">
                  <div className="sub-pills">
                    <button
                      type="button"
                      className={roleFilter === 'all' ? 'active' : ''}
                      onClick={() => {
                        setRoleFilter('all');
                        setRolePage(0);
                      }}
                    >
                      全部角色 (13)
                    </button>
                    <button
                      type="button"
                      className={roleFilter === 'chapter_lead' ? 'active' : ''}
                      onClick={() => {
                        setRoleFilter('chapter_lead');
                        setRolePage(0);
                      }}
                    >
                      1–10章主责 (10)
                    </button>
                    <button
                      type="button"
                      className={roleFilter === 'collaborator' ? 'active' : ''}
                      onClick={() => {
                        setRoleFilter('collaborator');
                        setRolePage(0);
                      }}
                    >
                      跨章协同 (3)
                    </button>
                  </div>
                  <div className="compact-pager">
                    <button type="button" className="mini-btn" disabled={safeRolePage <= 0} onClick={() => setRolePage((p) => p - 1)}>
                      ‹ 上一页
                    </button>
                    <span>
                      第 {safeRolePage + 1} / {roleTotalPages} 页
                    </span>
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={safeRolePage >= roleTotalPages - 1}
                      onClick={() => setRolePage((p) => p + 1)}
                    >
                      下一页 ›
                    </button>
                  </div>
                </div>

                <div className="role-map-grid">
                  {filteredRoles.slice(safeRolePage * ROLE_PAGE, (safeRolePage + 1) * ROLE_PAGE).map((r) => {
                    const theme = getRoleTheme(r.id);
                    const isCurrent = selectedRoleId === r.id;
                    return (
                      <article
                        key={r.id}
                        className={`role-map-card${isCurrent ? ' is-current' : ''}`}
                        style={{ borderLeft: `4px solid ${theme.color}` }}
                      >
                        <div className="role-map-card-head">
                          <div className="role-map-identity">
                            <RoleAvatar roleId={r.id} size="xl" />
                            <div className="role-map-title-stack">
                              <div className="role-map-title-row">
                                <strong className="role-map-title">{r.title}</strong>
                                {isCurrent && <span className="role-current-pill">当前</span>}
                              </div>
                              <div className="role-map-badges">
                                <span
                                  className="badge kind"
                                  style={{ background: theme.bg, borderColor: theme.border, color: theme.color }}
                                >
                                  {r.badge}
                                </span>
                                {r.id === 'tutor' ? (
                                  <span className="badge ok">全项目答疑</span>
                                ) : (
                                  <>
                                    <span className="badge">可诊断</span>
                                    <span className="badge ok">可生成</span>
                                    <span className="badge">可设计</span>
                                  </>
                                )}
                              </div>
                            </div>
                          </div>
                          <button
                            type="button"
                            className="role-switch-btn primary"
                            onClick={() => {
                              if (r.chapter_id !== 'all') {
                                const firstAid = curriculum?.chapters.find((c) => c.chapter_id === r.chapter_id)
                                  ?.assignment_ids[0];
                                if (firstAid) handleSelectAssignment(firstAid);
                              } else {
                                const currentCh = curriculum.chapters.find((c) =>
                                  c.assignment_ids.includes(selectedAssignmentId)
                                );
                                if (!currentCh || !currentCh.collaborators.includes(r.id)) {
                                  const targetCh = curriculum.chapters.find((c) => c.collaborators.includes(r.id));
                                  if (targetCh?.assignment_ids[0]) {
                                    handleSelectAssignment(targetCh.assignment_ids[0]);
                                  }
                                }
                              }
                              setSelectedRoleId(r.id);
                              setDialog(null);
                            }}
                          >
                            切换到此角色
                          </button>
                        </div>
                        <p className="role-map-desc" title={r.description}>
                          {r.description}
                        </p>
                        {r.focus.length > 0 && (
                          <ul className="role-map-focus">
                            {r.focus.slice(0, 2).map((item, idx) => (
                              <li key={idx} title={item}>
                                {item}
                              </li>
                            ))}
                          </ul>
                        )}
                        <p className="role-map-forbidden" title={r.forbidden}>
                          <strong>边界：</strong>
                          {r.forbidden}
                        </p>
                      </article>
                    );
                  })}
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {externalDiff && (
        <div
          className="modal-backdrop"
          onKeyDown={(e) => {
            if (e.key === 'Escape') closeModal();
          }}
        >
          <section ref={modalRef} className="modal diff-modal" role="dialog" aria-modal="true" aria-labelledby="diff-dialog-title">
            <div className="panel-title">
              <h2 id="diff-dialog-title">文件冲突对比（左栏：磁盘原代码 · 右栏：草稿 Diff）</h2>
              <button type="button" onClick={closeModal}>
                保留草稿并关闭
              </button>
            </div>
            <DiffViewer
              before={externalDiff.before}
              after={externalDiff.after}
              path={externalDiff.path}
              leftTitle="原代码（磁盘文件）"
              rightTitle="Diff 差异（当前草稿）"
            />
          </section>
        </div>
      )}

      {proposalDiff && (
        <div
          className="modal-backdrop"
          onKeyDown={(e) => {
            if (e.key === 'Escape') closeModal();
          }}
        >
          <section ref={modalRef} className="modal diff-modal" role="dialog" aria-modal="true" aria-labelledby="prop-diff-title">
            <div className="panel-title">
              <h2 id="prop-diff-title">
                AI 修改提案差异（{proposalDiff.items[proposalDiff.idx]?.path || '无变更'}）
              </h2>
              <button type="button" onClick={closeModal}>
                关闭
              </button>
            </div>
            <div className="sub-pills">
              {proposalDiff.items.map((item, idx) => (
                <button
                  key={item.path}
                  type="button"
                  className={proposalDiff.idx === idx ? 'active' : ''}
                  onClick={() => setProposalDiff({ ...proposalDiff, idx })}
                >
                  {item.kind} · {item.path}
                </button>
              ))}
            </div>
            <DiffViewer
              before={proposalDiff.items[proposalDiff.idx]?.before}
              after={proposalDiff.items[proposalDiff.idx]?.after}
              diffFallback={proposalDiff.items[proposalDiff.idx]?.diff}
              path={proposalDiff.items[proposalDiff.idx]?.path}
              kind={proposalDiff.items[proposalDiff.idx]?.kind}
              leftTitle="原代码"
              rightTitle="Diff 差异"
            />
          </section>
        </div>
      )}

      {restore && (
        <div
          className="modal-backdrop"
          onKeyDown={(e) => {
            if (e.key === 'Escape') closeModal();
          }}
        >
          <section ref={modalRef} className="modal diff-modal" role="dialog" aria-modal="true" aria-labelledby="restore-dialog-title">
            <div className="panel-title">
              <h2 id="restore-dialog-title">恢复快照：{restore.label}</h2>
              <button type="button" disabled={busy} onClick={closeModal}>
                返回
              </button>
            </div>
            <p className="muted">
              共 {restore.files.length} 个变更文件。恢复前会自动保存当前状态的安全快照，其余未管理文件保持不变。
            </p>
            {restore.files.length > 0 ? (
              <>
                <div className="sub-pills">
                  {restore.files.map((ch, idx) => (
                    <button
                      key={ch.path}
                      type="button"
                      className={restoreIdx === idx ? 'active' : ''}
                      onClick={() => setRestoreIdx(idx)}
                    >
                      {ch.kind} · {ch.path}
                    </button>
                  ))}
                </div>
                <DiffViewer
                  before={restore.files[restoreIdx]?.before}
                  after={restore.files[restoreIdx]?.after}
                  diffFallback={restore.files[restoreIdx]?.diff}
                  path={restore.files[restoreIdx]?.path}
                  kind={restore.files[restoreIdx]?.kind}
                  binary={restore.files[restoreIdx]?.binary}
                  leftTitle="原代码（当前文件）"
                  rightTitle="Diff 差异（恢复后快照）"
                />
              </>
            ) : (
              <div className="compact-empty">与当前项目内容完全一致。</div>
            )}
            <div className="actions">
              <button
                type="button"
                className="primary"
                disabled={busy || dirty || !restore.files.length}
                onClick={() =>
                  void operation(async () => {
                    const p = projectRef.current!;
                    const path = fileRef.current?.path;
                    await rpc('snapshot.restore', {
                      project_id: p.project_id,
                      snapshot_id: restore.snapshot_id,
                      confirm_token: restore.confirm_token,
                      operation_id: crypto.randomUUID(),
                    });
                    setRestore(null);
                    await refreshProject(p.project_id);
                    const chosen =
                      projectRef.current!.files.find((f) => f.path === path && f.editable)?.path ||
                      projectRef.current!.files.find((f) => f.editable)?.path;
                    if (chosen) await loadFile(p.project_id, chosen, false);
                    await refreshLivePreview(p.project_id);
                    report('已按快照恢复，恢复前的文件已保留在安全快照中。');
                  })
                }
              >
                确认按此差异恢复
              </button>
              {dirty && <span className="error">请先保存当前草稿，再恢复快照。</span>}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<Workbench />);
