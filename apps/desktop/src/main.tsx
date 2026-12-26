import React, { useEffect, useMemo, useRef, useState } from 'react';
import { invoke, listen, isWeb, requestId } from './transport';
import * as monaco from 'monaco-editor';
import editorWorker from 'monaco-editor/editor/editor.worker.js?worker';
import htmlWorker from 'monaco-editor/language/html/html.worker.js?worker';
import cssWorker from 'monaco-editor/language/css/css.worker.js?worker';
import jsonWorker from 'monaco-editor/language/json/json.worker.js?worker';
import tsWorker from 'monaco-editor/language/typescript/ts.worker.js?worker';
import './style.css';
import AgentPanel, { type ProposalReview } from './agent';
import type { SourceLocation } from './answer_body';
import { ProposalDiffReview } from './proposal_review';
import ProjectExplorer from './explorer';
import ModelSettings from './model_settings';
import TerminalDrawer from './terminal';
import { formatRpcError } from './errors';
import { RoleAvatar, getRoleTheme } from './role_icons';
import {
  AUTO_SAVE_DELAY_MS,
  AUTO_SAVE_KEY,
  createAutoSaveController,
  type AutoSaveController,
  type AutoSavePersistResult,
  type AutoSaveStatus,
} from './auto_save';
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
  type ProviderCollection,
  type RestoreDiff,
  type Snapshot,
  type TerminalExecResult,
} from './types';

type ThemeMode = 'system' | 'light' | 'dark';
const THEME_KEY = 'fla.theme';
const PRODUCT_TITLE = '分阶约束·渐进引导：多智能体协同的前端开发智能助学环境';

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

self.MonacoEnvironment = {
  getWorker(_id: string, label: string) {
    if (label === 'html') return new htmlWorker();
    if (label === 'css') return new cssWorker();
    if (label === 'json') return new jsonWorker();
    if (['typescript', 'javascript'].includes(label)) return new tsWorker();
    return new editorWorker();
  },
};

const HTML_VOID_TAGS = new Set([
  'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
  'link', 'meta', 'param', 'source', 'track', 'wbr',
]);

let monacoEnhancementsRegistered = false;
function ensureMonacoEnhancements() {
  if (monacoEnhancementsRegistered) return;
  monacoEnhancementsRegistered = true;

  const htmlTags = [
    'html', 'head', 'title', 'meta', 'link', 'style', 'body',
    'header', 'nav', 'main', 'section', 'article', 'aside', 'footer',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'div', 'span', 'br', 'hr',
    'ul', 'ol', 'li', 'dl', 'dt', 'dd',
    'a', 'img', 'figure', 'figcaption', 'audio', 'video', 'source',
    'strong', 'em', 'blockquote', 'code', 'pre',
    'table', 'thead', 'tbody', 'tr', 'th', 'td',
    'form', 'label', 'input', 'textarea', 'button', 'select', 'option',
  ];

  monaco.languages.registerCompletionItemProvider('html', {
    provideCompletionItems(model, position) {
      const linePrefix = model.getLineContent(position.lineNumber).slice(0, position.column - 1);
      // Already inside <...> tag or attribute context: let Monaco's built-in HTML worker handle it
      const lastLt = linePrefix.lastIndexOf('<');
      const lastGt = linePrefix.lastIndexOf('>');
      if (lastLt > lastGt) return { suggestions: [] };

      const word = model.getWordUntilPosition(position);
      const range = {
        startLineNumber: position.lineNumber,
        endLineNumber: position.lineNumber,
        startColumn: word.startColumn,
        endColumn: word.endColumn,
      };

      const suggestions: monaco.languages.CompletionItem[] = htmlTags.map((tag) => {
        const isVoid = HTML_VOID_TAGS.has(tag);
        let insertText = isVoid ? `<${tag}>$0` : `<${tag}>$0</${tag}>`;
        if (tag === 'a') insertText = '<a href="$1">$0</a>';
        else if (tag === 'img') insertText = '<img src="$1" alt="$2" />';
        else if (tag === 'link') insertText = '<link rel="stylesheet" href="$1" />';
        else if (tag === 'meta') insertText = '<meta name="$1" content="$2" />';
        else if (tag === 'input') insertText = '<input type="$1" name="$2" />';

        return {
          label: tag,
          kind: monaco.languages.CompletionItemKind.Snippet,
          documentation: `HTML <${tag}> 标签`,
          insertText,
          insertTextRules: monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
          range,
        };
      });

      return { suggestions };
    },
  });
}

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
      'policy.rechecked': '静态章节策略复核通过',
      'preview.passed': '静态章节策略复核通过',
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
const DEFAULT_RIGHT_WIDTH = 456;
const MIN_RIGHT_WIDTH = 280;
const MAX_RIGHT_WIDTH = 720;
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

export interface WorkbenchHost {
  defaultLockedProject?: boolean;
  defaultShowTopbarSlot?: boolean;
  resolveWorkspaceSession?: (
    initial: Record<string, unknown>,
    curriculum: CurriculumInfo,
  ) => Promise<{
    projectId: string;
    path?: string;
    assignmentId?: string;
    locked?: boolean;
    showTopbarSlot?: boolean;
    taskBrief?: { title: string; label?: string; focuses: string[] };
  } | null>;
  renderTopbarSlot?: (ctx: {
    project: Project | null;
    assignmentId: string;
    disabled: boolean;
    flushAndCommit: (submit: () => Promise<void>) => Promise<void>;
  }) => React.ReactNode;
  renderProfileExtra?: (portrait: Record<string, unknown>) => React.ReactNode;
  proposalSubmitClass?: string;
  proposalReadyHint?: (acceptedCount: number, rejectedCount: number) => string;
  trackEditor?: (
    editor: monaco.editor.IStandaloneCodeEditor,
    getContext: () => { projectId: string; filePath: string } | undefined,
  ) => () => void;
  onFileSelected?: (projectId: string, path: string, text: string, revision?: string) => void;
  onBeforeFileSave?: (projectId: string, path: string, text: string) => string | undefined;
  onAfterFileSave?: (
    projectId: string,
    path: string,
    version: string | undefined,
    operationId: string,
    trigger: 'student' | 'automatic',
  ) => void;
  extraGitParams?: (
    projectId: string,
    origin: 'student' | 'automatic_refresh' | 'automatic_commit',
  ) => Record<string, string>;
}

export default function Workbench({ host }: { host?: WorkbenchHost } = {}) {
  const hostRef = useRef(host);
  hostRef.current = host;
  const fileChoice = useRef(0);
  const fileLoad = useRef(0);
  const editBox = useRef<HTMLDivElement>(null);
  const ideGridRef = useRef<HTMLDivElement>(null);
  const centerPaneRef = useRef<HTMLElement>(null);
  const centerSplitRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<DragSession | null>(null);
  const terminalPrevHeightRef = useRef<number>(DEFAULT_TERMINAL_HEIGHT);
  const editor = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);
  const sourceMark = useRef<monaco.editor.IEditorDecorationsCollection | null>(null);
  const [pendingReveal, setPendingReveal] = useState<{ model: monaco.editor.ITextModel; range: monaco.Range } | null>(null);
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
  const [autoSave, setAutoSave] = useState<boolean>(() => readStoredBool(AUTO_SAVE_KEY, true));
  const conflictRef = useRef(false);
  const autoSaveCtrlRef = useRef<AutoSaveController | null>(null);
  const persistAutoSaveFn = useRef<() => Promise<AutoSavePersistResult>>(async () => ({ saved: false }));
  const [busy, setBusy] = useState(false);
  const [loadingPath, setLoadingPath] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [notice, setNotice] = useState('正在连接本地智能体后台并装配知识库…');
  const [failure, setFailure] = useState(false);

  const [curriculum, setCurriculum] = useState<CurriculumInfo | null>(null);
  const [selectedAssignmentId, setSelectedAssignmentId] = useState('P01');
  const [showTopbarSlot, setShowTopbarSlot] = useState(Boolean(host?.defaultShowTopbarSlot));
  const [lockedProject, setLockedProject] = useState(Boolean(host?.defaultLockedProject));
  const [customTaskBrief, setCustomTaskBrief] = useState<{ title: string; label?: string; focuses: string[] }>();
  const flushCodingRef = useRef<() => Promise<boolean>>(async () => true);
  const codingAssignment = useRef(selectedAssignmentId);
  codingAssignment.current = selectedAssignmentId;
  const [selectedRoleId, setSelectedRoleId] = useState('environment');
  const [roleSwitchSignal, setRoleSwitchSignal] = useState(0);

  const [viewMode, setViewMode] = useState<'code' | 'split' | 'preview'>(isWeb ? 'split' : 'code');
  const [themeMode, setThemeMode] = useState<ThemeMode>(readThemeMode);
  const [systemDark, setSystemDark] = useState<boolean>(
    () => typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-color-scheme: dark)').matches)
  );
  const effectiveTheme: 'light' | 'dark' =
    themeMode === 'system' ? (systemDark ? 'dark' : 'light') : themeMode;
  const [isMaximized, setIsMaximized] = useState(false);
  const [showExplorer, setShowExplorer] = useState<boolean>(() =>
    host?.defaultLockedProject ? true : readStoredBool(LEFT_VISIBLE_KEY, true)
  );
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
  const [previewImage, setPreviewImage] = useState<{ path: string; url: string; size: number } | null>(null);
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
  const [proposalDiff, setProposalDiff] = useState<(ProposalReview & { idx: number }) | null>(null);

  const [dialog, setDialog] = useState<'create' | 'file' | 'settings' | 'derive' | 'snapshots' | 'roles' | null>(null);
  const [settingsTab, setSettingsTab] = useState<'model' | 'tools' | 'appearance'>('model');
  const [snapshotTab, setSnapshotTab] = useState<'snaps' | 'events'>('snaps');
  const [snapPage, setSnapPage] = useState(0);
  const [eventPage, setEventPage] = useState(0);
  const [roleFilter, setRoleFilter] = useState<'all' | 'chapter_lead' | 'collaborator'>('all');

  const [projectName, setProjectName] = useState('我的前端项目');
  const [parent, setParent] = useState<{ token: string; display_path: string } | null>(null);
  const [newPath, setNewPath] = useState('new-page.html');
  const [providerCollection, setProviderCollection] = useState<ProviderCollection | null>(null);
  const [cancelable, setCancelable] = useState(false);
  const [gitInfo, setGitInfo] = useState<GitInfo | null>(null);
  const [deriveTarget, setDeriveTarget] = useState('P11');
  const [deriveName, setDeriveName] = useState('');

  const [terminalOpen, setTerminalOpen] = useState(false);
  const [terminalPendingCmd, setTerminalPendingCmd] = useState<string | undefined>(undefined);
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const [cursorPos, setCursorPos] = useState<{ line: number; col: number }>({ line: 1, col: 1 });
  const [autoSaveStatus, setAutoSaveStatus] = useState<AutoSaveStatus>('idle');

  const activeAssignmentMeta = useMemo(
    () => curriculum?.assignments.find((a) => a.id === selectedAssignmentId) || null,
    [curriculum, selectedAssignmentId]
  );

  function extractSandboxId(root?: string | null, sandboxBase?: string | null): string | null {
    if (!root) return null;
    const defaultMatch = /[\\/]sandboxes[\\/](P(?:0[1-9]|1[0-3]))$/i.exec(root);
    if (defaultMatch) return defaultMatch[1].toUpperCase();
    if (sandboxBase) {
      const normBase = sandboxBase.replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();
      const normRoot = root.replace(/\\/g, '/').replace(/\/+$/, '');
      if (normRoot.toLowerCase().startsWith(`${normBase}/`)) {
        const tail = normRoot.slice(normBase.length + 1);
        if (/^P(?:0[1-9]|1[0-3])$/i.test(tail)) return tail.toUpperCase();
      }
    }
    return null;
  }

  const currentSandboxId = useMemo(
    () => extractSandboxId(project?.root, toolsCfg.effective_sandbox_root || toolsCfg.sandbox_root),
    [project?.root, toolsCfg.effective_sandbox_root, toolsCfg.sandbox_root]
  );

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

  function updateConflict(value: boolean) {
    conflictRef.current = value;
    setConflict(value);
  }

  function canLeave() {
    if (!fileRef.current || editor.current?.getValue() === baseRef.current) return true;
    rememberDraft();
    return window.confirm('当前文件有未保存修改。继续切换时会保留本地草稿，稍后打开此文件可恢复。');
  }

  async function prepareLeave(): Promise<boolean> {
    autoSaveCtrlRef.current?.cancel();
    await autoSaveCtrlRef.current?.waitForIdle();
    if (!fileRef.current || editor.current?.getValue() === baseRef.current) return true;
    if (autoSaveCtrlRef.current?.isEnabled() && !conflictRef.current && !projectRef.current?.blocked) {
      const res = await persistAutoSaveFn.current();
      if (res.saved && !res.stillDirty) {
        autoSaveCtrlRef.current?.markClean();
        return true;
      }
    }
    return canLeave();
  }

  const modalOpen = Boolean(dialog);
  const inlineDiffOpen = Boolean(externalDiff || restore || proposalDiff);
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
  }, [modalOpen, dialog]);

  function closeModal() {
    if (busyRef.current) return;
    if (dialog) {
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
    if (!modalOpen && !inlineDiffOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeModal();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [modalOpen, inlineDiffOpen, dialog, externalDiff, restore, proposalDiff]);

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

  async function refreshLivePreview(projectId: string, preferredEntry?: string, studentRefresh = false): Promise<LivePreviewInfo | null> {
    try {
      const info = await rpc<LivePreviewInfo>('preview.live', {
        project_id: projectId,
        entry: preferredEntry || previewEntry || 'index.html',
        ...(studentRefresh ? { student_refresh: true, assignment_id: selectedAssignmentId } : {}),
      });
      setLivePreview(info);
      setPreviewEntry(info.entry);
      setPreviewNonce((n) => n + 1);
      return info;
    } catch {
      setLivePreview(null);
      setPreviewImage(null);
      return null;
    }
  }

  async function loadFile(id: string, path: string, keepDraft = true) {
    const load = ++fileLoad.current;
    setPreviewImage(null);
    const data = await rpc<FileData>('file.read', { project_id: id, path });
    if (load !== fileLoad.current) return false;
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
    setOpenTabs((prev) => {
      if (prev.includes(path)) return prev;
      const next = [...prev, path];
      return next.length > 8 ? next.slice(next.length - 8) : next;
    });
    updateConflict(changed);
    autoSaveCtrlRef.current?.markClean();
    const old = editor.current?.getModel();
    editor.current?.setModel(null);
    old?.dispose();
    const uri = monaco.Uri.from({ scheme: 'inmemory', path: `/${id}/${path}` });
    const existing = monaco.editor.getModel(uri);
    if (existing && !existing.isDisposed()) existing.dispose();
    const model = monaco.editor.createModel(value, language(path), uri);
    editor.current?.setModel(model);
    hostRef.current?.onFileSelected?.(id, path, model.getValue(), value === data.text ? data.revision : undefined);
    editor.current?.updateOptions({ readOnly: busyRef.current });
    setDirty(value !== base);
    if (/\.html?$/i.test(path) && projectRef.current) {
      void refreshLivePreview(projectRef.current.project_id, path);
    }
    return changed;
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

  async function openRecent(
    id: string,
    path?: string,
    checkLeave = true,
    currOverride?: CurriculumInfo,
    sandboxBaseOverride?: string
  ) {
    if (checkLeave && !(await prepareLeave())) return;
    const switchingProject = projectRef.current?.project_id !== id;
    if (switchingProject) setOpenTabs([]);
    const current = await refreshProject(id);
    const sbId = extractSandboxId(
      current.root,
      sandboxBaseOverride ?? (toolsCfg.effective_sandbox_root || toolsCfg.sandbox_root)
    );
    if (sbId) {
      syncAssignmentSelection(sbId, currOverride || curriculum);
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
    if (current.blocked) {
      report('项目因未知外部修改暂停写入；文件和快照已保留。', true);
    } else {
      report('');
    }
  }

  function syncAssignmentSelection(
    assignmentId: string,
    currData: CurriculumInfo | null,
    preferredRoleId?: string
  ) {
    setSelectedAssignmentId(assignmentId);
    if (preferredRoleId) {
      setSelectedRoleId(preferredRoleId);
      return;
    }
    const assign = currData?.assignments.find((a) => a.id === assignmentId);
    if (assign) {
      const ch = currData?.chapters.find((c) => c.chapter_id === assign.chapter_id);
      if (ch) {
        setSelectedRoleId((prev) =>
          prev === 'tutor' || prev === 'review' || prev === 'asset' ? prev : ch.lead_role
        );
      }
    }
  }

  async function initialize() {
    await rpc('system.health');
    setReady(true);
    const [initial, prov, curr, tCfg] = await Promise.all([
      rpc<{ workspace: { project_id: string; path: string } | null; projects: Project[]; database_id: string } & Record<string, unknown>>(
        'workspace.get'
      ),
      rpc<ProviderCollection>('provider.list'),
      rpc<CurriculumInfo>('curriculum.bootstrap'),
      rpc<ExternalToolsConfig>('workspace.tools.get'),
    ]);
    databaseId.current = initial.database_id;
    cursor.current = Number(localStorage.getItem(`event_cursor:${initial.database_id}`) || 0);
    setProjects(initial.projects);
    setProviderCollection(prov);
    setCurriculum(curr);
    setToolsCfg(tCfg);
    if (tCfg.preview_mode === 'browser_tab') setViewMode('preview');

    if (curr.chapters.length) {
      const ch01 = curr.chapters[0];
      setSelectedRoleId(ch01.lead_role);
      setSelectedAssignmentId(ch01.assignment_ids[0] || 'P01');
    }

    await syncEvents();
    const session = await hostRef.current?.resolveWorkspaceSession?.(initial, curr);
    if (session) {
      setLockedProject(session.locked ?? false);
      if (session.showTopbarSlot !== undefined) setShowTopbarSlot(session.showTopbarSlot);
      setCustomTaskBrief(session.taskBrief);
      if (session.assignmentId) syncAssignmentSelection(session.assignmentId, curr);
      await openRecent(session.projectId, session.path, false, curr);
    } else if (initial.workspace && initial.projects.some((p) => p.project_id === initial.workspace!.project_id)) {
      await openRecent(
        initial.workspace.project_id,
        initial.workspace.path,
        false,
        curr,
        tCfg.effective_sandbox_root || tCfg.sandbox_root
      );
    } else {
      try {
        setGitInfo(await rpc('git.detect', {}));
      } catch {}
      report(
        isWeb
          ? '独立项目沙盒与 13 位专业角色已就绪；可在右侧下拉框选择项目，或新建/上传目录。'
          : '独立项目沙盒与 13 位专业角色已就绪；可在右侧下拉框选择项目，或新建/打开本地目录。'
      );
    }
  }

  async function operation(action: () => Promise<void>, allowCancel = false, skipSync = false) {
    if (busyRef.current) return;
    autoSaveCtrlRef.current?.cancel();
    markBusy(true);
    setCancelable(allowCancel);
    try {
      await autoSaveCtrlRef.current?.waitForIdle();
      await action();
      if (!skipSync) await syncEvents();
    } catch (e) {
      const text = formatRpcError(e);
      if (text.includes('REVISION_CONFLICT')) updateConflict(true);
      report(text, true);
    } finally {
      pending.current = '';
      setCancelable(false);
      markBusy(false);
    }
  }

  function reconnectBackend(notice: string) {
    return operation(async () => {
      rememberDraft();
      await invoke('agent_restart');
      await initialize();
      report(notice);
    });
  }

  useEffect(() => {
    const hot = import.meta.hot;
    if (!hot) return;
    let retry: number | undefined;
    const reload = () => {
      window.clearTimeout(retry);
      if (busyRef.current) {
        retry = window.setTimeout(reload, 250);
      } else {
        void reconnectBackend('Python 后端已重新加载，工作区已恢复。');
      }
    };
    hot.on('fla:backend-change', reload);
    return () => {
      window.clearTimeout(retry);
      hot.off('fla:backend-change', reload);
    };
  }, []);

  async function persistCurrentFile(trigger: 'student' | 'automatic' = 'student'): Promise<{
    projectName: string;
    path: string;
    warnings: string[];
    stillDirty: boolean;
  } | null> {
    const f = fileRef.current;
    const p = projectRef.current;
    const ed = editor.current;
    if (!f || !p || !ed) return null;
    const savedText = ed.getValue();
    if (savedText === baseRef.current) return null;
    const version = hostRef.current?.onBeforeFileSave?.(p.project_id, f.path, savedText);
    const operationId = requestId();
    const result = await rpc<{ revision: string; hash: string; warnings: string[] }>('file.save', {
      project_id: p.project_id,
      path: f.path,
      text: savedText,
      base_hash: f.hash,
      expected_revision: f.revision,
      encoding: f.encoding,
      operation_id: operationId,
      assignment_id: selectedAssignmentId,
    });
    hostRef.current?.onAfterFileSave?.(p.project_id, f.path, version, operationId, trigger);
    if (projectRef.current?.project_id === p.project_id) {
      const byteSize = new TextEncoder().encode(savedText).length;
      const updatedProj: Project = {
        ...projectRef.current,
        revision: result.revision,
        files: projectRef.current.files.map((item) =>
          item.path === f.path ? { ...item, hash: result.hash, size: byteSize } : item
        ),
      };
      projectRef.current = updatedProj;
      setProject(updatedProj);
    }
    const sameFile = fileRef.current?.project_id === p.project_id && fileRef.current?.path === f.path;
    if (sameFile) {
      baseRef.current = savedText;
      const nextFile = { ...fileRef.current!, revision: result.revision, hash: result.hash };
      fileRef.current = nextFile;
      setFile(nextFile);
      const currentText = editor.current?.getValue() ?? savedText;
      const stillDirty = currentText !== savedText;
      if (stillDirty) {
        rememberDraft();
        setDirty(true);
      } else {
        localStorage.removeItem(draftKey(p.project_id, f.path));
        setDirty(false);
      }
      return { projectName: p.name, path: f.path, warnings: result.warnings, stillDirty };
    }
    localStorage.removeItem(draftKey(p.project_id, f.path));
    return { projectName: p.name, path: f.path, warnings: result.warnings, stillDirty: false };
  }

    persistAutoSaveFn.current = async (): Promise<AutoSavePersistResult> => {
    const p = projectRef.current;
    if (!p) return { saved: false };
    try {
      const saved = await persistCurrentFile('automatic');
      if (!saved) {
        return {
          saved: false,
          stillDirty: Boolean(editor.current && editor.current.getValue() !== baseRef.current),
        };
      }
      if (saved.warnings.length) {
        report('已自动保存；检测到疑似敏感信息，导出前请移除。', true);
      }
      void refreshLivePreview(p.project_id);
      void syncEvents();
      return { saved: true, stillDirty: saved.stillDirty, warnings: saved.warnings };
    } catch (e) {
      const text = formatRpcError(e);
      if (text.includes('REVISION_CONFLICT')) {
        updateConflict(true);
        report('检测到外部修改，自动保存已暂停；请对比差异或重新载入。', true);
        return { saved: false, conflict: true, error: text };
      }
      report(`自动保存失败（草稿已保留）：${text}`, true);
      return { saved: false, error: text };
    }
  };

  async function saveFile() {
    const p = projectRef.current;
    if (!p) return;
    const saved = await persistCurrentFile();
    if (!saved) return;
    updateConflict(false);
    if (!saved.stillDirty) {
      autoSaveCtrlRef.current?.markClean();
    } else {
      autoSaveCtrlRef.current?.schedule();
    }
    await refreshProject(p.project_id);
    await refreshLivePreview(p.project_id);
    report(
      saved.warnings.length
        ? '已保存；检测到疑似敏感信息，导出前请移除。'
        : '已保存并创建安全快照，实时预览已刷新。',
      saved.warnings.length > 0
    );
  }

  async function select(kind: string) {
    return invoke<{ token: string; display_path: string } | null>('select_path', { kind });
  }

  async function chooseOpen() {
    if (!(await prepareLeave())) return;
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
    if (!projectRef.current || !(await prepareLeave())) return;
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
      updateConflict(false);
      autoSaveCtrlRef.current?.markClean();
      setSnapshots([]);
      setLivePreview(null);
      setPreviewImage(null);
      setPreviewEntry('index.html');
      setOpenTabs([]);
      setExternalDiff(null);
      setProposalDiff(null);
      try {
        setGitInfo(await rpc('git.detect', {}));
      } catch {
        setGitInfo(null);
      }
      report('');
    });
  }

  async function handleResetSandbox(assignmentId: string) {
    if (currentSandboxId !== assignmentId) return;
    if (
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
        reset: true,
      });
      if (res.project?.project_id) {
        const prefix = draftKey(res.project.project_id, '');
        for (const k of Object.keys(localStorage)) {
          if (k.startsWith(prefix)) localStorage.removeItem(k);
        }
      }
      syncAssignmentSelection(assignmentId, curriculum);
      await openRecent(res.project.project_id, undefined, false);
      report(`已重置 ${assignmentId} 独立沙盒（${res.paths.join('、')}），重置前安全快照已保存。`);
    });
  }

  async function handleOpenExternal(target: 'editor' | 'explorer' | 'browser', relPath?: string) {
    const p = projectRef.current;
    if (!p) return;
    if (isWeb && target === 'browser') {
      if (livePreview) window.open(livePreview.url, '_blank', 'noopener,noreferrer');
      else report('当前项目没有可预览的 HTML 页面。', true);
      return;
    }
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
    if (initialCmd !== undefined) setTerminalPendingCmd(initialCmd);
  }

  async function handleRefreshGit(origin: 'student' | 'automatic_refresh' = 'student') {
    const p = projectRef.current;
    if (!p) return;
    try {
      const gi = await rpc<GitInfo>('git.status', {
        project_id: p.project_id,
        ...(hostRef.current?.extraGitParams?.(p.project_id, origin) ?? {}),
      });
      setGitInfo(gi);
    } catch {
      const gi = await rpc<GitInfo>('git.detect', { project_id: p.project_id }).catch(() => null);
      setGitInfo(gi);
    }
  }

  async function handleStageAllGit() {
    const p = projectRef.current;
    if (!p) return;
    await operation(async () => {
      const result = await rpc<TerminalExecResult>('terminal.exec', { project_id: p.project_id, command: 'git add .', cwd_rel: '' });
      if (result.exit_code !== 0) throw result.stderr || 'Git 暂存失败';
      await handleRefreshGit('automatic_refresh');
      report('已暂存全部更改 (git add .)。');
    });
  }

  async function handleCommitGit(message: string) {
    const p = projectRef.current;
    if (!p) return;
    const safeMsg = message.replace(/"/g, '\\"');
    await operation(async () => {
      const staged = await rpc<TerminalExecResult>('terminal.exec', {
        project_id: p.project_id, command: 'git add .', cwd_rel: '',
        ...(hostRef.current?.extraGitParams?.(p.project_id, 'automatic_commit') ?? {}),
      });
      if (staged.exit_code !== 0) throw staged.stderr || 'Git 暂存失败';
      const committed = await rpc<TerminalExecResult>('terminal.exec', {
        project_id: p.project_id,
        command: `git commit -m "${safeMsg}"`,
        cwd_rel: '',
      });
      if (committed.exit_code !== 0) throw committed.stderr || committed.stdout || 'Git 提交失败';
      await handleRefreshGit('automatic_refresh');
      await syncEvents();
      report(`已提交：${message}`);
    });
  }

  async function handleDeployGit(opts?: { userName?: string; userEmail?: string; initialCommit?: boolean }) {
    const p = projectRef.current;
    if (!p) {
      report('请先打开或载入一个本地项目，再部署 Git 环境。', true);
      return;
    }
    await operation(async () => {
      const res = await rpc<GitSetupResult>('git.setup', {
        project_id: p.project_id,
        user_name: opts?.userName || '',
        user_email: opts?.userEmail || '',
        init_archive: true,
        initial_commit: opts?.initialCommit ?? true,
      });
      setGitInfo(res.git_info);
      await refreshProject(p.project_id);
      await refreshLivePreview(p.project_id);
      await syncEvents();
      report(res.message);
    });
  }

  async function checkExternal() {
    if (busyRef.current || autoSaveCtrlRef.current?.isSaving() || !fileRef.current || !projectRef.current) return;
    const f = fileRef.current;
    const p = projectRef.current;
    const choice = fileChoice.current;
    try {
      const disk = await rpc<FileData>('file.read', { project_id: f.project_id, path: f.path });
      if (fileRef.current !== f || fileChoice.current !== choice || busyRef.current ||
          autoSaveCtrlRef.current?.isSaving()) return;
      if (disk.hash !== f.hash) {
        const hasLocalEdits = editor.current?.getValue() !== baseRef.current;
        if (!hasLocalEdits) {
          await refreshProject(p.project_id);
          if (fileRef.current !== f || fileChoice.current !== choice || busyRef.current) return;
          await loadFile(f.project_id, f.path, false);
          await refreshLivePreview(p.project_id);
          report('检测到外部编辑器保存的修改，已自动同步最新内容与预览。');
        } else {
          updateConflict(true);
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
    writeStoredBool(AUTO_SAVE_KEY, autoSave);
    autoSaveCtrlRef.current?.setEnabled(autoSave);
  }, [autoSave]);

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
    ensureMonacoEnhancements();
    editor.current = monaco.editor.create(editBox.current, {
      value: '',
      language: 'html',
      theme: effectiveTheme === 'dark' ? 'fla-dark' : 'fla-light',
      automaticLayout: true,
      minimap: { enabled: false },
      fontSize: 14,
      wordWrap: 'on',
      unicodeHighlight: { ambiguousCharacters: false },
      quickSuggestions: { other: true, comments: false, strings: true },
      suggestOnTriggerCharacters: true,
      acceptSuggestionOnEnter: 'on',
      tabCompletion: 'on',
      snippetSuggestions: 'inline',
      autoClosingBrackets: 'always',
      autoClosingQuotes: 'always',
      autoClosingDelete: 'always',
      autoSurround: 'languageDefined',
      ariaLabel: '项目文件编辑器',
      readOnly: true,
    });
    sourceMark.current = editor.current.createDecorationsCollection();
    const stopHostTracking = hostRef.current?.trackEditor?.(editor.current, () => {
      const selected = fileRef.current;
      return selected ? { projectId: selected.project_id, filePath: selected.path } : undefined;
    });
    type CodingBatch = { project_id: string; assignment_id: string; source_ref: string; metadata: { active_ms: number; editor_chars: number; pasted_chars: number; path: string; first_edit_ms: number; last_edit_ms: number } };
    let batch: CodingBatch | null = null;
    let lastEdit = 0;
    let lastContext = "";
    const queue: CodingBatch[] = [];
    let sending: Promise<boolean> | null = null;
    function finishBatch() {
      if (batch) queue.push(batch);
      batch = null;
    }
    async function flushCoding(): Promise<boolean> {
      finishBatch();
      if (sending) return sending;
      sending = (async () => {
        try {
          while (queue.length) {
            await rpc('memory.record', { ...queue[0], activity_type: 'coding_session' });
            queue.shift();
          }
          return true;
        } catch { return false; /* retry the same batch at the next heartbeat */ }
      })();
      try { return await sending; } finally { sending = null; }
    }
    flushCodingRef.current = flushCoding;
    function trackCoding(chars: number) {
      const f = fileRef.current;
      const p = projectRef.current;
      if (!f || !p || f.project_id !== p.project_id || !/\.(html?|css|js)$/i.test(f.path) || !editor.current?.hasTextFocus() || document.hidden) return;
      const assignment_id = codingAssignment.current;
      const context = `${p.project_id}:${assignment_id}:${f.path}`;
      if (context !== lastContext) {
        finishBatch();
        lastEdit = 0;
        lastContext = context;
      }
      const editedAt = Date.now();
      if (!batch) batch = { project_id: p.project_id, assignment_id, source_ref: requestId(), metadata: { active_ms: 0, editor_chars: 0, pasted_chars: 0, path: f.path, first_edit_ms: editedAt, last_edit_ms: editedAt } };
      batch.metadata.last_edit_ms = editedAt;
      const now = performance.now();
      const gap = now - lastEdit;
      if (lastEdit && gap <= 60000) batch.metadata.active_ms += Math.round(gap);
      lastEdit = now;
      batch.metadata.editor_chars += chars;
    }
    const codingTimer = setInterval(() => void flushCoding(), 15000);
    const blurCoding = editor.current.onDidBlurEditorText(() => { lastEdit = 0; void flushCoding(); });
    const pasteCoding = editor.current.onDidPaste((event) => {
      if (!batch) return;
      const chars = editor.current?.getModel()?.getValueInRange(event.range).length ?? 0;
      const pasted = Math.min(chars, batch.metadata.editor_chars);
      batch.metadata.editor_chars -= pasted;
      batch.metadata.pasted_chars += pasted;
    });
    const autoSaveCtrl = createAutoSaveController({
      delayMs: AUTO_SAVE_DELAY_MS,
      initialEnabled: readStoredBool(AUTO_SAVE_KEY, true),
      canSave: () =>
        Boolean(
          fileRef.current &&
          projectRef.current &&
          editor.current &&
          !projectRef.current.blocked &&
          !conflictRef.current &&
          !busyRef.current &&
          editor.current.getValue() !== baseRef.current
        ),
      isBusy: () => busyRef.current,
      isDirty: () => Boolean(fileRef.current && editor.current && editor.current.getValue() !== baseRef.current),
      persist: () => persistAutoSaveFn.current(),
      onStatusChange: (status) => setAutoSaveStatus(status),
    });
    autoSaveCtrlRef.current = autoSaveCtrl;
    const cursorChange = editor.current.onDidChangeCursorPosition((e) => {
      setCursorPos({ line: e.position.lineNumber, col: e.position.column });
    });
    const blurAutoSave = editor.current.onDidBlurEditorText(() => {
      autoSaveCtrl.scheduleOnBlur();
    });
    const change = editor.current.onDidChangeModelContent((e) => {
      if (!e.isFlush && !e.isUndoing && !e.isRedoing) trackCoding(e.changes.reduce((sum, item) => sum + item.text.length, 0));
      sourceMark.current?.clear();
      setDirty(editor.current!.getValue() !== baseRef.current);
      rememberDraft();
      if (!e.isFlush) autoSaveCtrl.schedule();
      if (e.isFlush || e.isUndoing || e.isRedoing || e.changes.length !== 1 || e.changes[0].text !== '>') return;
      const ed = editor.current;
      const model = ed?.getModel();
      const changeRange = e.changes[0].range;
      const pos = new monaco.Position(changeRange.startLineNumber, changeRange.startColumn + 1);
      if (!ed || !model || model.getLanguageId() !== 'html') return;
      const linePrefix = model.getLineContent(pos.lineNumber).slice(0, pos.column - 1);
      const match = /<([a-zA-Z][a-zA-Z0-9-]*)(?:\s[^<>]*?)?>$/.exec(linePrefix);
      if (!match) return;
      const tag = match[1].toLowerCase();
      if (HTML_VOID_TAGS.has(tag) || linePrefix.endsWith('/>')) return;
      const restOfLine = model.getLineContent(pos.lineNumber).slice(pos.column - 1);
      if (restOfLine.startsWith(`</${tag}>`)) return;
      ed.executeEdits('auto-close-html-tag', [
        {
          range: new monaco.Range(pos.lineNumber, pos.column, pos.lineNumber, pos.column),
          text: `</${match[1]}>`,
        },
      ]);
      ed.setPosition(pos);
    });
    editor.current.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
      document.getElementById('save-file')?.click();
    });
    void operation(initialize);
    const timer = setInterval(() => void checkExternal(), 3000);
    const focus = () => void checkExternal();
    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') void autoSaveCtrl.flush();
    };
    const onWindowBlur = () => {
      void autoSaveCtrl.flush();
    };
    const onPageHide = () => {
      rememberDraft();
      void autoSaveCtrl.flush();
    };
    window.addEventListener('focus', focus);
    document.addEventListener('visibilitychange', onVisibilityChange);
    window.addEventListener('blur', onWindowBlur);
    window.addEventListener('pagehide', onPageHide);
    let dispose: (() => void) | undefined;
    void listen('agent-event', () => void syncFn.current())
      .then((fn) => {
        dispose = fn;
      })
      .catch(() => {});
    return () => {
      clearInterval(timer);
      clearInterval(codingTimer);
      blurCoding.dispose();
      pasteCoding.dispose();
      stopHostTracking?.();
      void flushCoding();
      window.removeEventListener('focus', focus);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.removeEventListener('blur', onWindowBlur);
      window.removeEventListener('pagehide', onPageHide);
      dispose?.();
      blurAutoSave.dispose();
      cursorChange.dispose();
      autoSaveCtrl.dispose();
      autoSaveCtrlRef.current = null;
      change.dispose();
      editor.current?.getModel()?.dispose();
      editor.current?.dispose();
    };
  }, []);

  useEffect(() => {
    if (lockedProject) setShowExplorer(true);
  }, [lockedProject]);

  useEffect(() => {
    if (!lockedProject) writeStoredBool(LEFT_VISIBLE_KEY, showExplorer);
  }, [showExplorer, lockedProject]);

  useEffect(() => {
    const onGlobalShortcut = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      const key = e.key.toLowerCase();
      if (!e.shiftKey && key === 'b' && !lockedProject) {
        e.preventDefault();
        setShowExplorer((v) => !v);
      } else if (!e.shiftKey && key === 'j' && ready) {
        e.preventDefault();
        setTerminalOpen((v) => !v);
      } else if (e.shiftKey && key === 'i') {
        e.preventDefault();
        setShowAgent((v) => !v);
      }
    };
    window.addEventListener('keydown', onGlobalShortcut);
    return () => window.removeEventListener('keydown', onGlobalShortcut);
  }, [lockedProject, ready]);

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

  async function handleImportLocalAsset(opts?: { author?: string; license?: string }): Promise<string | null> {
    const p = projectRef.current;
    if (!p) return null;
    let importedPath: string | null = null;
    await operation(async () => {
      const selected = await select('asset');
      if (!selected) return;
      const author = opts?.author?.trim() || 'unknown';
      const license = opts?.license?.trim() || 'unknown';
      const imported = await rpc<{ path: string }>('asset.import', {
        project_id: p.project_id,
        expected_revision: p.revision,
        operation_id: requestId(),
        location_token: selected.token,
        author,
        license,
      });
      importedPath = imported.path;
      await refreshProject(p.project_id);
      if (fileRef.current) fileRef.current.revision = projectRef.current!.revision;
      await refreshLivePreview(p.project_id);
      report(`已导入 ${imported.path}（许可状态：${license}）。`);
    });
    return importedPath;
  }

  async function handleSelectAssignment(assignmentId: string, preferredRoleId?: string) {
    if (!assignmentId) return;
    if (lockedProject && assignmentId !== selectedAssignmentId) {
      report('当前项目已锁定，请在当前题目中继续。');
      return;
    }
    if (lockedProject || currentSandboxId === assignmentId) {
      syncAssignmentSelection(assignmentId, curriculum, preferredRoleId);
      if (preferredRoleId) setRoleSwitchSignal((n) => n + 1);
      return;
    }
    await operation(async () => {
      report(`正在切换项目 ${assignmentId}…`);
      let savedInfo: { projectName: string; path: string; warnings: string[] } | null = null;
      const curProj = projectRef.current;
      const curFile = fileRef.current;
      if (curProj && curFile && editor.current && editor.current.getValue() !== baseRef.current) {
        rememberDraft();
        if (curProj.blocked) {
          throw new Error('当前项目因未知外部修改已暂停写入，请先处理或恢复后再切换（草稿已保留）。');
        }
        savedInfo = await persistCurrentFile();
      }
      let res: {
        status: string;
        assignment_id: string;
        paths: string[];
        title: string;
        project: Project;
      };
      try {
        res = await rpc<{
          status: string;
          assignment_id: string;
          paths: string[];
          title: string;
          project: Project;
        }>('curriculum.open_sandbox', {
          assignment_id: assignmentId,
          reset: false,
        });
      } catch (err) {
        if (savedInfo && curProj) {
          await refreshProject(curProj.project_id).catch(() => {});
          throw new Error(
            `原项目「${savedInfo.projectName} / ${savedInfo.path}」已自动保存，但打开 ${assignmentId} 沙盒失败：${formatRpcError(err)}`
          );
        }
        throw err;
      }
      await openRecent(res.project.project_id, undefined, false);
      syncAssignmentSelection(assignmentId, curriculum, preferredRoleId);
      if (preferredRoleId) setRoleSwitchSignal((n) => n + 1);
      const savedNote = savedInfo
        ? savedInfo.warnings.length
          ? `已自动保存「${savedInfo.projectName} / ${savedInfo.path}」（检测到疑似敏感信息，导出前请移除），`
          : `已自动保存「${savedInfo.projectName} / ${savedInfo.path}」，`
        : '';
      const loadedNote =
        res.status === 'created'
          ? `已创建并载入 ${assignmentId} 独立沙盒（${res.paths.length} 个初始文件）。`
          : `已切换至 ${assignmentId} 独立沙盒（保留原有修改）。`;
      report(savedNote + loadedNote, Boolean(savedInfo?.warnings.length));
    });
  }

  // A full-screen preview hides Monaco with display:none. Reveal only after React
  // restores the split pane and operation() releases the editor's read-only lock.
  React.useLayoutEffect(() => {
    if (!pendingReveal || busy) return;
    const { model, range } = pendingReveal;
    const ed = editor.current;
    setPendingReveal(null);
    if (!ed || ed.getModel() !== model || model.isDisposed() || !sourceMark.current?.length) return;
    ed.layout();
    ed.setSelection(range);
    ed.focus();
    ed.revealRangeInCenter(range, monaco.editor.ScrollType.Immediate);
  }, [pendingReveal, busy]);

  function locateSource(projectId: string, { path, line, evidence }: SourceLocation) {
    const project = projectRef.current;
    const needle = evidence.trim();
    if (!project || project.project_id !== projectId || !project.files.some(f => f.path === path && f.editable)
        || !needle || /[\r\n]/.test(needle)) {
      report('当前项目中没有可定位的对应源码，请重新诊断。', true);
      return;
    }
    if (inlineDiffOpen) {
      report('请先关闭当前差异视图，再定位源码。', true);
      return;
    }
    const sameFile = fileRef.current?.project_id === projectId && fileRef.current.path === path;
    void (async () => {
      if (!sameFile && !(await prepareLeave())) return;
      void operation(async () => {
        // Keep a live draft and its undo stack intact. For a clean file, also check
        // the disk hash in case an external edit beat the periodic refresh.
        if (!sameFile) await loadFile(projectId, path);
        if (sameFile || editor.current?.getValue() !== baseRef.current) {
          const disk = await rpc<FileData>('file.read', { project_id: projectId, path });
          if (disk.hash !== fileRef.current?.hash) {
            if (editor.current?.getValue() !== baseRef.current) {
              updateConflict(true);
              report('磁盘和草稿均已变化，请先处理冲突再定位。', true);
              return;
            }
            await loadFile(projectId, path, false);
          }
        }
        const ed = editor.current;
        const model = ed?.getModel();
        if (!model || !ed || projectRef.current?.project_id !== projectId || fileRef.current?.path !== path) return;
        setPreviewImage(null);
        setViewMode(mode => mode === 'preview' ? 'split' : mode);
        sourceMark.current?.clear();
        const matches = model.findMatches(needle, false, false, true, null, false, 2);
        if (matches.length !== 1) {
          report(matches.length ? '这段源码在当前文件中出现多次，请重新诊断。' : '这段源码已发生变化，请重新诊断。', true);
          return;
        }
        const range = matches[0].range;
        sourceMark.current?.set([{
          range,
          options: { isWholeLine: true, className: 'source-target-line', linesDecorationsClassName: 'source-target-gutter' },
        }, { range, options: { inlineClassName: 'source-target-text' } }]);
        setPendingReveal({ model, range });
        report(`已定位 ${path}:${range.startLineNumber}${range.startLineNumber === line ? '' : `（原第 ${line} 行，已按源码重新定位）`}`);
      });
    })();
  }

  function handleSelectFile(f: FileItem) {
    if (!project) return;
    if (f.editable) {
      if (
        fileRef.current?.project_id === project.project_id &&
        fileRef.current?.path === f.path &&
        !previewImage
      ) {
        return;
      }
      const choice = ++fileChoice.current;
      void (async () => {
        if (!(await prepareLeave()) || choice !== fileChoice.current) return;
        if (viewMode === 'preview') setViewMode('split');
        void operation(async () => {
          setLoadingPath(f.path);
          report(`正在加载 ${f.path}…`);
          try {
            const hasConflict = await loadFile(project.project_id, f.path);
            if (!hasConflict) report('');
          } finally {
            setLoadingPath(null);
          }
        }, false, true);
      })();
    } else if (/\.(png|jpe?g|gif|webp|ico)$/i.test(f.path)) {
      if (previewImage?.path === f.path) return;
      if (viewMode === 'preview') setViewMode('split');
      void operation(async () => {
        setLoadingPath(f.path);
        report(`正在加载图片 ${f.path}…`);
        try {
          const origin = livePreview?.origin || (await refreshLivePreview(project.project_id))?.origin;
          if (!origin) {
            report(`无法加载图片预览：${f.path}`, true);
            return;
          }
          const encoded = f.path.split('/').map(encodeURIComponent).join('/');
          const pid = encodeURIComponent(project.project_id);
          setPreviewImage({ path: f.path, url: `${origin}/p/${pid}/${encoded}?t=${Date.now()}`, size: f.size });
          report('');
        } finally {
          setLoadingPath(null);
        }
      }, false, true);
    } else {
      report(`${f.path} 为二进制/媒体资源，不支持在代码编辑器中直接打开。`);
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

  function closeTab(tabPath: string) {
    setOpenTabs((prev) => {
      if (prev.length <= 1) return prev;
      const idx = prev.indexOf(tabPath);
      if (idx === -1) return prev;
      const next = prev.filter((p) => p !== tabPath);
      if (file?.path === tabPath && project) {
        const fallbackPath = next[Math.min(idx, next.length - 1)];
        const item = project.files.find((f) => f.path === fallbackPath) || {
          path: fallbackPath,
          editable: true,
          size: 0,
          hash: '',
        };
        handleSelectFile(item);
      }
      return next;
    });
  }

  const topbar = (
      <header
        className="topbar"
        onMouseDown={(e) => {
          if (isWeb || e.button !== 0) return;
          if ((e.target as HTMLElement).closest('button, input, select, a, .no-drag')) return;
          void invoke<boolean>('window_control', { action: 'drag' }).catch(() => {});
        }}
        onDoubleClick={(e) => {
          if (isWeb || (e.target as HTMLElement).closest('button, input, select, a, .no-drag')) return;
          void invoke<boolean>('window_control', { action: 'toggle_maximize' })
            .then((v) => setIsMaximized(Boolean(v)))
            .catch(() => {});
        }}
      >
        <div className="brand" title={PRODUCT_TITLE}>
          <span className="logo" role="img" aria-label={PRODUCT_TITLE}>
            <img src={effectiveTheme === 'dark' ? './logo-dark.svg' : './logo-light.svg'} width={26} height={26} alt="" />
          </span>
          <h1>astep-agent</h1>
          {project && (
            <span
              className="topbar-project-pill active"
              title={currentSandboxId ? `${currentSandboxId} · ${project.name}` : project.name}
            >
              {currentSandboxId ? `${currentSandboxId} · ${project.name}` : project.name}
            </span>
          )}
        </div>

        <div
          className={`topbar-status${failure ? ' error' : ''}`}
          role="status"
          aria-live={failure ? 'assertive' : 'polite'}
          style={!notice && !cancelable ? { visibility: 'hidden' } : undefined}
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
          {showTopbarSlot && hostRef.current?.renderTopbarSlot?.({
            project,
            assignmentId: selectedAssignmentId,
            disabled: !ready || busy,
            flushAndCommit: async (submit) => {
              if (busyRef.current) throw '工作台正在保存，请稍后再提交。';
              autoSaveCtrlRef.current?.cancel();
              markBusy(true);
              try {
                await autoSaveCtrlRef.current?.waitForIdle();
                await persistCurrentFile();
                if (!await flushCodingRef.current()) {
                  throw '编码记录尚未上传，请检查网络后重试。';
                }
                await submit();
              } finally {
                markBusy(false);
              }
            },
          })}
          <div className="view-toggles" role="group" aria-label="视图面板开关">
            <button
              type="button"
              className={showExplorer ? 'active' : ''}
              aria-label={showExplorer ? '隐藏左文件栏' : '显示左文件栏'}
              aria-pressed={showExplorer}
              title={showExplorer ? '隐藏左文件栏 (Ctrl+B)' : '显示左文件栏 (Ctrl+B)'}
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
              className={terminalOpen ? 'active' : ''}
              disabled={!ready}
              aria-label={terminalOpen ? '隐藏下终端栏' : '显示下终端栏'}
              aria-pressed={terminalOpen}
              title={terminalOpen ? '隐藏下终端栏 (Ctrl+J)' : '显示下终端栏 (Ctrl+J)'}
              onClick={() => setTerminalOpen((open) => !open)}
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
            <button
              type="button"
              className={showAgent ? 'active' : ''}
              aria-label={showAgent ? '隐藏右智能体栏' : '显示右智能体栏'}
              aria-pressed={showAgent}
              title={showAgent ? '隐藏右智能体栏 (Ctrl+Shift+I)' : '显示右智能体栏 (Ctrl+Shift+I)'}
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
          </div>
          <button
            type="button"
            className="btn-ghost topbar-theme-btn"
            aria-label="快速切换主题"
            title={`主题：${themeMode === 'system' ? '跟随系统' : themeMode === 'light' ? '亮色' : '暗色'}（点击切换）`}
            onClick={() => setThemeMode((m) => (m === 'system' ? 'light' : m === 'light' ? 'dark' : 'system'))}
          >
            {themeMode === 'system' ? (
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="2" y="2.5" width="12" height="8.5" rx="1.5" stroke="currentColor" strokeWidth="1.3" />
                <path d="M5.5 13.5h5M8 11v2.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
              </svg>
            ) : themeMode === 'light' ? (
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <circle cx="8" cy="8" r="3" stroke="currentColor" strokeWidth="1.3" />
                <path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
              </svg>
            ) : (
              <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M13.2 9.8A5.5 5.5 0 0 1 6.2 2.8a5.5 5.5 0 1 0 7 7z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
              </svg>
            )}
          </button>
          {!lockedProject && (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => {
                setSnapshotTab('snaps');
                setDialog('snapshots');
              }}
            >
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M2.5 8a5.5 5.5 0 1 0 1.6-3.9L2.5 5.7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M2.5 2.5v3.2h3.2M8 5v3.2l2.1 1.3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              快照与导出
              {snapshots.length > 0 && <span className="topbar-count-badge">{snapshots.length}</span>}
            </button>
          )}
          {!lockedProject && <button
            type="button"
            onClick={() => {
              setSettingsTab('model');
              setDialog('settings');
            }}
          >
            模型与系统设置
          </button>}
          {!lockedProject && (
            <div className="conn-group">
              <span className={`connection ${ready ? 'ok' : ''}`}>{ready ? '已连接' : '连接中'}</span>
              <button
                type="button"
                className="conn-reconnect"
                disabled={busy}
                onClick={() => void reconnectBackend('后台已重连，事件游标与工作区已恢复。')}
              >
                重连后台
              </button>
            </div>
          )}
        </nav>

        {!isWeb && <div className="win-controls" aria-label="窗口控制">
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
              void (async () => {
                if (!(await prepareLeave())) return;
                void invoke<boolean>('window_control', { action: 'close' }).catch(() => {});
              })();
            }}
          >
            <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
              <path d="M1.5 1.5l7 7M8.5 1.5l-7 7" stroke="currentColor" strokeWidth="1.2" />
            </svg>
          </button>
        </div>}
      </header>
  );

  return (
    <div
      className={`workbench-shell${isWeb ? ' web-workbench' : ''}${
        resizing ? ` is-resizing ${resizing === 'terminal' ? 'is-resizing-row' : 'is-resizing-col'}` : ''
      }`}
    >
      {!isWeb && topbar}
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
        {isWeb && topbar}
        <ProjectExplorer
          fixedProject={lockedProject}
          project={project}
          projects={projects}
          activePath={previewImage?.path || file?.path || null}
          loadingPath={loadingPath}
          dirty={dirty}
          busy={busy}
          ready={ready}
          gitInfo={gitInfo}
          protectedFiles={activeAssignmentMeta?.protected_files || []}
          activeAssignmentId={selectedAssignmentId}
          currentSandboxId={currentSandboxId}
          onSelectProject={(id) => void operation(() => openRecent(id))}
          onCreateProject={() => {
            void (async () => {
              if (await prepareLeave()) {
                setParent(null);
                setDialog('create');
              }
            })();
          }}
          onOpenProject={() => void operation(chooseOpen)}
          onDeriveProject={() => {
            void (async () => {
              if (project && (await prepareLeave())) {
                setParent(null);
                setDeriveName(`${project.name}-${deriveTarget}`);
                setDialog('derive');
              }
            })();
          }}
          onCloseProject={() => void closeProject()}
          onSelectFile={handleSelectFile}
          onNewFile={() => {
            void (async () => {
              if (await prepareLeave()) setDialog('file');
            })();
          }}
          onImportAsset={() => void handleImportLocalAsset()}
          onResetSandbox={() => void handleResetSandbox(selectedAssignmentId)}
          onOpenExternal={(t, rel) => void handleOpenExternal(t, rel)}
          onRefreshGit={handleRefreshGit}
          onStageAllGit={handleStageAllGit}
          onCommitGit={handleCommitGit}
          onInitGit={() => handleDeployGit()}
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
          {project && openTabs.length > 0 && !inlineDiffOpen && (
            <div className="editor-tabs-bar" role="tablist" aria-label="已打开文件标签">
              {openTabs.map((tabPath) => {
                const isActive = !previewImage && file?.path === tabPath;
                const ext = (tabPath.split('.').pop() || '').toLowerCase();
                const name = tabPath.split('/').pop() || tabPath;
                return (
                  <button
                    key={tabPath}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    className={`editor-tab${isActive ? ' active' : ''}`}
                    title={tabPath}
                    onClick={() => {
                      const item = project.files.find((f) => f.path === tabPath) || {
                        path: tabPath,
                        editable: true,
                        size: 0,
                        hash: '',
                      };
                      handleSelectFile(item);
                    }}
                  >
                    <span className={`tab-ext-dot ext-${ext}`} aria-hidden="true" />
                    <span className="editor-tab-name">{name}</span>
                    {isActive && dirty && <span className="tab-dirty-dot" aria-hidden="true">●</span>}
                    {openTabs.length > 1 && (
                      <span
                        role="button"
                        tabIndex={0}
                        className="editor-tab-close"
                        aria-label={`关闭标签 ${tabPath}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          closeTab(tabPath);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            e.stopPropagation();
                            closeTab(tabPath);
                          }
                        }}
                      >
                        ×
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}
          <div className="center-toolbar">
            <div className="file-title-group">
              <strong>
                {previewImage?.path || file?.path || '尚未打开文件'}
                {!previewImage && dirty ? ' ●' : ''}
              </strong>
              <small>{previewImage ? '图片预览' : file?.encoding || 'UTF-8'}</small>
              {loadingPath && <span className="loading-pill" role="status">加载中…</span>}
              {!previewImage && file && activeAssignmentMeta?.protected_files.includes(file.path) && (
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
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path d="M5.5 4L2 8l3.5 4M10.5 4L14 8l-3.5 4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  仅代码
                </button>
                <button
                  type="button"
                  className={viewMode === 'split' ? 'active' : ''}
                  onClick={() => setViewMode('split')}
                >
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" stroke="currentColor" strokeWidth="1.3" />
                    <path d="M8 2.5v11" stroke="currentColor" strokeWidth="1.3" />
                  </svg>
                  代码+预览
                </button>
                <button
                  type="button"
                  className={viewMode === 'preview' ? 'active' : ''}
                  onClick={() => setViewMode('preview')}
                >
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" stroke="currentColor" strokeWidth="1.3" />
                    <path d="M1.5 5.5h13" stroke="currentColor" strokeWidth="1.2" />
                  </svg>
                  全屏预览
                </button>
              </div>
              {!isWeb && <button
                type="button"
                className="mini-btn btn-ghost toolbar-ghost-btn"
                disabled={busy || !project}
                title="使用配置的外部编辑器打开"
                onClick={() => void handleOpenExternal('editor', file?.path)}
              >
                <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path d="M9.5 2.5h4v4M13.5 2.5L7.5 8.5M6.5 4H3.5a1 1 0 0 0-1 1v7.5a1 1 0 0 0 1 1H11a1 1 0 0 0 1-1V9.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                外置编辑器
              </button>}
              <button
                type="button"
                className="mini-btn btn-ghost toolbar-ghost-btn"
                disabled={busy || !project}
                title="在外置浏览器打开实时预览"
                onClick={() => void handleOpenExternal('browser')}
              >
                <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.3" />
                  <path d="M2.5 8h11M8 2.5a8.5 8.5 0 0 1 0 11M8 2.5a8.5 8.5 0 0 0 0 11" stroke="currentColor" strokeWidth="1.1" />
                </svg>
                {isWeb ? '新标签页预览' : '外置预览'}
              </button>
              <button
                type="button"
                id="auto-save-toggle"
                className={`mini-btn auto-save-toggle${autoSave ? ' active' : ''}`}
                aria-pressed={autoSave}
                title={
                  autoSave
                    ? '已开启代码自动保存（停顿约 1.2 秒、切换文件或切出窗口时自动保存并刷新预览），点击关闭'
                    : '代码自动保存已关闭，点击开启'
                }
                onMouseDown={() => autoSaveCtrlRef.current?.cancel()}
                onClick={() => setAutoSave((v) => !v)}
              >
                <span className="auto-save-dot" aria-hidden="true" />
                自动保存{autoSave ? '：开' : '：关'}
              </button>
              <button
                type="button"
                id="save-file"
                className="primary mini-save"
                disabled={busy || !file || !dirty || project?.blocked}
                onMouseDown={() => autoSaveCtrlRef.current?.cancel()}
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

          {inlineDiffOpen && (
            <section className="inline-diff-panel" aria-label="左右栏代码差异对比">
              {externalDiff && (
                <>
                  <div className="inline-diff-header">
                    <strong>文件冲突对比（左栏：磁盘原代码 · 右栏：草稿 Diff）</strong>
                    <button type="button" className="mini-btn" onClick={() => setExternalDiff(null)}>
                      保留草稿并返回编辑器
                    </button>
                  </div>
                  <DiffViewer
                    before={externalDiff.before}
                    after={externalDiff.after}
                    path={externalDiff.path}
                    leftTitle="原代码（磁盘文件）"
                    rightTitle="Diff 差异（当前草稿）"
                  />
                </>
              )}

              {!externalDiff && proposalDiff && (
                <ProposalDiffReview
                  key={proposalDiff.id}
                  items={proposalDiff.items}
                  units={proposalDiff.units}
                  submitButtonClass={hostRef.current?.proposalSubmitClass}
                  readyHint={hostRef.current?.proposalReadyHint}
                  activeIdx={proposalDiff.idx}
                  onSelectIdx={(idx) => setProposalDiff({ ...proposalDiff, idx })}
                  onApply={proposalDiff.apply}
                  onFinished={() => setProposalDiff(null)}
                  onClose={() => setProposalDiff(null)}
                />
              )}

              {!externalDiff && !proposalDiff && restore && (
                <>
                  <div className="inline-diff-header">
                    <div>
                      <strong>恢复快照：{restore.label}</strong>
                      <small className="muted" style={{ marginLeft: 10 }}>
                        共 {restore.files.length} 个变更文件；恢复前自动保存当前安全快照
                      </small>
                    </div>
                    <div className="mini-actions">
                      {dirty && <span className="error">请先保存当前草稿再恢复</span>}
                      <button
                        type="button"
                        className="mini-btn primary"
                        disabled={busy || dirty || !restore.files.length}
                        onClick={() =>
                          void operation(async () => {
                            const p = projectRef.current!;
                            const path = fileRef.current?.path;
                            await rpc('snapshot.restore', {
                              project_id: p.project_id,
                              snapshot_id: restore.snapshot_id,
                              confirm_token: restore.confirm_token,
                              operation_id: requestId(),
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
                      <button type="button" className="mini-btn" disabled={busy} onClick={() => setRestore(null)}>
                        返回编辑器
                      </button>
                    </div>
                  </div>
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
                </>
              )}
            </section>
          )}

          <div
            ref={centerSplitRef}
            className={`center-split mode-${viewMode}`}
            style={inlineDiffOpen ? { display: 'none' } : undefined}
          >
            <div className="code-column" style={viewMode === 'split' ? { flex: `0 0 ${codeRatio}%` } : undefined}>
              <div ref={editBox} className="monaco-host" style={previewImage ? { display: 'none' } : undefined} />
              {previewImage && (
                <div className="image-preview-pane">
                  <img src={previewImage.url} alt={previewImage.path} />
                  <div className="image-preview-meta">
                    <span>相对路径：<code>{previewImage.path}</code></span>
                    <span>大小：{(previewImage.size / 1024).toFixed(1)} KB</span>
                    <button type="button" className="mini-btn" onClick={() => setPreviewImage(null)}>
                      返回代码编辑
                    </button>
                  </div>
                </div>
              )}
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
                    <span className="vp-dim-pill" aria-label="当前预览宽度">
                      {vpWidth > 0 ? `${vpWidth}px` : '100%'}
                    </span>
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={!project}
                      onClick={() => {
                        if (!project) return;
                        void (async () => {
                          if (autoSaveCtrlRef.current?.isEnabled() && dirty && !conflictRef.current && !project.blocked) {
                            await autoSaveCtrlRef.current.flush();
                          }
                          await refreshLivePreview(project.project_id, previewEntry, true);
                        })();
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
                      {isWeb ? '新标签页' : '外置打开'}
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
                      sandbox={isWeb ? 'allow-scripts' : undefined}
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
              <TerminalDrawer
                open={terminalOpen}
                ready={ready}
                project={project}
                height={terminalHeight}
                maxHeight={maxTerminalHeight(centerPaneRef.current?.clientHeight || 0)}
                initialCommand={terminalPendingCmd}
                onConsumeInitialCommand={() => setTerminalPendingCmd(undefined)}
                onToggleExpand={toggleTerminalExpand}
                onClosePanel={() => setTerminalOpen(false)}
                onDeployGit={handleDeployGit}
                onGitInfo={(gi) => setGitInfo(gi)}
                onProjectMutated={async () => {
                  const p = projectRef.current;
                  if (!p) return;
                  await refreshProject(p.project_id);
                  await refreshLivePreview(p.project_id);
                  await syncEvents();
                }}
                onNotice={report}
              />
            </>
          )}

          <footer className="center-statusbar" aria-label="编辑器状态栏">
            <div className="statusbar-left">
              <span className="statusbar-save">
                <span
                  className={`statusbar-dot ${
                    autoSaveStatus === 'error'
                      ? 'err'
                      : dirty || autoSaveStatus === 'pending' || autoSaveStatus === 'saving'
                        ? 'warn'
                        : 'ok'
                  }`}
                  aria-hidden="true"
                />
                {autoSaveStatus === 'saving'
                  ? '正在保存…'
                  : autoSaveStatus === 'pending'
                    ? '待自动保存'
                    : autoSaveStatus === 'error'
                      ? '保存失败'
                      : dirty
                        ? '未保存更改'
                        : autoSaveStatus === 'saved'
                          ? '已自动保存'
                          : autoSave
                            ? '自动保存就绪'
                            : '手动保存'}
              </span>
              <span className="statusbar-preview-badge">
                <span className={`live-dot ${livePreview ? 'on' : ''}`} aria-hidden="true" />
                {livePreview ? '实时预览运行中' : '预览未启动'}
              </span>
            </div>
            <div className="statusbar-right">
              {file && !previewImage && (
                <>
                  <span>行 {cursorPos.line}, 列 {cursorPos.col}</span>
                  <span className="statusbar-sep" aria-hidden="true">|</span>
                  <span>
                    {({
                      html: 'HTML',
                      css: 'CSS',
                      javascript: 'JS',
                      json: 'JSON',
                      markdown: 'MD',
                      plaintext: 'TEXT',
                    } as Record<string, string>)[language(file.path)] || 'TEXT'}
                  </span>
                  <span className="statusbar-sep" aria-hidden="true">|</span>
                  <span>{file.encoding || 'UTF-8'}</span>
                </>
              )}
            </div>
          </footer>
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
          fixedProject={lockedProject}
          customTaskBrief={customTaskBrief}
          renderProfileExtra={hostRef.current?.renderProfileExtra}
          ready={ready}
          busy={busy}
          gitInfo={gitInfo}
          curriculum={curriculum}
          selectedAssignmentId={selectedAssignmentId}
          selectedRoleId={selectedRoleId}
          roleSwitchSignal={roleSwitchSignal}
          currentSandboxId={currentSandboxId}
          onSelectAssignment={(aid) => void handleSelectAssignment(aid)}
          onSelectRole={setSelectedRoleId}
          onOpenRoleMap={() => {
            setRoleFilter('all');
            setDialog('roles');
          }}
          onResetSandbox={(aid) => void handleResetSandbox(aid)}
          onImportAsset={handleImportLocalAsset}
          onSelectProjectFile={handleSelectFile}
          onLocateSource={locateSource}
          onDeployGit={handleDeployGit}
          onOpenTerminal={openTerminalPanel}
          onViewProposalDiff={(review, focusPath) => {
            const idx = focusPath ? Math.max(0, review.items.findIndex((i) => i.path === focusPath)) : 0;
            setProposalDiff({ ...review, idx });
          }}
          onNotice={report}
          onApplied={async (projectId, changedPaths, kind) => {
            if (projectRef.current?.project_id !== projectId) return;
            const choice = fileChoice.current;
            if (kind === 'proposal') {
              setProposalDiff(null);
              setViewMode((mode) => mode === 'preview' ? 'code' : mode);
            }
            const updated = await refreshProject(projectId);
            const currentPath = fileRef.current?.path;
            const target =
              currentPath && updated.files.some((f) => f.path === currentPath && f.editable)
                ? currentPath
                : changedPaths.find((cp) => updated.files.some((f) => f.path === cp && f.editable));
            if (target && choice === fileChoice.current && !busyRef.current) {
              if (editor.current?.getValue() === baseRef.current) await loadFile(projectId, target, false);
              else if (fileRef.current) fileRef.current.revision = updated.revision;
            }
            await refreshLivePreview(projectId);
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
              <button
                type="button"
                disabled={busy}
                onClick={closeModal}
                aria-label={dialog === 'settings' ? '关闭设置' : undefined}
                title={dialog === 'settings' ? '关闭设置' : undefined}
              >
                {dialog === 'settings' ? <span aria-hidden="true">×</span> : '关闭'}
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
                      {isWeb ? '使用工作区' : '选择目录'}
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
                      {isWeb ? '使用工作区' : '选择派生目录'}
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
                        operation_id: requestId(),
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
                  {!isWeb && <button
                    type="button"
                    className={settingsTab === 'tools' ? 'active' : ''}
                    onClick={() => setSettingsTab('tools')}
                  >
                    自定义编辑器与预览浏览器
                  </button>}
                  <button
                    type="button"
                    className={settingsTab === 'appearance' ? 'active' : ''}
                    onClick={() => setSettingsTab('appearance')}
                  >
                    外观与主题
                  </button>
                </div>

                {settingsTab === 'model' ? (
                  providerCollection ? (
                    <ModelSettings collection={providerCollection} onCollection={setProviderCollection}
                      busy={busy} operation={operation} report={report} setPendingId={(id) => { pending.current = id; }} />
                  ) : <p className="muted">等待后台加载模型配置…</p>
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
                          if (
                            autoSaveCtrlRef.current?.isEnabled() &&
                            editor.current &&
                            fileRef.current &&
                            editor.current.getValue() !== baseRef.current &&
                            !conflictRef.current &&
                            !projectRef.current?.blocked
                          ) {
                            await persistAutoSaveFn.current();
                          }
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
                          if (
                            autoSaveCtrlRef.current?.isEnabled() &&
                            editor.current &&
                            fileRef.current &&
                            editor.current.getValue() !== baseRef.current &&
                            !conflictRef.current &&
                            !projectRef.current?.blocked
                          ) {
                            const res = await persistAutoSaveFn.current();
                            if (res.saved) await refreshProject(projectRef.current!.project_id);
                          }
                          if (editor.current && fileRef.current && editor.current.getValue() !== baseRef.current) {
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
                      onClick={() => setRoleFilter('all')}
                    >
                      全部角色 (13)
                    </button>
                    <button
                      type="button"
                      className={roleFilter === 'chapter_lead' ? 'active' : ''}
                      onClick={() => setRoleFilter('chapter_lead')}
                    >
                      1–10章主责 (10)
                    </button>
                    <button
                      type="button"
                      className={roleFilter === 'collaborator' ? 'active' : ''}
                      onClick={() => setRoleFilter('collaborator')}
                    >
                      跨章协同 (3)
                    </button>
                  </div>
                </div>

                <div className="role-map-grid">
                  {filteredRoles.map((r) => {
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
                                  <>
                                    <span className="badge ok">专职答疑</span>
                                    <span className="badge">只读不改码</span>
                                  </>
                                ) : r.id === 'review' ? (
                                  <>
                                    <span className="badge ok">全项目审查</span>
                                    <span className="badge">只读体检</span>
                                  </>
                                ) : r.id === 'asset' ? (
                                  <>
                                    <span className="badge ok">图文解读/体检</span>
                                    <span className="badge">导入/配图</span>
                                  </>
                                ) : (
                                  <>
                                    <span className="badge">可诊断</span>
                                    <span className="badge ok">按方案协助修改</span>
                                    <span className="badge">可设计</span>
                                  </>
                                )}
                              </div>
                            </div>
                          </div>
                          {(() => {
                            const currentCh = curriculum.chapters.find((c) =>
                              c.assignment_ids.includes(selectedAssignmentId)
                            );
                            const allowedInProject = currentCh
                              ? [currentCh.lead_role, ...currentCh.collaborators, 'tutor', 'review', 'asset']
                              : ['tutor', 'review', 'asset'];
                            const isAllowedHere = allowedInProject.includes(r.id);
                            if (isCurrent) {
                              return (
                                <button
                                  type="button"
                                  className="role-switch-btn"
                                  onClick={() => {
                                    setRoleSwitchSignal((n) => n + 1);
                                    setDialog(null);
                                  }}
                                >
                                  回到该角色卡片
                                </button>
                              );
                            }
                            if (isAllowedHere) {
                              return (
                                <button
                                  type="button"
                                  className="role-switch-btn primary"
                                  onClick={() => {
                                    setSelectedRoleId(r.id);
                                    setRoleSwitchSignal((n) => n + 1);
                                    setDialog(null);
                                  }}
                                >
                                  切换为此协同角色
                                </button>
                              );
                            }
                            const targetChapter = curriculum.chapters.find((c) => c.chapter_id === r.chapter_id);
                            const targetAssignmentId = targetChapter?.assignment_ids[0];
                            if (targetAssignmentId) {
                              return (
                                <button
                                  type="button"
                                  className="role-switch-btn"
                                  title={`切换到 ${targetAssignmentId} 并使用「${r.short_title}」`}
                                  onClick={() => {
                                    setDialog(null);
                                    void handleSelectAssignment(targetAssignmentId, r.id);
                                  }}
                                >
                                  切至 {targetAssignmentId} 并使用
                                </button>
                              );
                            }
                            return (
                              <span className="badge" title="智能体跟随当前打开的项目，请先切换对应项目">
                                仅限对应章节项目
                              </span>
                            );
                          })()}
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

    </div>
  );
}

