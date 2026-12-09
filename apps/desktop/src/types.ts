import { invoke } from '@tauri-apps/api/core';

export type FileItem = {
  path: string;
  hash: string;
  editable: boolean;
  size: number;
};

export type ProjectAsset = {
  path: string;
  hash: string;
  origin_name: string;
  author: string;
  license: string;
  generated?: {
    model: string;
    prompt: string;
    created_at: number;
  };
};

export type Project = {
  project_id: string;
  name: string;
  root: string;
  revision: string;
  blocked?: boolean;
  files: FileItem[];
  assets?: ProjectAsset[];
};

export type FileData = {
  project_id: string;
  path: string;
  text: string;
  hash: string;
  revision: string;
  encoding: string;
  warnings: string[];
};

export type Snapshot = {
  snapshot_id: string;
  label: string;
  revision: string;
  created_at: number;
};

export type HistoryEvent = {
  seq: number;
  kind: string;
  project_id: string | null;
  data: Record<string, unknown>;
  created_at: number;
};

export type ProviderCollection = {
  active: Provider;
  profiles: Pick<Provider, 'id' | 'model' | 'base_url'>[];
};

export type Provider = {
  id: string;
  base_url: string;
  model: string;
  native_schema: boolean;
  secret_configured: boolean;
  capabilities: Record<string, unknown>;
};

export type RestoreDiff = {
  snapshot_id: string;
  revision: string;
  confirm_token: string;
  label: string;
  files: { path: string; kind: string; before?: string; after?: string; binary?: boolean; diff: string }[];
};

export type Draft = {
  project_id: string;
  path: string;
  text: string;
  base_hash: string;
  baseText: string;
  revision: string;
  encoding: string;
};

export type RoleInfo = {
  id: string;
  title: string;
  short_title: string;
  badge: string;
  category: 'chapter_lead' | 'collaborator';
  chapter_id: string;
  icon?: string;
  accent?: string;
  outputs: string[];
  description: string;
  focus: string[];
  forbidden: string;
};

export type QuickPrompt = {
  label: string;
  role_id: string;
  intent: 'generate' | 'diagnose' | 'design' | 'explain';
  prompt: string;
};

export type ChapterSection = {
  chapter_id: string;
  order: number;
  title: string;
  lead_role: string;
  collaborators: string[];
  assignment_ids: string[];
  ai_section: {
    title: string;
    method: string;
    workflow: string[];
    objectives: string[];
    prompts: QuickPrompt[];
  };
  project_prompts: Record<string, QuickPrompt[]>;
};

export type AssignmentMeta = {
  id: string;
  chapter_id: string;
  title: string;
  allowed_outputs: string[];
  required_decisions: { id: string; prompt: string; kind?: string; options?: string[] }[];
  starter_files: string[];
  protected_files: string[];
};

export type CurriculumInfo = {
  installation_id: string;
  course_id: string;
  course_version: string;
  indexed: boolean;
  chapters: ChapterSection[];
  assignments: AssignmentMeta[];
  roles: RoleInfo[];
};

export type ExternalToolsConfig = {
  editor_preset: 'auto' | 'vscode' | 'cursor' | 'notepad' | 'custom';
  editor_path: string;
  preview_mode: 'split' | 'browser_tab' | 'external_default' | 'external_custom';
  browser_path: string;
  sandbox_root?: string;
  effective_sandbox_root?: string;
  detected: {
    vscode: string;
    cursor: string;
    notepad: string;
  };
};

export type LivePreviewInfo = {
  project_id: string;
  entry: string;
  entries: string[];
  origin: string;
  url: string;
  revision: string;
  fingerprint: string;
};

export type GitInfo = {
  git_available: boolean;
  git_installed?: boolean;
  version?: string;
  is_repo?: boolean;
  branch?: string;
  dirty?: boolean;
  changed_count?: number;
  entries?: Array<{ code: string; kind: string; path: string }>;
  recent_commit?: { short_hash: string; subject: string } | null;
  fallback?: string;
  message?: string;
};

export type GitSetupResult = {
  status: string;
  git_installed: boolean;
  user_name: string;
  user_email: string;
  created_files: string[];
  steps: { step: string; ok: boolean; output: string }[];
  revision: string;
  git_info: GitInfo;
  message: string;
};

export type TerminalExecResult = {
  command: string;
  cwd: string;
  cwd_rel: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  duration_ms: number;
  cleared?: boolean;
  revision?: string | null;
  git_info?: GitInfo | null;
};

export async function rpc<T>(
  method: string,
  params: Record<string, unknown> = {},
  id: string = crypto.randomUUID()
): Promise<T> {
  return invoke<T>('agent_request', { request: { v: 1, id, method, params } });
}
