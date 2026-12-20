# 版本变更说明（Changelog）

## [未发布] — 2026-12-14 流式回答与源码定位（第二期）

- 桌面端在生成期间逐步展示答疑、设计与诊断正文，支持暂停跟随、回到最新内容与取消。修改提案仅预览摘要，完成校验后才展示操作入口。
- 诊断中已核对的文件行号可直接跳到 Monaco。编辑器按当前内容重新查找证据，高亮唯一匹配的片段。位置变化时报告新旧行号，未命中或有歧义时提示重新诊断。
- `task.status.stream_progress` 用结构化的 `answer` 替代原始 JSON 尾段 `preview`。工作台测试新增受控 SSE 分片、取消、全屏预览跳转、草稿重定位及失效证据场景。详见[用户指南](USER_GUIDE.md#53-角色协同与记录回溯)和[测试说明](BUILD_AND_DEV.md)。

## [未发布] — 2026-12-13 智能体回答排版（第一期）

- 答疑按结论、示例、解释和练习的顺序展示。诊断按问题组织已核对的源码、排查方法与建议。执行轨迹和调用统计收进「执行详情」。
- 正文支持 Markdown 标题、嵌套列表、引用、表格和行内代码。Markdown 围栏、独立示例与诊断证据共用代码块，支持明暗主题高亮、行号、换行、折叠及复制完整原文。
- `ExplainAnswer` 增加可选 `example_language`。未标注的旧示例按常见语法推断，未知语言仍可阅读和复制。模型返回的标签保留为文字，外链和远程图片不触发导航或加载。
- 工作台端到端测试增加明暗主题截图、窄侧栏、复制失败回退、诊断定位和只读展示验证。详见[阅读回答](USER_GUIDE.md#53-角色协同与记录回溯)及[构建与验证](BUILD_AND_DEV.md)。

## [0.3.1] — 2026-12-07（第三阶段第 3 批：课程检索打通、教材正文补齐与起始沙盒清理）

- **`ch03–ch10` 检索黑洞打通**：`services/agent/app/curriculum.py` 新增 `OUTLINE_TEACHING`（`ch03`–`ch10` 共 `34` 个单元的核心知识点／常见提问／易错点）与 `_write_teaching_sources()`，在 `_build_builtin_package()` 内生成 `sources/builtin.ch03.md` … `sources/builtin.ch10.md` 共 `8` 个内置来源，把 `outline_only` 单元升级为 `partial` 并按行区间建立 `source_refs`。实测内置包单元状态由 `available 26 / outline_only 34` 变为 `available 26 / partial 34`，`knowledge.query` 的 `allowed_units` 由 `26` 升至 `60`，`flex 弹性布局`、`keyframes 关键帧动画`、`localStorage 本地存储`、`@media 媒体查询` 等查询均命中对应章节单元。
- **索引切片归属与多版本主键修复**：`services/agent/app/course_index.py` 新增 `resolve_owner()` 与 `CourseIndex.source_refs()`，按定位器段落号精确匹配 → 行区间重叠 → 最近段落回退，把共享来源切片分派给真正引用它的单元（内置教学提要切片由“全部落到首个单元”改为分布在 `34` 个单元）；`unit_meta` 主键改为 `unit_meta:<installation_id>:<unit_id>`，同课程多版本并存不再触发 `UNIQUE constraint failed: index_chunks.chunk_id`；召回条件收紧为“已授权单元 或 已授权来源的未归属切片”，使进度门控对切片同样生效。
- **口语化检索评测扩充**：`tests/eval_search.py` 扩展至 `81` 组学生口语提问（覆盖 `ch01–ch10`）并新增首位精度断言（阈值 `0.8`）与前 5 章节命中率断言（阈值 `0.9`），实测前 5 章节命中率 `80/81 = 0.988`、首位命中率 `73/81 = 0.901`、`16` 组无关查询零召回，产物写入 `artifacts/reports/p3-eval-colloquial.json`；`tests/test_course_index.py` 新增多版本索引回归测试。
- **`courses/starters/P01..P13` 起始沙盒系统整治**：清除 `http-equiv`、`<style>`（越章 CSS）、`<iframe>`、`<marquee>`、`http:`/`mailto:` 外链、`@font-face` 断链字体、`overflow`/`overflow-wrap`/`float` 等越章属性与未开放的 `data-*` 属性；`P01/intrduction.txt` 更名为 `introduction.txt`；清理 `P04/css/libai-achievement.css` 错名空文件；`P07` 字体改为系统字体栈；`P01`、`P02`、`P04`、`P05`、`P06`、`P07` 的 `index.html` 入口由 `_scan_starter_dir()` 自动合成；媒体素材与第三方压缩库统一列入只读 `protected_files`。实测 `P01..P13` 全部非受保护文本文件在本章策略下 `100%` 通过 `judge_change_set`。
- **写范围与预览注入**：`ch01` 写范围新增 `*.html`（项目一需在第 1 章即可改写自己的页面）；`_inject_live_reload` 兼容 `css/*.css` 路径，为 `P04–P08`、`P12`、`P13` 的子目录样式表补齐预览用 `<link>`。
- **版本与缓存失效**：`BUILTIN_COURSE_VERSION` 由 `0.3.0-workbench` 升级为 `0.3.1-workbench.<内容指纹>`，`curriculum.builtin_content_fingerprint()` 对 `ch01–ch10` 策略、教材原稿 `manifest.json`、内置教学提要及起始素材目录（`_starters_signature()`）计算指纹，内容变化即自动换版并重建策略、单元状态与 FTS5 索引，旧工作区 SQLite 库不再被旧缓存锁死。
- **教学提要扩写与检索提要（第三批补强）**：`OUTLINE_TEACHING` 由每单元 3–7 条扩写到共 `36` 个单元、每单元 5–10 条，覆盖真实学生口语提问；新增 `ch02.4_1.images`、`ch02.6.tables` 两个**检索提要**单元（教材正文已存在的章节只追加提要来源、不改 `material_state`），并为每章生成「本章项目实践」段落。
- **切片归属补强**：新增 `match_by_title()` 与 `CourseIndex.title_index()`，对没有定位器的目录表格条目按标题文字找回所属单元；多候选仍无法定位时留空，不再把整本目录记到某个单元名下。
- **像素级渲染验证与修复**：安装 Playwright Chromium 后，用无头浏览器在 `375/768/1280` 三档宽度逐页比较整改前后的滚动宽度与坏图、控制台错误；据此回退了「给原本没有样式表链接的页面补 `<link>`」的错误改动（会激活教材里未启用的固定宽度 CSS），按章节策略逐条过滤后恢复了 `P05`/`P07`/`P13` 的内联样式（丢弃 `overflow-wrap` 等越章声明），并把 `P08` 的 `main{width:1200px}` 改为 `max-width` + `width:100%`（桌面端视觉不变、窄窗口溢出减少）。
- **常驻巡检脚本**：新增 `scripts/verify-starter-policies.py`（只读巡检 `P01–P13` 起始项目：装配内置课程 → 从 `course_assignments` 取章节与受保护声明 → 逐文件 `judge_change_set` → 核对媒体/`.min.` 压缩库/关键只读模板的保护契约；数据只落 `%TEMP%`，有问题逐条打印并以退出码 1 结束），并在 `scripts/README.md` 登记。
- **文档回写**：`docs/AUDIT_AND_ROADMAP.md` 标记第 3 批已完成并附实测数据，`docs/KNOWN_LIMITATIONS.md` 更新第 3–10 章正文边界、多版本索引说明与窄窗口溢出边界，`docs/COURSE_MAINTENANCE.md` 更新版本号语义，新增 `docs/PHASE3_M4_HANDOFF.md`（第三批任务书与执行记录）。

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
- SQLite v10 迁移新增学习行为证据的 `activity_type` 与 `score` 字段，画像评分改为依据学生学习行为，不再依赖内置做题；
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
