import React, { useEffect, useMemo, useRef, useState } from 'react';
import { isWeb } from './transport';
import type { FileItem, GitInfo, Project } from './types';

type TreeNode = {
  kind: 'dir' | 'file';
  name: string;
  path: string;
  depth: number;
  children?: TreeNode[];
  file?: FileItem;
  count?: number;
};

type FlatRow = {
  kind: 'dir' | 'file';
  name: string;
  path: string;
  depth: number;
  file?: FileItem;
  count?: number;
};

type SidebarView = 'explorer' | 'scm';

type Props = {
  project: Project | null;
  fixedProject?: boolean;
  projects: Project[];
  activePath: string | null;
  loadingPath?: string | null;
  dirty: boolean;
  busy: boolean;
  ready: boolean;
  gitInfo: GitInfo | null;
  protectedFiles: string[];
  activeAssignmentId: string;
  currentSandboxId?: string | null;
  onSelectProject: (projectId: string) => void;
  onCreateProject: () => void;
  onOpenProject: () => void;
  onDeriveProject: () => void;
  onCloseProject: () => void;
  onSelectFile: (file: FileItem) => void;
  onNewFile: () => void;
  onImportAsset: () => void;
  onResetSandbox: () => void;
  onOpenExternal: (target: 'editor' | 'explorer', relPath?: string) => void;
  onRefreshGit: (origin?: 'student' | 'automatic_refresh') => Promise<void>;
  onStageAllGit: () => Promise<void>;
  onCommitGit: (message: string) => Promise<void>;
  onInitGit: () => Promise<void>;
};

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}K`;
  return `${(bytes / (1024 * 1024)).toFixed(1)}M`;
}

function fileBadge(path: string): { label: string; cls: string } {
  const ext = path.split('.').pop()?.toLowerCase() || '';
  if (ext === 'html' || ext === 'htm') return { label: 'HTM', cls: 'ext-html' };
  if (ext === 'css') return { label: 'CSS', cls: 'ext-css' };
  if (ext === 'js') return { label: 'JS', cls: 'ext-js' };
  if (ext === 'json') return { label: 'JSN', cls: 'ext-json' };
  if (ext === 'md' || ext === 'txt') return { label: ext.toUpperCase(), cls: 'ext-doc' };
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'ico'].includes(ext)) return { label: 'IMG', cls: 'ext-img' };
  if (ext === 'woff2') return { label: 'FNT', cls: 'ext-font' };
  return { label: 'MED', cls: 'ext-media' };
}

function scmStatusBadge(kind: string): { letter: string; cls: string } {
  if (kind === 'untracked') return { letter: 'U', cls: 'scm-u' };
  if (kind === 'added') return { letter: 'A', cls: 'scm-a' };
  if (kind === 'deleted') return { letter: 'D', cls: 'scm-d' };
  if (kind === 'renamed') return { letter: 'R', cls: 'scm-r' };
  return { letter: 'M', cls: 'scm-m' };
}

function buildTree(files: FileItem[]): TreeNode[] {
  type DirMap = { children: Map<string, DirMap | FileItem>; count: number };
  const root: DirMap = { children: new Map(), count: 0 };

  for (const file of files) {
    const parts = file.path.split('/');
    let cur = root;
    cur.count += 1;
    for (let i = 0; i < parts.length - 1; i++) {
      const seg = parts[i];
      let next = cur.children.get(seg);
      if (!next || 'path' in next) {
        next = { children: new Map(), count: 0 };
        cur.children.set(seg, next);
      }
      next.count += 1;
      cur = next;
    }
    cur.children.set(parts[parts.length - 1], file);
  }

  function toNodes(dir: DirMap, prefix: string, depth: number): TreeNode[] {
    const dirs: TreeNode[] = [];
    const items: TreeNode[] = [];
    for (const [name, entry] of dir.children.entries()) {
      const fullPath = prefix ? `${prefix}/${name}` : name;
      if ('path' in entry) {
        items.push({ kind: 'file', name, path: entry.path, depth, file: entry });
      } else {
        dirs.push({
          kind: 'dir',
          name,
          path: fullPath,
          depth,
          count: entry.count,
          children: toNodes(entry, fullPath, depth + 1),
        });
      }
    }
    dirs.sort((a, b) => a.name.localeCompare(b.name));
    items.sort((a, b) => a.name.localeCompare(b.name));
    return [...dirs, ...items];
  }

  return toNodes(root, '', 0);
}

export default function ProjectExplorer({
  project,
  fixedProject,
  projects,
  activePath,
  loadingPath,
  dirty,
  busy,
  ready,
  gitInfo,
  protectedFiles,
  activeAssignmentId,
  currentSandboxId,
  onSelectProject,
  onCreateProject,
  onOpenProject,
  onDeriveProject,
  onCloseProject,
  onSelectFile,
  onNewFile,
  onImportAsset,
  onResetSandbox,
  onOpenExternal,
  onRefreshGit,
  onStageAllGit,
  onCommitGit,
  onInitGit,
}: Props) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const [sidebarView, setSidebarView] = useState<SidebarView>('explorer');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [commitMsg, setCommitMsg] = useState('');

  useEffect(() => {
    setCollapsed({});
    if (fixedProject) setSidebarView('explorer');
  }, [project?.project_id, fixedProject]);

  const rows = useMemo<FlatRow[]>(() => {
    if (!project) return [];
    const tree = buildTree(project.files);
    const out: FlatRow[] = [];
    const walk = (nodes: TreeNode[]) => {
      for (const node of nodes) {
        out.push({
          kind: node.kind,
          name: node.name,
          path: node.path,
          depth: node.depth,
          file: node.file,
          count: node.count,
        });
        if (node.kind === 'dir' && !collapsed[node.path] && node.children) {
          walk(node.children);
        }
      }
    };
    walk(tree);
    return out;
  }, [project, collapsed]);

  const scmCount = gitInfo?.is_repo ? gitInfo.changed_count || 0 : 0;

  async function submitCommit() {
    const msg = commitMsg.trim();
    if (!msg || busy || !project) return;
    await onCommitGit(msg);
    setCommitMsg('');
  }

  return (
    <aside className="explorer-pane vscode-sidebar-shell" aria-label="工作区侧边栏">
      <nav className="activity-bar" aria-label="侧边栏视图切换">
        <button
          type="button"
          className={`activity-btn${sidebarView === 'explorer' ? ' active' : ''}`}
          aria-label="文件资源管理器"
          aria-pressed={sidebarView === 'explorer'}
          title="文件资源管理器"
          onClick={() => setSidebarView('explorer')}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              d="M4 4h6l2 2h8v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinejoin="round"
            />
          </svg>
        </button>
        <button
          type="button"
          className={`activity-btn${sidebarView === 'scm' ? ' active' : ''}`}
          aria-label="源代码管理（版本管理）"
          aria-pressed={sidebarView === 'scm'}
          title="版本管理（Git）"
          onClick={() => {
            setSidebarView('scm');
            if (project) void onRefreshGit('automatic_refresh');
          }}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="6" cy="6" r="2.5" stroke="currentColor" strokeWidth="1.7" />
            <circle cx="18" cy="8" r="2.5" stroke="currentColor" strokeWidth="1.7" />
            <circle cx="6" cy="18" r="2.5" stroke="currentColor" strokeWidth="1.7" />
            <path d="M6 8.5v7M18 10.5c0 4-12 2-12 5" stroke="currentColor" strokeWidth="1.7" />
          </svg>
          {scmCount > 0 && <span className="activity-badge">{scmCount > 99 ? '99+' : scmCount}</span>}
        </button>
      </nav>

      <div className="sidebar-content">
        <div className="explorer-project-box">
          <div className="explorer-proj-top">
            <span className="section-label">当前项目</span>
            {!fixedProject && <div className="mini-actions">
              <button type="button" className="mini-btn" title="新建本地项目" disabled={busy || !ready} onClick={onCreateProject}>
                ＋新建
              </button>
              <button type="button" className="mini-btn" title={isWeb ? '选择并上传项目目录' : '打开本地项目目录'} disabled={busy || !ready} onClick={onOpenProject}>
                {isWeb ? '上传' : '打开'}
              </button>
              {project && (
                <button type="button" className="mini-btn" title="从当前项目派生独立副本（P11/P12）" disabled={busy || !ready} onClick={onDeriveProject}>
                  派生
                </button>
              )}
              {project && (
                <button type="button" className="mini-btn" title="关闭当前项目" disabled={busy || !ready} onClick={onCloseProject}>
                  关闭
                </button>
              )}
            </div>}
          </div>
          {!fixedProject && <select
            aria-label="切换最近项目"
            disabled={busy}
            value={project?.project_id || ''}
            onChange={(e) => {
              if (e.target.value) onSelectProject(e.target.value);
              else if (project) onCloseProject();
            }}
          >
            <option value="">选择项目…</option>
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.name}
                {p.blocked ? ' · 待恢复' : ''}
              </option>
            ))}
          </select>}
          {project && (
            <div className="explorer-meta-row">
              <span className="root-chip" title={project.root}>
                {project.root}
              </span>
            </div>
          )}
        </div>

        {sidebarView === 'explorer' ? (
          <>
            <div className="explorer-toolbar" role="toolbar" aria-label="文件资源管理器操作">
              <button type="button" className="tool-chip" disabled={busy || !project} title="新建项目文件" onClick={onNewFile}>
                ＋文件
              </button>
              <button type="button" className="tool-chip" disabled={busy || !project} title="导入本地图片、音视频或字体素材" onClick={onImportAsset}>
                ＋素材
              </button>
              {activeAssignmentId && currentSandboxId === activeAssignmentId && (
                <button
                  type="button"
                  className="tool-chip accent"
                  disabled={busy || !ready}
                  title={`重置 ${activeAssignmentId} 独立沙盒为初始模板（修改前自动保留快照）`}
                  onClick={onResetSandbox}
                >
                  {`重置${activeAssignmentId}`}
                </button>
              )}
              {!isWeb && <button
                type="button"
                className="tool-chip"
                disabled={busy || !project}
                title="在系统文件资源管理器中打开项目目录"
                onClick={() => onOpenExternal('explorer', activePath || undefined)}
              >
                目录
              </button>}
            </div>

            <div className="explorer-tree-head">
              <span>资源管理器</span>
              <small>{project ? `${project.files.length} 项` : ''}</small>
            </div>

            <div ref={viewportRef} className="tree-viewport" role="tree" aria-label="项目目录树">
              {!project ? (
                <div className="tree-empty">
                  <p>暂无活动项目</p>
                </div>
              ) : !rows.length ? (
                <div className="tree-empty">
                  <p>项目目录为空</p>
                </div>
              ) : (
                rows.map((row) => {
                  if (row.kind === 'dir') {
                    const isCollapsed = !!collapsed[row.path];
                    return (
                      <button
                        key={`dir:${row.path}`}
                        type="button"
                        role="treeitem"
                        aria-expanded={!isCollapsed}
                        className="tree-row dir-row"
                        style={{ paddingLeft: `${8 + row.depth * 14}px` }}
                        onClick={() => setCollapsed((old) => ({ ...old, [row.path]: !isCollapsed }))}
                      >
                        <span className="tree-caret">{isCollapsed ? '▸' : '▾'}</span>
                        <span className="tree-folder-icon" aria-hidden="true">📁</span>
                        <span className="tree-name">{row.name}</span>
                        <span className="tree-count">{row.count}</span>
                      </button>
                    );
                  }
                  const file = row.file!;
                  const badge = fileBadge(file.path);
                  const selected = activePath === file.path;
                  const isLoading = loadingPath === file.path;
                  const isProtected = protectedFiles.includes(file.path);
                  return (
                    <button
                      key={`file:${file.path}`}
                      type="button"
                      role="treeitem"
                      aria-selected={selected}
                      aria-busy={isLoading || undefined}
                      title={file.path}
                      disabled={busy}
                      className={`tree-row file-row${selected ? ' selected' : ''}${isLoading ? ' loading' : ''}`}
                      style={{ paddingLeft: `${10 + row.depth * 14}px` }}
                      onClick={() => onSelectFile(file)}
                    >
                      <span className={`file-badge ${badge.cls}`}>{badge.label}</span>
                      <span className="tree-name">
                        {row.name}
                        {selected && dirty ? ' ●' : ''}
                      </span>
                      {isLoading && <span className="loading-pill">加载中…</span>}
                      {isProtected && <span className="lock-pill">只读</span>}
                      <span className="tree-size">{formatSize(file.size)}</span>
                    </button>
                  );
                })
              )}
            </div>
          </>
        ) : (
          <div className="scm-panel" aria-label="源代码管理视图">
            <div className="explorer-tree-head">
              <span>源代码管理</span>
              <div className="mini-actions">
                <button
                  type="button"
                  className="mini-btn"
                  disabled={busy || !project}
                  title="刷新 Git 状态"
                  onClick={() => void onRefreshGit()}
                >
                  刷新
                </button>
                {project && gitInfo?.is_repo && (
                  <button
                    type="button"
                    className="mini-btn"
                    disabled={busy}
                    title="暂存全部更改 (git add .)"
                    onClick={() => void onStageAllGit()}
                  >
                    暂存+
                  </button>
                )}
              </div>
            </div>

            {!project ? (
              <div className="tree-empty">
                <p>暂无活动项目</p>
              </div>
            ) : (
              <div className="scm-body">
                {gitInfo?.git_installed === false ? (
                  <div className="scm-card">
                    <div className="scm-status-line">未检测到系统 Git</div>
                  </div>
                ) : !gitInfo?.is_repo ? (
                  <div className="scm-card">
                    <div className="scm-status-line">当前目录尚未初始化 Git 仓库</div>
                    <button
                      type="button"
                      className="mini-btn primary"
                      disabled={busy || !ready}
                      onClick={() => void onInitGit()}
                    >
                      初始化仓库
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="scm-commit-box">
                      <div className="scm-branch-row">
                        <span className="git-pill">分支 · {gitInfo.branch || 'main'}</span>
                        {gitInfo.recent_commit && (
                          <span className="scm-last-commit" title={gitInfo.recent_commit.subject}>
                            {gitInfo.recent_commit.short_hash}
                          </span>
                        )}
                      </div>
                      <textarea
                        rows={2}
                        className="scm-commit-input"
                        aria-label="Git 提交信息"
                        placeholder="提交信息 (Ctrl+Enter 提交)"
                        value={commitMsg}
                        disabled={busy || !ready}
                        onChange={(e) => setCommitMsg(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                            e.preventDefault();
                            void submitCommit();
                          }
                        }}
                      />
                      <button
                        type="button"
                        className="mini-btn primary scm-commit-btn"
                        disabled={busy || !ready || !commitMsg.trim()}
                        onClick={() => void submitCommit()}
                      >
                        提交 (Commit)
                      </button>
                    </div>

                    <div className="scm-section-head">
                      <span>更改</span>
                      <small>{gitInfo.entries?.length || 0}</small>
                    </div>
                    <div className="scm-changes-list">
                      {!gitInfo.entries || gitInfo.entries.length === 0 ? (
                        <div className="scm-empty-line">工作区干净，无未提交更改</div>
                      ) : (
                        gitInfo.entries.map((item) => {
                          const st = scmStatusBadge(item.kind);
                          const matchedFile = project.files.find((f) => f.path === item.path);
                          return (
                            <button
                              key={`${item.code}:${item.path}`}
                              type="button"
                              className={`tree-row scm-change-row${activePath === item.path ? ' selected' : ''}`}
                              disabled={!matchedFile || busy}
                              title={item.path}
                              onClick={() => {
                                if (matchedFile) onSelectFile(matchedFile);
                              }}
                            >
                              <span className="tree-name">{item.path}</span>
                              <span className={`scm-badge ${st.cls}`}>{st.letter}</span>
                            </button>
                          );
                        })
                      )}
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
