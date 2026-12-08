# 技术决策记录

## ADR-001 — P0 Windows技术基线（2026-11-16）

状态：实现与实测中；P0不等于完整产品发布。（历史阶段记录；后续能力已由 ADR-002 至 ADR-004 持续演进，现行系统契约见 [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md)。）

采用用户已确认的Tauri 2 + React + TypeScript、Python + LangGraph、SQLite文本检索、Monaco及Playwright独立Chromium。学生HTML永不装入Tauri WebView；可信工作台仅接收截图。Python是后续课程权限权威，Rust再检查协议形状、方法白名单和启动来源，不向UI提供shell、文件系统或任意进程接口。

### 已锁定基线

| 组件 | 版本 | 依据/说明 |
|---|---|---|
| Python | 3.13.18 | uv项目局部下载，避免改变系统3.15；`.python-version` |
| Rust | 1.99.1 MSVC | 复用Readest既有编译器，不修改Readest；`rust-toolchain.toml` |
| Node | 24.22.1 | 复用已有Node用于开发/构建，成品无需Node |
| Tauri / tauri-build | 2.12.6 / 2.7.5 | crates.io、Cargo.lock |
| React / TypeScript / Vite | 19.3.1 / 7.0.2 / 8.3.8 | npm package-lock.json |
| Monaco | 0.57.0 | ESM本地worker，使用当前公开exports路径 |
| DOMPurify | 3.4.18 | Monaco原依赖3.4.15存在审计告警，显式覆盖已修复版本 |
| LangGraph / Pydantic | 1.2.22 / 2.14.3 | uv.lock与有hash的requirements.lock |
| Playwright / Chromium | 1.65.2 / 159.0.8154.6 (v1255) | 下载相配浏览器，完整包随安装分发 |
| HTML / CSS / JS | html5lib 1.1 / tinycss2 1.5.1 / esprima 4.0.1 | AST解析；未知语法保守阻断 |
| Python打包 | PyInstaller 6.22.3 one-folder | 已真实生成并运行exe；`_internal`目录须完整同行 |

工具链只供构建。依赖版本来自官方注册表并通过本机安装、编译和实测，不假设“最新版必然兼容”。包体不为追求小体积改用日常浏览器，也不复用用户浏览器配置。

### 协议与生命周期

UTF-8 JSONL v1、2MiB单行限制、请求ID唯一、最多8个后台任务；方法和参数分别由Rust与Python检查。握手版本不符时Rust不开放其他方法。`probe.cancel`取消异步任务并让迟到结果失效；退出取消所有活动请求。Rust将sidecar加入KILL_ON_JOB_CLOSE的Windows Job；每个预览另有嵌套Job，超时或取消关闭Python预览worker、Playwright Node driver和Chromium整棵树。此机制是进程生命周期控制，并非声称Python处于OS安全沙箱。

### 浏览器隔离

独立Chromium、新context、临时loopback随机端口，仅服务内存中当前HTML，严格Host/路径校验；无控制API、任意文件读取或任意URL RPC。阻断非本地授权请求、WebSocket、service worker、下载、弹窗、权限请求；增加CSP、禁QUIC及非代理WebRTC UDP。P0检查localStorage在刷新和显式storage_state恢复时保持、全新context为空。P1/P5仍需实现按project_id持久化和测试存储分离，不能把本探针称为完整项目持久化。

### 解析器可行性和限制

HTML/CSS/JS均解析语法结构，不用正则代替语法解析。P0只验证审阅过的小子集，含允许正例及别名、动态属性、eval、CSS转义、url/import、内联脚本等阻断样本。esprima 4.0.1不覆盖可选链、模块及部分新JS；未知语法阻断，不退回关键词扫描。P2/P5须基于教材正文扩展显式AST规则与正例，相关自动写入在覆盖完成前保持关闭。

### 中文检索

SQLite FTS5默认unicode token无法召回连续中文字符串中的子词。选择NFKC规范化汉字bigram加英文/CSS标识符保留，索引版本`han-bigram-identifier-v1`。SQL先按knowledge_id过滤再排序；不存在资料返回空。P0样例为人工夹具，非教材。P2须用每章5条以上、总计50条的人工标注集验收Recall@5；目前不声明达到90%。未采用embedding。

### 模型及密钥

兼容Chat Completions HTTPS接口；可请求原生JSON Schema，也支持受控JSON文本并经严格Pydantic校验，格式错误限次修正；认证失败停止。P0使用httpx离线传输夹具，明确`real_api_verified=false`。无真实密钥，真实API联调未完成。UI无密钥配置入口；安全存储与Windows凭据接入在P1实现，不能将当前样机称为已具备密钥管理。

### 后续强制门槛

阶段/节点动态工具白名单且执行层二次检查；单次确认票据绑定产物hash、base revision与授权作用域；重复无进展工具调用熔断；上下文、日志及导出做敏感信息检查。P0只开放无项目写入的探针，尚无应用票据、教材写入或模型可调用副作用；完整机制在P1/P3实现并测试，不能只写进提示词。

### 官方依据

- [Tauri sidecar](https://v2.tauri.app/develop/sidecar/) 与 [prerequisites](https://v2.tauri.app/start/prerequisites/)
- [uv安装Python](https://docs.astral.sh/uv/guides/install-python/)
- [Playwright browsers](https://playwright.dev/python/docs/browsers) 与 [isolation](https://playwright.dev/python/docs/browser-contexts)
- [SQLite FTS5](https://www.sqlite.org/fts5.html)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [PyInstaller license](https://pyinstaller.org/en/stable/license.html)
- 实际版本：PyPI JSON、npm registry与crates.io API元数据；精确传递依赖以提交锁文件为准。

安装包采用NSIS zlib压缩：保留完整隔离运行时，缩短本机重构建时间；实际体积与校验记录在兼容性报告。

显式关闭继承自开发环境的LangSmith/LangChain tracing开关；课程上下文不因用户终端已有追踪变量而自动上传。


## ADR-002 — P1本地工作台（2026-11-17）

> 历史状态注记：本节记录 0.2.0 本地工作台基线决策；工作台后续已在 `0.3.0`（ADR-003 与 ADR-004）升级为三栏 IDE 工作台并接通全十章智能体。

版本0.2.0沿用P0框架与局部工具链。新增rfd 0.18.0原生路径选择、uuid 1.29.2随机授权票据；精确传递版本以Cargo.lock为准。没有安装全局开发依赖，没有替换主技术栈。

项目权限先经Rust交互选择票据，再经Python本机路径/真实路径/目录联接/设备名检查。业务数据与项目分离，SQLite schema v2在迁移前备份。内容地址快照与Git独立；保存冲突不覆盖，prepared事务中断后回滚，出现未知外部修改时保留文件并标blocked。

API密钥由Rust使用Windows Credential Manager保存；没有从UI读回密钥的命令。Python只在用户点击探测时经拥有stdin的Rust临时收到密钥，数据库仅存非敏感引用。依据：[Microsoft CredWriteW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew)。凭据读写删除已做本机随机条目原生单测；真实服务未联调。

工作台Tauri capability仅允许接收自身事件，不提供shell/filesystem/http插件权限。自定义命令再做白名单与参数检查；参见[Tauri capabilities](https://v2.tauri.app/security/capabilities/)。静态服务只服务当前内存revision，无控制API，按项目导入导出localStorage状态，验证context不污染真实状态。

测试层明确分开：真实Python进程/文件/SQLite/Chromium、Rust系统凭据单测、头无React/Monaco闭环（原生选择器与凭据桥为替身）、构建打包。遵照用户停止Computer Use要求，P1不运行桌面输入或安装，不能把这些测试称为原生GUI端到端。


## ADR-003 — P2–P7 课程包契约、17 节点受控智能体、AST 分章裁决与公平归因记忆（2026-11-17）

状态：已实现并通过离线集成、隔离 Chromium 及随包 `fla-agent.exe` 验证（版本 `0.3.0`）；仍待外部干净 Windows 环境、真实云端 API、物理中文 IME 与代码签名人工验收。

### 决策要点

1. **纯数据课程包与独立提取/检索（P2）**：
   - 课程包采用 `schema_version = 1` 纯目录包（`services/agent/app/course_schema.py`、`courses.py`），导入时全量校验 SHA-256 `file_hashes`、路径安全性与先修拓扑无环，绝不解压或执行包内任何代码；数据库 `policy_approval` 固定保持 `not_approved`，与包内 `review_state` 彻底解耦。
   - 文本提取器（`EXTRACTOR_VERSION="structured-text-v2"`）使用纯标准库解析 DOCX/PDF 文本层及 `html5lib` 解析 HTML，过滤 `w:del`/`w:moveFrom` 修订并保留真实行/段/表/页定位；中文检索采用 SQLite FTS5 `han-bigram-identifier-v1`（SQLite v5），在 SQL 层按已学及先修完成状态先过滤再排序。
2. **17 节点确定性 LangGraph 编排内核（P3）**：
   - 将受控任务编排固定为 17 个只读/校验/暂存/应用节点（`load_context` → … → `finish`，见 [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md) 第 5 节），图路由只读结构化状态字段，模型自由文本无法跳过任何 `validate_*` 节点。
   - 强制硬预算（单 run 至多 `12` 次模型调用、`30` 次工具调用、`2` 轮自修复、`64` 步、活跃时长 `900s`，等待学生选择/应用时冻结计时）、提案先入 `proposals` staging 经 HMAC `confirm_token` 二次确认再走 `Workspace.mutate` 幂等写入，进程崩溃后 `checkpoint.recover` 仅收敛状态而不重放未提交副作用（SQLite v6）。
3. **AST 分章裁决、C17 矛盾裁决与 POL-03 反绕过（P3–P5）**：
   - 策略经 `compile_policy` 编译为不可变 `CompiledPolicy` 与 `canonical_hash`，`html5lib`/`tinycss2`/`esprima` 执行严格语法树裁决：空规则与 `unknown` 状态均等效阻断（fail-closed）；`judge_html` 显式传入 `css_rules`，不使用全局策略登记表以避免并发串策略。
   - 裁决第 3 章教材矛盾 C17（13 个示例的 `.sample { min-height: 32px; display: flow-root; }` 与正文 3.8 四值冲突）：严格保留 `display` 四值且不放宽策略，剥离脚手架正例 18/18 通过，原样文件固化为回归测试（详见 [archive/P3_CH03_CORPUS.md](archive/P3_CH03_CORPUS.md)）。
   - 第 6–9 章升级 `policy/js.py` 保留标识符大小写并落实 `POL-03` 硬黑名单与别名/计算属性污点反绕过；所有生成 JS 用例（`logic.run_cases`）、三档视口检查（`preview.responsive`）与存储隔离验证（`preview.storage_verify`）均在嵌套 `WindowsJob` 包裹的独立 Chromium `--p5-worker` 中执行，绝不交由 Node 运行。
4. **公平归因学习记忆与第 10 章发布边界（P6）**：
   - SQLite v7 引入 `profiles`、`learning_evidence`、`memory_candidates` 与 `learning_state`（`app/memory.py`）：`MEM-01` 禁止将 `agent`/`environment`/`template` 错误归因给学生；`MEM-02` 规定 `full_generation` 成功最高记为 `with_hint`；`MEM-03` 在删除/清空时同步抹除 `runs.result` 中的 `context.memory_hints` 缓存防复活。
   - 第 10 章（`app/p6_release.py`）提供全站断链/外链/敏感凭据/许可检查与净静态导出，`AssetSearch.search`、`ImageGenerate.generate`、`Deployment.publish` 在未接通外部服务时诚实返回 `not_configured`（`REL-01`/`REL-02`）。
5. **Windows 交付与降级加固（P7）**：
   - 统一版本至 `0.3.0`，补充浏览器缺失/损坏的 `BROWSER_UNAVAILABLE` 结构化中文降级（非浏览器功能保持可用）、数据库迁移失败自动关闭句柄并支持 `Database.restore_backup` 回滚、sidecar 启动失败容错记录、WCAG 键盘焦点与 150%+ 缩放兼容，以及 `324` 条第三方许可调查（[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)）。


## ADR-004 — 三栏 IDE 工作台重构、本地实时预览、受控项目终端、双栏红蓝 Diff 与高分屏工作区自适应（2026-11-17 ~ 2026-11-18）

状态：已实现并完成前端构建与后端测试（提交 `cb7d373`、`bc3eacd`、`847c503` 及高分屏/图标未提交增量）；待最终统一回归与 E2E 收口验证。

### 背景与动机

初版 P7 工作台沿用「项目工作台 / 课程体系 / 学习记忆与发布」多标签分屏与独立静态截图，存在三项体验摩擦：学生需要在标签页间频繁切换、第 1 章缺乏原生 Git 一键部署与项目内命令实操闭环、代码差异仅以原始文本展示而缺少对照视图。为此在保持原有零信任安全与 AST 裁决基线不变的前提下，将界面与辅助能力重构为一体化三栏 IDE 工作台。

### 决策要点

1. **三栏一体化 IDE 工作台与静默知识库装配（`cb7d373`）**：
   - 移除独立 `apps/desktop/src/course.tsx` 视图，将左侧项目树（`explorer.tsx`）、中央「代码编辑器 / 本地实时预览 / 底部项目终端」、右侧「多角色 AI 协同 + 记录与画像」（`agent.tsx` + `memory.tsx`）整合为可拖拽、比例持久化到 `localStorage` 的三栏工作台，配套 13 个专属 SVG 角色头像与色板（`role_icons.tsx`）。
   - 启动时静默执行 `curriculum.bootstrap`（`app/curriculum.py` `ensure_builtin_curriculum`），在不修改 `courses/frontend/package/` 原稿的前提下自动装配并索引 `frontend.builtin@0.3.1-workbench.<内容指纹>`（含 `p4_policies` / `p5_policies` / `p6_release` 完整第 1–10 章策略、`ROLE_CATALOG` 与 `P01–P13` 项目模板），并在 `<data_dir>/sandboxes/P01..P13` 中按项目互不叠加地提供独立沙盒（`curriculum.open_sandbox`）。
2. **按项目分端口的本地实时预览与外部工具联动（`cb7d373`）**：
   - 新增 `LivePreviewServer`（`preview.live`），为每个 `project_id` 启动独立 `127.0.0.1:<port>` 静态服务，保障各项目 `localStorage` 同源隔离并通过轻量目录指纹轮询实现保存/外部编辑/AI 应用后自动热刷新。
   - 新增 `workspace.tools.get`/`save` 与 `workspace.open_external`，支持在系统资源管理器、自定义外部编辑器（VS Code / Cursor / 记事本 / `.exe`）与外置浏览器中打开当前项目。
3. **第 1 章 `git.setup` 一键部署与受控项目终端（`cb7d373`）**：
   - 在 `git_assist.py` 中新增 `setup_git_environment`（`git.setup`）与 `exec_project_terminal`（`terminal.exec`）：仅在当前项目根目录（或无项目时 `<data_dir>/sandboxes`）非交互执行命令，禁止路径穿越与符号链接，单命令 `30s` 超时与 `32,000` 字符输出截断；缺失 Git 时依然生成 `.gitignore` 与 `docs/learning-log.md` 并降级为本地快照。
4. **本地回环模型网关 HTTP 支持与 13 角色图谱分页（`cb7d373` / `bc3eacd`）**：
   - `main.rs`（`provider_save_config`）与 `providers.py` / `runtime/model.py`（`is_allowed_provider_url`）仅对本机回环地址（`127.0.0.1`、`localhost`、`[::1]`）放行 `http://`（并显式关闭代理环境变量 `trust_env=False`），远程地址仍强制无凭据 `https://`。
   - `13 角色图谱` 弹窗改用大卡片 9 卡/页布局与分类筛选（全部 13 / 1–10 章主责 10 / 跨章协同 3），方便大二学生直观对比角色能力与红线。
5. **双栏红蓝 `DiffViewer` 与默认连续多轮对话上下文（`847c503`）**：
   - 移除可选的对话衔接开关；在 `TaskService.load_context` 与 `agent.tsx` 中默认携带最近最多 6 轮同项目历史问答摘要（支持「新对话」写入 `fresh_conversation="1"` 重置）。
   - `DiffViewer`（`main.tsx`）采用左栏只读原代码（Monaco `IStandaloneCodeEditor`）+ 右栏差异视图（Monaco `IStandaloneDiffEditor`，红删蓝增统一语义令牌 `--diff-del-*` / `--diff-add-*`）并保持垂直滚动同步；`TaskService._diff_project` 与 `Workspace.diff` 同步返回完整 `before` / `after` 字段，统一服务 AI 提案审查、快照恢复与外部文件冲突对比。
6. **无边框主题标题栏、HiDPI 工作区窗口自适应与亮色图标体系**：
   - 顶栏集成无边框窗口控制（`window_control`）及「系统 / 亮色 / 暗色」三态主题切换（同步更新 Monaco `fla-light`/`fla-dark` 与原生窗口主题）。
   - `tauri.conf.json` 默认窗口设为 `1200×700`（最小 `900×600`、`center: true`），并在 `main.rs` 新增 `fit_main_window` / `compute_work_area_bounds` 按显示器 `work_area` 与 DPI 缩放留边钳位，避免 150%–200% 高分屏下溢出任务栏；同步配置多尺寸亮色应用图标与安装包图标（`32x32.png`、`128x128.png`、`128x128@2x.png`、`icon.ico`）。

## ADR-005 — 交互式终端不设目录沙盒，智能体仅走受控路径（2026-11-20）

**背景**：`5d913a8` 引入基于 ConPTY 的多标签交互终端（`terminal.rs`），与此前锁定项目根目录的 `terminal.exec` 并存。

**决策**：
1. 交互终端是学生本人手动操作的系统终端，**不做目录锁定、命令白名单或超时**，以保证 `npm create`、全局安装、上级目录引用、本机工具链等正常前端开发；
2. **智能体不得使用交互终端**：`terminal_create`/`terminal_write`/`terminal_resize`/`terminal_close` 仅为前端调用的 Tauri 命令，不得加入 Python sidecar 方法表（`METHODS`/`WORKBENCH_METHODS`）或以会话 ID 形式暴露给智能体；
3. 智能体侧的命令执行只允许 `terminal.exec` / `git.setup`（项目根锁定、非交互、30 秒超时），文件修改仍须经 AST 裁决与人工 Diff 确认；
4. UI 在终端栏常驻提示“系统终端 · AI 不会在此执行命令”。

**后果**：安全边界位于智能体一侧而非终端；如需面向教学部署收紧，可另行增加“限制在项目根目录”的可选开关（未实现）。

