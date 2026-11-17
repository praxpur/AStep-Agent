import React, { useEffect, useMemo, useRef, useState } from 'react';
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

type Props = {
  project: Project | null;
  projects: Project[];
  activePath: string | null;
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
  onInitStarter: () => void;
  onOpenExternal: (target: 'editor' | 'explorer', relPath?: string) => void;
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
  projects,
  activePath,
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
  onInitStarter,
  onOpenExternal,
}: Props) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(12);

  useEffect(() => {
    setCollapsed({});
    setPage(0);
  }, [project?.project_id]);

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const measure = () => {
      const h = el.clientHeight;
      if (h > 40) {
        setPageSize(Math.max(4, Math.floor(h / 29)));
      }
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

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

  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const safePage = Math.min(page, totalPages - 1);
  const visibleRows = rows.slice(safePage * pageSize, (safePage + 1) * pageSize);

  useEffect(() => {
    if (!activePath || !rows.length) return;
    const idx = rows.findIndex((r) => r.kind === 'file' && r.path === activePath);
    if (idx >= 0) {
      const targetPage = Math.floor(idx / pageSize);
      if (targetPage !== safePage) setPage(targetPage);
    }
  }, [activePath, pageSize]);

  return (
    <aside className="explorer-pane" aria-label="项目文件资源管理器">
      <div className="explorer-project-box">
        <div className="explorer-proj-top">
          <span className="section-label">当前项目</span>
          <div className="mini-actions">
            <button type="button" className="mini-btn" title="新建本地项目" disabled={busy || !ready} onClick={onCreateProject}>
              ＋新建
            </button>
            <button type="button" className="mini-btn" title="打开本地项目目录" disabled={busy || !ready} onClick={onOpenProject}>
              打开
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
          </div>
        </div>
        <select
          aria-label="切换最近项目"
          disabled={busy}
          value={project?.project_id || ''}
          onChange={(e) => {
            if (e.target.value) onSelectProject(e.target.value);
            else if (project) onCloseProject();
          }}
        >
          <option value="">选择或新建前端项目…</option>
          {projects.map((p) => (
            <option key={p.project_id} value={p.project_id}>
              {p.name}
              {p.blocked ? ' · 待恢复' : ''}
            </option>
          ))}
        </select>
        <div className="explorer-meta-row">
          <span className="root-chip" title={project?.root || '尚未选择项目'}>
            {project ? project.root : '点击上方「新建」「打开」或右侧「载入沙盒」'}
          </span>
        </div>
        {gitInfo && (
          <div className="git-pill">
            {gitInfo.git_available
              ? gitInfo.is_repo
                ? `Git · ${gitInfo.branch || '已初始化'}`
                : 'Git 可用 · 快照已就绪'
              : '本地安全快照已启用'}
          </div>
        )}
      </div>

      <div className="explorer-toolbar" role="toolbar" aria-label="文件资源管理器操作">
        <button type="button" className="tool-chip" disabled={busy || !project} title="新建项目文件" onClick={onNewFile}>
          ＋文件
        </button>
        <button type="button" className="tool-chip" disabled={busy || !project} title="导入本地图片、音视频或字体素材" onClick={onImportAsset}>
          ＋素材
        </button>
        <button
          type="button"
          className="tool-chip accent"
          disabled={busy || !ready || !activeAssignmentId}
          title={
            activeAssignmentId && currentSandboxId === activeAssignmentId
              ? `重置 ${activeAssignmentId} 独立沙盒为初始模板（修改前自动保留快照）`
              : activeAssignmentId
              ? `打开 ${activeAssignmentId} 独立项目沙盒`
              : '请先在右侧选择项目'
          }
          onClick={onInitStarter}
        >
          {activeAssignmentId && currentSandboxId === activeAssignmentId
            ? `重置${activeAssignmentId}`
            : activeAssignmentId
            ? `${activeAssignmentId}沙盒`
            : '项目沙盒'}
        </button>
        <button
          type="button"
          className="tool-chip"
          disabled={busy || !project}
          title="使用配置的自定义外部编辑器打开项目或当前文件"
          onClick={() => onOpenExternal('editor', activePath || undefined)}
        >
          编辑器
        </button>
        <button
          type="button"
          className="tool-chip"
          disabled={busy || !project}
          title="在系统文件资源管理器中打开项目目录"
          onClick={() => onOpenExternal('explorer', activePath || undefined)}
        >
          目录
        </button>
      </div>

      <div className="explorer-tree-head">
        <span>资源管理器</span>
        <small>{project ? `${project.files.length} 项` : '未打开'}</small>
      </div>

      <div ref={viewportRef} className="tree-viewport" role="tree" aria-label="项目目录树">
        {!project ? (
          <div className="tree-empty">
            <p>暂无活动项目</p>
            <small>新建或打开本机前端目录即可开始</small>
          </div>
        ) : !rows.length ? (
          <div className="tree-empty">
            <p>项目目录为空</p>
            <small>点击「＋文件」或「项目沙盒」</small>
          </div>
        ) : (
          visibleRows.map((row) => {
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
            const isProtected = protectedFiles.includes(file.path);
            return (
              <button
                key={`file:${file.path}`}
                type="button"
                role="treeitem"
                aria-selected={selected}
                title={file.path}
                disabled={busy}
                className={`tree-row file-row${selected ? ' selected' : ''}`}
                style={{ paddingLeft: `${10 + row.depth * 14}px` }}
                onClick={() => onSelectFile(file)}
              >
                <span className={`file-badge ${badge.cls}`}>{badge.label}</span>
                <span className="tree-name">
                  {row.name}
                  {selected && dirty ? ' ●' : ''}
                </span>
                {isProtected && <span className="lock-pill">只读</span>}
                <span className="tree-size">{formatSize(file.size)}</span>
              </button>
            );
          })
        )}
      </div>

      <div className="explorer-pager">
        <button
          type="button"
          className="mini-btn"
          disabled={safePage <= 0}
          onClick={() => setPage((p) => Math.max(0, p - 1))}
        >
          ‹ 上页
        </button>
        <span>
          {safePage + 1} / {totalPages}
        </span>
        <button
          type="button"
          className="mini-btn"
          disabled={safePage >= totalPages - 1}
          onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
        >
          下页 ›
        </button>
      </div>
    </aside>
  );
}
