# 系统架构与接口契约（v0.3.0）

版本：`0.3.0` · 状态：现行权威基线（整合并取代 [archive/P1_CONTRACTS.md](archive/P1_CONTRACTS.md) 与 [archive/P3_CONTRACTS.md](archive/P3_CONTRACTS.md)） · 更新：2026-11-18

本文件汇总 astep-agent（分阶约束·渐进引导：多智能体协同的前端开发智能助学环境）`v0.3.0` 的进程与信任边界、11 项 Tauri 主进程 IPC、80 项 JSONL v1 后端受控方法（Rust `agent_request` 转发白名单 77 项）、SQLite v1–v10 存储契约、17 节点 LangGraph 编排内核、13 角色目录、AST 分章策略裁决与公平归因记忆系统。

---

## 1. 进程拓扑与信任边界

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ 可信工作台 UI（React 19 + TypeScript + Monaco 0.57 + DOMPurify 3.4.18）  │
│ - apps/desktop/src/main.tsx, explorer.tsx, agent.tsx, memory.tsx,       │
│   role_icons.tsx, errors.ts, types.ts                                   │
│ - 仅渲染工作台界面与项目内 iframe 实时预览（独立 127.0.0.1 端口，禁父页访问）│
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ Tauri IPC（仅 6 个命令；capability 仅允许事件监听）
┌──────────────────────────────────▼──────────────────────────────────────┐
│ Tauri 2 Rust 宿主（apps/desktop/src-tauri/src/main.rs, credentials.rs） │
│ - 校验 JSONL v1 形状、71 项对外方法白名单、拒绝任何 "_" 开头前端传参     │
│ - rfd 原生路径/程序选择 + 5 分钟单次 location_token 授权（上限 32）     │
│ - Windows Credential Manager 密钥读写（绝不向 UI 返回密钥明文）          │
│ - 生成单次会话 FLA_HOST_NONCE，通过 KILL_ON_JOB_CLOSE Windows Job 托管   │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ stdio UTF-8 JSONL v1（单行 ≤ 2 MiB，并发上限 8）
┌──────────────────────────────────▼──────────────────────────────────────┐
│ Python Sidecar（services/agent/main.py -> app/main.py）                 │
│ - 强制关闭 LANGSMITH_TRACING / LANGCHAIN_TRACING_V2                     │
│ - SQLite v10（app.sqlite）+ 内容寻址 blobs/ + course_store/ + sandboxes/ │
│ - 17 节点 LangGraph TaskService + AST Policy + FTS5 + MemoryStore       │
└──────────┬────────────────────────┬─────────────────────────┬───────────┘
           │ 嵌套 WindowsJob        │ 每项目独立 127.0.0.1    │ shell=False
           ▼                        ▼                         ▼
┌─────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐
│ 隔离 Chromium Worker│  │ LivePreviewServer    │  │ 受控本地工具         │
│ --browser-worker    │  │ _ProjectPreviewHost  │  │ - git_assist.py      │
│ --p5-worker         │  │ 127.0.0.1:<port>/p/  │  │   只读探测 / git.setup│
│ 内存 HTTP + CSP     │  │ 同源 localStorage 隔离│  │   与项目终端 (30s)   │
│ 禁外网/WS/SW/下载   │  │ /__fla_revision 轮询 │  │ - 外部编辑器/浏览器  │
└─────────────────────┘  └──────────────────────┘  └──────────────────────┘
```

### 1.1 安全与隔离原则

1. **WebView 权限最小化**：`apps/desktop/src-tauri/capabilities/workbench.json` 仅授予 `core:event:allow-listen` 与 `core:event:allow-unlisten`，**不授予** Tauri shell、filesystem 或通用 HTTP 插件权限。
2. **CSP 策略**：`apps/desktop/src-tauri/tauri.conf.json` 配置严格 CSP：
   - `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; worker-src 'self' blob:; connect-src ipc: http://ipc.localhost http://127.0.0.1:*; object-src 'none'; frame-src 'self' http://127.0.0.1:* http://localhost:* data: blob:; base-uri 'none'`。
3. **无边框窗口与 HiDPI 自适应**：默认 `1200×700`（最小 `900×600`、`decorations: false`、`center: true`），启动时由 `fit_main_window` / `compute_work_area_bounds` 按当前显示器 `work_area` 与 `scale_factor` 自动钳位，防止在 150%–200% 缩放屏幕（如 `1280×800` / `1920×1080`）下被任务栏遮挡。
4. **Windows Job 进程树控制**：
   - Rust `Job::new` 将 Python sidecar（`fla-agent.exe`）绑定到 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`，主进程退出或重启时连带终止子进程。
   - Python `WindowsJob`（`services/agent/app/winjob.py`，`LimitFlags = 0x2000`）包裹每个 `--browser-worker`（`browser.py`）和 `--p5-worker`（`p5_browser_tools.py`）独立 Chromium 子进程，超时（如死循环）或取消时关闭句柄即强制销毁 worker、Playwright Node driver 与 Chromium 渲染进程整棵树。
   - 如 [DECISIONS.md](DECISIONS.md) 所述，Windows Job 与路径检查属于进程生命周期与目录边界控制，并非宣称 Python 处于操作系统级安全沙箱中。
5. **独立浏览器隔离（`browser.py` & `p5_browser_tools.py`）**：
   - 仅从临时 `127.0.0.1:0` 内存服务器读取当前项目字节快照，严格校验 `Host` 与路径安全；
   - 启动参数包含 `--disable-extensions`、`--disable-background-networking`、`--disable-quic`、`--force-webrtc-ip-handling-policy=disable_non_proxied_udp`、`--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1`；
   - 浏览器上下文禁用 `service_workers="block"`、`accept_downloads=False`、`permissions=[]`，拦截所有非本机 `GET` 与 `WebSocket`，注入 `connect-src 'none'; frame-src 'none'; object-src 'none'; worker-src 'none'; form-action 'none'; base-uri 'none'` CSP，自动 dismiss `dialog` 与关闭 `popup`。
   - 绝不在 Node 中运行任何学生或 AI 生成的 JavaScript。
6. **每项目同源实时预览（`curriculum.py` `LivePreviewServer`）**：
   - `preview.live` 为每个 `project_id` 分配独立 `127.0.0.1:<port>` 的 `_ProjectPreviewHost`，保证各项目在内置预览与外置浏览器中 `localStorage` 天然同源隔离；
   - 通过 `/p/{project_id}/{rel_path}` 提供磁盘文件（经 `paths.inside` 校验），对 HTML 注入 `data-fla-live="1"` 轮询 `/__fla_revision/{project_id}` 实现保存/外部编辑/AI 应用后自动热刷新。

---

## 2. Tauri 2 主进程 IPC 契约（6 个命令）

`apps/desktop/src-tauri/src/main.rs` 仅注册 6 个 `#[tauri::command]`：

| 命令 | 参数 | 关键校验与行为 |
|---|---|---|
| `agent_request` | `request: { v: 1, id, method, params }` | 1. 校验 `v == 1`、`id`（1–128 位 `[a-zA-Z0-9_-]`）、`method` 属于 71 项 `METHODS` 白名单、`params` 为 JSON 对象且**禁止任何 `_` 前缀字段**（`RESERVED_PARAMS`）。<br>2. 对 7 项路径操作（`project.create`/`project.derive`/`project.open`/`asset.import`/`export.site`/`release.export`/`course.import`）消费 5 分钟（300 秒）单次 `location_token` 并注入 `_authorized_path` 与 `_host_nonce`。<br>3. 对 `provider.probe` 要求空 `params` 并注入 `_host_nonce` 与 `_api_key`；对 `provider.get` 补充 `secret_configured: bool`。<br>4. 默认超时 35s；`task.start` / `task.decide` / `provider.probe` 放宽至 180s。 |
| `select_path` | `kind: string` | 1. `custom_editor` / `custom_browser`：通过 `rfd::AsyncFileDialog` 选取可执行文件（`.exe` / `.cmd` / `.bat`），返回 `{token: "", display_path}`。<br>2. 授权目录/素材选择：`course_package` (`course.import`)、`project_parent` (`project.create`)、`project_derive` (`project.derive`)、`project_open` (`project.open`)、`asset` (`asset.import`)、`export` (`export.site`)、`release_export` (`release.export`)，签发绑定方法、300s 有效、并发上限 32 的单次 UUID `location_token`。 |
| `provider_save_config` | `config: {base_url, model, native_schema}`, `secret`, `clear_secret` | 1. 校验 `base_url`（无凭据/查询/片段，长度 ≤ 2000，仅允许 `https://` 或本机回环 `http://127.0.0.1` / `localhost` / `[::1]` / `::1`）与 `model`（1–256 字符）。<br>2. 通过 `credentials.rs`（`CredReadW`/`CredWriteW`/`CredDeleteW`）写入或删除 Windows Generic Credential（Target：`dev.frontend-learning-agent.desktop/provider/primary`）。<br>3. 调用内部方法 `provider.config.save`（附 `secret_reference` 与 `_host_nonce`），失败时自动回滚系统凭据。**全应用无任何回读密钥到 UI 的命令。** |
| `agent_restart` | 无 | 发送 `system.shutdown` 优雅退出旧 sidecar（最多等待 750ms 后强杀），清空 `grants`，以新 `FLA_HOST_NONCE` 重启 `fla-agent.exe`。 |
| `task_start` | `config: {project_id, installation_id, assignment_id, mode, intent, decisions?}` | 从 Windows Credential Manager 读取密钥（为空返回 `PROVIDER_NOT_CONFIGURED`），注入 `_host_nonce` 与 `_api_key` 后调用 `task.start`（180s 超时）。密钥仅驻留本次请求与内存 `CompatibleChatClient`，不写日志、SQLite 或导出产物。 |
| `window_control` | `action: string` | 支持无边框窗口动作：`drag`、`minimize`、`toggle_maximize`、`is_maximized`、`close`、`theme_light`、`theme_dark`、`theme_system`。 |

---

## 3. JSONL v1 通信协议与 80 项后端方法全览

### 3.1 帧格式与生命周期

- **协议版本**：`PROTOCOL_VERSION = 1`（`services/agent/app/protocol.py`），`MAX_LINE = 2 MiB`（`2 * 1024 * 1024` 字节），UTF-8 JSONL。
- **握手门控**：sidecar 启动后，Rust `Agent::call` 要求首条请求 `system.health` 返回 `protocol_version == 1` 且 `backend_version == "0.3.0"` 后方置 `ready = true`，否则返回 `HANDSHAKE_REQUIRED` 或 `PROTOCOL_MISMATCH`。
- **并发与去重**：Python 端（`app/main.py` `serve()`）维护活动异步任务上限 `8`（`probe.cancel` 除外，超限返回 `BUSY`）；`seen` 集合去重 `req.id`（上限 10,000 后断开重建）；Rust 端 `pending` 并发上限 `16`。
- **事件推送**：sidecar 经 stdout 发送 `{"v": 1, "event": "workspace.event", "seq": <int>, ...}`，Rust 转发为 Tauri 事件 `"agent-event"`；前端记录游标 `event_cursor:{database_id}` 并可通过 `workspace.events` 断线续读。

### 3.2 80 项受控方法分类清单

`app/main.py` 共注册 80 项。Rust 通用入口允许 77 项，排除 `system.shutdown`、`provider.config.save` 和 `image.generate`。健康检查返回除关闭命令以外的 79 项能力。下表包含学习画像请求。

| 分类（数量） | 方法列表 | 权限与主要用途 |
|---|---|---|
| `system.*` (2) | `system.health`, `system.shutdown` | 版本/依赖/能力/schema 握手自检；`system.shutdown` 仅宿主机退出/重启时调用 |
| `probe.*` (7) | `probe.echo`, `probe.delay`, `probe.cancel`, `probe.preview`, `probe.validate`, `probe.search`, `probe.provider` | P0 探针与取消原语（`probe.cancel` 可中断进行中的耗时请求） |
| `workspace.*` (5) | `workspace.get`, `workspace.events`, `workspace.tools.get`, `workspace.tools.save`, `workspace.open_external` | 工作区恢复、`events` 游标续读、外部编辑器/浏览器预设读写及调用（`explorer`/`editor`/`browser`） |
| `project.*` (6) | `project.create`†, `project.open`†, `project.close`, `project.list`, `project.files`, `project.derive`† | 本地项目创建/打开/关闭/列表/文件清单；`project.derive` 支持 P11←P02 / P12←P08 独立派生副本 |
| `file.*` (2) | `file.read`, `file.save` | 受控文本读写（≤ 256 KiB，UTF-8/BOM，双检 `base_hash` 与 `expected_revision`，`operation_id` 幂等与自动快照） |
| `snapshot.*` (4) | `snapshot.list`, `snapshot.create`, `snapshot.diff`, `snapshot.restore` | 内容寻址安全快照、返回 `before`/`after`/`diff` 的差异对比、5 分钟单次 `confirm_token` 原子恢复 |
| `asset.import` (1) | `asset.import`† | 文件魔数签名校验（PNG/JPG/GIF/WEBP/ICO/MP3/WAV/MP4/WOFF2；拒 SVG/HTML/可执行文件）、SHA-256 命名入库 |
| `export.site` (1) | `export.site`† | 敏感信息扫描、HTML 相对链接核查，导出独立静态子目录及 `SOURCE_MANIFEST.json` |
| `provider.*` (3) | `provider.get`, `provider.config.save`‡, `provider.probe` | 非敏感模型元数据查询；`provider.config.save` 仅由 `provider_save_config` 内部调用；`provider.probe` 由宿主注入 `_api_key` 探测连通与 Schema |
| `preview.*` (4) | `preview.capture`, `preview.live`, `preview.responsive`, `preview.storage_verify` | 独立 Chromium 截图（`browser.py`）、每项目 `127.0.0.1` 实时预览地址、多视口（375/768/1280）溢出检测与 `localStorage` 隔离验证 |
| `course.*` (3) | `course.import`†, `course.list`, `course.get` | 数据目录课程包 SHA-256 与拓扑DAG 校验导入、列表及详情（导入后 `policy_approval` 恒为 `not_approved`） |
| `knowledge.*` (7) | `knowledge.extract`, `knowledge.source`, `knowledge.chunks`, `knowledge.index`, `knowledge.query`, `knowledge.progress.get`, `knowledge.progress.save` | 来源文本提取与防篡改分页（≤50 条/页、1 MiB 上限）、FTS5 `han-bigram-identifier-v1` 索引、先修权限过滤检索与进度保存 |
| `curriculum.*` (3) | `curriculum.bootstrap`, `curriculum.init_starter`, `curriculum.open_sandbox` | 静默装配内置知识库（`frontend.builtin`）、载入项目初始模板（写前自动快照）、创建/打开/重置 `P01–P13` 独立沙盒 |
| `task.*` (8) | `task.start`, `task.status`, `task.cancel`, `task.decide`, `task.proposal`, `task.apply`, `task.runs`, `task.run` | 17 节点智能体运行控制；`task.start` 仅经 `task_start` IPC 注入 `_api_key` |
| `git.*` (3) | `git.detect`, `git.status`, `git.setup` | 只读 Git 状态探测（无 Git 降级 `local_snapshots`）及第 1 章 `git.setup` 一键部署（`init`/身份/`.gitignore`/`docs/learning-log.md`/首次提交） |
| `terminal.exec` (1) | `terminal.exec` | 锁定在当前项目目录（或 `sandboxes/`）的非交互终端执行（命令 ≤2000 字符、30s 超时、输出截断 32000 字符、支持内建 `cd`/`pwd`/`cls`） |
| `logic.run_cases` (1) | `logic.run_cases` | 在 `--p5-worker` 隔离 Chromium 页面执行第 6 章纯逻辑 JS 用例（1–50 条）与死循环进程树强杀 |
| `memory.*` (9) | `memory.list`, `memory.toggle`, `memory.record`, `memory.confirm`, `memory.reject`, `memory.edit`, `memory.state.set`, `memory.delete`, `memory.reset` | MEM-01..03 学习证据、候选记忆审核编辑、行为画像状态与防复活彻底清除 |
| `release.*` (3) | `release.check`, `release.adapters`, `release.export`† | 第 10 章发布前全站检查、外部适配器真实状态（`not_configured`）与净静态发布导出 |

> 标记说明：`†` 表示需消费 Rust `select_path` 签发的 5 分钟单次 `location_token` 并校验 `_host_nonce`；`‡` 表示仅由 Rust 主进程内部调用。

---

## 4. SQLite 存储契约（v1–v10）与事务恢复

`services/agent/app/storage.py` 锁定 `SCHEMA_VERSION = 10`，初始化时启用 `PRAGMA foreign_keys = ON`、`PRAGMA synchronous = FULL` 并切换 `PRAGMA journal_mode = WAL`：

- **向上兼容保护**：若检测到数据库 `PRAGMA user_version > 9`，立即关闭连接并抛出 `SCHEMA_TOO_NEW`，拒绝降级写入。
- **自动备份与回滚**：非空库执行迁移前，通过 `sqlite3.Connection.backup` 自动生成同目录 `.before-v{version}.sqlite`；若任意迁移步失败，立即 `rollback()` 并关闭句柄避免 Windows 文件锁，抛出 `MIGRATION_FAILED`；`Database.restore_backup(db_path, backup_path)` 可用于显式回退。

| 版本 | 新增表与索引 | 核心职责 |
|---|---|---|
| `v1` | `projects`, `settings`, `snapshots` (`snapshot_project`), `operations`, `assets` | 项目登记与 `blocked` 锁、设置、内容寻址快照、两阶段操作日志、素材许可清单 |
| `v2` | `events`, `providers` | 单调递增事件流（`seq`）、模型非敏感配置（仅存 `secret_reference`） |
| `v3` | `courses`, `course_chapters`, `course_units`, `course_policies`, `course_assignments`, `course_sources`, `course_progress` | 课程包元数据与学习进度（`policy_approval='not_approved'`） |
| `v4` | `source_extractions`, `source_chunks` (`source_chunk_order`) | 结构化文本提取摘要与分块（`EXTRACTOR_VERSION="structured-text-v2"`） |
| `v5` | `index_chunks`, `index_fts` (FTS5) | 汉字二元组 + 英文/CSS 标识符倒排检索索引（`han-bigram-identifier-v1`） |
| `v6` | `runs` (`run_project`, `run_status`), `run_events` (`run_event_order`), `proposals` (`proposal_run`) | 17 节点运行状态/不可变 `policy_snapshot`/`intent`/`error_code`、节点事件流、暂存提案（软删除 `discarded_at`） |
| `v7` | `profiles`, `learning_evidence` (`evidence_profile_knowledge`, `evidence_run`), `memory_candidates` (`candidate_profile`), `learning_state` | 个性化学习画像、证据归因、弱项候选与掌握状态 |
| `v8` | `generated_asset_sources` | 生成素材的来源和哈希 |
| `v9` | `learning_evidence` 增加结果、维度、课程项目与题号，候选附维度，掌握状态标明来源 | [四维形成性评价](LEARNING_PROFILE.md)，旧记录默认不计分 |
| `v10` | `learning_evidence` 增加 `activity_type` 与 `score`，记录提问答疑、诊断、设计、AI 生成和 AI 结果审查行为 | [学习行为画像](LEARNING_PROFILE.md) |

### 4.1 原子写入与崩溃恢复（`Workspace.mutate` & `Workspace.recover`）

1. 所有受控文件写入（`file.save`、`snapshot.restore`、`asset.import`、`curriculum.init_starter`、`curriculum.open_sandbox`、`task.apply`）统一经由 `Workspace.mutate`：
   - 校验 `operation_id` 幂等性（同 ID 不同 `payload_hash` 报 `IDEMPOTENCY_CONFLICT`；已 `committed` 直接返回既有结果）；
   - 核对 `expected == current` 项目整体 `revision`；
   - 将新旧文件内容以 SHA-256 写入 `blobs/`（`fsync` + `os.replace`），创建写前自动安全快照；
   - 写入 `operations(..., state='prepared', before_manifest, after_manifest)`；
   - 逐文件原子替换前再次复检磁盘文件 `digest`，写入后全盘扫描验证 `after_manifest` 一致再更新 `state='committed'`。
2. 启动调用 `Workspace.recover()`：扫描 `state='prepared'` 操作，若磁盘未出现未知第三方修改则原子回滚到 `before_manifest`（`state='rolled_back'`）；若检测到未知外部变化则置 `projects.blocked = 1` 与 `operations.state = 'recovery_required'`，保留全部现场文件等待人工核对。

---

## 5. 17 节点 LangGraph 编排内核与 13 专业角色

### 5.1 17 节点状态机与路由（`app/runtime/`）

`NODES` 冻结顺序（`runtime/state.py` & `runtime/graph.py`）：

```text
load_context ─▶ classify_intent ─▶ enforce_scope ─▶ retrieve ─▶ plan ─▶ optional_student_choice
   │                                                                           │ (waiting_student)
   ▼ (或由 decide/apply 直接条件进入)                                           ▼
specialist ◀───────────────────────────(validate_schema 自修复 ≤2 轮)──────── validate_schema
   │                                                                           │
   │                                                                           ▼
   │                                                                     validate_policy
   │                                                                      ├─ (explain/diagnose/design) ─▶ record_evidence ─▶ finish
   │                                                                      └─ (generate) ─────────────────▶ stage ─▶ preview_test
   │                                                                                                                 │
   └─(await_apply 暂停 waiting_apply ─▶ 学生逐项审阅 task.apply)─▶ transactional_apply ─▶ verify ─▶ record_evidence ─▶ finish
```

- **四种真实分流意图（`INTENTS` & `INTENT_OUTPUT`）**：
  - `explain` → `ExplainAnswer`（`explain_answer`）。教学答疑优先结合 `student_request` 检索全教材，非代码提问不强行注入 `file_excerpts`，跳过 `optional_student_choice` 与 `stage/apply`。独立示例用 `example_code` 保存无围栏的原文，可选 `example_language` 指定语言，最长 32 个字符，默认空字符串。旧记录和未提供语言的模型回复仍然有效。正文中的额外示例可以使用带语言名的 Markdown 围栏。
  - `diagnose` → `DiagnosticReport`（`diagnostic_report`）：只读代码与环境体检，注入 `file_excerpts` 与 `git_status`，强制 `findings` 引用真实相对路径与行号；
  - `design` → `DesignSpec`（`design_spec`）：只读架构与方案规划，输出 `layout_notes` / `visual_notes` / `constraints` / `knowledge_ids`；与 `diagnose` 一致，仅在确有改动必要时附带可选的 `change_plan`。
  - `generate` → `PatchProposal`（`patch_proposal`）：仅在学生于方案卡片中主动选择生成后触发；`task.start` 要求传入 `source_run_id`，指向同一项目、课程、作业、策略指纹与文件基线下已完成的只读修改方案，由后端直接提取方案而非信任客户端指令；若原角色为只读角色，则由当前章节主责角色沿用原策略执行生成。
- **去除 UI 模式选择**：前端工作台移除冗余的 `模式（协作/演示/审阅）` 选择器（底层 `task.start` 仍兼容接收 `mode` 字段并默认传入 `"collaborate"`）。
- **条件入口点（`_entry`）**：`load_context`（新任务）、`optional_student_choice`（`task.decide` 提交学生决定后逐题续流）、`specialist`（恢复进入专家节点）、`transactional_apply`（`task.apply` 校验逐项审阅决定、确认票据及重组后的最终改动后写入）。
- **Diff 审阅契约**：`task.proposal` 从基线与暂存内容派生有序 `review` 审阅单元，独立改动单行审阅，配对标签、声明与引用及关联新文件归入同一审阅项；`task.apply` 要求 `review_decisions` 完整覆盖全部审阅项（`accept` / `reject`），后端据此重组拟写入内容并重新执行章节 AST 校验，不合规则退回调整勾选，全部拒绝则不产生写入操作与快照。
- **状态集合与迁移（`STATES` / `TRANSITIONS`）**：`queued`、`running`、`waiting_student`、`waiting_apply`、`validating`、`applying`、`completed`、`failed`、`cancelled`、`interrupted`。非法迁移直接抛出 `IllegalTransition`。
- **流式阅读**。模型客户端合并 SSE 的 `delta.content`，约每 100 ms 通知一次累计字符数和当前前缀，结束时补发尾段。运行时用 `pydantic_core.from_json` 的部分解析模式读取前 32,768 个字符。只投影适合阅读的字段，过滤凭据。答疑可显示示例和解释，诊断只显示问题描述、排查方法和建议，设计可显示布局、视觉与章节约束，修改提案仅显示摘要。
- **进度契约**。`task.status.stream_progress` 在运行和校验期间可返回 `{chars, answer}`，其中 `answer` 是未校验的部分结构，替代原始 JSON 尾部 `preview`。该快照只留在内存中，模型转交、重试时重置，取消、等待或终态时清理。桌面端通过现有 RPC 轮询，收到进度时约每 125 ms 查询一次。非流式服务直接展示完整结果。只有最终校验结果能提供源码定位、修改方案与 Diff 审阅入口。
- **可机读原因码（`REASONS`）**：契约核心 7 码为 `policy_denied`、`provider_unavailable`、`revision_conflict`、`budget_exceeded`、`schema_invalid`、`scope_denied`、`unknown_syntax`；运行控制补充 `cancelled_by_user`、`interrupted`、`internal_error`、`verify_failed`。
- **硬预算上限（`Budget`）**：单次 run 默认且不可上调的硬上限为 `model_calls = 12`、`tool_calls = 30`、`repairs = 2`、`steps = 64`、`timeout_seconds = 900.0`；进入 `waiting_student` / `waiting_apply` 时调用 `budget.pause()` 冻结计时。
- **节点级工具准入（`_policy_tools`）**：`load_context` 检查 `read_project` 后决定是否提供 `file_excerpts`（纯概念 `explain` 可按需省去模板摘录避免误批）；`enforce_scope` 在 `generate` 意图下强检 `write_scopes` 与 `propose_patch` + `validate_patch`；`retrieve` 检查 `retrieve_course` 并优先结合 `student_request` 与章节知识库检索；`preview_test` 复检 `validate_patch`。
- **幂等应用与重启收敛（`apply.py` / `checkpoint.py`）**：
  - `perform_apply` 使用派生幂等键 `ai-{sha256(run_id:proposal_id)[:40]}`，依次通过确认票据、策略哈希、项目基线以及所选改动组合的二次 `policy.judge_change_set` 校验后，方调用 `Workspace.mutate`，并按实际落盘文件集合核对字节 SHA-256 哈希；
  - `TaskService.__init__` 调用 `checkpoint.recover()`：未到 `applying` 的残留运行收敛为 `interrupted`；`applying` 状态仅当 `operations.state == 'committed'` 且磁盘 `after_manifest` 完全一致时收敛为 `completed`，绝不重放模型或写入副作用。
- **多轮对话自动上下文（`load_context` + `roles/prompts.py`）**：
  - `build_messages` 将 `decisions.student_request` 置顶展示，再附带策略快照与项目上下文；
  - 若 `decisions.conversation_context` 显式传入则截断至 3000 字符注入；
  - 否则只要 `decisions.fresh_conversation != "1"`，后端自动通过 `_recent_conversation_context` 读取同一项目最近最多 6 轮运行摘要（上限 2800 字符）拼入提示，实现跨角色连续追问接力；点击「新对话」传递 `fresh_conversation="1"` 即可清零重开。

### 5.2 13 专业角色目录（`ROLE_CATALOG` & `app/roles/`）

| 角色 ID | 标题 | 主责范围 | 允许输出类型 |
|---|---|---|---|
| `environment` | 环境与版本辅助 | 第 1 章：Git 环境部署/命令查询、最小骨架与快照核对 | `patch_proposal`, `diagnostic_report`, `design_spec` |
| `semantic` | 语义结构 | 第 2 章：HTML5 语义地标、链接、媒体、表格与表单 | `patch_proposal`, `diagnostic_report`, `design_spec` |
| `visual` | 视觉设计 | 第 3 章：字体排版、配色背景、边框与选择器优先级 | `patch_proposal`, `design_spec`, `diagnostic_report` |
| `layout` | 盒模型与布局 | 第 4 章：盒模型、浮动定位、Flex/Grid 与溢出防治 | `patch_proposal`, `design_spec`, `diagnostic_report` |
| `motion` | 动效与特效 | 第 5 章：滤镜混合、过渡、变形、`@keyframes` 与减动效保护 | `patch_proposal`, `design_spec`, `diagnostic_report` |
| `logic` | 程序逻辑 | 第 6 章：纯函数 JS 逻辑、数组对象统计与边界用例 | `patch_proposal`, `diagnostic_report`, `design_spec` |
| `dom` | DOM 操控 | 第 7 章：安全 DOM 读取/更新/创建，禁 `innerHTML` | `patch_proposal`, `diagnostic_report`, `design_spec` |
| `interaction` | 事件与交互 | 第 8 章：事件委托、状态模型、`localStorage` 与动态可访问性 | `patch_proposal`, `diagnostic_report`, `design_spec` |
| `responsive` | 响应式适配 | 第 9 章：多视口断点、`@media` 与本地 Bootstrap 对照 | `patch_proposal`, `design_spec`, `diagnostic_report` |
| `release` | 整合发布 | 第 10 章：多页整合、全站检查与手工上线指引 | `diagnostic_report`, `design_spec`, `patch_proposal` |
| `tutor` | 答疑导师 | 第 1–10 章全项目专职答疑：概念问答、原理拆解与报错解答 | `explain_answer`, `diagnostic_report` |
| `review` | 独立审查 | 第 1–10 章跨章：只读质量、语义与越界体检 | `diagnostic_report` |
| `asset` | 素材助手 | 第 1–10 章跨章：图文解读、媒体路径/`alt`/许可体检与按方案配图导入 | `explain_answer`, `diagnostic_report`, `design_spec` |

所有角色产物均经 Pydantic 严格模型校验。各角色卡片仅开放答疑、诊断或设计提问入口，待只读答复返回可用的 `change_plan` 后，才按需展示对应的生成动作；素材助手的 AI 配图同样须先由素材方案触发，生成草稿经学生预览确认后方可导入项目。角色转交（`Handoff`，单 run 最多 2 次）仅切换视角，始终沿用当前运行锁定的 `CompiledPolicy`。

---

## 6. AST 分章策略内核、课程包与公平记忆边界

### 6.1 AST 裁决语义（`app/policy/`）

- **不可变编译（`compiler.py`）**：`compile_policy` 校验 `schema_version=1`、`external_network=False`、`dependency_changes=False`、`write_scopes`（POSIX 相对 glob）、`protected_files` 与预算上限，产出冻结 `CompiledPolicy` 与 `canonical_hash`。
- **零正则、Fail-Closed 裁决**：
  - `html.py`（`html5lib 1.1`）：拦截命名空间标签（SVG/MathML）、`HARD_DENY_TAGS`（`script`、`iframe`、`object`、`embed`、`applet`、`base`、`frame`、`frameset`）、协议/绝对/`..` 路径越界；内联 `style=` 与 `<style>` 块必须显式传入 `css_rules=`（未传按空规则全阻断）。
  - `css.py`（`tinycss2 1.5.1`）：空白 `properties` 返回 `POLICY_EMPTY_RULE`；拦截 `var()`、`env()`、`attr()`、`if()`、`random()`、`toggle()` 与外部 `url()`（标记 `CSS_UNKNOWN` 同等阻断）；`@` 规则按白名单递归裁决内部声明；忽略 `!important` 放行企图。
  - `js.py`（`esprima 4.0.1` + `POL-03` 反绕过）：保留大小写匹配；空 `node_types` 返回 `POLICY_EMPTY_RULE`；永久禁止 `WithStatement`/`DebuggerStatement`/`Import*` 与 `eval`/`Function`/`fetch`/`XMLHttpRequest`/`WebSocket`/`Worker`/`sessionStorage`/`indexedDB`/`window`/`globalThis`/`__proto__`/`constructor` 等 27 个硬禁标识；对 Ch07/08 受控全局 `document`、`localStorage` 阻断别名转存、解构、传参、计算属性及多轮字符串污点拼接绕过。
  - `patch.py`：路径规范化拦截盘符/UNC/`..`/隐藏文件，先判 `protected_files`（返回 `PATCH_PROTECTED`）与 `write_scopes`（返回 `PATCH_SCOPE_DENIED`），再按后缀分发 AST 裁决。
- **第 3 章教材矛盾 C17 裁决**：第 3 章 13 个教材示例共用脚手架 `.sample { min-height: 32px; display: flow-root; }`，而正文 3.8 仅讲授 `display` 四值（`none`/`block`/`inline`/`inline-block`）。策略严格保持四值且不开放 `min-height`，剥离脚手架的教学正例 18/18 通过，原样文件 fail 固化为回归基线（见 [archive/P3_CH03_CORPUS.md](archive/P3_CH03_CORPUS.md)）。

### 6.2 课程包契约与内置装配

课程包格式与双重来源机制详见 [COURSE_MAINTENANCE.md](COURSE_MAINTENANCE.md) 及 [archive/P2_COURSE_FORMAT.md](archive/P2_COURSE_FORMAT.md)。简要契约：

- 原始课程包 `courses/frontend/package/`（`frontend.textbook@0.1.1-draft`）保持只读数据目录形态，导入后数据库 `policy_approval` 默认为 `not_approved`。
- 独立项目初始文件夹目录 `courses/starters/P01..P13/`（打包后位于 `resources/agent/starters/`）支持直接放入或调整各项目初始文件（HTML/CSS/JS/图片/文档等），`curriculum.py`（`resolve_starters_root` / `_scan_starter_dir`）在装配与每次 `curriculum.open_sandbox` / `curriculum.init_starter` 时实时递归扫描目录热生效，免改 JSON 清单；媒体素材与第三方 `.min.` 压缩库按只读 `protected_files` 处理，`P08`/`P10`/`P12` 的只读模板自动兜底，`P01`/`P02`/`P04`/`P05`/`P06`/`P07` 缺入口时自动合成 `index.html`。
- 工作台启动调用 `curriculum.bootstrap`（`ensure_builtin_curriculum`）静默装配 `frontend.builtin@0.3.1-workbench.<内容指纹>`（整合 Ch01–Ch10 策略、P01–P13 受保护模板与全部知识点 FTS5 索引），不修改原稿目录。

### 6.3 公平归因学习记忆（`app/memory.py`）与第 10 章发布门禁（`app/p6_release.py`）

- **MEM-01（错误归因）**：`TaskService._fail` 与 `MemoryStore.record_evidence` 严格区分 `actor`（`student`/`agent`/`template`/`environment`）；非学生错误绝不创建薄弱点候选，也不修改 `learning_state`。
- **MEM-02（学习行为画像）** 四维画像依据学生发起的学习行为记录。答疑、诊断、设计分别进入对应维度，AI 生成单独记录为工具使用行为并计 0 分，逐项审阅生成结果才计入 AI 协作与审查分。画像不再通过内置题目判分，也不把 AI 输出当作学生独立掌握。
- **MEM-03（防复活删除与开关）**：`memory.delete` 与 `memory.reset` 调用 `_purge_run_memory_cache` 同步清除历史 `runs.result` 中缓存的 `context.memory_hints`，防止重启恢复后从 checkpoint 复活；关闭 `memory_enabled` 后停止新增跨任务画像（保留项目文件、快照、课程与密钥）。
- **REL-01 / REL-02（发布预检与外部适配器）**：`release.check` 与 `release.export` 核查 `index.html`、相对断链、外链引用、敏感凭据扫描（`paths.sensitive_kinds`）、UTF-8 编码与素材许可（标 `unknown` 仍保留提醒），导出目录（含 `SOURCE_MANIFEST.json`）绝不含密钥或学习画像；`release.adapters` 如实返回 `AssetSearch.search`、`ImageGenerate.generate`、`Deployment.publish` 为 `not_configured`。
