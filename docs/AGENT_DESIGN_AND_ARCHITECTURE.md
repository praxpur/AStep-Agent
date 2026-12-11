# 智能体设计与底层架构说明

本文档说明 astep-agent（分阶约束·渐进引导：多智能体协同的前端开发智能助学环境）的多智能体体系、LangGraph 17 节点编排、AST 章节策略、模型接入、课程检索与进程信任边界。

> **核心设计信条**：**角色不携带权限、模型不直接写盘、确定性系统裁决、单调累积边界、人类确认落盘。**

---

## 1. 设计哲学与差异化定位

通用大模型或常见 ReAct 智能体在教学场景中存在两个根本痛点：

1. **只靠提示词（Prompt）防代写/防超纲易越狱**：模型可能受用户输入诱导忽略约束，或在底层未学阶段提前生成复杂 CSS/JS/框架代码。
2. **模型自由调工具直接改写磁盘**：一旦产生幻觉或越界写入，容易破坏课程受保护模板或覆盖学生已有成果。

本项目采用的方案是**“受控状态机 + 不可变策略编译 + 多语言 AST 硬裁决 + 暂存审阅后事务写盘”**：

| 维度 | 传统单模型 / 通用 ReAct Agent | 本项目受控多智能体架构 |
|---|---|---|
| **交互与权限边界** | 单模型 + 长 Prompt，权限与角色混在一起 | **角色与权限解耦**：13 个角色仅切换教学提示词与输出视角；所有权限来自编译后的不可变 `CompiledPolicy` |
| **工具与落盘控制** | LLM 自主决定何时调用文件写工具 | **确定性 LangGraph 编排**：模型在 `specialist` 节点只能产出结构化 JSON 提案，无任何磁盘写入工具；写入必须经过 `validate_schema` → `validate_policy` → `stage` → `preview_test` → `await_apply` 人工确认 → `transactional_apply` |
| **代码合规检验** | 依赖模型自检或简单正则 | **三语言 AST 裁决引擎**：基于 `html5lib`、`tinycss2`、`esprima`（含 ES2020+ 保行词法规范化）逐文件、逐节点、逐属性与 URL 校验；无法解析一律按 `UNKNOWN` 阻断 |
| **课程递进控制** | 前后章节规则容易冲突或一刀切禁写 | **单调累积策略（`ch01 <= ch02 <= ... <= ch10`）**：既拦截后续未学超纲语法，又保证后章完整保留前章已开放的标签、属性与写入范围 |
| **大模型适配性** | 强绑定特定厂商私有 Function Calling | **模型无关 OpenAI 兼容协议**：支持远程 HTTPS 与本机回环 HTTP、SSE 流式进度、非原生 Schema 提示注入与受限解码 Schema 简化（`simplify_json_schema`） |

### 1.2 核心教学与工程设计思路（教学目标 → 架构映射）

为了在“用大模型提效”和“守住学生独立编程能力底线”之间取得工程可落地的平衡，系统做了四项关键架构取舍：

1. **权限与角色分离（为什么不靠“长 Prompt 防越狱”）**：
   - 系统提示词只负责设定当前角色的教学语气、关注视角与编码建议；真实权限边界全部外置到不可变策略对象 `CompiledPolicy` 与 LangGraph 条件边路由中。即使模型受用户输入干扰输出超纲代码或试图跳过验证，确定性状态机节点也会在落盘前予以拦截或打回自修。
2. **单调累积边界（为什么选 `ch01 <= ch02 <= ... <= ch10`）**：
   - 课程伴随 `P01–P13` 贯穿式项目逐步推进：后一章必须完整保留前一章已开放的标签、属性与写范围，避免出现“第 2 章能写的标签到第 6 章反而被禁”；同时未开放的后续特性（如第 2 章禁止 CSS/JS、第 6 章禁止 `document`/`localStorage`/`fetch`）保持严格关闭，实现“渐进解锁”与“连续工程演化”的统一。
3. **分层诊断引导与“三级反馈”的工程落地**：
   - 教学设计中的渐进反馈思想（**概念/总体原因点拨 → 精确代码位置定位 → 修复方向与思路建议**）在本系统中映射为三层受控辅助闭环，而非强制点三下才解锁的折叠弹窗：
     - **只读诊断层（`diagnose` / `review`）**：产出结构化《代码与环境诊断报告》（`DiagnosticReport`），先给出 `summary`（总体结论与概念提示），再逐条列出经源码回锚核验的 `findings`（精确文件/行号 + 原因 + 单条修复提示 `hint`）及 `suggestions`（总体改进建议）。报告卡片在界面中一次性分层呈现，**不改动学生任何一行源码**；
     - **答疑与设计层（`explain` / `design`）**：由 `tutor` 针对概念、命令与报错原因做纯教学讲解（带示例与 `next_steps`），或由主责角色先输出只读《架构与设计方案》（`DesignSpec`），避免未经思考直接要答案；
     - **受控提案层（`generate` + 红蓝逐项 Diff）**：学生先向角色提问；仅当只读答复返回可执行修改方案（`change_plan`）且学生主动点击「按此方案生成代码」时，才触发受控代码生成。审阅阶段支持对独立改动逐行接受或拒绝、对存在语义依赖的片段按最小关联块统一确认；后端据此重组代码并再次通过本章 AST 策略复核后，自动创建写前安全快照并原子落盘（全部拒绝则原样保留源码）。
4. **本地优先与模型解耦**：
   - 项目源码、SQLite 检索与状态库、实时预览与 API 密钥均留在本地桌面环境中；模型网关统一采用标准 OpenAI Chat Completions 兼容协议，不绑定特定云厂商，可随时在云端大模型与本机回环模型之间切换。

---

## 2. 系统整体分层与信任边界

系统由 **React 19 桌面工作台 + Rust Tauri v2 宿主 + Python 智能体 Sidecar** 三层进程组成，前端与大模型均不直接触碰本机文件系统、进程管理或明文凭据。

```mermaid
flowchart TB
    UI["桌面前端层 React 19 + Monaco Editor — 三栏工作台 explorer / main / agent / terminal / memory"]
    RUST["Rust 桌面宿主层 Tauri v2 — 11 个 IPC 命令 · 76 项转发白名单 · ConPTY · Credential Manager"]
    PY["Python 智能体 Sidecar 层 — JSONL v1 协议 77 项方法 · Stdio 单行帧 2 MiB 上限"]
    GRAPH["LangGraph 17 节点状态机 — TaskService · Budget · Staging · 事务应用"]
    POLICY["不可变策略编译器 & AST 引擎 — CompiledPolicy · html5lib / tinycss2 / esprima"]
    STORE["本地数据与隔离运行环境 — SQLite WAL + FTS5 · 独立沙盒 · LivePreviewServer · 隔离 Chromium"]
    LLM["外部 / 本地 OpenAI 兼容网关 — CompatibleChatClient · ImageGeneration"]

    UI -->|"Tauri IPC (11 命令)"| RUST
    RUST -->|"JSONL v1 over Stdio"| PY
    PY --> GRAPH
    GRAPH --> POLICY
    GRAPH --> STORE
    GRAPH -->|"HTTPS / 本机回环 HTTP"| LLM
```

各层职责与安全边界如下：

1. **桌面前端层（`apps/desktop/src/`）**：
   - `explorer.tsx`：项目树、分页浏览、外部工具（VS Code / Cursor / 资源管理器）联动、P01–P13 独立沙盒入口；
   - `main.tsx`：Monaco 代码编辑器、本地实时预览分栏/视口切换、文件差异入口与对话框管理；
   - `terminal.tsx`：交互式多标签终端前端（支持 `terminal.create/write/resize/close`）及受控 `terminal.exec`（用于第 1 章 Git 一键部署等）；
   - `agent.tsx`、`proposal_review.tsx` 与 `memory.tsx`：提供 13 位角色提问、按方案受控生成、`stream_progress` 流式字符预览、红蓝双栏逐项 Diff 审阅、`confirm_token` 落盘触发与学习记忆画像面板；生成入口严格依赖已完成的修改方案，写入需同时校验确认票据与完整的逐项审阅决定。
   - **安全约束**：前端绝不读取真实 API Key 明文（配置页不回显密钥），也不直接执行文件写入。
2. **Rust 宿主层（`apps/desktop/src-tauri/src/`）**：
   - `main.rs` 与 `terminal.rs` 共暴露 `11` 个 Tauri IPC 命令（`agent_request`、`select_path`、`provider_save_config`、`agent_restart`、`task_start`、`image_generate`、`window_control` 及 `terminal_create/write/resize/close`），并将通用 `agent_request` 严格限制在 `76` 项转发方法白名单内；
   - `credentials.rs` 通过 Windows Credential Manager（`CredReadW`/`CredWriteW`/`CredDeleteW`）保管模型网关 API Key，仅在受控请求时由宿主注入；
   - `terminal.rs` 负责 Windows ConPTY 多标签真实终端；`main.rs` 负责 Python Sidecar（开发态 `.venv` / 打包态 `fla-agent.exe`）生命周期与退出清理。
3. **Python 智能体 Sidecar 层（`services/agent/app/`）**：
   - `main.py` 注册了 `77` 项受控 JSONL 方法（含 `image.generate`/`image.chunk`/`image.discard`/`image.import` 4 项生图方法），通过 `paths.py` 强制校验相对 POSIX 路径、防 `..`/符号链接/目录联接与敏感凭据扫描；
   - `storage.py` 使用 SQLite（WAL 模式，Schema `v1`–`v7`）持久化课程安装、FTS5 检索索引、学习记忆、快照历史、任务检查点与事件流。

---

## 3. “10 + 3”多智能体角色体系与四意图分流

### 3.1 13 个角色分工（`ROLE_CATALOG`）

系统在 `services/agent/app/curriculum.py`（`ROLE_CATALOG`）与 `services/agent/app/roles/`（`__init__.py`、`prompts.py`、`p4_roles.py`、`p5_roles.py`、`p6_roles.py`）中定义了 **10 位章节主责角色 + 3 位全项目跨章协作者**：

| 类别 | 角色 ID | 名称 | 覆盖章节 | 教学定位与约束边界 |
|---|---|---|---|---|
| **章节主责（10 位）** | `environment` | 环境与版本辅助 | `ch01` | Git 环境部署与常用命令查询、仓库初始化与 `.gitignore`、`index.html` 最小骨架与 `docs/*.md`、`snapshot`/`export_site` |
| | `semantic` | 语义结构 | `ch02` | HTML5 语义地标、标题层级、相对/锚点超链接、多媒体、表格与无障碍表单；禁用 CSS 与 JS |
| | `visual` | 视觉设计 | `ch03` | 字体、排版层级、颜色与背景、边框与列表样式、选择器优先级诊断；禁用 Flex/Grid/`float`/`@media`/JS |
| | `layout` | 盒模型与布局 | `ch04` | 盒模型、浮动与定位、Flex 与 Grid 布局对比、窄窗口横向溢出排查；禁用 `@media` 与 JS |
| | `motion` | 动效与特效 | `ch05` | 滤镜混合模式、`transition`、`transform`、`@keyframes` 关键帧动画；遵循选学开关，保持 `reduced-motion.css` 只读 |
| | `logic` | 程序逻辑 | `ch06` | JS 变量、流程控制、纯函数、数组与对象边界统计（继承前置 HTML/CSS）；禁用 `document`/`localStorage`/`@media`/`fetch`/`eval` |
| | `dom` | DOM 操控 | `ch07` | DOM 树定位（`querySelector`）、安全读写（`textContent`/`classList`/`setAttribute`）与节点增删；禁用 `innerHTML` 注入，保持 `bridge.js` 只读 |
| | `interaction` | 事件与交互 | `ch08` | 事件监听与委托、数据驱动状态模型、`localStorage` 本地持久化与动态无障碍；禁用 `fetch`/XHR 与外部框架 |
| | `responsive` | 响应式适配 | `ch09` | 多视口断点分析、`@media` 媒体查询、流式媒体与固定本地 Bootstrap 对照（继承前置 HTML/CSS/JS）；保持 `vendor/bootstrap/bootstrap.min.css` 只读 |
| | `release` | 整合发布 | `ch10` | 多页站点整合、站内相对链接与素材许可审查、静态导出检查与手工发布指引；未接通远程发布前绝不宣称公网部署 |
| **跨章协作（3 位）** | `tutor` | 答疑导师 | `all` | 全项目只读教学答疑（`explain_answer` / `diagnostic_report`）：讲清概念、Git 工作流、报错原因与章节边界，不修改文件 |
| | `review` | 独立审查 | `all` | 全项目独立只读体检（`diagnostic_report`）：定位超纲写法、语义缺陷、溢出与无障碍隐患，不替代确定性 AST 检查器 |
| | `asset` | 素材助手 | `all` | 全项目素材导入、按方案生成 AI 配图预览入库、路径/大小写与 `<img>` `alt` 无障碍规范体检、素材来源与 `unknown` 许可清单管理，不改写业务代码 |

> **角色与项目的映射**：课程共包含 `P01–P13` 13 个贯穿式“唐代诗人群像 / 问卷”实战项目，分别绑定 `ch01–ch10` 章节策略（例如 `P01→ch01`、`P02/P03→ch02`、`P04/P05→ch03`、`P06/P07→ch04`、`P08→ch05`、`P09→ch06`、`P10→ch07`、`P11→ch08`、`P12→ch09`、`P13→ch10`）。协作者卡片可在各章按权限辅助，不会越权放宽本章策略。

### 3.2 四意图与 Pydantic 严格产物契约（`roles/schemas.py`）

所有角色产物均继承 `StrictModel(extra="forbid", strict=True)`，并禁止模型输出任何“已通过检查/已写入”自证字段：

| 意图（`intent`） | 输出 Schema | 写入权限 | 关键机制 |
|---|---|---|---|
| `explain` | `ExplainAnswer` | 无（只读） | 全项目可用（`summary`、`explanation`、`key_points`、`example_code`、`next_steps`）；针对纯概念提问跳过无关源码挑错 |
| `design` | `DesignSpec` | 无（只读） | 输出 `layout_notes`、`visual_notes`、`constraints`、`knowledge_ids`，用于架构与设计对齐 |
| `diagnose` | `DiagnosticReport` | 无（只读） | 输出带 `code`/`message`/`path`/`line`/`hint`/`evidence` 的诊断列表；经 `TaskService._anchor_findings()` 对照源码逐行回锚 `evidence`，验证通过才保留 `location_verified=True` 与精确行号 |
| `generate` | `PatchProposal` | 经审阅确认后事务写盘 | 每项 `PatchChange` 支持 `content`（全量文本）与 `edits`（`[{"search": ..., "replace": ...}]` 局部精确替换）**互斥二选一**；上下文截断文件强制要求使用 `edits`，禁止输出 `…（已截断）` 占位符 |

### 3.3 角色交接（Handoff）与单调角色解析

- 当模型在 `PatchProposal` 中提出 `handoff: {role, reason}` 时，`TaskService._resolve_role()` 会检查目标角色是否属于当前章节允许角色集合且支持目标产物类型，单次运行最多允许 **2 次** Handoff。
- 转交时通过 `handoff_notes` 将前序角色的 `from`、`to`、`reason` 与 `summary` 注入下一轮提示词，防止上下文断档；**Handoff 只切换提示视角，绝不扩大策略权限**。

---

## 4. LangGraph 17 节点确定性编排与状态机

引擎核心实现在 `services/agent/app/runtime/state.py`、`graph.py`、`service.py`、`budget.py`、`checkpoint.py`、`staging.py` 与 `apply.py`。

### 4.1 17 节点执行拓扑

```mermaid
flowchart TD
    E(["条件入口点: load_context / optional_student_choice / specialist / transactional_apply"])
    N1["1. load_context — 加载快照/base_revision/摘录/truncated_files/记忆/对话上下文"]
    N2["2. classify_intent — 校验意图 explain / design / diagnose / generate"]
    N3["3. enforce_scope — 提取写范围/受保护文件/工具白名单并拦截无权 generate"]
    N4["4. retrieve — 调用 CourseIndex FTS5 检索课程知识"]
    N5["5. plan — 设定输出类型、修复预算与目标文件清单"]
    N6["6. optional_student_choice — 若缺必需决策则挂起 waiting_student"]
    N7["7. specialist — 构建提示 + 调用 ModelClient 最多2次handoff + 流式 progress"]
    N8["8. validate_schema — Pydantic StrictModel 校验"]
    N9["9. validate_policy — PatchApply + judge_change_set 或诊断回锚"]
    N10["10. stage — 校验 base_revision 并写入 Staging 暂存区"]
    N11["11. preview_test — 写入前二次策略复核 policy.rechecked"]
    N12["12. present_proposal — 生成红蓝 Diff、逐项审阅单元与 confirm_token"]
    N13["13. await_apply — 挂起 waiting_apply 等待逐项审阅确认"]
    N14["14. transactional_apply — 核验 token/revision/policy_hash + 重组所选改动二次复核 + 写前快照原子落盘"]
    N15["15. verify — 逐文件 SHA-256 校验落盘一致性"]
    N16["16. record_evidence — 记录学习行为证据与事件"]
    N17["17. finish"]

    E --> N1 --> N2 --> N3 --> N4 --> N5 --> N6
    N6 -->|"waiting_student"| END1(["END 挂起等待学生选择"])
    N6 -->|"已就绪"| N7
    N7 --> N8
    N8 -->|"repair_pending (<=2轮)"| N7
    N8 -->|"通过"| N9
    N9 -->|"repair_pending (<=2轮)"| N7
    N9 -->|"diagnose/design/explain/空补丁"| N16
    N9 -->|"有效 Patch"| N10 --> N11 --> N12 --> N13 --> END2(["END 挂起等待人类确认"])
    E -->|"确认应用入口"| N14 --> N15 --> N16 --> N17 --> END3(["END 完成"])
```

### 4.2 状态机、预算与并发控制

- **10 种显式状态**（`runtime/state.py`）：`queued`、`running`、`waiting_student`、`waiting_apply`、`validating`、`applying`、`completed`、`failed`、`cancelled`、`interrupted`。每次迁移均通过 `assert_transition()` 强校验，非法迁移立即抛出 `IllegalTransition`。
- **7 个契约级失败原因码**：`policy_denied`、`provider_unavailable`、`revision_conflict`、`budget_exceeded`、`schema_invalid`、`scope_denied`、`unknown_syntax`（外加内部原因码 `cancelled_by_user`、`interrupted`、`internal_error`、`verify_failed`）。
- **硬预算限制**（`runtime/budget.py`）：课程包只能下调不能上调上限——默认及硬上限均为 **12 次模型调用、30 次工具调用、2 轮 Schema/策略自修复、64 步、900 秒超时**。
- **并发与立即取消**：`TaskService` 对全局背景模型槽位实行单活动任务互斥（`BUSY`）；触发 `task.cancel` 时立即置位取消事件、主动关闭/中止在途 HTTP 客户端流并抛出 `ModelCancelledError`、取消异步任务，立刻释放后台槽位。
- **事务化落盘（`staging.py` + `apply.py`）**：
  - `stage` 阶段检查当前工作区修订号 `revision == base_revision`；
  - `present_proposal` 生成红蓝双栏 Diff 与 `confirm_token`（`task.proposal` 同步派生逐项/成组审阅单元 `review`）；
  - `transactional_apply` 再次复核 `confirm_token`、`base_revision` 与 `policy_hash`，按学生提交的 `review_decisions` 重组所选改动并二次执行章节 AST 校验，通过后自动在 `Workspace` 创建**写前安全快照**并原子替换目标文件，最后由 `verify` 逐文件核对落盘字节 SHA-256 哈希（全部拒绝则不写入且保留原版本）。

---

## 5. “分阶约束”核心：不可变策略编译与三语言 AST 引擎

策略引擎位于 `services/agent/app/policy/`，章节策略定义位于 `p4_policies.py`（`ch01–ch05`）、`p5_policies.py`（`ch06–ch09`）与 `p6_release.py`（`ch10`）。

### 5.1 策略编译与单调累积设计

- **不可变编译（`policy/compiler.py`）**：从数据库读取策略 JSON 后，重新校验字段类型、正规化标识符与路径白名单，生成带 `canonical_hash` 的不可变 `CompiledPolicy` 对象。课程包元数据中的 `review_state` 或自由文本不能提升权限。
- **单调累积继承（`ch01 <= ch02 <= ... <= ch10`）**：
  - 无论选修开关 `include_electives` 为 `False` 还是 `True`，后一章的 `write_scopes`、`html_rules.tags`、`html_rules.attributes`、`css_rules.properties`、`css_rules.at_rules`、`js_rules.ast_nodes`、`js_rules.globals` 与 `js_rules.allowed_members` 均为前一章的**严格超集**。
  - 典型分阶示例：
    - **`ch01`**：仅开放基础骨架标签与 `*.html`/`*.md`/`*.txt` 写范围，CSS 与 JS 规则全部关闭；
    - **`ch02`**：扩展 HTML5 语义/表格/表单/多媒体标签（仍禁止 `<style>` 与内联 `style` 及 `<script>`、`<iframe>`）；
    - **`ch03–ch05`**：按章逐步开放外部/内联样式属性（颜色字体排版 → 盒模型/Flex/Grid → 滤镜/过渡/`transform`/`@keyframes`）；
    - **`ch06–ch09`**：逐步开放基础 JS 纯逻辑 → 安全 DOM 操作（`textContent`/`classList` 等，禁 `innerHTML`）→ 事件监听与 `localStorage`（禁 `fetch`/XHR）→ `@media` 媒体查询；
    - **`ch10`**：全站整合、链接/版权/敏感词预检与离线静态导出。
- **硬禁标签红线（`HARD_DENY_TAGS`）**：`script`、`iframe`、`object`、`embed`、`applet`、`base`、`frame`、`frameset` 永不开放，与 `ch01..ch10` 全章节允许标签保持严格零交集。

### 5.2 四层静态裁决流水线（`policy/patch.py`）

`CompiledPolicy.judge_change_set(changes, root_anchored=True)` 对每一个拟修改文件依次执行以下裁决：

1. **路径与只读保护裁决（`patch.py`）**：
   - 校验 POSIX 相对路径，拒绝反斜杠、盘符、`..`、隐藏文件与非常规扩展名；
   - 命中 `protected_files`（如媒体素材、`*.min.*` 第三方压缩库及 `P08/reduced-motion.css`、`P10/bridge.js`、`P12/vendor/bootstrap/bootstrap.min.css`）立即拒绝并返回 `PATCH_PROTECTED`；
   - 不在 `write_scopes` glob 范围内拒绝并返回 `PATCH_SCOPE_DENIED`。
2. **HTML AST 裁决（`policy/html.py`，基于 `html5lib`）**：
   - 严格校验命名空间（拒绝 SVG/MathML 绕过）、`HARD_DENY_TAGS`、章节标签与属性白名单；
   - 阻断一切 `on*` 事件属性与外链/`javascript:`/`data:` URL（仅允许 `url_kinds` 指定的相对路径与 `#` 片段锚点，配合控制字符清洗与多层 URL 解码防绕过）；
   - 将 `<style>` 内容及行内 `style=""` 声明直接转交 CSS 裁决器。
3. **CSS AST 裁决（`policy/css.py`，基于 `tinycss2`）**：
   - 校验属性名白名单、受限取值白名单与 `@rule`（如 `@keyframes`、`@media`）白名单；
   - 加固 `@import` 字符串字面量 token 与 prelude 检验；
   - 对 `url(...)` 执行控制字符清洗、多层 URL 解码、反斜杠、`..` 路径穿越及协议外链拦截，并在 `root_anchored=True` 时阻止 `/abs/path` 根绝对路径。
4. **JS AST 裁决（`policy/js.py`，基于 `esprima`）**：
   - **现代语法兼容**：解析前运行纯 Python 保行词法规范化器 `_normalize_es2020_for_esprima`，支持 `?.`/`?.[`/`?.(`、`??`/`??=`/`||=`/`&&=`、数字分隔符 `1_000` 与 `async/await`（`AwaitExpression`/`LabeledStatement`），同时跳过注释、字符串、正则与模板字面量静态片段并保留行号定位；
   - **POL-03 反绕过与污点传播**：除白名单 `ast_nodes`、`globals` 与 `allowed_members` 外，跟踪字符串字面量、模板插值、`LogicalExpression` 与 `ConditionalExpression` 污点，拦截通过计算属性（如 `obj[k]`）、全局别名转存、`window?.fetch`、`document?.["cookie"]`、`eval`/`Function` 等方式绕过静态成员检查的行为。
5. **安全默认值**：空规则列表表示“全部阻断”，任何无法解析或未识别语法均返回 `UNKNOWN` 并在 `Verdict.blocked` 上等同于阻断。

---

## 6. 模型访问、课程知识检索与教学闭环支持层

### 6.1 模型与生图兼容层（`runtime/model.py`、`providers.py`、`image_generation.py`）

- **全兼容传输**：`CompatibleChatClient` 对接标准 OpenAI Chat Completions 接口，支持 SSE 流式输出与节流 `on_progress` 回调（遇不支持 `stream: true` 的网关自动一次性非流式回退）。
- **Schema 兼容优化**：`simplify_json_schema()` 剥离易触发严格受限解码网关（如 Gemini FST）状态爆炸的量化与正则约束，改由本地 Pydantic `StrictModel` 执行完整约束校验；对于 `native_schema=False` 网关，自动把精简 JSON Schema 注入系统/用户提示。
- **错误清洗透传**：`extract_upstream_error()` 提取上游 4xx/5xx 报错正文并严格脱敏 `api_key`、`sk-*`、`Bearer` 与敏感字段，同时在 `providers.py` 与 `image_generation.py` 复用。
- **AI 配图草案入库**：`image_generation.py` 同时支持 `b64_json` 与安全受限 `url`（魔数校验 + 跨源不转发 `Authorization`）生成草稿图片，经前端预览与人工确认后原子写入项目目录并登记来源清单。

### 6.2 课程知识库与 FTS5 检索（`curriculum.py`、`course_index.py`、`knowledge.py`）

- **双源装配与版本指纹**：保留 `courses/frontend/package/` 只读原稿不变；工作台通过 `ensure_builtin_curriculum()` 装配 `frontend.builtin@0.3.1-workbench.<内容指纹>`（指纹覆盖策略 JSON、原稿 `manifest.json`、`OUTLINE_TEACHING` 与起始素材目录 `_starters_signature()`），内容变更时自动安装新版本并重建索引，彻底消除旧 SQLite 缓存锁死问题。
- **消除 `ch03–ch10` 检索黑洞**：针对原稿中 `ch03–ch10` 的 34 个 `outline_only` 单元，`_write_teaching_sources()` 生成 `sources/builtin.ch03.md`–`builtin.ch10.md` 内置 AI 辅助教学提要并将单元升级为 `partial`（含教材原稿环境下实测为 `available 26 / partial 34`，总可检索单元 `60`）。
- **精准切片归属与多版本隔离**：`CourseIndex.build()` 通过定位器段落号精确匹配 → 行区间重叠匹配 → 标题最长匹配（`match_by_title`）→ 最近段落锚点回退分派切片归属，不再误归首单元；`unit_meta:<installation_id>:<unit_id>` 消除同课程多版本并存主键冲突。
- **口语化检索评测**：`tests/eval_search.py` 包含 81 组覆盖 `ch01–ch10` 的真实学生口语提问与 16 组无关查询断言。

### 6.3 沙盒预览、浏览器核验与学习记忆（`curriculum.py`、`p5_browser_tools.py`、`p6_release.py`、`memory.py`）

- **实时预览与起始沙盒**：`courses/starters/P01..P13/` 运行时实时扫描，缺入口项目自动合成 `index.html`；`LivePreviewServer` 为每个项目分配独立 `127.0.0.1:<port>` 实现 `localStorage` 同源隔离，并在注入热刷新脚本时兼容 `style.css` 与 `css/*.css`。常驻巡检脚本 `scripts/verify-starter-policies.py` 可一键验证全部 13 个项目策略合规性。
- **隔离浏览器核验**：`browser.py` 与 `p5_browser_tools.py` 在独立无头 Chromium（启用 Windows Job Object 进程树回收）中运行 `P09` JS 用例、`ch08` 存储持久化检验及 `ch09` 多视口横向溢出检验。
- **发布预检与学习记忆**：`p6_release.py` 提供静态站导出前链接/敏感词/编码预检；`memory.py` 基于学习证据更新掌握度并生成薄弱点候选（附带隐私删除控制）。

---

## 7. 核心工程技术细节（源码级实现）

### 7.1 诊断判错、源码证据回锚与前端分层展示

1. **只读源码上下文采样（`TaskService._read_excerpts`）**：
   - 执行诊断或生成前，后端从项目目录读取受控源码摘录：自动过滤参考答案目录（`paths.is_reference_answer` 识别 `答案`/`solutions`/`answers` 等目录），跳过超过 256 KiB 的单文件，总预算上限 8 个文件、28,000 字符（单文件上限 12,000 字符），并优先纳入学生提问中提及的文件及入口页面；
   - `prompts.build_messages()` 为源码每行加上 `行号 | 内容` 前缀，便于模型引用行号定位，并显式注入 `truncated_files` 列表。
2. **多源确定性查错 + 模型证据回锚（`TaskService._anchor_findings`）**：
   - 系统侧的确定性判错来源包括：三语言 AST 策略裁决器（返回精确 `code`/`path`/`line`/`column`）、基础语法校验器 `validators.py`、第 6/8/9 章无头 Chromium 行为与溢出检验（`p5_browser_tools.py`），以及第 10 章静态发布预检 `release_preflight_check`；
   - 在只读诊断场景，模型输出 `DiagnosticReport` 后，后端不直接信任模型填写的行号，而是调用 `_anchor_findings()`（`runtime/service.py`）校验每条 `Finding` 的 `evidence`：仅当 `len(evidence.strip()) >= 5` 且在对应文件真实源码中**唯一命中某一行**时，才标记 `location_verified = True` 并回填真实行号 `line`；若匹配不到或多行歧义，则移除不可靠行号（前端显示 `行号待核对`），防止大模型“编造行号”。
3. **前端分层呈现与修复衔接（`apps/desktop/src/agent.tsx`）**：
   - `extractDiagnosticItems()` 按 `summary`、`findings` 与 `suggestions` 分层呈现引导结果；仅当诊断或设计输出包含可执行 `change_plan` 时，才展示「按此方案生成代码」入口，后端同步校验该方案来源是否匹配当前项目、作业、章节策略与文件基线。整份提案的初次 AST 校验仍支持最多 2 轮模型自修复；若学生逐项勾选后的代码组合未能通过写入前二次复核，系统会停留在审阅界面并提示调整勾选决定。

### 7.2 局部增量补丁（`edits`）与截断文件保护

1. **全量与增量互斥契约（`roles/schemas.py`）**：
   - `PatchChange` 定义 `content: str | None` 与 `edits: list[PatchEdit] | None`（每项含 `search`/`replace`），通过 `@model_validator` `validate_content_or_edits` 强制同一文件只能二选一。
2. **截断文件保护与确定性打补丁（`runtime/service.py`）**：
   - 若某文件在 `_read_excerpts` 阶段被截断或未完整放入上下文，系统将其记入 `truncated_files`；`prompts.py` 强制禁止模型对其输出整文件 `content` 或 `…（已截断）` 占位符，要求改用 `edits` 精确匹配；
   - `_changes_from_validated()` 解析 `PatchChange` 时再次核验截断边界并执行确定性字符串匹配替换；若 `search` 片段未命中或存在多处歧义，抛出 `PatchApplyError` 并交由 `validate_policy` 节点触发最多 2 轮模型自修复，避免部分替换写坏文件。

### 7.3 三语言 AST 裁决与反绕过实现

1. **路径与保护边界（`policy/patch.py`）**：
   - `normalize_path()` 统一转成 POSIX 相对路径，阻断反斜杠 `\`、盘符或 NTFS 备用流 `:`、控制字符、UNC 前缀 `//`、绝对路径 `/`、`..` 上级目录、隐藏文件及空格/点结尾片段；
   - `_PatchJudge` 优先匹配 `protected_files`（媒体素材、`.min.` 第三方压缩库及教材只读模板），命中即以 `PATCH_PROTECTED` 拒绝；再核对 `write_scopes` glob，未命中返回 `PATCH_SCOPE_DENIED`。
2. **HTML AST 与控制字符清洗（`policy/html.py`）**：
   - 使用 `html5lib` 解析文档树，拒绝 SVG/MathML 等非 HTML 命名空间绕过，严格核对 `HARD_DENY_TAGS` 与章节允许标签/属性集合；
   - 对 URL 先执行 `_squeeze()` 剔除空白与控制字符，并对原始值、单次 `unquote`、二次 `unquote` 结果逐层拦截外链协议与目录穿越；内联 `<style>` 与 `style=""` 属性直接委托给 CSS 裁决器。
3. **CSS AST 与 `@import`/`url()` 加固（`policy/css.py`）**：
   - 基于 `tinycss2` 校验属性白名单、受限属性值与 `@rule` 白名单；`_at_rule` 同步检验 `@import` 的字符串字面量 token 与 prelude 扩展参数；
   - `_external_reason()` 在控制字符清洗与多层 URL 解码基础上，拦截协议外链、反斜杠、`..` 穿越，并在 `judge_change_set(..., root_anchored=True)` 场景下阻断前导 `/` 根绝对路径。
4. **JS ES2020+ 词法兼容与 POL-03 污点传播（`policy/js.py`）**：
   - 在 `esprima.parseScript` 之前运行纯 Python 保行词法规范化器 `_normalize_es2020_for_esprima()`，支持可选链（`?.`/`?.[`/`?.(`）、空值合并与逻辑赋值（`??`/`??=`/`||=`/`&&=`）、数字分隔符（`1_000`）与 `async/await`（`AwaitExpression`/`LabeledStatement`），同时跳过注释、字符串、正则表达式与模板字面量静态块并保持原始行号；
   - `_is_string_expr` 污点跟踪扩展至 `LogicalExpression` 与 `ConditionalExpression`，与静态成员白名单配合阻断 `window?.fetch`、`document?.["cookie"]`、逻辑表达式拼装危险键名及全局别名转存等 POL-03 绕过手法。

### 7.4 事务化落盘、防篡改票据与崩溃可恢复（`runtime/staging.py`、`apply.py`）

1. **暂存区隔离（`Staging`）**：
   - 验证通过的改动以 Base64 编码存入 SQLite `proposals` 表，仅记录拟改动快照，此时学生磁盘文件零变化。
2. **防篡改应用票据与幂等键（`runtime/apply.py`）**：
   - `present_proposal` 调用 `confirm_token_for()`，基于当前库实例密钥 `work.database_id` 对 `run_id:proposal_id:base_revision` 计算 HMAC-SHA256 票据；`transactional_apply` 入口通过 `verify_token()`（`hmac.compare_digest`）校验票据合法性，防止前端未展示确认即直接落盘；
   - `operation_id_for(run_id, proposal_id)` 生成确定性幂等键，配合 `existing_result()` 保证同一提案即使遭遇重试也不会重复写入。
3. **逐项审阅、写前复核与字节核验**：
   - `review.py` 基于项目基线与暂存内容生成有序审阅单元：可独立生效的改动逐行单列，配对标签、声明与引用以及关联新文件则归入同一审阅项；若连续片段无法单独通过当前章节解析，则自动扩展至最小可校验范围，新建/删除文件按整体审阅；
   - `task.apply` 强制要求提交覆盖全部审阅项的 `review_decisions`；`perform_apply()` 依次复核确认票据、策略哈希与项目基线，依据勾选结果重组拟落盘代码并再次调用 `policy.judge_change_set()`；全部通过后由 `Workspace.mutate()` 创建写前安全快照并原子写入，再由 `verify` 核对实际写入文件的 SHA-256 哈希；若学生全部拒绝，则直接结束审阅并原样保留文件与版本。

### 7.5 模型传输层、流式预览与立即取消（`runtime/model.py`、`providers.py`、`service.py`）

1. **SSE 流式进度与非流式回退**：
   - `CompatibleChatClient` 发送 `"stream": true` 并逐行解析 SSE chunk，通过 `on_progress` 回调上报进度；`TaskService._complete_model()` 按 `0.2s` 节流刷新 `_stream_progress[run_id]` 供前端展示实时已接收字符与预览片段；若上游网关因不支持流式返回 HTTP 400，客户端自动执行一次性非流式回退重试。
2. **立即取消与槽位释放**：
   - 调用 `TaskService.cancel()` 时立即置位该 `run_id` 的 `threading.Event`、置状态为 `cancelled`、丢弃暂存提案、主动关闭进行中的 HTTP 流并触发 `ModelCancelledError`，同步取消后台异步任务，立即释放单活动任务并发槽位。
3. **受限解码简化与错误脱敏**：
   - `simplify_json_schema()` 从发送给模型接口的 wire schema 中裁剪 `minLength`/`maxLength`/`pattern`/`format` 等易引发受限解码状态爆炸的约束，完整严格校验仍由本地 Pydantic `StrictModel` 执行；`native_schema=False` 网关自动在提示中注入精简 Schema；
   - `extract_upstream_error()` 统一在 `model.py`、`providers.py` 与 `image_generation.py` 提取上游 4xx/5xx 错误明细，并清洗 `api_key`、`sk-*`、`Bearer` 等凭据信息。

### 7.6 课程索引归属算法与内容指纹自刷新（`curriculum.py`、`course_index.py`）

1. **多级切片归属（`CourseIndex.build`）**：
   - 针对多个单元共享同一份文档来源（如 `ch01-body.docx` 或 `toc` 目录）的场景，依次按 `resolve_owner()`（定位器段落号精确匹配 / 行区间重叠匹配）→ `match_by_title()`（去除标点后的最长标题匹配）→ `nearest_anchor()`（最近段落号锚点回退）→ 单候选兜底归属，无法确定时留空而不硬归首单元；
   - `unit_meta` 切片主键采用 `f"unit_meta:{installation}:{unit['id']}"`，确保同课程多版本并存索引互不冲突。
2. **内容指纹自刷新（`builtin_content_fingerprint`）**：
   - 由基础版本号 `0.3.1-workbench`、原稿 `manifest.json` 哈希、`ch01–ch10` 策略 JSON、`OUTLINE_TEACHING` 教学提要与 `_starters_signature()` 共同计算 12 位指纹并拼接到 `BUILTIN_COURSE_VERSION`；内容变动后自动安装新版课程条目、提取内置提要并重建 FTS5 索引，消除既有 SQLite 数据库缓存锁死问题。

### 7.7 公平归因学习记忆与防复活清理（`memory.py`）

- `MemoryStore` 通过三条硬规则约束学习画像更新：
  1. **MEM-01（错误不冤枉学生）**：`actor` 为 `agent`、`environment` 或 `template` 的失败事件绝不记入学生薄弱点候选；
  2. **MEM-02（防代写虚高掌握度）**：`assistance_level == "full_generation"`（AI 完整生成并应用）最高仅推进至 `with_hint`，绝不直接升级为 `independent` 或 `transfer_verified`；
  3. **MEM-03（彻底遗忘与关闭生效）**：删除学习证据、候选或掌握状态时同步清理摘要及历史 `runs` 中的 `context.memory_hints` 缓存，防止记忆从运行检查点中复活。

---

## 8. 当前能力边界与持续演进方向

对照 [AUDIT_AND_ROADMAP.md](AUDIT_AND_ROADMAP.md) 与 [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)，当前已完成第 1、2、3 批全部整改，仍存在以下明确边界待第 4、5 批继续完善：

1. **教学评测与归因闭环（第 4 批）**：除 `P09` 外其余项目尚缺自动 DOM/交互功能评分量规；`TaskService.record_evidence` 与 `memory.py` 的自动掌握度推进链路尚待打通；`release_preflight_check` 待补充 CSS `url(...)` 本地断链检查。
2. **桌面端工程化（第 5 批）**：Monaco 编辑器尚未接入基于 `CompiledPolicy` 的实时波浪线诊断标记（`setModelMarkers`）；前端巨石文件拆包与跨平台非 Windows 终端/凭据适配待推进。
