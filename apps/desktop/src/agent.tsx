import React, { useEffect, useMemo, useState } from 'react';
import { invoke, requestId } from './transport';
import { AnswerBody, Inline, Prose, type SourceLocation } from './answer_body';
import { StreamingAnswer } from './answer_code';
import { promptsForIntent } from './quick_prompts';
import { formatRpcError } from './errors';
import RecordsMemoryRelease, { type TaskRunSummary } from './memory';
import { RoleAvatar, RoleIcon, getRoleTheme } from './role_icons';
import type { ReviewDecision, ReviewUnit } from './proposal_review';
import './answer.css';
import './agent_panel.css';
import {
  rpc,
  type AssignmentMeta,
  type ChapterSection,
  type CurriculumInfo,
  type FileItem,
  type GitInfo,
  type Project,
  type QuickPrompt,
  type RoleInfo,
} from './types';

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
  role_id?: string;
  role_title?: string;
  handoff_log?: { from: string; to: string; reason: string }[];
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
  stream_progress?: { chars: number; answer?: Record<string, unknown> } | null;
  change_plan?: { kind: 'code' | 'image'; instructions: string } | null;
  result?: Record<string, unknown> | null;
  finished_at?: number | null;
};

export type ProposalDiffItem = {
  path: string;
  kind: string;
  before?: string;
  after?: string;
  diff: string;
};

type TaskProposal = {
  proposal_id: string;
  run_id: string;
  base_revision: string;
  verdict: { status: string; issues?: VerdictIssue[] };
  changes: { path: string; kind: string; bytes: number }[];
  diff: ProposalDiffItem[];
  review: ReviewUnit[];
  applied: boolean;
  confirm_token: string;
};

export type ProposalReview = {
  id: string;
  items: ProposalDiffItem[];
  units: ReviewUnit[];
  apply: (decisions: Record<string, ReviewDecision>) => Promise<boolean>;
};

type TaskRunDetail = {
  run_id: string;
  state?: {
    decisions?: Record<string, unknown>;
    validated?: { summary?: string; changes?: { path: string; rationale?: string }[] } | null;
  };
  events?: { node: string; kind: string; data: Record<string, unknown>; created_at: number }[];
};

export type AgentIntent = 'explain' | 'diagnose' | 'generate' | 'design';

type ChatTurn = {
  run_id: string;
  role_id: string;
  role_title: string;
  intent: AgentIntent;
  prompt: string;
  status: string;
  summary: string;
  items: string[];
  errorMessage?: string;
  changesCount?: number;
};

type Props = {
  project: Project | null;
  fixedProject?: boolean;
  ready: boolean;
  busy: boolean;
  gitInfo: GitInfo | null;
  curriculum: CurriculumInfo | null;
  customTaskBrief?: { title: string; label?: string; focuses: string[] };
  selectedAssignmentId: string;
  selectedRoleId: string;
  roleSwitchSignal?: number;
  currentSandboxId?: string | null;
  onSelectAssignment: (assignmentId: string) => void;
  onSelectRole: (roleId: string) => void;
  onOpenRoleMap: () => void;
  onResetSandbox: (assignmentId: string) => void;
  onImportAsset?: (opts?: { author?: string; license?: string }) => Promise<string | null>;
  onSelectProjectFile?: (file: FileItem) => void;
  onLocateSource: (projectId: string, source: SourceLocation) => void;
  onDeployGit: (opts?: { userName?: string; userEmail?: string; initialCommit?: boolean }) => Promise<void>;
  onOpenTerminal: (initialCmd?: string) => void;
  onViewProposalDiff: (review: ProposalReview, focusPath?: string) => void;
  onNotice: (text: string, error?: boolean) => void;
  onApplied: (projectId: string, paths: string[], kind: 'proposal' | 'asset') => Promise<void>;
  renderProfileExtra?: (portrait: Record<string, unknown>) => React.ReactNode;
};

const STATUS_LABEL: Record<string, string> = {
  queued: '排队中',
  running: '运行中',
  waiting_student: '等待学生决定',
  waiting_apply: '待确认应用',
  validating: '校验中',
  applying: '应用中',
  completed: '已完成',
  failed: '策略已阻断',
  cancelled: '已取消',
  interrupted: '已中断',
};

const INTENT_META: Record<
  AgentIntent,
  { label: string; badge: string; desc: string; outputType: string }
> = {
  explain: {
    label: '答疑',
    badge: '纯答疑 · 不改文件',
    desc: '直接回答概念、命令与报错原因（优先检索全教材，不强行挑错模板）',
    outputType: 'explain_answer',
  },
  diagnose: {
    label: '诊断',
    badge: '只读体检 · 定位行号',
    desc: '逐行核查当前项目文件与 Git 状态，给出 path:line 定位报告',
    outputType: 'diagnostic_report',
  },
  generate: {
    label: '生成',
    badge: '代码提案 · AST裁决',
    desc: '生成可应用的代码补丁，经章节 AST 校验与 Diff 对比后原子写入',
    outputType: 'patch_proposal',
  },
  design: {
    label: '设计',
    badge: '只读规划 · 先想后写',
    desc: '输出结构选型、视觉/布局规划与章节约束，暂不改文件',
    outputType: 'design_spec',
  },
};

const CARD_INTENT_ORDER: AgentIntent[] = ['diagnose', 'design'];

const NODE_LABEL: Record<string, string> = {
  load_context: '上下文',
  classify_intent: '意图',
  enforce_scope: '范围门禁',
  retrieve: '知识检索',
  plan: '规划',
  optional_student_choice: '决策点',
  specialist: '角色执行',
  validate_schema: '结构校验',
  validate_policy: 'AST裁决',
  stage: '暂存',
  preview_test: '复核',
  present_proposal: '生成Diff',
  await_apply: '待确认',
  transactional_apply: '写入',
  verify: '校验落盘',
  record_evidence: '记录证据',
  finish: '完成',
};

const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'interrupted']);
const IN_PROGRESS = new Set(['queued', 'running', 'validating', 'applying']);
const GLOBAL_ROLE_IDS = new Set(['tutor', 'review', 'asset']);
const MEDIA_ASSET_EXTS = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'ico', 'mp3', 'wav', 'mp4', 'woff2']);

function assetKindBadge(path: string): { label: string; kind: 'image' | 'audio' | 'video' | 'font' | 'text' } {
  const ext = path.split('.').pop()?.toLowerCase() || '';
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'ico'].includes(ext)) return { label: '图', kind: 'image' };
  if (['mp3', 'wav'].includes(ext)) return { label: '音', kind: 'audio' };
  if (ext === 'mp4') return { label: '视', kind: 'video' };
  if (ext === 'woff2') return { label: '字', kind: 'font' };
  return { label: '文', kind: 'text' };
}

function buildAssetHtmlSnippet(path: string): string {
  const kind = assetKindBadge(path).kind;
  const stem = (path.split('/').pop() || path).replace(/\.[^.]+$/, '') || '素材';
  if (kind === 'image') return `<img src="${path}" alt="${stem}">`;
  if (kind === 'audio') return `<audio controls src="${path}"></audio>`;
  if (kind === 'video') return `<video controls src="${path}"></video>`;
  if (kind === 'font') return `@font-face { font-family: '${stem}'; src: url('${path}') format('woff2'); }`;
  return path;
}

function intentLabelForRole(roleId: string | undefined, itemIntent: AgentIntent): string {
  if (roleId === 'asset' && itemIntent === 'explain') return '查看解读';
  return INTENT_META[itemIntent].label;
}

function defaultIntentForRole(role: RoleInfo | null): AgentIntent {
  if (!role) return 'diagnose';
  if (role.id === 'tutor') return 'explain';
  if (role.id === 'asset' && role.outputs.includes('explain_answer')) return 'explain';
  const first = role.outputs[0];
  if (first === 'diagnostic_report') return 'diagnose';
  if (first === 'design_spec') return 'design';
  if (role.outputs.includes('design_spec')) return 'design';
  return 'diagnose';
}

function intentsForRole(role: RoleInfo | null): AgentIntent[] {
  if (!role) return CARD_INTENT_ORDER;
  if (role.id === 'tutor') return ['explain'];
  if (role.id === 'asset') {
    const order: AgentIntent[] = ['explain', ...CARD_INTENT_ORDER];
    const allowedAsset = order.filter((item) =>
      role.outputs.includes(INTENT_META[item].outputType)
    );
    return allowedAsset.length > 0 ? allowedAsset : ['diagnose'];
  }
  const allowed = CARD_INTENT_ORDER.filter((item) =>
    role.outputs.includes(INTENT_META[item].outputType)
  );
  return allowed.length > 0 ? allowed : ['diagnose'];
}

function inferAssetIntentFromPrompt(promptBody: string, fallback: AgentIntent): AgentIntent {
  if (!promptBody) return fallback;
  if (/(规划|目录结构|组织规范|设计方案|命名规范|如何组织)/.test(promptBody)) {
    return 'design';
  }
  const hasExplicitCheck = /(检查|诊断|排查|体检|报错|出错|断链|缺失|遗漏|大小写|合规|审查|unknown|alt.*核查|核查.*alt)/i.test(
    promptBody
  );
  const isLookAtAssets = /(看看|查看|看下|瞧瞧).*(素材|图片|图像|配图).*(如何|怎么样|内容|是什么|有哪些)?/.test(
    promptBody
  );
  if (hasExplicitCheck && !isLookAtAssets) {
    return 'diagnose';
  }
  if (/(看看|查看|看下|瞧瞧|解读|介绍|说说|讲讲|描述|识别|分析|是什么|有哪些|有什么|如何|怎么样|画面|尺寸|内容)/.test(promptBody)) {
    return 'explain';
  }
  return fallback;
}

function inferIntentFromPrompt(promptBody: string, fallback: AgentIntent): AgentIntent {
  if (!promptBody) return fallback;
  const hasCodeEditVerb = /(编写|生成|修改|改写|创建|搭建|添加|补全|实现|写一个|重构|加上|帮我写|帮我改|帮我做)/.test(
    promptBody
  );
  const hasExplainCue =
    /(是啥|是什么|啥意思|什么意思|为啥|为什么|怎么理解|如何理解|有啥区别|有什么区别|区别|原理|没听|不懂|概念|怎么用|啥叫|有啥问题|什么问题|哪里有问题|哪有问题|有问题吗|对吗|合理吗|合适吗|行吗|可以吗|对不对|合不合理|行不行|可不可以|怎么看|怎么样|能不能解释|讲讲|说说)/.test(
      promptBody
    ) ||
    /(?:看看|查看|看下).*(?:素材|图片|图像|配图)|(?:素材|图片|图像|配图).*(?:如何|怎么样)/.test(promptBody) ||
    (/git/i.test(promptBody) && !/(检查|状态|配置好了吗|初始化|查看|看看|诊断|部署)/.test(promptBody));
  const hasDiagnoseCue = /(检查|诊断|排查|报错|出错|状态|好了吗|哪里错|有问题|溢出|核查|审查)/.test(promptBody);
  const hasDesignCue = /(规划|设计方案|设计一下|布局方案|配色方案|方案对比|对比.*方案|梳理结构)/.test(promptBody);

  if (!hasCodeEditVerb) {
    if (hasExplainCue) return 'explain';
    if (hasDiagnoseCue) return 'diagnose';
    if (hasDesignCue) return 'design';
    if (/([？?]|[吗呢][？?]?)$/.test(promptBody)) return 'explain';
  }
  if (hasCodeEditVerb) return 'design';
  return fallback;
}

function extractDiagnosticItems(diagnostic: Record<string, unknown> | null): string[] {
  if (!diagnostic) return [];
  const list: string[] = [];
  if (typeof diagnostic.explanation === 'string' && diagnostic.explanation.trim()) {
    list.push(diagnostic.explanation.trim());
  }
  if (Array.isArray(diagnostic.key_points)) {
    for (const kp of diagnostic.key_points as string[]) list.push(`要点：${kp}`);
  }
  if (Array.isArray(diagnostic.next_steps)) {
    for (const ns of diagnostic.next_steps as string[]) list.push(`下一步：${ns}`);
  }
  if (Array.isArray(diagnostic.findings)) {
    for (const f of diagnostic.findings as Record<string, unknown>[]) {
      if (!f || typeof f !== 'object') continue;
      const loc = f.location_verified === true && f.path && f.line
        ? `${String(f.path)} 第 ${String(f.line)} 行：`
        : (f.path ? `${String(f.path)}（行号待核对）：` : '');
      const hint = f.hint ? `（建议：${String(f.hint)}）` : '';
      list.push(`${loc}${String(f.message || '')}${hint}`.trim());
    }
  }
  if (Array.isArray(diagnostic.layout_notes)) {
    for (const n of diagnostic.layout_notes as string[]) list.push(`布局：${n}`);
  }
  if (Array.isArray(diagnostic.visual_notes)) {
    for (const n of diagnostic.visual_notes as string[]) list.push(`视觉：${n}`);
  }
  if (Array.isArray(diagnostic.constraints)) {
    for (const c of diagnostic.constraints as string[]) list.push(`约束：${c}`);
  }
  if (Array.isArray(diagnostic.suggestions)) {
    for (const s of diagnostic.suggestions as string[]) list.push(`建议：${s}`);
  }
  return list;
}

function buildTurnFromRun(
  status: TaskStatus,
  detail: TaskRunDetail | null,
  prop: TaskProposal | null,
  promptFallback = ''
): ChatTurn {
  const diagnostic = (status.result?.diagnostic as Record<string, unknown> | undefined) || null;
  const items = extractDiagnosticItems(diagnostic);
  const req = detail?.state?.decisions?.student_request;
  const prompt = typeof req === 'string' && req.trim() ? req.trim() : promptFallback;
  let summary = diagnostic?.summary ? String(diagnostic.summary) : '';
  if (!summary && status.status === 'waiting_apply' && prop) {
    summary = detail?.state?.validated?.summary || `已生成修改提案（${prop.changes.length} 个文件），等待确认应用。`;
  } else if (!summary && status.status === 'waiting_student' && status.waiting?.decision?.prompt) {
    summary = `等待选择：${status.waiting.decision.prompt}`;
  } else if (!summary && status.status === 'completed') {
    summary = '任务已完成，提案已安全写入项目。';
  } else if (!summary && status.status === 'failed') {
    summary = status.error?.message || '未通过当前章节规则检查，未写入文件。';
  }
  const intentVal: AgentIntent =
    status.intent === 'diagnose' ||
    status.intent === 'design' ||
    status.intent === 'generate' ||
    status.intent === 'explain'
      ? status.intent
      : 'generate';
  return {
    run_id: status.run_id,
    role_id: status.role_id || 'visual',
    role_title: status.role_title || status.role_id || '智能体',
    intent: intentVal,
    prompt,
    status: status.status,
    summary,
    items,
    errorMessage: status.error?.message,
    changesCount: prop?.changes.length,
  };
}

export default function AgentPanel({
  project,
  fixedProject,
  ready,
  busy,
  gitInfo,
  curriculum,
  customTaskBrief,
  selectedAssignmentId,
  selectedRoleId,
  roleSwitchSignal,
  currentSandboxId,
  onSelectAssignment,
  onSelectRole,
  onOpenRoleMap,
  onResetSandbox,
  onImportAsset,
  onSelectProjectFile,
  onLocateSource,
  onDeployGit,
  onOpenTerminal,
  onViewProposalDiff,
  onNotice,
  onApplied,
  renderProfileExtra,
}: Props) {
  const [selectedTab, setAgentTab] = useState<'collaborate' | 'records'>('collaborate');
  const agentTab = fixedProject ? 'collaborate' : selectedTab;
  const [collabView, setCollabView] = useState<'card' | 'chat'>('card');
  const [intent, setIntent] = useState<AgentIntent>('diagnose');
  const [manualIntent, setManualIntent] = useState(false);
  const [showGitDeploy, setShowGitDeploy] = useState(false);
  const [gitUserName, setGitUserName] = useState('');
  const [gitUserEmail, setGitUserEmail] = useState('');
  const [gitInitialCommit, setGitInitialCommit] = useState(true);
  const [note, setNote] = useState('');
  const [followUpNote, setFollowUpNote] = useState('');

  const [showAssetMeta, setShowAssetMeta] = useState(false);
  const [assetAuthor, setAssetAuthor] = useState('');
  const [assetLicense, setAssetLicense] = useState('');
  const [lastImportedAsset, setLastImportedAsset] = useState<string | null>(null);
  const [imageBusy, setImageBusy] = useState(false);
  const [imageDraft, setImageDraft] = useState<{id: string; projectId: string; url: string; model: string} | null>(null);
  const [taskBusy, setTaskBusy] = useState(false);
  const [runs, setRuns] = useState<TaskRunSummary[]>([]);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [activeStatus, setActiveStatus] = useState<TaskStatus | null>(null);
  const [proposal, setProposal] = useState<TaskProposal | null>(null);
  const [runDetail, setRunDetail] = useState<TaskRunDetail | null>(null);
  const [decisionValue, setDecisionValue] = useState('');

  const selectedPromptRef = React.useRef<{ item: QuickPrompt; assignmentId?: string } | null>(null);
  const freshConversationRef = React.useRef(false);
  const responseScrollRef = React.useRef<HTMLDivElement | null>(null);
  const responseStartRef = React.useRef<HTMLDivElement | null>(null);
  const currentProject = React.useRef(project?.project_id);
  const [followPaused, setFollowPaused] = useState(false);
  const streamedRun = React.useRef<string | null>(null);
  const streaming = !!activeStatus && IN_PROGRESS.has(activeStatus.status);
  const progress = streaming ? activeStatus?.stream_progress : null;
  const preview = progress?.answer && Object.keys(progress.answer).length ? progress.answer : null;

  const promptInputRef = React.useRef<HTMLTextAreaElement | null>(null);
  const followUpInputRef = React.useRef<HTMLTextAreaElement | null>(null);

  const activeAssignment: AssignmentMeta | null = useMemo(() => {
    if (!curriculum?.assignments.length) return null;
    return curriculum.assignments.find((a) => a.id === selectedAssignmentId) || curriculum.assignments[0];
  }, [curriculum, selectedAssignmentId]);

  const chapter: ChapterSection | null = useMemo(() => {
    if (!curriculum?.chapters.length) return null;
    if (activeAssignment) {
      return curriculum.chapters.find((c) => c.chapter_id === activeAssignment.chapter_id) || curriculum.chapters[0];
    }
    return curriculum.chapters[0];
  }, [curriculum, activeAssignment]);

  const roleMap = useMemo(() => {
    const map = new Map<string, RoleInfo>();
    for (const r of curriculum?.roles || []) map.set(r.id, r);
    return map;
  }, [curriculum]);

  const chapterRoleIds = useMemo(() => {
    if (!chapter) return [] as string[];
    const list = Array.from(
      new Set([chapter.lead_role, ...chapter.collaborators, 'tutor', 'review', 'asset'])
    ).filter((id) => roleMap.has(id));
    return list;
  }, [chapter, roleMap]);

  const activeRole: RoleInfo | null = useMemo(() => {
    if (!roleMap.size) return null;
    if (selectedRoleId && chapterRoleIds.includes(selectedRoleId)) return roleMap.get(selectedRoleId)!;
    return chapter && roleMap.has(chapter.lead_role) ? roleMap.get(chapter.lead_role)! : (curriculum?.roles[0] || null);
  }, [roleMap, selectedRoleId, chapterRoleIds, chapter, curriculum]);

  const roleIntents = useMemo(() => intentsForRole(activeRole), [activeRole]);

  // Drop only an untouched preset when the user leaves its role or intent; keep typed drafts.
  useEffect(() => {
    const preset = selectedPromptRef.current;
    if (preset && (preset.item.role_id !== activeRole?.id || preset.item.intent !== intent || preset.assignmentId !== activeAssignment?.id)) {
      selectedPromptRef.current = null;
      setNote((draft) => draft === preset.item.prompt ? '' : draft);
    }
  }, [activeRole?.id, activeAssignment?.id, intent]);

  // 若当前章节已变化且选中角色不在本章允许名单中，自动回退到本章主责角色
  useEffect(() => {
    if (chapter && !chapterRoleIds.includes(selectedRoleId)) {
      onSelectRole(chapter.lead_role);
    }
  }, [chapter, chapterRoleIds, selectedRoleId, onSelectRole]);

  function applyRoleDefaults(role: RoleInfo | null) {
    setIntent(defaultIntentForRole(role));
    setManualIntent(false);
  }

  function handleSwitchRole(roleId: string, options?: { keepView?: boolean }) {
    const nextRole = roleMap.get(roleId) || null;
    onSelectRole(roleId);
    applyRoleDefaults(nextRole);
    if (!options?.keepView) {
      setAgentTab('collaborate');
      setCollabView('card');
    }
  }

  function handleSelectIntent(nextIntent: AgentIntent) {
    setIntent(nextIntent);
    setManualIntent(true);
  }

  // 当切换角色或课程加载时，默认跟随当前角色自动带出最适合的功能
  useEffect(() => {
    if (!activeRole) return;
    applyRoleDefaults(activeRole);
  }, [activeRole?.id]);

  // 从 13 角色图谱弹窗切换角色时，回到协同卡片视图
  useEffect(() => {
    if (!roleSwitchSignal) return;
    setAgentTab('collaborate');
    setCollabView('card');
  }, [roleSwitchSignal]);

  async function loadRuns(projectId: string) {
    if (!ready || !projectId) {
      setRuns([]);
      return;
    }
    try {
      const res = await rpc<{ runs: TaskRunSummary[] }>('task.runs', { project_id: projectId });
      if (currentProject.current === projectId) setRuns(res.runs || []);
    } catch {
      if (currentProject.current === projectId) setRuns([]);
    }
  }

  function upsertTurn(turn: ChatTurn) {
    setTurns((prev) => {
      const idx = prev.findIndex((t) => t.run_id === turn.run_id);
      if (idx >= 0) {
        const next = prev.slice();
        next[idx] = turn;
        return next;
      }
      return [...prev, turn];
    });
  }

  async function waitForAgent(runId: string, promptFallback = '') {
    let current = await inspectRun(runId, promptFallback);
    if (!IN_PROGRESS.has(current.status)) return current;
    while (IN_PROGRESS.has(current.status) && current.project_id === currentProject.current) {
      await new Promise((resolve) => window.setTimeout(resolve, current.stream_progress ? 125 : 250));
      current = await rpc<TaskStatus>('task.status', { run_id: runId });
      if (current.project_id !== currentProject.current) return current;
      if (IN_PROGRESS.has(current.status)) {
        const next = current;
        setActiveStatus(prev => prev?.run_id === runId && IN_PROGRESS.has(prev.status) ? next : prev);
      }
    }
    return inspectRun(runId, promptFallback);
  }

  async function inspectRun(runId: string, promptFallback = '') {
    const [status, detailRes] = await Promise.all([
      rpc<TaskStatus>('task.status', { run_id: runId }),
      rpc<TaskRunDetail>('task.run', { run_id: runId }),
    ]);
    if (status.project_id !== currentProject.current) return status;
    setActiveStatus(status);
    setRunDetail(detailRes);
    if (status.status === 'waiting_student') {
      const dec = status.waiting?.decision;
      setDecisionValue(dec?.kind === 'choice' && dec.options?.length ? dec.options[0] : '');
    }
    let prop: TaskProposal | null = null;
    if (status.status === 'waiting_apply' && status.proposal_id) {
      try {
        prop = await rpc<TaskProposal>('task.proposal', { run_id: runId });
        setProposal(prop);
      } catch {
        setProposal(null);
      }
    } else {
      setProposal(null);
    }
    upsertTurn(buildTurnFromRun(status, detailRes, prop, promptFallback));
    return status;
  }

  React.useLayoutEffect(() => {
    currentProject.current = project?.project_id;
    setActiveStatus(null);
    setProposal(null);
    setRunDetail(null);
    setTurns([]);
    setFollowUpNote('');
    setLastImportedAsset(null);
    setCollabView('card');
    freshConversationRef.current = false;
    if (project?.project_id) {
      void loadRuns(project.project_id);
    } else {
      setRuns([]);
    }
  }, [project?.project_id, ready]);

  React.useLayoutEffect(() => {
    if (agentTab !== 'collaborate') return;
    const el = responseScrollRef.current;
    if (!el) return;
    if (streaming) {
      if (preview) streamedRun.current = activeStatus.run_id;
      if (!followPaused) el.scrollTop = el.scrollHeight;
      return;
    }
    const keepReading = streamedRun.current === activeStatus?.run_id && activeStatus?.status === 'completed';
    streamedRun.current = null;
    setFollowPaused(false);
    if (keepReading) {
      if (!followPaused) el.scrollTop = el.scrollHeight;
      return;
    }
    const start = responseStartRef.current;
    if (start && ['completed', 'failed', 'waiting_apply', 'waiting_student'].includes(activeStatus?.status || '')) {
      el.scrollTop += start.getBoundingClientRect().top - el.getBoundingClientRect().top;
    } else {
      el.scrollTop = el.scrollHeight;
    }
  }, [agentTab, turns.length, activeStatus?.run_id, activeStatus?.status, progress?.chars, imageDraft?.id, imageBusy]);

  function syncTextareaHeight(
    el: HTMLTextAreaElement | null,
    value: string,
    minHeight: number,
    maxRatio: number,
    maxCap: number
  ) {
    if (!el) return;
    if (!value) {
      el.style.height = '';
      return;
    }
    el.style.height = 'auto';
    const cap = Math.min(maxCap, Math.round(window.innerHeight * maxRatio));
    el.style.height = `${Math.min(cap, Math.max(minHeight, el.scrollHeight + 2))}px`;
  }

  React.useLayoutEffect(() => {
    if (agentTab !== 'collaborate') return;
    syncTextareaHeight(promptInputRef.current, note, 60, 0.36, 200);
  }, [note, agentTab]);

  React.useLayoutEffect(() => {
    if (agentTab !== 'collaborate') return;
    syncTextareaHeight(followUpInputRef.current, followUpNote, 40, 0.26, 140);
  }, [followUpNote, agentTab]);

  function buildConversationContext(): { previousRunId: string; summaryText: string } | null {
    if (freshConversationRef.current) return null;
    const recent = turns.slice(-6);
    if (recent.length > 0) {
      const lines = recent.map((t, idx) => {
        const q = t.prompt ? `问：${t.prompt.slice(0, 180)}` : '问：（沿用当前项目）';
        const ans = t.summary || t.errorMessage || t.status;
        const extra = t.items.length ? `；要点：${t.items.slice(0, 3).join(' | ').slice(0, 220)}` : '';
        return `第${idx + 1}轮[${t.role_title}] ${q} => 答：${ans.slice(0, 240)}${extra}`;
      });
      return {
        previousRunId: recent[recent.length - 1].run_id,
        summaryText: lines.join('\n').slice(0, 2600),
      };
    }
    if (activeStatus) {
      const fallbackTurn = buildTurnFromRun(activeStatus, runDetail, proposal, '');
      const q = fallbackTurn.prompt ? `问：${fallbackTurn.prompt.slice(0, 220)} => ` : '';
      const text = `[${fallbackTurn.role_title}] ${q}答：${(fallbackTurn.summary || fallbackTurn.status).slice(0, 400)}`;
      return {
        previousRunId: activeStatus.run_id,
        summaryText: text.slice(0, 2600),
      };
    }
    return null;
  }

  async function discardImage() {
    if (!imageDraft) return;
    try { await rpc('image.discard', { project_id: imageDraft.projectId, draft_id: imageDraft.id }); } catch { /* Session may have restarted. */ }
    setImageDraft(null);
    if (!activeStatus && turns.length === 0) setCollabView('card');
  }

  async function generateAsset(sourceRunId: string) {
    if (!project || imageBusy) return;
    const projectId = project.project_id;
    setImageBusy(true);
    setAgentTab('collaborate');
    setCollabView('chat');
    try {
      if (imageDraft) await discardImage();
      const draft = await invoke<{draft_id: string; mime: string; model: string; length: number}>('image_generate', { projectId, sourceRunId });
      let offset = 0;
      const chunks: string[] = [];
      while (offset < draft.length) {
        const part = await rpc<{data: string; next_offset: number}>('image.chunk', { project_id: projectId, draft_id: draft.draft_id, offset });
        if (part.next_offset <= offset) throw new Error('图片预览读取失败');
        chunks.push(part.data);
        offset = part.next_offset;
      }
      setImageDraft({id: draft.draft_id, projectId, model: draft.model, url: 'data:' + draft.mime + ';base64,' + chunks.join('')});
      onNotice('图片已生成，请在预览区核对后选择是否导入项目。');
    } catch (error) { onNotice(formatRpcError(error), true); } finally { setImageBusy(false); }
  }

  async function importGeneratedAsset() {
    if (!imageDraft || !project || project.project_id !== imageDraft.projectId) return;
    setImageBusy(true);
    try {
      const result = await rpc<{path: string}>('image.import', {
        project_id: project.project_id,
        draft_id: imageDraft.id,
        operation_id: requestId(),
        author: assetAuthor.trim() || 'AI生成',
        license: assetLicense.trim() || 'unknown',
      });
      setImageDraft(null);
      setLastImportedAsset(result.path);
      await onApplied(project.project_id, [result.path], 'asset');
      if (!activeStatus && turns.length === 0) setCollabView('card');
      onNotice('图片已导入 ' + result.path + '，可一键复制引用标签或继续核查许可。');
    } catch (error) { onNotice(formatRpcError(error), true); } finally { setImageBusy(false); }
  }

  async function triggerLocalAssetImport() {
    if (!onImportAsset || !project) return;
    const importedPath = await onImportAsset({
      author: assetAuthor.trim() || 'unknown',
      license: assetLicense.trim() || 'unknown',
    });
    if (importedPath) {
      setLastImportedAsset(importedPath);
    }
  }

  function copyAssetText(text: string, noticeText: string) {
    void navigator.clipboard?.writeText(text);
    onNotice(noticeText);
  }

  async function startTask(override?: {
    roleId?: string;
    intent?: AgentIntent;
    promptText?: string;
    fromFollowUp?: boolean;
    sourceRunId?: string;
  }) {
    if (!project || !curriculum || !activeAssignment) return;
    const requestedText = (override?.promptText ?? (override?.fromFollowUp ? followUpNote : note)).trim();
    if ((!requestedText && !override?.sourceRunId) || (override?.intent === 'generate' && !override.sourceRunId)) return;
    const preset = selectedPromptRef.current;
    const submittingPreset = !override && preset !== null &&
      preset.item.role_id === activeRole?.id && preset.item.intent === intent &&
      preset.assignmentId === activeAssignment?.id && preset.item.prompt === requestedText;
    let chosenRoleId = override?.roleId || activeRole?.id || chapter?.lead_role || 'visual';
    const rawText = override?.promptText ?? (override?.fromFollowUp ? followUpNote : note);
    const promptBody = rawText.trim();
    let chosenIntent = override?.intent || intent;
    if (chosenRoleId === 'tutor' && !override?.intent) {
      chosenIntent = 'explain';
      if (intent !== 'explain') setIntent('explain');
    } else if (chosenRoleId === 'review' && !override?.intent) {
      chosenIntent = 'diagnose';
      if (intent !== 'diagnose') setIntent('diagnose');
    } else if (chosenRoleId === 'asset' && !override?.intent) {
      let nextAssetIntent: AgentIntent =
        chosenIntent === 'explain' || chosenIntent === 'design' || chosenIntent === 'diagnose'
          ? chosenIntent
          : 'explain';
      if (/(?:生成|制作|绘制|画|设计).{0,24}(?:图片|插图|封面|图像|素材|背景|水墨画|海报|壁纸|配图)/.test(promptBody)) {
        nextAssetIntent = 'design';
      } else if (!manualIntent && promptBody.length > 0) {
        nextAssetIntent = inferAssetIntentFromPrompt(promptBody, nextAssetIntent);
      }
      chosenIntent = nextAssetIntent;
      if (intent !== nextAssetIntent) setIntent(nextAssetIntent);
    } else if (!submittingPreset && !override?.intent && promptBody.length > 0) {
      const inferred = inferIntentFromPrompt(promptBody, chosenIntent);
      const asksAssetOverview =
        /(素材|配图|images\/|assets\/|\.png|\.jpe?g|\.webp|\.gif)/i.test(promptBody) ||
        /(?:看看|查看|看下).*(?:图片|图像)/.test(promptBody);
      if (
        inferred === 'explain' &&
        asksAssetOverview &&
        chapterRoleIds.includes('asset') &&
        !manualIntent
      ) {
        chosenRoleId = 'asset';
        chosenIntent = 'explain';
        onSelectRole('asset');
        setIntent('explain');
        setManualIntent(false);
      } else if (inferred === 'explain' && !manualIntent) {
        chosenRoleId = 'tutor';
        chosenIntent = 'explain';
        onSelectRole('tutor');
        setIntent('explain');
        setManualIntent(false);
      } else if (!manualIntent && inferred !== chosenIntent) {
        chosenIntent = inferred;
        setIntent(inferred);
      }
    }

    setTaskBusy(true);
    setProposal(null);
    try {
      const decisions: Record<string, string> = {
        preferred_role: chosenRoleId,
        scene: 'project',
        chapter_id: chapter?.chapter_id || activeAssignment.chapter_id || 'ch01',
      };
      if (promptBody) {
        decisions.student_request = promptBody.slice(0, 1800);
      }
      if (freshConversationRef.current) {
        decisions.fresh_conversation = '1';
      } else {
        const carry = buildConversationContext();
        if (carry) {
          decisions.previous_run_id = carry.previousRunId;
          decisions.conversation_context = carry.summaryText;
        }
      }
      const started = await invoke<{ run_id: string; status: string }>('task_start', {
        config: {
          project_id: project.project_id,
          installation_id: curriculum.installation_id,
          assignment_id: activeAssignment.id,
          mode: 'collaborate',
          intent: chosenIntent,
          decisions,
          ...(override?.sourceRunId ? { source_run_id: override.sourceRunId } : {}),
        },
      });
      if (currentProject.current !== project.project_id) return;
      freshConversationRef.current = false;
      setAgentTab('collaborate');
      setCollabView('chat');
      const current = await waitForAgent(started.run_id, promptBody);
      if (currentProject.current !== project.project_id) return;
      await loadRuns(project.project_id);
      if (override?.fromFollowUp) {
        setFollowUpNote('');
      } else {
        setNote('');
      }
      setAgentTab('collaborate');
      setCollabView('chat');
      if (current.status === 'waiting_student') {
        onNotice(`${current.role_title || '智能体'} 需要你先回答项目选择问题，然后继续生成。`);
      } else if (current.status === 'waiting_apply') {
        onNotice(`${current.role_title || '智能体'} 已生成代码提案，请逐项审阅 Diff。`);
      } else if (current.status === 'completed') {
        if (chosenIntent === 'explain') {
          if (current.role_id === 'asset') {
            onNotice('素材助手已完成目录素材查看与解读，未修改项目文件。');
          } else {
            onNotice(`${current.role_title || '答疑导师'} 已完成教学答疑，未修改项目文件。`);
          }
        } else {
          onNotice(`${current.role_title || '智能体'} 已完成只读${INTENT_META[chosenIntent].label}，未修改项目文件。`);
        }
      } else if (current.status === 'cancelled') {
        onNotice('任务已取消。');
      } else if (current.status === 'failed') {
        onNotice(current.error?.message || '提案未通过当前章节边界检查，已阻断且未写入文件。', true);
      }
    } catch (error) {
      onNotice(formatRpcError(error), true);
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
      const current = await waitForAgent(activeStatus.run_id);
      await loadRuns(project.project_id);
      if (current.status === 'waiting_student') {
        onNotice('请继续回答下一项项目决策。');
      } else if (current.status === 'waiting_apply') {
        onNotice('决定已记录，提案已通过章节策略复核，请对比 Diff 并确认应用。');
      } else if (current.status === 'completed') {
        onNotice('任务已完成（未修改项目文件）。');
      } else if (current.status === 'cancelled') {
        onNotice('任务已取消。');
      } else if (current.status === 'failed') {
        onNotice(current.error?.message || '未通过章节策略检查，未修改文件。', true);
      }
    } catch (error) {
      onNotice(formatRpcError(error), true);
    } finally {
      setTaskBusy(false);
    }
  }

  async function applyProposal(decisions: Record<string, ReviewDecision>) {
    if (!activeStatus || !proposal || !project) return false;
    setTaskBusy(true);
    try {
      const applied = await rpc<{ status: string; paths?: string[]; revision?: string }>('task.apply', {
        run_id: activeStatus.run_id,
        proposal_id: proposal.proposal_id,
        confirm_token: proposal.confirm_token,
        review_decisions: decisions,
      });
      const completed = applied.status === 'completed' || applied.status === 'applied';
      if (completed && applied.paths?.length) {
        await onApplied(project.project_id, applied.paths, 'proposal');
      }
      await inspectRun(activeStatus.run_id);
      await loadRuns(project.project_id);
      if (completed) {
        onNotice(applied.paths?.length ? '所选改动已通过复核并写入，已创建修改前安全快照。' : '已拒绝全部改动，项目文件保留原样。');
      } else {
        onNotice('应用未完成，未覆盖项目文件。', true);
      }
      return completed;
    } catch (error) {
      onNotice(formatRpcError(error), true);
      return false;
    } finally {
      setTaskBusy(false);
    }
  }

  function openProposalReview(focusPath?: string) {
    if (!proposal) return;
    onViewProposalDiff({ id: proposal.proposal_id, items: proposal.diff, units: proposal.review, apply: applyProposal }, focusPath);
  }

  async function cancelRun() {
    if (!activeStatus || !project) return;
    try {
      await rpc('task.cancel', { run_id: activeStatus.run_id });
      await inspectRun(activeStatus.run_id);
      await loadRuns(project.project_id);
      onNotice('已取消当前任务，暂存提案已作废。');
    } catch (error) {
      onNotice(formatRpcError(error), true);
    }
  }

  function applyQuickPrompt(qp: QuickPrompt) {
    selectedPromptRef.current = { item: qp, assignmentId: activeAssignment?.id };
    setManualIntent(true);
    setNote(qp.prompt);
    promptInputRef.current?.focus();
  }

  const quickPrompts: QuickPrompt[] = useMemo(() => {
    if (!chapter || !activeAssignment || !activeRole || !roleIntents.includes(intent)) return [];
    if (customTaskBrief) {
      const request = intent === 'design' ? '给出最小修改方案和复测步骤，先别改文件'
        : intent === 'explain' ? '用初学者能理解的方式解释可能的原因，先不给我完整答案'
        : '帮我根据现有代码定位问题，并告诉我怎样验证';
      return customTaskBrief.focuses.map(focus => ({
        label: focus, prompt: `我在做「${customTaskBrief.title}」。想检查${focus}：${request}。`,
        role_id: activeRole.id, intent,
      }));
    }
    return promptsForIntent(activeRole, intent, chapter.title, activeAssignment.title,
      chapter.project_prompts[activeAssignment.id] || [], chapter.ai_section?.prompts || []);
  }, [chapter, activeAssignment, activeRole, roleIntents, intent, customTaskBrief]);

  const projectAssetItems = useMemo(() => {
    if (!project) return [];
    const metaByPath = new Map((project.assets || []).map((a) => [a.path, a]));
    return project.files
      .filter((f) => {
        const ext = f.path.split('.').pop()?.toLowerCase() || '';
        return MEDIA_ASSET_EXTS.has(ext) || f.path.includes('素材') || ext === 'txt' || metaByPath.has(f.path);
      })
      .map((f) => ({
        file: f,
        badge: assetKindBadge(f.path),
        meta: metaByPath.get(f.path) || null,
      }));
  }, [project]);

  const verdict = (activeStatus?.result?.verdict as { status?: string; issues?: VerdictIssue[] } | undefined) || null;
  const diagnostic = streaming ? preview : (activeStatus?.result?.diagnostic as Record<string, unknown> | undefined) || null;
  const disabled = busy || taskBusy || !ready;


  const traceNodes = useMemo(() => {
    const events = runDetail?.events || [];
    const nodes: string[] = [];
    for (const ev of events) {
      if (ev.node && ev.kind === 'node.start') {
        const label = NODE_LABEL[ev.node] || ev.node;
        if (!nodes.length || nodes[nodes.length - 1] !== label) nodes.push(label);
      }
    }
    return nodes.slice(-5);
  }, [runDetail]);

  const issuesList = verdict?.issues || [];
  const propChanges = proposal?.changes || [];
  // Only decorate authoritative staged paths; explanations never drive diff or apply.
  const validatedProposal = proposal && runDetail?.run_id === proposal.run_id
    ? runDetail.state?.validated : null;
  const rationales = new Map((validatedProposal?.changes || []).map(c => [c.path, c.rationale]));
  const activeTurn = turns.find((t) => t.run_id === activeStatus?.run_id) || null;
  const previousTurns = activeStatus ? turns.filter((t) => t.run_id !== activeStatus.run_id) : turns;
  const hasContextSource = turns.length > 0 || !!activeStatus;
  const hasActiveImage = Boolean(imageBusy || (imageDraft && imageDraft.projectId === project?.project_id));
  const hasChatContent = Boolean(activeStatus || turns.length > 0 || hasActiveImage);
  const activeIntentMeta = INTENT_META[intent];

  const imagePreviewBlock = hasActiveImage ? (
    <div className="generated-image-panel">
      {imageBusy && !imageDraft && <p className="muted">正在调用网关生成图片，请稍候…</p>}
      {imageDraft && imageDraft.projectId === project?.project_id && (
        <div className="generated-image-card">
          <img
            src={imageDraft.url}
            alt="AI 生成图片预览"
            style={{ maxWidth: '100%', maxHeight: 280, objectFit: 'contain' }}
          />
          <p className="muted">由 {imageDraft.model} 生成，确认后将写入项目 assets/ 目录。</p>
          <div className="mini-actions">
            <button
              type="button"
              className="mini-btn primary"
              disabled={imageBusy}
              onClick={() => void importGeneratedAsset()}
            >
              {imageBusy ? '导入中…' : '确认导入'}
            </button>
            <button
              type="button"
              className="mini-btn"
              disabled={imageBusy}
              onClick={() => void discardImage()}
            >
              放弃
            </button>
          </div>
        </div>
      )}
    </div>
  ) : null;

  return (
    <aside className="agent-sidebar" aria-label="多角色 AI 协同工作区">
      <div className="agent-context-bar">
        {!fixedProject && (
          <div className="context-row">
            <select
              aria-label="切换项目"
              disabled={!curriculum || !ready || busy}
              value={currentSandboxId || ''}
              onChange={(e) => onSelectAssignment(e.target.value)}
            >
              {!currentSandboxId && (
                <option value="" disabled>
                  选择并载入课程项目…
                </option>
              )}
              {(curriculum?.assignments || []).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.id} · {a.title}
                </option>
              ))}
            </select>
            <button type="button" className="role-map-trigger" onClick={onOpenRoleMap} title="查看全部 13 位专业智能体角色图谱">
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                <circle cx="8" cy="4" r="2.1" />
                <circle cx="3.5" cy="12" r="2.1" />
                <circle cx="12.5" cy="12" r="2.1" />
                <path d="M6.8 5.8 4.6 10.1M9.2 5.8l2.2 4.3M5.6 12h4.8" />
              </svg>
              <span>13角色图谱</span>
            </button>
          </div>
        )}

        {activeAssignment && (
          <div className="scene-brief">
            <div className="brief-title">
              <strong>{customTaskBrief ? `${customTaskBrief.label ? `${customTaskBrief.label} · ` : ''}${customTaskBrief.title}` : activeAssignment.title}</strong>
              {fixedProject && (
                <button type="button" className="role-map-trigger" onClick={onOpenRoleMap} title="查看全部 13 位专业智能体角色图谱">
                  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                    <circle cx="8" cy="4" r="2.1" />
                    <circle cx="3.5" cy="12" r="2.1" />
                    <circle cx="12.5" cy="12" r="2.1" />
                    <path d="M6.8 5.8 4.6 10.1M9.2 5.8l2.2 4.3M5.6 12h4.8" />
                  </svg>
                  <span>13角色图谱</span>
                </button>
              )}
              {!fixedProject && currentSandboxId === activeAssignment.id && (
                <button
                  type="button"
                  className="sandbox-reset-btn"
                  disabled={disabled}
                  title={`重置 ${activeAssignment.id} 独立沙盒为初始模板（修改前自动保留快照）`}
                  onClick={() => onResetSandbox(activeAssignment.id)}
                >
                  重置 {activeAssignment.id} 沙盒
                </button>
              )}
            </div>
            {!customTaskBrief && !fixedProject && (
              <div className="scene-brief-pills">
                <span className="scene-pill accent">
                  独立沙盒 · {chapter?.title || activeAssignment.chapter_id}
                </span>
                <span className="scene-pill">
                  决策点 {activeAssignment.required_decisions.length}
                </span>
                {activeAssignment.protected_files.length > 0 && (
                  <span
                    className="scene-pill lock"
                    title={`只读模板：${activeAssignment.protected_files.join('、')}`}
                  >
                    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                      <rect x="3.5" y="7" width="9" height="6.5" rx="1.5" />
                      <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
                    </svg>
                    只读模板 {activeAssignment.protected_files.length}
                  </span>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="agent-tabs" role="tablist" aria-label="智能体工作区页签">
        <button
          type="button"
          role="tab"
          aria-selected={agentTab === 'collaborate'}
          className={agentTab === 'collaborate' ? 'active' : ''}
          onClick={() => setAgentTab('collaborate')}
        >
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
            <path d="M2.5 3.5h11v7.5H7l-3 2.5V11H2.5z" strokeLinejoin="round" />
          </svg>
          <span>角色协同</span>
          {activeStatus && (
            <span className={`dot-indicator st-${activeStatus.status}`} aria-hidden="true" />
          )}
        </button>
        {!fixedProject && <button
          type="button"
          role="tab"
          aria-selected={agentTab === 'records'}
          className={agentTab === 'records' ? 'active' : ''}
          onClick={() => setAgentTab('records')}
        >
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
            <path d="M3 12.5V9m5 3.5V4m5 8.5V6.5" strokeLinecap="round" />
          </svg>
          <span>记录与画像</span>
        </button>}
      </div>

      <div className="agent-tab-body">
        {agentTab === 'collaborate' && collabView === 'card' && (
          <div className="collab-pane">
            <div className="collab-scroll">
              <div className="role-strip" role="group" aria-label="选择协同卡片">
              {chapterRoleIds.map((rid) => {
                const r = roleMap.get(rid)!;
                const isLead = chapter?.lead_role === rid;
                const globalTag = rid === 'tutor' || rid === 'asset' || rid === 'review' ? '跨章' : '';
                const selected = activeRole?.id === rid;
                const theme = getRoleTheme(rid);
                return (
                  <button
                    key={rid}
                    type="button"
                    disabled={disabled}
                    className={`role-chip${selected ? ' selected' : ''}${isLead ? ' lead' : ''}${globalTag ? ' qa-global' : ''}`}
                    style={
                      (selected
                        ? { background: theme.color, borderColor: theme.color, color: 'var(--accent-contrast, #ffffff)', '--role-color': theme.color }
                        : { borderColor: theme.border, '--role-color': theme.color }) as React.CSSProperties & Record<string, string>
                    }
                    onClick={() => handleSwitchRole(rid)}
                    title={r.description}
                  >
                    <RoleAvatar roleId={rid} size="xs" inverted={selected} />
                    <span>{r.short_title}</span>
                    {isLead && <span className="role-chip-tag">主责</span>}
                    {!isLead && globalTag && <span className="role-chip-tag">{globalTag}</span>}
                  </button>
                );
              })}
            </div>

            {activeRole && (
              <div
                className="role-card"
                style={{
                  borderLeft: `3px solid ${getRoleTheme(activeRole.id).color}`,
                  '--role-color': getRoleTheme(activeRole.id).color,
                  '--role-bg': getRoleTheme(activeRole.id).bg,
                  '--role-border': getRoleTheme(activeRole.id).border,
                } as React.CSSProperties}
              >
                <div className="role-card-head">
                  <div>
                    <RoleAvatar roleId={activeRole.id} size="md" />
                    <div className="role-title-col">
                      <strong>{activeRole.title}</strong>
                      <span
                        className="badge kind"
                        style={{
                          background: getRoleTheme(activeRole.id).bg,
                          borderColor: getRoleTheme(activeRole.id).border,
                          color: getRoleTheme(activeRole.id).color,
                        }}
                      >
                        {activeRole.badge}
                      </span>
                    </div>
                  </div>
                  <div className="output-pills">
                    <span className="badge ok">{intentLabelForRole(activeRole.id, intent)}</span>
                  </div>
                </div>
                <div className="role-card-body">
                <p className="role-desc">{activeRole.description}</p>
                <div className="card-intent-section">
                  {activeRole.id === 'tutor' ? (
                    <p className="intent-desc-line">
                      专职功能：全项目教学答疑 — {INTENT_META.explain.desc}
                    </p>
                  ) : roleIntents.length <= 1 ? (
                    <p className="intent-desc-line">
                      专职功能：只读{INTENT_META[roleIntents[0]].label} — {INTENT_META[roleIntents[0]].desc}
                    </p>
                  ) : (
                    <>
                      <div className="card-intent-bar" role="group" aria-label="选择卡片功能">
                        {roleIntents.map((itemIntent) => {
                          const active = intent === itemIntent;
                          return (
                            <button
                              key={itemIntent}
                              type="button"
                              disabled={disabled}
                              aria-pressed={active}
                              className={`intent-pill${active ? ' active' : ''}`}
                              onClick={() => handleSelectIntent(itemIntent)}
                              title={INTENT_META[itemIntent].desc}
                            >
                              {intentLabelForRole(activeRole.id, itemIntent)}
                            </button>
                          );
                        })}
                      </div>
                      <p className="intent-desc-line">
                        {activeRole.id === 'asset' && intent === 'explain'
                          ? '查看并解读目录内图片画面、像素尺寸与文本素材内容，不修改项目文件'
                          : activeIntentMeta.desc}
                      </p>
                    </>
                  )}
                </div>
                {activeRole.id === 'asset' && (
                  <div className="asset-assistant-panel" aria-label="素材助手工作区">
                    <div className="asset-assistant-head">
                      <span className="asset-assistant-title">
                        {project ? `项目素材清单（${projectAssetItems.length} 项）` : '未打开项目'}
                      </span>
                      <div className="mini-actions">
                        <button
                          type="button"
                          className="mini-btn primary"
                          disabled={disabled || !project || !onImportAsset}
                          onClick={() => void triggerLocalAssetImport()}
                        >
                          ＋导入本地素材
                        </button>
                        <button
                          type="button"
                          className="mini-btn"
                          disabled={disabled || !project}
                          onClick={() => setShowAssetMeta((v) => !v)}
                        >
                          {showAssetMeta ? '收起登记' : '来源登记'}
                        </button>
                      </div>
                    </div>

                    {showAssetMeta && (
                      <div className="asset-meta-fields">
                        <input
                          aria-label="素材作者或来源"
                          value={assetAuthor}
                          disabled={disabled}
                          placeholder="来源/作者（留空默认 unknown）"
                          onChange={(e) => setAssetAuthor(e.target.value)}
                        />
                        <input
                          aria-label="素材许可协议"
                          value={assetLicense}
                          disabled={disabled}
                          placeholder="许可协议（如 CC-BY / 自绘 / unknown）"
                          onChange={(e) => setAssetLicense(e.target.value)}
                        />
                      </div>
                    )}

                    {imagePreviewBlock}

                    {lastImportedAsset && (
                      <div className="asset-imported-banner">
                        <span>已入库：<code>{lastImportedAsset}</code></span>
                        <div className="mini-actions">
                          <button
                            type="button"
                            className="mini-btn"
                            onClick={() =>
                              copyAssetText(buildAssetHtmlSnippet(lastImportedAsset), `已复制引用标签：${lastImportedAsset}`)
                            }
                          >
                            复制引用标签
                          </button>
                          <button
                            type="button"
                            className="mini-btn"
                            onClick={() => copyAssetText(lastImportedAsset, `已复制路径：${lastImportedAsset}`)}
                          >
                            复制路径
                          </button>
                        </div>
                      </div>
                    )}

                    {project && (
                      <div className="asset-list-compact" role="list" aria-label="当前项目素材列表">
                        {projectAssetItems.length === 0 ? (
                          <div className="asset-empty-line">当前项目暂无图片、音视频或文本素材，可导入本地素材，也可向助教询问配图方案。</div>
                        ) : (
                          projectAssetItems.map(({ file, badge, meta }) => (
                            <div key={file.path} className="asset-row" role="listitem">
                              <span className={`asset-kind-tag kind-${badge.kind}`}>{badge.label}</span>
                              <button
                                type="button"
                                className="asset-path-btn"
                                title={
                                  meta
                                    ? `${file.path}\n作者：${meta.author} · 许可：${meta.license}${meta.generated ? ` · 模型：${meta.generated.model}` : ''}`
                                    : `${file.path}（点击预览或查看）`
                                }
                                onClick={() => onSelectProjectFile?.(file)}
                              >
                                {file.path}
                              </button>
                              <span className={`badge ${meta && meta.license !== 'unknown' ? 'ok' : 'warn'}`}>
                                {meta ? meta.license : '本地'}
                              </span>
                              <button
                                type="button"
                                className="mini-btn"
                                title={`复制 ${file.path} 的 HTML/CSS 引用代码`}
                                onClick={() =>
                                  copyAssetText(buildAssetHtmlSnippet(file.path), `已复制 ${file.path} 引用代码`)
                                }
                              >
                                引用
                              </button>
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                )}
                {!customTaskBrief && activeRole.id === 'environment' && (
                  <div className="env-git-panel">
                    <div className="env-git-head">
                      <span className="env-git-status">
                        {!project
                          ? '未打开项目'
                          : gitInfo?.git_available && gitInfo?.is_repo
                          ? `Git 已就绪 · ${gitInfo.branch || 'main'}`
                          : gitInfo?.git_installed === false
                          ? '未检测到 Git（可生成档案与快照）'
                          : '当前项目尚未初始化 Git 仓库'}
                      </span>
                      <div className="mini-actions">
                        <button
                          type="button"
                          className="mini-btn primary"
                          disabled={disabled || !project}
                          onClick={() => setShowGitDeploy((v) => !v)}
                        >
                          {gitInfo?.is_repo ? '配置/同步 Git' : '一键部署 Git 环境'}
                        </button>
                        <button
                          type="button"
                          className="mini-btn"
                          disabled={disabled}
                          onClick={() => onOpenTerminal('git status')}
                        >
                          打开终端
                        </button>
                      </div>
                    </div>
                    {showGitDeploy && (
                      <div className="env-git-form">
                        <div className="env-git-fields">
                          <input
                            aria-label="Git 用户名"
                            value={gitUserName}
                            disabled={disabled}
                            placeholder="user.name（留空沿用全局或默认）"
                            onChange={(e) => setGitUserName(e.target.value)}
                          />
                          <input
                            aria-label="Git 邮箱"
                            value={gitUserEmail}
                            disabled={disabled}
                            placeholder="user.email（留空沿用全局或默认）"
                            onChange={(e) => setGitUserEmail(e.target.value)}
                          />
                        </div>
                        <div className="env-git-actions">
                          <label className="carry-toggle">
                            <input
                              type="checkbox"
                              checked={gitInitialCommit}
                              disabled={disabled}
                              onChange={(e) => setGitInitialCommit(e.target.checked)}
                            />
                            <span>创建 .gitignore、docs/learning-log.md 并首次提交</span>
                          </label>
                          <button
                            type="button"
                            className="mini-btn primary"
                            disabled={disabled || !project}
                            onClick={() =>
                              void onDeployGit({
                                userName: gitUserName,
                                userEmail: gitUserEmail,
                                initialCommit: gitInitialCommit,
                              }).then(() => setShowGitDeploy(false))
                            }
                          >
                            立即部署
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
                <p className="role-forbidden">
                  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                    <path d="M8 1.8 2.8 4v3.8c0 3.3 2.2 5.5 5.2 6.4 3-.9 5.2-3.1 5.2-6.4V4L8 1.8Z" strokeLinejoin="round" />
                  </svg>
                  <span>边界红线：{activeRole.forbidden}</span>
                </p>
                </div>
              </div>
            )}

            <div className="quick-prompts">
              <span className="section-label">
                {activeRole ? `${activeRole.short_title} · ${intentLabelForRole(activeRole.id, intent)}推荐指令（点击填入）` : '推荐指令'}
              </span>
              {quickPrompts.length > 0 ? (
                <div className="prompt-chips">
                  {quickPrompts.map((qp) => (
                    <button
                      key={qp.prompt}
                      type="button"
                      className="prompt-chip"
                      disabled={disabled}
                      onClick={() => applyQuickPrompt(qp)}
                      title={qp.prompt}
                    >
                      <svg className="prompt-chip-icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                        <path d="m8 2 1.4 3.6L13 7l-3.6 1.4L8 12 6.6 8.4 3 7l3.6-1.4Z" strokeLinejoin="round" />
                      </svg>
                      <span className="prompt-chip-label">{qp.label}</span>
                    </button>
                  ))}
                </div>
              ) : (
                <small className="muted">
                  当前功能暂无推荐指令，可在下方直接输入。
                </small>
              )}
            </div>
            </div>

            <div className="prompt-composer">
              {hasChatContent && (
                <div className="context-carry-row">
                  <span className="muted">
                    {hasContextSource
                      ? `当前对话共 ${turns.length || 1} 轮（自动携带上下文）`
                      : '有正在进行的图片生成或待导入预览'}
                  </span>
                  <button
                    type="button"
                    className="mini-btn"
                    onClick={() => setCollabView('chat')}
                  >
                    回到对话
                  </button>
                </div>
              )}
              <div className="composer-box">
                <textarea
                  ref={promptInputRef}
                  aria-label="向当前智能体角色提问或下达任务"
                  rows={3}
                  disabled={disabled}
                  placeholder={
                    activeRole?.id === 'tutor'
                      ? '直接输入你的前端概念、Git 命令、语法或报错疑问…'
                      : activeRole?.id === 'asset'
                      ? '询问素材检查、目录规划或项目配图方案…'
                      : activeRole?.id === 'review'
                      ? '输入审查重点（如：检查 HTML 语义、超纲属性或链接完整性）…'
                      : `以「背景 / 任务 / 约束」向 ${activeRole?.title || '智能体'} 下达请求…`
                  }
                  value={note}
                  onChange={(e) => {
                    selectedPromptRef.current = null;
                    setNote(e.target.value);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      if (!disabled && project && !project.blocked && curriculum && activeAssignment) {
                        void startTask();
                      }
                    }
                  }}
                />
                <div className="composer-footer">
                  <span className="composer-kbd-hint">Enter 发送 · Shift+Enter 换行</span>
                  <div className="composer-actions">
                    <button
                      type="button"
                      className="primary primary-with-icon"
                      disabled={disabled || !project || project.blocked || !curriculum || !activeAssignment || !note.trim()}
                      onClick={() => void startTask()}
                    >
                      {activeRole && <RoleAvatar roleId={activeRole.id} size="xs" inverted />}
                      <span>
                        {taskBusy
                          ? '角色协作执行中…'
                          : !project
                          ? '请先选择课程项目或打开本地项目'
                          : activeRole?.id === 'tutor'
                          ? '向答疑导师提问'
                          : `由「${activeRole?.short_title || '智能体'}」执行${intentLabelForRole(activeRole?.id, intent)}`}
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {agentTab === 'collaborate' && collabView === 'chat' && (
          <div className="response-pane">
            {!activeStatus && (
              <div className="resp-status-bar">
                <div className="resp-status-left">
                  <span className="status-tag">素材预览</span>
                  {activeRole && (
                    <span
                      className="role-pill-sm"
                      style={{
                        background: getRoleTheme(activeRole.id).bg,
                        color: getRoleTheme(activeRole.id).color,
                        borderColor: getRoleTheme(activeRole.id).border,
                      }}
                    >
                      <RoleAvatar roleId={activeRole.id} size="xs" />
                      <span>{activeRole.title}</span>
                    </span>
                  )}
                </div>
                <div className="mini-actions">
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={disabled}
                    onClick={() => setCollabView('card')}
                  >
                    角色卡片
                  </button>
                </div>
              </div>
            )}
            {imagePreviewBlock}
            {activeStatus && (
              <>
                <div className="resp-status-bar">
                  <div className="resp-status-left">
                    <span className={`status-tag st-${activeStatus.status}`}>
                      {STATUS_LABEL[activeStatus.status] || activeStatus.status}
                    </span>
                    <span
                      className="role-pill-sm"
                      style={{
                        background: getRoleTheme(activeStatus.role_id).bg,
                        color: getRoleTheme(activeStatus.role_id).color,
                        borderColor: getRoleTheme(activeStatus.role_id).border,
                      }}
                    >
                      <RoleAvatar roleId={activeStatus.role_id} size="xs" />
                      <span>{activeStatus.role_title || activeStatus.role_id || '专家角色'}</span>
                    </span>
                    {activeStatus.handoff_log && activeStatus.handoff_log.length > 0 && (
                      <span className="handoff-pill" title={activeStatus.handoff_log.map((h) => `${h.from}→${h.to}: ${h.reason}`).join('\n')}>
                        接力：{activeStatus.handoff_log.map((h) => roleMap.get(h.to)?.short_title || h.to).join(' → ')}
                      </span>
                    )}
                  </div>
                  <div className="mini-actions">
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={disabled}
                      title="返回角色卡片与素材/Git 工具面板"
                      onClick={() => setCollabView('card')}
                    >
                      角色卡片
                    </button>
                    <button type="button" className="mini-btn" disabled={disabled} onClick={() => void inspectRun(activeStatus.run_id)}>
                      刷新
                    </button>
                    {!TERMINAL.has(activeStatus.status) && (
                      <button type="button" className="mini-btn danger" disabled={busy || !ready} onClick={() => void cancelRun()}>
                        取消
                      </button>
                    )}
                    <button
                      type="button"
                      className="mini-btn"
                      disabled={disabled}
                      title="清空当前对话上下文，开启全新一轮"
                      onClick={() => {
                        setTurns([]);
                        setActiveStatus(null);
                        setProposal(null);
                        setRunDetail(null);
                        setFollowUpNote('');
                        freshConversationRef.current = true;
                        setAgentTab('collaborate');
                        setCollabView('card');
                      }}
                    >
                      新对话
                    </button>
                  </div>
                </div>

                <div ref={responseScrollRef} className="response-scroll" onScroll={event => {
                  if (!streaming) return;
                  const el = event.currentTarget;
                  setFollowPaused(el.scrollHeight - el.scrollTop - el.clientHeight > 32);
                }}>
                  {previousTurns.map((turn, idx) => (
                    <div key={turn.run_id} className="turn-history-card">
                      {turn.prompt && (
                        <div className="turn-bubble-user">
                          <span className="turn-tag">第 {idx + 1} 轮 · 我</span>
                          <p>{turn.prompt}</p>
                        </div>
                      )}
                      <button
                        type="button"
                        className="turn-history-reply"
                        disabled={disabled}
                        onClick={() => void inspectRun(turn.run_id, turn.prompt)}
                      >
                        <div className="sub-head">
                          <span
                            className="role-pill-sm"
                            style={{
                              background: getRoleTheme(turn.role_id).bg,
                              color: getRoleTheme(turn.role_id).color,
                              borderColor: getRoleTheme(turn.role_id).border,
                            }}
                          >
                            <RoleAvatar roleId={turn.role_id} size="xs" />
                            <span>{turn.role_title}</span>
                          </span>
                          <span className="muted">
                            {intentLabelForRole(turn.role_id, turn.intent)} · {STATUS_LABEL[turn.status] || turn.status} · 点击查看
                          </span>
                        </div>
                        {turn.summary && <p className="resp-summary"><Inline value={turn.summary} /></p>}
                      </button>
                    </div>
                  ))}

                  {activeTurn?.prompt && (
                    <div className="turn-bubble-user">
                      <span className="turn-tag">我</span>
                      <p>{activeTurn.prompt}</p>
                    </div>
                  )}

                  <div className="answer-start" ref={responseStartRef} aria-hidden="true" />
                  {streaming && !preview && (
                    <div className="answer-progress" aria-live="polite">
                      <span className="stream-dot" />
                      {activeStatus.status === 'queued' ? '任务排队中'
                        : activeStatus.status === 'validating' ? '正在校验回答'
                        : progress?.chars ? '正在整理回答'
                        : progress ? '正在等待模型回复'
                        : NODE_LABEL[activeStatus.node || activeStatus.step] || '正在准备回答'}
                      {!!activeStatus.repairs && <small>第 {activeStatus.repairs} 次修正</small>}
                    </div>
                  )}

                  {activeStatus.status === 'waiting_student' && activeStatus.waiting?.decision && (
                    <div className="agent-card warn compact-card">
                      <h3>需要你的决定：{activeStatus.waiting.decision.prompt}</h3>
                      {activeStatus.waiting.decision.kind === 'choice' && activeStatus.waiting.decision.options?.length ? (
                        <div className="choice-group compact-choices">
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
                              <span>{opt}</span>
                            </label>
                          ))}
                        </div>
                      ) : (
                        <input
                          aria-label="学生决定输入"
                          value={decisionValue}
                          disabled={disabled}
                          placeholder="请输入你的选择理由或设计方案"
                          onChange={(e) => setDecisionValue(e.target.value)}
                        />
                      )}
                      <button
                        type="button"
                        className="primary wide"
                        disabled={disabled || !decisionValue.trim()}
                        onClick={() => void submitDecision()}
                      >
                        提交决定并继续执行
                      </button>
                    </div>
                  )}

                  {activeStatus.status === 'waiting_apply' && proposal && (
                    <div className="agent-card compact-card">
                      <div className="sub-head">
                        <strong>待确认修改提案（{proposal.changes.length} 个文件）</strong>
                        <span className="badge ok">AST 裁决 {proposal.verdict.status}</span>
                      </div>
                      {validatedProposal?.summary && <div className="answer-lead"><Prose value={validatedProposal.summary} /></div>}
                      <p className="muted">请逐项接受或拒绝。关联代码作为一组，提交后会重新校验所选改动。</p>
                      <div className="scroll-list">
                        {propChanges.map((ch) => (
                          <button
                            key={ch.path}
                            type="button"
                            className="diff-file-row"
                            onClick={() => openProposalReview(ch.path)}
                          >
                            <span className="badge">{ch.kind === 'write' ? '写入' : ch.kind === 'delete' ? '删除' : ch.kind}</span>
                            <span className="answer-file"><code>{ch.path}</code>
                              {rationales.get(ch.path) && <small><Inline value={rationales.get(ch.path)!} /></small>}
                            </span>
                            <small>{ch.bytes} B · 查看差异</small>
                          </button>
                        ))}
                      </div>
                      <div className="row-tight">
                        <button
                          type="button"
                          className="primary mini-wide"
                          onClick={() => openProposalReview()}
                        >
                          审阅 Diff
                        </button>
                      </div>
                    </div>
                  )}

                  {activeStatus.status === 'failed' && activeStatus.error && (
                    <div className="agent-card error-card compact-card">
                      <div className="sub-head">
                        <strong>{activeStatus.error.code || activeStatus.reason}</strong>
                      </div>
                      <p className="resp-summary">{activeStatus.error.message}</p>
                      {issuesList.length > 0 && (
                        <ul className="compact-issues">
                          {issuesList.map((issue, idx) => (
                            <li key={idx}>
                              <code>{issue.code}</code> {issue.path ? `${issue.path}:${issue.line || 1}` : ''} — {issue.message}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  {diagnostic && (() => {
                    const isExplain =
                      activeStatus.intent === 'explain' || typeof diagnostic.explanation === 'string';
                    const isDesign =
                      activeStatus.intent === 'design' ||
                      Array.isArray(diagnostic.layout_notes) ||
                      Array.isArray(diagnostic.visual_notes);
                    const gitExample = typeof diagnostic.example_code === 'string'
                      ? diagnostic.example_code.split(/\r?\n/).find(line => /^\s*git\s+/i.test(line))?.trim() : '';
                    const boundary = diagnostic.chapter_boundary === true;
                    const noChange = activeStatus.intent === 'generate' && !isExplain && !isDesign && !Array.isArray(diagnostic.findings);
                    const asset = activeStatus.role_id === 'asset';
                    const title = boundary ? '章节学习提示' : noChange ? (streaming ? '修改提案' : '未生成修改')
                      : isExplain ? (asset ? '素材解读' : '教学答疑')
                      : isDesign ? '设计方案' : (asset ? '素材体检' : '代码与环境诊断');
                    return (
                      <article key={activeStatus.run_id} className="answer-card" aria-label={title} aria-busy={streaming}>
                        <header className="answer-heading">
                          <RoleIcon roleId={activeStatus.role_id} />
                          <strong>{title}</strong>
                          {streaming ? <span className="stream-label"><i className="stream-dot" />
                            {activeStatus.status === 'validating' ? '校验中' : '生成中'}
                          </span> : <span>{noChange && !boundary ? '未写入' : '只读'}</span>}
                        </header>
                        <StreamingAnswer.Provider value={streaming}>
                          {boundary || noChange ? <div className="answer-lead"><Prose value={String(diagnostic.summary || '')} /></div> : (
                            <AnswerBody data={diagnostic} kind={isExplain ? 'explain' : isDesign ? 'design' : 'diagnose'}
                              onLocate={!streaming && !disabled && activeStatus.status === 'completed'
                                ? source => onLocateSource(activeStatus.project_id, source) : undefined}
                              exampleActions={!streaming && gitExample && (
                                <button type="button" className="mini-btn" disabled={disabled}
                                  onClick={() => onOpenTerminal(gitExample)}>打开终端实操</button>
                              )} />
                          )}
                        </StreamingAnswer.Provider>
                        {!customTaskBrief && !streaming && !boundary && !isExplain && !noChange && activeStatus.role_id === 'environment' && (
                          <div className="mini-actions">
                            <button type="button" className="mini-btn" disabled={disabled || !project}
                              onClick={() => void onDeployGit()}>一键部署 Git 环境</button>
                            <button type="button" className="mini-btn" disabled={disabled}
                              onClick={() => onOpenTerminal('git status')}>在终端运行</button>
                          </div>
                        )}
                        {!streaming && activeStatus.change_plan && (
                          <div className="change-plan">
                            <strong>可选修改方案</strong>
                            <Prose value={activeStatus.change_plan.instructions} />
                            <button type="button" className="mini-btn primary" disabled={disabled || imageBusy || !project}
                              onClick={() => {
                                if (activeStatus.change_plan?.kind === 'image') {
                                  void generateAsset(activeStatus.run_id);
                                } else {
                                  void startTask({ intent: 'generate', sourceRunId: activeStatus.run_id, roleId: activeStatus.role_id, promptText: '按此方案生成代码' });
                                }
                              }}>
                              {activeStatus.change_plan.kind === 'image' ? '按此方案生成配图' : '按此方案生成代码'}
                            </button>
                          </div>
                        )}
                      </article>
                    );
                  })()}

                  {activeStatus.status === 'completed' && !diagnostic && (
                    <div className="agent-card compact-card">
                      <strong>任务已完成</strong>
                      <p className="muted">{Array.isArray(activeStatus.result?.paths) && activeStatus.result.paths.length > 0
                        ? '所选改动已校验并写入。' : '审阅已完成，项目文件保留原样。'}</p>
                    </div>
                  )}

                  <div className="response-extras">
                  {(traceNodes.length > 0 || activeStatus.budget?.used) && (
                    <details className="answer-log" key={'log-' + activeStatus.run_id}>
                      <summary>执行详情</summary>
                      {traceNodes.length > 0 && (
                        <div className="trace-bar" aria-label="节点执行轨迹">
                          {traceNodes.map((label, i) => (
                            <React.Fragment key={i}>
                              {i > 0 && <span className="trace-arrow">→</span>}
                              <span className="trace-node">{label}</span>
                            </React.Fragment>
                          ))}
                        </div>
                      )}
                      {activeStatus.budget?.used && (
                        <div className="budget-strip">
                          <span>模型 {activeStatus.budget.used.model_calls ?? 0}/{activeStatus.budget.limits?.model_calls ?? 12}</span>
                          <span>工具 {activeStatus.budget.used.tool_calls ?? 0}/{activeStatus.budget.limits?.tool_calls ?? 30}</span>
                          <span>自修复 {activeStatus.repairs ?? 0}</span>
                          <span>转交 {activeStatus.handoffs ?? 0}</span>
                        </div>
                      )}
                    </details>
                  )}
                  </div>
                </div>
                {streaming && followPaused && (
                  <button type="button" className="mini-btn stream-follow" onClick={() => {
                    const el = responseScrollRef.current;
                    if (el) el.scrollTop = el.scrollHeight;
                    setFollowPaused(false);
                  }}>↓ 回到最新内容</button>
                )}
              </>
            )}

            <div className="followup-composer">
              <div className="followup-role-bar">
                <div className="role-strip compact-strip" role="group" aria-label="切换后续对话角色">
                  {chapterRoleIds.map((rid) => {
                    const r = roleMap.get(rid)!;
                    const selected = activeRole?.id === rid;
                    const theme = getRoleTheme(rid);
                    return (
                      <button
                        key={rid}
                        type="button"
                        disabled={disabled}
                        className={`role-chip${selected ? ' selected' : ''}`}
                        style={
                          (selected
                            ? { background: theme.color, borderColor: theme.color, color: 'var(--accent-contrast, #ffffff)', '--role-color': theme.color }
                            : { borderColor: theme.border, '--role-color': theme.color }) as React.CSSProperties & Record<string, string>
                        }
                        onClick={() => handleSwitchRole(rid, { keepView: true })}
                        title={r.description}
                      >
                        <RoleAvatar roleId={rid} size="xs" inverted={selected} />
                        <span>{r.short_title}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="followup-input-row">
                <textarea
                  ref={followUpInputRef}
                  aria-label="继续追问或切换智能体角色"
                  rows={2}
                  disabled={disabled}
                  placeholder={`继续向「${activeRole?.short_title || '智能体'}」追问，或切换上方角色接着聊…`}
                  value={followUpNote}
                  onChange={(e) => setFollowUpNote(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      if (!disabled && project && !project.blocked && curriculum && activeAssignment && followUpNote.trim()) {
                        void startTask({ fromFollowUp: true });
                      }
                    }
                  }}
                />
                <div className="followup-footer">
                  {roleIntents.length > 1 && (
                    <div className="followup-intent-bar" role="group" aria-label="切换后续功能">
                      {roleIntents.map((itemIntent) => {
                        const active = intent === itemIntent;
                        return (
                          <button
                            key={itemIntent}
                            type="button"
                            disabled={disabled}
                            aria-pressed={active}
                            className={`intent-pill compact${active ? ' active' : ''}`}
                            onClick={() => handleSelectIntent(itemIntent)}
                            title={INTENT_META[itemIntent].desc}
                          >
                            {intentLabelForRole(activeRole?.id, itemIntent)}
                          </button>
                        );
                      })}
                    </div>
                  )}
                  <div className="composer-actions">
                    <button
                      type="button"
                      className="primary primary-with-icon"
                      disabled={disabled || !project || project.blocked || !curriculum || !activeAssignment || !followUpNote.trim()}
                      onClick={() => void startTask({ fromFollowUp: true })}
                    >
                      {activeRole && <RoleAvatar roleId={activeRole.id} size="xs" inverted />}
                      <span>
                        {taskBusy
                          ? '执行中…'
                          : activeRole?.id === 'tutor'
                          ? '继续答疑'
                          : `继续由「${activeRole?.short_title || '智能体'}」${intentLabelForRole(activeRole?.id, intent)}`}
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {agentTab === 'records' && (
          <RecordsMemoryRelease
            key={`${project?.project_id}-${activeAssignment?.id}`}
            assignmentId={activeAssignment?.id || ''}
            active={agentTab === 'records'}
            project={project}
            runs={runs}
            activeRunId={activeStatus?.run_id || null}
            disabled={disabled}
            onSelectRun={(runId) => {
              void inspectRun(runId).then(() => {
                setAgentTab('collaborate');
                setCollabView('chat');
              });
            }}
            onNotice={onNotice}
            renderProfileExtra={renderProfileExtra}
          />
        )}
      </div>
    </aside>
  );
}

