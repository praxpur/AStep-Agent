# 实施状态

更新：2026-11-20。目标仓库由用户指定，Git 已提交至 `5d913a8`（其后含前端 Vite 拆包与文档同步），未推送。2026-11-19 起新增 VS Code 风格侧栏、ConPTY 多标签交互终端、可配置沙盒目录与 `courses/starters` 热加载，详见 [CHANGELOG.md](CHANGELOG.md)；2026-11-20 复测：`pytest` 488 passed / 1 skipped，`npm run build`（含 `tsc --noEmit`）通过，Rust 侧本次未复测。没有修改原教材或规划文件。

## P0

技术样机0.1.0已生成并保留独立安装包、SHA256及 [archive/P0_COMPATIBILITY.md](archive/P0_COMPATIBILITY.md)。此前中文路径桌面/Monaco/截图/取消/退出验证已完成；最后包GUI复装因用户Esc停止Computer Use未继续。真实API/物理IME/干净系统未测，不能把P0说成完整v1。

## P1

本地工作台0.2.0已实现：项目创建打开、Monaco读写/本地草稿、外部冲突、独立多文件静态截图、快照/diff/安全恢复、素材签名导入、最小静态导出、SQLite v2迁移/事务恢复、持久化事件续读、模型设置与Windows系统凭据。

源码60 passed/1 packaged-only skipped；最终随包exe3 passed（含真实P1项目保存/关闭重启/事件及多文件Chromium截图）；Rust原生凭据1 passed；无窗口React/Monaco十项闭环通过；前端/Rust/release/NSIS构建通过，npm audit0。新工件/校验和及精确分层证据见 [archive/P1_COMPATIBILITY.md](archive/P1_COMPATIBILITY.md)。

原生P1窗口、文件对话框、安装升级未实测；无窗口UI测试的原生桥是替身。用户停止Computer Use后未再做桌面操作。真实API/视觉和工具能力、物理IME、干净Windows/WebView2缺失、签名、升级/卸载仍待验收。P1不提供课程正文/策略或AI代码修改。

## P2-A（数据层批次）

课程schema v1、安全目录包导入、SQLite v3迁移、课程查询及Rust/Python受控方法已实现。22项P2-A与29项受影响P1回归合计51 passed；Rust check通过；详见 [archive/P2A_COMPATIBILITY.md](archive/P2A_COMPATIBILITY.md)。人工测试包不冒充教材，已学状态不由包设置，策略导入后仍not_approved，知识索引not_built。没有重打NSIS，P1包保留。

## P2-B（结构化提取）

- **B1 文本/Markdown**：真实行号、标题路径、完整代码块；未闭合代码块与图片标partial。片段持久化到`source_extractions`/`source_chunks`（SQLite v4迁移），`knowledge.extract/source/chunks`受控方法上线：提取缓存去重、事务回滚、安装副本SHA256校验（篡改拒返回）、分页（limit≤50、1MiB响应上限、64KB单块不内联）、路径越权与任意参数拒绝。
- **B2 DOCX**：stdlib zip+XML，无宏/DTD/渲染；段落/表格真实定位（paragraph/table_cell），标题层级从styles.xml+outlineLvl识别，`w:del`/`w:moveFrom`修订删除被排除，图片/编号/页眉页脚标partial，加密/超限/损坏诚实拒绝。真实教材第1章391块、第2章1214块实测通过。

详见P2B_COMPATIBILITY.md；`EXTRACTOR_VERSION="structured-text-v2"`。

## P2-C（PDF/HTML/URL）

- **PDF 文本层**：纯stdlib，无OCR无渲染；FlateDecode流、Tj/TJ/'/"操作符、latin/ToUnicode bfchar+bfrange；页码真实定位（kind="page"）；加密、对象流、无Unicode映射的CID字体、DCTDecode等一律不猜字。
- **HTML**：html5lib静态解析，脚本/样式永不执行不收录，脚本报文不进任何块；文档序定位，行号缺失诚实标注`line_numbers_not_available`；未标记文本拒绝。
- **URL 导入**：`scripts/fetch-url-source.py`维护期离线工具（不进运行时）；https-only、每跳DNS全公网校验、≤3跳重定向、text/html强校验、8MiB上限、connect5s/read20s；内网/降级http/超限一律拒绝。

详见P2C_COMPATIBILITY.md。

## P2-D（中文索引与检索）

SQLite v5新增`index_chunks`+FTS5（`index_fts`）；`knowledge.index/query/progress.get/progress.save`上线。检索权限先行：仅召回"已学或先修全已学"且材料可用的单元，命中带引用（来源标题+定位+片段），未建索引`index_not_built`、无命中不伪造。进度只影响之后的新查询，不回溯。评测 `artifacts/reports/p2d-eval.json`：40条相关查询Recall@5=100%、10条无关查询全部空。已知遗留：同课程双版本`unit_meta`主键会冲突；unit_meta用schema外locator kind；snippet无高亮。

详见P2D_COMPATIBILITY.md。

## P2-E（课程界面 · 历史阶段）

（历史阶段记录：独立课程页文件已于后续 P7+ 三栏 IDE 重构中被移除，能力整合入主工作台与静默课程知识库装配。）该批次曾实现课程主视图（与项目工作台顶部标签切换，双视图保活不卸载）：已安装课程列表（maintainer_fixture红色"人工测试夹具，非教材"徽标、policy_approval≠approved"策略未审阅"横幅）、十章章节树（材料状态/必学选学模板徽标、缺失只标注不补写）、来源提取与片段分页浏览、检索（indexed=false提示建索引、结果带引用）、进度勾选与三模式（演示/协作/审阅）。无窗口UI测试12项+P1回归10项通过，`npm run build`通过；历史产物见 `artifacts/reports/p2e-ui-report.json`、`artifacts/screenshots/p2e-course-view.png`。

Rust `agent_request`白名单与`packages/contracts/request.schema.json`已补齐四个新方法（本主智能体补）。课程导入界面、原生WebView2手工验证未做；后端`course.get`的`knowledge_index_state`已由P2-D改为动态。

## P2-F（十章十三项目课程包）

`courses/frontend/package/`（141文件/24MB，`content_kind="textbook_draft"`，course_id=`frontend.textbook`，version=`0.1.0-draft`）：10章、60知识点、10策略、13项目（P01-P13）、24来源。ch01/ch02正文可用（各391/1214块），ch03-ch10按目录大纲outline_only不编造；策略全部`needs_review`；Gemini草稿10条矛盾原样保留在`courses/frontend/REVIEW_NOTES.md`。真实`course.import`校验通过（`artifacts/reports/p2f-import-check.json`），`policy_approval=not_approved`。ID映射零改名、仅Locator从草稿[P#]改为真实段落号。未重打NSIS，P1包仍为最新发行工件。

> 2026-11-17 后续变更：方案文档目录已从 `D:/学习/大二（上）/Web前端/前端学习智能体开发方案/` 移入仓库
> `docs/planning/前端学习智能体开发方案/`。课程包同步升到 `0.1.1-draft`，只改了 `sources/gemini-ch01-ch02-draft.md`
> 中记录的 3 条输入路径与该来源的 `origin`，并重算其 sha256（140 项 `file_hashes` 全量校验一致、重新导入通过）；
> 章节/知识点/策略/项目内容未变，`policy_approval` 仍为 `not_approved`。0.1.0-draft 的已安装实例需重新导入。

## P3（第3章智能体闭环，代码与无窗口验证完成；待真实 API 联调与原生窗口实测）

本轮已完成 **P3 后端闭环 + React 前端任务/提案界面 + 课程导入入口 + 节点级 `tool_ids` 准入 + P04/P05 端到端案例与无窗口 UI 验证**；因无真实模型密钥且未在原生 GUI 窗口点击测试，尚不能声称 P3 全部外部验收门槛已完成。

- **策略内核**（`app/policy/`）：`compile_policy` 把课程包 Policy 编译为不可变 `CompiledPolicy`（规则、写范围、
  受保护文件、限额、稳定 hash）；`css.py`/`html.py`/`js.py`/`patch.py` 做 AST 裁决，`unknown` 与 `fail`
  同等阻断。删除了一切按 `policy_hash` 的全局登记表——内联 `style` 与 `<style>` 的 css 段改为显式传参，
  未传即空规则 fail-closed。
- **真实语料**：第3章正文（`第三章 11-16.docx`，1685 块/35 标题）由语料线逐节提取，产出 73 个 CSS 属性的
  候选策略（`display` 严格四值，`js_rules` 全空）、18 个正例、12 个反例与四档证据（正文明确/正文代码块/
  仅示例出现/未出现）。证据与 20 条矛盾见 [archive/P3_CH03_CORPUS.md](archive/P3_CH03_CORPUS.md)。
- **教材矛盾 C17 已裁决而非掩盖**：13 个示例共用脚手架 `.sample{min-height:32px;display:flow-root}`，
  而正文 3.8 只讲四值。策略不放宽；教学子集（剥离脚手架）18/18 通过，原样文件的 fail 被固化为
  回归测试，谁放宽谁红。
- **编排内核与节点准入**（`app/runtime/`）：17 节点 LangGraph 流程全部落地；预算（12 模型/30 工具/2 自修复）、
  协作式取消、staging 不落项目、`work.mutate` 事务复用、operation_id 幂等、恢复时核对状态/hash 不重放。
  本轮新增：`decide()` 修复多步 `required_decisions` 逐题流转（`entry=optional_student_choice`）；
  `load_context` 读取有限量项目文件摘录 `file_excerpts` 供诊断与改写引用；执行层对 `policy.tool_ids`
  落实节点级准入检查（`read_project`/`retrieve_course`/`propose_patch`/`validate_patch`）；
  `CompatibleChatClient` 支持 `native_schema=False` 并安全剥离外层 Markdown JSON 代码块。
- **SQLite v6**：`runs`/`run_events`/`proposals`，含 `intent`/`error_code`/`finished_at`/`applied_revision`
  等审计列；提案取消写 `discarded_at` 而非物理删除。
- **方法注册与主进程**：`task.start/status/cancel/decide/proposal/apply/runs/run` 已进 Python 白名单、Rust
  `METHODS` 与 `packages/contracts/request.schema.json`；Rust `Agent::call` 为 `task.start`/`task.decide`/`provider.probe`
  放宽至 180s 超时；模型密钥仍只由主进程临时注入并校验会话 nonce。
- **前端界面**（`apps/desktop/src/agent.tsx`、`main.tsx` 及历史课程页）：历史课程视图新增「导入课程包」按钮；
  项目工作台新增 P3「教学智能体」面板，支持选课程/作业/模式/意图启动任务、`waiting_student` 交互答题、
  `waiting_apply` 预览统一 diff 并确认原子应用、取消任务、`policy_denied` 逐条违规展示、`diagnose`/`design`
  只读报告展示与 17 节点运行历史回溯。
- **P3 试行课程包脚本**：`scripts/create-p3-course-fixture.py` 可在不改动 `courses/frontend/package/` 原稿的前提下，
  生成带第 3 章 73 项 CSS 候选策略的独立可导入试行课程包，供 P04/P05 实机联调使用。

### 测试证据（分层，P3 阶段实测）

| 层 | 命令 | 结果 |
|---|---|---|
| Python 非浏览器全量回归（含 P3 新案例） | `.venv/Scripts/python.exe -m pytest -q --ignore=tests/test_browser.py --ignore=tests/test_project_browser.py` | 416 passed, 1 skipped（54.49s） |
| 真实独立 Chromium 测试 | `PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"` 运行 `pytest -q tests/test_browser.py tests/test_project_browser.py` | 3 passed（26.95s） |
| 前端构建 | `npm run build`（`tsc --noEmit && vite build`） | 通过 |
| Rust 测试 | `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | 1 passed（`windows_credential_roundtrip`，0.02s） |
| P3 无窗口 UI 端到端 | `scripts/archive/verify-p3-ui.py` | 通过（`artifacts/reports/p3-ui-report.json`、`artifacts/screenshots/p3-ui-view.png`，`page_errors=[]`） |
| P1 / P2-E 无窗口 UI 回归 | `scripts/archive/verify-p1-ui.py`、`scripts/archive/verify-p2e-ui.py` | 均通过（`page_errors=[]`） |

### 仍需本机外部条件或后续决定的事项

1. **真实模型 API 联调**：仓库内无真实 API 密钥，`CompatibleChatClient` 目前由 mock transport 验证；需在桌面端「模型与设置」填入真实 HTTPS 地址、模型 ID 与密钥，实机跑通一次 P04 CSS 生成应用与一次越界阻断。
2. **原生桌面窗口实测与重打包**：本轮仅验证了 `npm run build`、Rust 编译单测与无窗口 React/Chromium 流程；尚未重新执行 `./scripts/build-windows.ps1` 打新安装包及原生窗口录屏/截图。
3. **取消限制**：取消仍为协作式，进行中的 HTTP 请求返回后丢弃结果。
4. **待裁决口径**：CSS `url()` 是否收紧、`visibility` 是否放行 `visible`、`font-weight` 是否改为精确取值、多值属性组合、`P05/assignment.json` 中 `"test_report"` 与 `"diagnostic_report"` 对齐——见 [archive/P3_CONTRACTS.md](archive/P3_CONTRACTS.md) 3.5，未单方面改动。

## P4（第 1–5 章完整能力，代码、接线与离线/集成验证完成）

- **Git 只读辅助与无 Git 降级**（`services/agent/app/git_assist.py`）：`detect_git`、`git_status_summary` 仅使用白名单只读子命令（`shell=False`、路径穿越拒绝、不自动改仓）；本机无 Git 或非 Git 目录时降级 `fallback="local_snapshots"`，本地快照恢复独立可用。
- **第 1–5 章策略与选学/模板保护**（`services/agent/app/p4_policies.py`）：覆盖 `ch01`（最小 HTML，禁样式/脚本）、`ch02`（语义 HTML5/表格/表单，禁 `<style>`/`style=`/`<script>`/`on*`/`javascript:`）、`ch03`（第 3 章语料候选）、`ch04`（盒模型/浮动/定位/Flex/Grid，严禁 `@media`/JS）、`ch05`（滤镜混合/过渡/变形/`@keyframes`，选学 `@starting-style`/`scroll-timeline*` 受 `include_electives` 控制，只读受保护 `reduced-motion.css` 模板，严禁 `@media`）；提供 `build_p4_course_package` 组装可导入试行课程包（不改 `courses/frontend/package/` 原稿）。
- **角色合并**：`P4_ROLES`/`P4_ROLE_PROMPTS`（`environment`/`semantic`/`layout`/`motion`/`asset`）已并入 `app/roles/__init__.py`、`prompts.py`、`schemas.py`。

## P5（第 6–9 章完整能力，代码、接线与隔离浏览器验证完成）

- **JS AST 分级裁决与 POL-03 反绕过**（`services/agent/app/policy/js.py`、`compiler.py`）：`compiler.py` 对 `js_rules` 保留大小写（`lowercase=False`）；`js.py` 保持空规则 `POLICY_EMPTY_RULE` 兼容并强化硬边界（`eval`/`Function`/`fetch`/`XMLHttpRequest`/`WebSocket`/`Worker`/`sessionStorage`/`indexedDB`/`window`/`__proto__`/`constructor` 等永不开放），支持 `document`（Ch07/08）与 `localStorage`（Ch08）分级门控，阻断别名转存、`document["querySelector"]` 等计算属性与字符串拼接绕过。
- **隔离浏览器工具**（`services/agent/app/p5_browser_tools.py`）：复用 `WindowsJob` + 独立 Playwright Chromium（无 Node 执行）：`run_logic_cases`（Ch06 纯逻辑用例执行与死循环强杀）、`capture_responsive`（375/768/1280 三档视口截图、横向溢出检测与外部 CDN 阻断统计）、`verify_storage_isolation`（`localStorage` 持久与 `test_mode=True` 零污染）。支持源码运行与 `--p5-worker` 冻结包入口。
- **第 6–9 章策略与项目派生**（`services/agent/app/p5_policies.py`）：`ch06`–`ch09` 策略（Ch09 `@container` 受选学开关控制，仅允许本地固定 Bootstrap 资源、禁外部 CDN）、`derive_project_plan`/`derive_project_copy`（P11←P02、P12←P08 独立副本派生不改源项目）及 `P5_ROLES` 并入主角色表。
- **主干与前端接线**：`git.detect`、`git.status`、`project.derive`、`preview.responsive`、`preview.storage_verify`、`logic.run_cases` 已注册进 `app/main.py`、Rust `METHODS`/`select_path` 与 `request.schema.json`；前端 `main.tsx` 接入 Git 状态展示、「派生项目副本」与「多视口检查」界面。

### P4/P5 统一接线后实测结果

| 层 | 命令 | 结果 |
|---|---|---|
| Python 全量回归（含 P0–P5 与真实 Chromium） | `PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"` 运行 `.venv/Scripts/python.exe -m pytest -q` | **454 passed, 1 skipped**（289.93s；skipped 为仅打包 exe 用例） |
| 前端构建 | `npm run build` | **通过** |
| Rust 测试 | `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | **1 passed**（`windows_credential_roundtrip`，0.04s） |
| P1 / P2-E / P3 无窗口 UI 验证 | `scripts/archive/` 中对应阶段脚本 | **均通过**（`page_errors=[]`） |

> 仍待后续完成：真实云端 API 联调、原生桌面窗口实测与安装包重打；**P6（学习证据/画像与第 10 章 P13）** 与 **P7（干净 Windows 交付验收）**。

## P6（个性化记忆归因与第 10 章综合发布，代码、界面与离线/集成验证完成）

- **SQLite v7 与学习记忆引擎**（`services/agent/app/storage.py`、`services/agent/app/memory.py`）：
  - 迁移 v7 新增 `profiles`、`learning_evidence`、`memory_candidates`、`learning_state`（含 `.before-v6.sqlite` 自动备份）。
  - **MEM-01（错误归因）**：`TaskService` 在 `_fail`/`record_evidence` 中严格区分 `actor`（`student`/`agent`/`template`/`environment`），AI 或环境失败绝不生成学生薄弱点候选。
  - **MEM-02（掌握证据）**：`assistance_level == "full_generation"`（AI 完整生成成功）最高只记 `with_hint`，绝不自动标为 `independent`；只有同一知识点在至少两次独立任务中出现学生自身错误才形成薄弱点候选。
  - **MEM-03（删除与禁用）**：支持确认/编辑/拒绝/单条删除与一键清空记忆，并同步抹除历史 `runs.result` 中的 `context.memory_hints` 缓存，防止从 checkpoint 复活；关闭 `memory_enabled` 后停止新增跨任务画像。
- **第 10 章综合发布与外部适配器**（`services/agent/app/p6_release.py`、`roles/p6_roles.py`）：
  - 注册 `release`、`review` 角色与第 10 章综合策略 `p6_policy_for("ch10")`（以及 10 章 13 项目试行包构建器 `build_p6_course_package`）。
  - `release_preflight_check` 与 `export_release_bundle` 执行导出前站内相对链接、外链、编码、敏感信息与素材许可扫描，导出产物绝不含密钥与个人画像。
  - `external_adapters_status` 如实返回 `AssetSearch.search`、`ImageGenerate.generate`、`Deployment.publish` 为 `not_configured`（REL-02）并附手工静态发布指引。
- **主干与界面接入**：新增 `memory.*` 与 `release.*` 12 项受控 RPC（Python、Rust `METHODS`/`select_path`、`request.schema.json`）；前端新增第 3 个主视图标签「学习记忆与发布」（`apps/desktop/src/memory.tsx`）。

### P6 整合后全量实测结果（P6 阶段实测）

| 层 | 命令 | 结果 |
|---|---|---|
| Python 全量回归（含 P0–P6 与真实 Chromium） | `PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"` 运行 `.venv/Scripts/python.exe -m pytest -q` | **461 passed, 1 skipped**（137.90s；skipped 为仅打包 exe 用例） |
| 前端构建 | `npm run build` | **通过** |
| Rust 测试 | `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | **1 passed**（`windows_credential_roundtrip`，0.02s） |
| P1 / P2-E / P3 / P6 无窗口 UI 验证 | `scripts/archive/` 中对应阶段脚本 | **全部通过**（`artifacts/reports/p6-ui-report.json`、`artifacts/screenshots/p6-ui-view.png`，`page_errors=[]`） |

> 阶段 P6 已完成；以下为 **P7（Windows 交付与教学验收）** 实施与实测状态。

## P7（Windows 交付、无障碍/降级加固与发布打包，代码/文档/随包验收完成；待外部干净机与真实 API 联调）

- **版本一致性与安装配置**：统一根 `package.json`、`package-lock.json`、`apps/desktop/package.json`、`Cargo.toml`、`tauri.conf.json`、`pyproject.toml` 与 `system.health` 为 `0.3.0`；更新窗口标题（`apps/desktop/index.html`）与 `Cargo.toml` 描述；核实 NSIS `currentUser` 配置无任何删除 AppData 或用户项目目录的卸载钩子。
- **前端无障碍、键盘操作、缩放与长文本体验**（初版 P7 对 `main.tsx`、`agent.tsx`、`memory.tsx`、`errors.ts`、`style.css` 及原历史课程页的加固）：
  - 补齐 `role="tablist"` / `tab` / `tabpanel` 语义关联及 `ArrowLeft`/`ArrowRight`/`Home`/`End` 键盘切换、顶部跳过链接、弹窗 `Escape` 关闭与焦点恢复、`aria-labelledby` 与实时播报区（`role="status"`/`aria-live`）；
  - 统一 `:focus-visible` 高对比焦点环，抽取公共 `formatRpcError` 友好中文错误格式化；
  - 修复 `min-width: 0` 与响应式断点（含 `1024×700`、`900×650` 及 `680px` 150%+ 缩放），确保长中文项目名/长路径不触发横向滚动条且不裁剪操作按钮。
- **降级环境与组件故障加固**（`services/agent/app/browser.py`、`p5_browser_tools.py`、`main.py`、`storage.py`、`apps/desktop/src-tauri/src/main.rs`）：
  - `check_browser_installation` / `ensure_browser_ready` 预检及 worker 异常拦截：缺失或损坏内置 Chromium 时输出结构化中文提示（`BROWSER_UNAVAILABLE`，不泄原始 traceback），非浏览器功能保持完全可用；
  - `storage.py` 迁移失败自动关闭句柄并支持 `Database.restore_backup` 回滚；`main.rs` 记录 sidecar 启动异常而非直接 panic 退出。
- **P7 文档与验收产物**：交付 [USER_GUIDE.md](USER_GUIDE.md)、[BUILD_AND_DEV.md](BUILD_AND_DEV.md)、[COURSE_MAINTENANCE.md](COURSE_MAINTENANCE.md)、[CHANGELOG.md](CHANGELOG.md)、[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) 与 32 项矩阵验收报告 [archive/P7_ACCEPTANCE_REPORT.md](archive/P7_ACCEPTANCE_REPORT.md)，刷新 `324` 条第三方许可调查。

### P7 整合后全量实测结果（2026-11-17 历史实测基线）

| 层 | 命令 | 结果 |
|---|---|---|
| 前端构建与类型检查 | `npm.cmd run build`（`tsc --noEmit && vite build`） | **通过**（`2.39s`） |
| Rust 离线单测 | `cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | **1 passed**（`windows_credential_roundtrip`，`0.02s`） |
| npm 安全审计 | `npm.cmd audit --json` | **0 vulnerabilities** |
| Python 全量回归（P0–P7 + Chromium） | `PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"` `.venv\Scripts\python.exe -m pytest -q --junitxml=artifacts/reports/p7-tests.xml` | **468 passed, 1 skipped**（`188.50s`；skipped 为仅打包 exe 用例） |
| P1 / P2-E / P3 / P6 / P7 历史无窗口 UI 验证 | `scripts/archive/` 下历史阶段脚本（`verify-p1-ui.py` 等 5 项） | **5 项全部通过**（`artifacts/reports/p7-ui-report.json`、`artifacts/screenshots/p7-ui-view.png`，`page_errors=[]`） |
| Windows Sidecar + Tauri NSIS 完整构建 | `scripts/build-windows.ps1` | **通过**（历史 P7 包已归档于 `artifacts/releases/archive/`，`279.27 MiB`，SHA-256 `9f14d63d030f9bbf0b60bba7c591c845f477ab073d5f169fc6fdb54657617a79`） |
| 随包 `fla-agent.exe` 分层与冒烟测试 | `FLA_TEST_SIDECAR=...fla-agent.exe` 运行 `pytest -q tests/test_stdio.py tests/test_p1_stdio.py` 与 `scripts/verify-packaged-sidecar.py` | **3 passed（14.03s）** + 随包正常/降级冒烟通过（`artifacts/reports/p7-packaged-smoke.json`、`artifacts/releases/archive/p7-release-manifest.json`） |

> 仍待外部环境人工验收：独立干净 Windows 机器（无开发工具/缺 WebView2）安装升级卸载实测、真实云端大模型 API 全 10 章联调、原生窗口与物理中文 IME 操作、以及安装包数字签名。

## P7+ 工作台重构、交互升级与全量治理（2026-11-17 ~ 2026-11-18）

在初版 P7 基线之后，项目完成了面向一线教学使用体验的 IDE 级工作台重构、多轮对话与 Diff 审查升级、高分屏窗口/图标打磨，以及全仓目录与文档治理：

1. **三栏一体化 IDE 工作台重构（提交 `cb7d373`）**：
   - 新增 `apps/desktop/src/explorer.tsx`（可折叠项目树、分页、外置编辑器/资源管理器联动与沙盒入口）、`apps/desktop/src/role_icons.tsx`（13 个专属 SVG 角色头像与主题色板）、`apps/desktop/src/types.ts`、`apps/desktop/src/errors.ts`，移除旧版独立课程标签视图，形成「左栏资源管理器 + 中栏 Monaco/本地实时预览/内置项目终端 + 右栏多角色 AI 协同与记录画像」三栏可拖拽布局。
   - 新增 `services/agent/app/curriculum.py`（`ensure_builtin_curriculum` / `curriculum.bootstrap`），启动即静默装配并索引 `frontend.builtin@0.3.1-workbench.<内容指纹>`（整合 `p4_policies.py`、`p5_policies.py`、`p6_release.py` 全十章策略与 13 角色目录），并提供 `P01–P13` 互不叠加的独立项目沙盒（`curriculum.open_sandbox`、`curriculum.init_starter`）及 `project.close`。
   - 上线每项目独立端口静态预览服务 `LivePreviewServer`（`preview.live`，同源 `localStorage` 隔离 + 轻量目录指纹热刷新 + 多视口切换）与外部工具集成（`workspace.tools.get`/`save`、`workspace.open_external`）。
   - 上线第 1 章 `git.setup` 一键部署（仓库初始化、身份配置、`.gitignore`、`docs/learning-log.md` 与首次提交；无 Git 时保留模板生成并降级本地快照）及受控非交互项目终端 `terminal.exec`（锁定当前项目目录，30s 超时）。
   - 允许本机回环地址（`127.0.0.1`、`localhost`、`[::1]`）以 `http://` 连接本地模型网关（`providers.py`、`runtime/model.py`、`main.rs`），远程地址仍强制 HTTPS；顶栏新增无边框窗口控制（`window_control`）与系统/亮色/暗色三态主题切换。JSONL v1 后端受控方法扩充至 **73 项**（`request.schema.json` 与 `app/main.py` 对齐，Rust `agent_request` 开放 **71 项**）。
2. **13 角色图谱大卡片分页（提交 `bc3eacd`）**：
   - 放大「13 位专业智能体角色图谱」弹窗卡片尺寸并调整为每页展示 **9 张**角色卡片，支持全部 / 1–10 章主责 / 跨章协同筛选与一键切换。
3. **双栏红蓝 Diff 视图与默认连续多轮对话上下文（提交 `847c503`）**：
   - 重写 `DiffViewer`（`apps/desktop/src/main.tsx` + `style.css`）：左栏展示原代码只读编辑器、右栏展示红删蓝增 Monaco Diff 并同步滚动，统一覆盖 AI 提案审查、快照对比恢复与外部文件冲突；后端 `TaskService._diff_project` 与 `Workspace.diff` 同步返回完整 `before`/`after` 原文。
   - 移除可选对话开关，改为默认在 `TaskService.load_context`（`_recent_conversation_context`）与 `agent.tsx` 自动衔接同一项目最近最多 6 轮对话上下文，点击「新对话」提交 `fresh_conversation="1"` 即可清零开启新会话。
4. **Tauri 高分屏工作区自适应与亮色应用图标（最新工作区更新）**：
   - `apps/desktop/src-tauri/tauri.conf.json` 将默认窗口调整为 `1200×700`（最小 `900×600`、`center: true`），并在 `apps/desktop/src-tauri/src/main.rs` 新增 `fit_main_window` 与 `compute_work_area_bounds`，按显示器 `work_area` 与 DPI 缩放留边钳位，防止高缩放屏底部被任务栏遮挡（附 `work_area_centers_and_fits_above_taskbar_on_1280x800_hidpi` 与 `work_area_clamps_tall_window_on_1080p_150pct` Rust 单测，及 `test_desktop_window_workarea_defaults_and_light_icon_config` 校验）。
   - 新增并配置 `32x32.png`、`128x128.png`、`128x128@2x.png` 与多尺寸亮色 `icon.ico`（同步配置 `bundle.windows.nsis.installerIcon`）。
5. **目录整理、统一 E2E 脚本与文档体系重构**：
   - 新建统一架构契约文档 [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md)，补全 ADR-003/ADR-004（[DECISIONS.md](DECISIONS.md)）与其余活跃文档。
   - 12 份 P0–P7 历史阶段文档归档至 `docs/archive/`（含 `docs/archive/README.md`），8 份旧 UI/证据脚本归档至 `scripts/archive/`，并由统一无窗口三栏工作台 E2E 脚本 `scripts/verify-workbench-ui.py` 取代旧阶段 UI 脚本；`artifacts/` 整理为根目录最新安装工件 + `releases/archive/`、`reports/`、`screenshots/` 三类子目录，清理根目录下遗留 `.pytest-*` 临时目录与构建日志。


6. **去除模式选择、全项目答疑卡片与四项功能真实差异（`5c5f9c8`）及方案 A 正交收口（最新提交）**：
   - 前端（`apps/desktop/src/agent.tsx`、`main.tsx`、`style.css`、`types.ts`）移除无实际差异的「模式（协作/演示/审阅）」选择器与策略微调面板；
   - 按方案 A 彻底正交拆分卡片职责：`tutor`（`全项目答疑`）开放至第 1–10 章全部项目（`P01–P13`）并专职负责教学答疑（`explain`，不再重复挂 `诊断 / 生成 / 设计` 按钮）；其余 12 张业务卡片各自提供 **「诊断 / 生成 / 设计」** 三个可选功能（在业务卡片未手动选功能而直接提问概念时自动转入 `tutor + explain`），且在 `当前响应` 面板区分渲染「全项目教学答疑」（含原理讲解、核心要点、可复制/实操示例与下一步建议）、「代码与环境诊断报告」与「架构与设计方案」；
   - 后端（`services/agent/app/roles/schemas.py`、`__init__.py`、`p4_roles.py`、`p5_roles.py`、`p6_roles.py`、`prompts.py`、`runtime/graph.py`、`runtime/service.py`、`curriculum.py`）新增 `explain` 意图与 `ExplainAnswer` 严格契约并将 `"explain_answer"` 唯一收敛归属 `tutor`；`retrieve` 优先结合 `student_request` 检索全教材，`load_context` 对纯概念答疑不强行注入空白模板摘录，`build_messages` 将学生提问置顶，且从只读业务卡片触发「生成」时保留原卡片视角并委派章节授权写角色经 AST 裁决执行。
   - **本轮全量验证与最新安装包重打结果（2026-11-19）**：

| 验证层级 | 命令 / 工具链 | 实测结果 | 产物证据 |
|---|---|---|---|
| 前端构建与类型检查 | `npm.cmd run build`（`tsc --noEmit && vite build`） | **通过**（`2.36s`） | `apps/desktop/dist/` |
| Rust 离线单测 | `cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | **3 passed, 0 failed**（`0.02s`） | — |
| Python 源码全量回归 | `pytest -q`（含 `tests/test_workbench_rearchitecture.py` 方案 A 角色正交与四意图差异校验） | **486 passed, 1 skipped**（`264.67s`；skipped 为仅随包 exe 用例） | — |
| 三栏工作台无窗口 UI E2E | `scripts/verify-workbench-ui.py` | **通过**（`status: "pass"`，含无模式选择、全项目答疑专职卡片及业务卡片三功能切换，`1200×700`/`900×600` 零溢出零裁剪，`page_errors: []`） | `artifacts/reports/workbench-ui-report.json`、`artifacts/screenshots/workbench-ui-view.png` |
| Windows 完整重打包 | `scripts/build-windows.ps1` | **通过**（`279.36 MiB`，SHA-256 `56410cf2940697bef0a9b27d2e5d63ccd99c6d229dfb1010106b69d919c02fc0`） | `artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`、`artifacts/SHA256SUMS.txt` |
| 随包 `fla-agent.exe` 分层与冒烟 | `FLA_TEST_SIDECAR=...fla-agent.exe` 运行 `pytest -q tests/test_stdio.py tests/test_p1_stdio.py` 与 `scripts/verify-packaged-sidecar.py` | **3 passed**（`24.00s`）+ 正常（Chromium `159.0.8154.6`）/ 降级（`BROWSER_UNAVAILABLE`）冒烟通过 | `artifacts/reports/p7-packaged-smoke.json`、`artifacts/screenshots/p1-packaged-project-preview.png` |

7. **即插即用项目初始文件夹 `courses/starters/P01..P13` 与随包分发（最新提交）**：
   - 新增统一项目初始文件夹 `courses/starters/P01/`–`P13/` 及 [courses/starters/README.md](../courses/starters/README.md)，集中存放全部 13 个章末项目的初始文件（保留 `courses/frontend/package/` 原稿目录不变）；
   - `services/agent/app/curriculum.py` 新增 `resolve_starters_root()` 与 `_scan_starter_dir()`，在内置课程装配及每次 `curriculum.open_sandbox` / `curriculum.init_starter` 载入/重置沙盒时**实时递归扫描**对应项目目录内的所有合法扩展名文件热生效（自动过滤隐藏文件与非法扩展名，并自动补齐 `P08 reduced-motion.css`、`P10 bridge.js`、`P12 vendor/bootstrap/bootstrap.min.css` 只读受保护模板），无需手工修改 `assignment.json` 或重算 `manifest.json` 哈希；
   - `scripts/package-sidecar.ps1` 同步将 `courses/starters/` 与 `courses/frontend/package/` 打入安装包 `resources/agent/`，保证安装版同样内置完整 13 个项目初始目录；
   - **本轮全量验证与最新安装包重打结果（2026-11-19）**：

| 验证层级 | 命令 / 工具链 | 实测结果 | 产物证据 |
|---|---|---|---|
| 前端构建与类型检查 | `npm.cmd run build`（`tsc --noEmit && vite build`） | **通过**（`2.09s`） | `apps/desktop/dist/` |
| Rust 离线单测 | `cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | **3 passed, 0 failed**（`0.02s`） | — |
| Python 源码全量回归 | `pytest -q`（含 `test_live_starters_directory_auto_discovery_and_hot_reload`） | **487 passed, 1 skipped**（`250.79s`；skipped 为仅随包 exe 用例） | — |
| 三栏工作台无窗口 UI E2E | `scripts/verify-workbench-ui.py` | **通过**（`status: "pass"`，`1200×700`/`900×600` 零溢出零裁剪，`page_errors: []`） | `artifacts/reports/workbench-ui-report.json`、`artifacts/screenshots/workbench-ui-view.png` |
| Windows 完整重打包 | `scripts/build-windows.ps1` | **通过**（`301.85 MiB`，SHA-256 `c736bd8382232b4053036eedef688e800b73fb60879036e85cce2a33a38e1fda`） | `artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`、`artifacts/SHA256SUMS.txt` |
| 随包 `fla-agent.exe` 分层与冒烟 | `FLA_TEST_SIDECAR=...fla-agent.exe` 运行 `pytest -q tests/test_stdio.py tests/test_p1_stdio.py` 与 `scripts/verify-packaged-sidecar.py` | **3 passed**（`36.18s`）+ 正常（Chromium `159.0.8154.6`）/ 降级（`BROWSER_UNAVAILABLE`）冒烟通过 | `artifacts/reports/p7-packaged-smoke.json`、`artifacts/screenshots/p1-packaged-project-preview.png` |

   > 外部环境人工验收项（独立干净 Windows 虚拟机/缺失 WebView2 实测、真实云端大模型 API 全 10 章联调、原生窗口与物理中文 IME 操作、安装包代码签名）仍待后续实机验证。

2026-11-22：素材管家接入网关生图，支持预览后确认导入、项目版本冲突检查和生成来源记录，SQLite升级到v8。已验证本机网关及打包后台的真实生成和导入；生图面板的原生桌面点击流程仍待人工体验。
