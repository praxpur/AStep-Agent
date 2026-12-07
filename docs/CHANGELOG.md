# 版本变更说明（Changelog）

## [0.3.0] — 2026-11-17 / 2026-11-18（P2–P7+ 完整三栏 IDE 教学工作台与交付候选版）

### P7+ 三栏 IDE 工作台重构、协同体验升级与全仓治理（2026-11-17 ~ 2026-11-20）
- **前端构建拆包（2026-11-20）**：
  - `apps/desktop/vite.config.ts` 新增 `codeSplitting.groups`，将 `monaco-editor`、`react`/`react-dom` 与业务代码分为独立 chunk（`monaco-*.js`、`react-vendor-*.js`、`index-*.js`）；业务入口由约 `4.3 MB` 降至约 `137 KB`；
  - 新增 Vite 插件 `fla-trim-monaco-languages`：仅保留 `html`/`css`/`javascript`/`typescript`/`markdown` 的 Monaco 基础语言定义，其余约 70 种语言替换为空模块，构建产物不再生成数十个无用语言 chunk；html/css/json/ts 语言服务与 worker 保持不变；
  - `chunkSizeWarningLimit` 调整为 `4200`（Monaco 核心单块约 `4 MB`，随安装包本地加载，不走网络）。
- **VS Code 风格侧栏与实时多标签终端（2026-11-19，`5d913a8`）**：
  - 左栏重构为带活动栏的 `vscode-sidebar-shell`：**「文件资源管理器」** 与 **「版本管理（Git 与快照）」** 两个视图，版本管理视图提供刷新状态、暂存全部（`git add .`）、提交信息输入及最近提交展示，变更数以徽标显示；
  - 新增 Rust 模块 `src-tauri/src/terminal.rs`（Windows ConPTY 伪终端 + `WindowsJob` 托管，命令 `terminal_create`/`terminal_write`/`terminal_resize`/`terminal_close`）与前端 `terminal.tsx`：支持多个并行 **PowerShell / CMD** 标签、交互式输入输出（ANSI 颜色、窗口缩放同步、`Ctrl+C` 复制/中断）、默认在当前项目根目录启动、关闭标签或退出应用时回收进程树；
  - 该交互终端为**完整系统 shell，不再受 `terminal.exec` 的项目根目录锁定、30 秒超时与非交互限制约束**（见 [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) §3.2 与 [ADR-005](DECISIONS.md)；终端栏常驻提示“系统终端 · AI 不会在此执行命令”，智能体不得使用该终端）；`terminal.exec` 后端方法与 Git 一键部署仍保留。
- **支持用户自定义内置项目沙盒目录（2026-11-19）**：
  - `main.rs`（`select_path` 新增 `sandbox_root`）、`curriculum.py`（`_resolve_sandbox_parent`、`workspace.tools.get`/`save`）与 `main.tsx` 支持在 **「模型与工具设置」** 中自主选择或输入 `P01–P13` 内置沙盒存放目录（如 `D:\学习\前端沙盒`），并阻止与应用数据目录重叠；留空可随时恢复默认路径。
- **即插即用项目初始文件夹 `courses/starters/P01..P13` 与随包分发（2026-11-19，`f4d18b3`）**：
  - 新增统一项目初始文件夹目录 `courses/starters/P01/`–`P13/`（及说明文档 [courses/starters/README.md](../courses/starters/README.md)），不改写只读原稿 `courses/frontend/package/`；
  - `curriculum.py` 新增 `resolve_starters_root` 与 `_scan_starter_dir`，载入/重置 `P01–P13` 沙盒或初始模板时实时递归扫描对应文件夹内的全部合法文件热生效（自动忽略隐藏文件与非法扩展名，并自动补齐 `P08 reduced-motion.css`、`P10 bridge.js`、`P12 vendor/bootstrap/bootstrap.min.css` 只读模板），无需手工编辑 `assignment.json` 或重算 `manifest.json` 哈希；
  - `scripts/package-sidecar.ps1` 同步将 `courses/starters/` 与 `courses/frontend/package/` 随 `fla-agent.exe` 打入安装包 `resources/agent/`。
- **方案 A 卡片与功能正交收口（2026-11-19，`dc9cb22`）**：
  - 将「全项目答疑（`tutor`）」收敛为专职全项目教学答疑卡片（仅执行 `explain`，不再重复挂载 `诊断 / 生成 / 设计` 按钮）；
  - 其余业务卡片（各章主责、`review`、`asset`）收敛为专职提供 **「诊断 / 生成 / 设计」** 三项可选功能，从角色注册表（`roles/__init__.py`、`p4_roles.py`、`p5_roles.py`、`p6_roles.py`、`curriculum.py`）到前端交互彻底消除答疑重叠；若用户在业务卡片下直接提出概念性疑问，自动转交 `tutor + explain` 作答。
- **移除模式选择、全项目答疑卡片与四大能力真实差异（2026-11-18，`5c5f9c8`）**：
  - 移除 `apps/desktop/src/agent.tsx` 中无实质行为差异的「模式（协作/演示/审阅）」选择器与折叠策略微调栏，前端直接展示清晰任务入口；
  - 将 `tutor` 开放至第 1–10 章全部项目（`P01–P13`），作为固定可见的 **「全项目答疑」** 卡片；所有卡片统一提供 **「答疑 / 诊断 / 生成 / 设计」** 四个可选功能按钮（并在 `当前响应` 卡片提供快捷转修复/转生成联动）；
  - 后端新增 `explain` 意图与严格模型 `ExplainAnswer`（`explain_answer`）：`retrieve` 节点优先结合 `student_request` 检索全教材知识库，`load_context` 对纯概念答疑不强行注入空白模板源码摘录，`build_messages` 将学生提问置顶，使 **答疑 / 诊断 / 设计 / 生成** 在检索词、上下文构建、提示词、JSON Schema、图路径及 UI 渲染上具备明确且可验证的差异；只读/答疑卡片选择「生成」时保留原卡片视角并自动委派当前章节授权写角色通过 AST 裁决执行。
- **三栏一体化 IDE 工作台（`cb7d373`）**：
  - 新增 `apps/desktop/src/explorer.tsx`（可折叠项目树、分页、外部工具快捷入口与沙盒加载）、`apps/desktop/src/role_icons.tsx`（13 个专属 SVG 角色头像与主题色板）、`apps/desktop/src/types.ts`；移除旧版独立课程标签视图，将左栏资源管理器、中栏编辑器/实时预览/内置终端、右栏多角色协同与记录画像整合为可拖拽、比例持久化到 `localStorage` 的三栏工作台。
  - 新增 `services/agent/app/curriculum.py`：支持启动时静默执行 `curriculum.bootstrap` 自动装配并索引内置知识库（`frontend.builtin@0.3.0-workbench`），并提供 `P01–P13` 互不叠加的独立项目沙盒（`curriculum.open_sandbox`）、项目模板载入（`curriculum.init_starter`）及 `project.close`。
- **本地实时预览与外部工具联动（`cb7d373`）**：
  - 新增 `LivePreviewServer`（`preview.live`），为每个 `project_id` 分配独立 `127.0.0.1:<port>` 静态服务实现 `localStorage` 同源隔离，并注入轻量目录指纹轮询实现自动热刷新与多视口（`自适应`/`1280`/`768`/`375`）切换；
  - 新增 `workspace.tools.get`/`save` 与 `workspace.open_external`，支持配置与调用系统文件资源管理器、自定义编辑器（VS Code / Cursor / 记事本 / `.exe`）及外置浏览器实时预览。
- **第 1 章 Git 一键部署与内置项目终端（`cb7d373`）**：
  - `git_assist.py` 新增 `git.setup`（一键初始化仓库、配置 `user.name`/`user.email`、生成 `.gitignore` 与 `docs/learning-log.md` 并可选首次提交；缺失 Git 时生成学习档案并降级本地快照）与受控非交互终端 `terminal.exec`（锁定项目目录、30 秒超时、支持内建 `cd`/`pwd`/`cls`）。
- **13 角色图谱与多轮双栏审查体验升级（`bc3eacd`、`847c503`）**：
  - `13 位专业智能体角色图谱` 弹窗改用大卡片 9 卡/页分页与分类筛选（全部 13 / 1–10 章主责 10 / 跨章协同 3），支持一键切换（`bc3eacd`）；
  - 重写 `DiffViewer` 为左栏只读原代码 + 右栏红删蓝增 Monaco Diff 双栏对照并同步滚动，统一覆盖 AI 提案差异、快照恢复与外部文件冲突；`TaskService._diff_project` 与 `Workspace.diff` 同步返回完整 `before`/`after` 原文（`847c503`）；
  - 移除可选衔接开关，改为由 `TaskService.load_context`（`_recent_conversation_context`）与 `agent.tsx` 自动继承最近最多 6 轮同项目上下文，支持点击「新对话」（`fresh_conversation="1"`）开启全新会话（`847c503`）。
- **本地回环模型网关、主题标题栏与高分屏自适应**：
  - `providers.py`、`runtime/model.py` 与 `main.rs` 开放对本机回环地址（`127.0.0.1`、`localhost`、`[::1]`）的 `http://` 模型接入（并禁用代理变量），远程地址仍强制无凭据 HTTPS；
  - 顶栏集成无边框窗口拖拽/最小化/最大化/关闭（`window_control`）与系统/亮色/暗色三态主题切换；
  - `tauri.conf.json` 默认窗口设为 `1200×700`（最小 `900×600`、`center: true`），`main.rs` 新增 `fit_main_window` / `compute_work_area_bounds` 按显示器 `work_area` 与 DPI 缩放钳位防任务栏遮挡，并补齐多尺寸亮色应用图标与 NSIS 安装器图标（`32x32.png`、`128x128.png`、`128x128@2x.png`、`icon.ico`）。
- **端到端验证与全仓目录治理**：
  - 新增统一无窗口三栏工作台 E2E 脚本 `scripts/verify-workbench-ui.py`（取代预重构阶段脚本 `scripts/archive/verify-*.py`）；
  - 新增 [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md) 与 ADR-003/ADR-004（[DECISIONS.md](DECISIONS.md)），12 份历史阶段文档归档至 `docs/archive/`，`artifacts/` 分区整理为根目录发行工件与 `releases/archive/`、`reports/`、`screenshots/`。

### P7 Windows 交付与验收加固（2026-11-17 基线）
- **版本对齐与安装配置**：统一根 `package.json`、`apps/desktop/package.json`、`Cargo.toml`、`tauri.conf.json`、`pyproject.toml` 与 `system.health` 版本号为 `0.3.0`；更新桌面窗口标题与 NSIS `currentUser` 配置确认（卸载默认保留用户项目与应用数据）。
- **无障碍、键盘操作与响应式加固**：
  - 完善主视图 `role="tablist"` / `tab` / `tabpanel` 语义关联及 `ArrowLeft` / `ArrowRight` / `Home` / `End` 键盘切换；
  - 新增「跳转到当前主内容」跳过链接、弹窗 `Escape` 关闭与焦点恢复、`aria-labelledby` 与状态实时播报区（`role="status"` / `aria-live`）；
  - 为按钮、输入框、下拉框和折叠面板增加高对比 `:focus-visible` 焦点环；
  - 修复窄窗口及 150%+ 缩放下的网格 `min-width: 0` 与长文本换行，避免横向溢出或裁剪操作按钮。
- **降级容错与组件故障处理**：
  - `browser.py` 与 `p5_browser_tools.py` 新增 `check_browser_installation` / `ensure_browser_ready` 预检及启动异常结构化拦截，缺失或损坏 Chromium 时返回明确中文提示（`BROWSER_UNAVAILABLE`）而不泄露原始 traceback，非浏览器功能保持完全可用；
  - `storage.py` 优化迁移异常时自动关闭数据库句柄（避免 Windows 文件锁）并新增 `Database.restore_backup` 回滚方法；
  - `main.rs` 改进 sidecar 启动失败容错（记录启动错误供界面提示与重连，避免直接 panic 闪退）；
  - 抽取公共错误格式化工具 `apps/desktop/src/errors.ts` 统一友好中文报错。
- **文档与验收矩阵**：补充用户手册、开发构建说明、课程维护说明、已知限制清单及 32 项验收矩阵报告（现归档于 [archive/P7_ACCEPTANCE_REPORT.md](archive/P7_ACCEPTANCE_REPORT.md)）。

### P6 个性化学习记忆与第 10 章发布（已合并基线）
- SQLite v7 迁移新增 `profiles`、`learning_evidence`、`memory_candidates`、`learning_state`；
- 落地 `MEM-01`（AI/环境错误不归因给学生）、`MEM-02`（AI 完整生成最高只记 `with_hint`）、`MEM-03`（删除/清空同步抹除 `runs.result` 提示缓存防复活）；
- 实现第 10 章全站链接/外链/敏感信息/素材许可检查、静态发布导出及未配置外部适配器诚实状态（`REL-01`/`REL-02`）；
- 新增前端「学习记忆与发布」视图模块（`apps/desktop/src/memory.tsx`）。

### P4–P5 第 1–9 章能力与隔离浏览器工具（已合并基线）
- 实现只读 Git 辅助与无 Git 优雅降级（`git_assist.py`）；
- 覆盖第 1–5 章（`ch01`–`ch05`）与第 6–9 章（`ch06`–`ch09`）AST 策略、选学开关及只读受保护模板机制；
- 实现 JS AST 分级裁决与反绕过（`POL-03`）、隔离逻辑沙箱（`run_logic_cases`）、三档视口响应式检查（`capture_responsive`）、`localStorage` 隔离验证（`verify_storage_isolation`）与项目派生副本（`project.derive`）。

### P3 第 3 章智能体闭环与课程导入 UI（已合并基线）
- 落地 17 节点 LangGraph 编排流程、预算与协作式取消、staging 事务提交、`CompatibleChatClient` 与 SQLite v6；
- 采集第 3 章真实教材语料 73 项 CSS 候选规则并固化教材矛盾 C17 回归测试；
- 新增「教学智能体」交互面板（`apps/desktop/src/agent.tsx`）与课程包导入能力。

### P2 课程与中文检索（已合并基线）
- 课程目录包 schema v1、安全目录导入与 SQLite v3/v4/v5 迁移；
- 实现 Markdown/TXT、DOCX、PDF 文本层、HTML 静态提取与汉字二元组 FTS5 权限过滤检索（Recall@5 达 100%）；
- 交付第 1–10 章教材课程包草稿（`0.1.0-draft` → `0.1.1-draft`）与历史课程主视图（后于 P7+ 整合为静默知识库装配与三栏工作台）。

---

## [0.2.0] — 2026-11-17（P1 本地项目工作台）
- 项目创建/打开、Monaco 读写与本地草稿、外部修改冲突检测与对比、快照 diff 与单次恢复票据、媒体签名导入、最小静态导出、SQLite v2 迁移与事务中断恢复、事件游标续读、模型设置与 Windows Credential Manager 系统凭据保护。
- 构建并保留独立安装包 `artifacts/releases/archive/FrontendLearningAgent-P1-0.2.0-x64-setup.exe`。

---

## [0.1.0] — 2026-11-16（P0 技术可行性样机）
- 锁定 Tauri 2 + React + TS + Monaco + Python 3.13 + LangGraph + Playwright 独立 Chromium 技术基线（ADR-001）。
- 验证 stdio JSONL v1 协议、Windows Job 进程树清理、隔离浏览器截图与基础 AST 策略可行性。
- 构建并保留独立样机包 `artifacts/releases/archive/FrontendLearningAgent-P0-x64-setup.exe`。
