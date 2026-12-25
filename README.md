# astep-agent

**分阶约束·渐进引导：多智能体协同的前端开发智能助学环境**

版本：`v0.3.0` · 仓库：[`praxpur/AStep-Agent`](https://github.com/praxpur/AStep-Agent)

**astep-agent** 是面向《Web 前端开发》十章十三项目教学与自学的智能助学工作台。它基于 **Tauri 2 + React 19 + Monaco Editor** 与 **Python 3.13 + LangGraph + SQLite FTS5 + 隔离 Playwright Chromium** 构建，既支持**在线网页版**即开即用，也提供**离线优先的 Windows 桌面版**。

学生提问后，AI 助教默认先给出只读答疑、诊断或设计建议；确需改动时再由学生决定是否生成代码提案，并在**红蓝双栏 Diff** 视图中逐项/按最小关联块接受或拒绝。经后端重组并通过当前章节 **AST 规则二次复核** 后，系统才会先保存安全快照再原子落盘。

---

## 快速入口

| 入口 | 地址与说明 |
|---|---|
| **项目官网** | [https://astep-agent.cn/](https://astep-agent.cn/) — 项目介绍、架构概览与在线演示 |
| **在线网页工作台** | [https://astep-agent.cn/workbench/](https://astep-agent.cn/workbench/) — 无需登录，浏览器打开即获得独立隔离工作区 |
| **Windows 桌面版安装包 (`v0.3.0`)** | [GitHub Releases v0.3.0](https://github.com/praxpur/AStep-Agent/releases/tag/v0.3.0) — 下载 `FrontendLearningAgent-0.3.0-x64-setup.exe`（附 `SHA256SUMS.txt` 校验） |
| **开源仓库** | [https://github.com/praxpur/AStep-Agent](https://github.com/praxpur/AStep-Agent) |

> **离线可用**：即使未配置大模型 API、未安装 Git 或处于断网环境，本机项目管理、Monaco 编辑、实时预览、快照对比恢复、多媒体导入、第 10 章全站检查与静态站点导出均可完整使用。

### 网页版 vs Windows 桌面版

| 能力维度 | 在线网页版（`apps/web`） | Windows 桌面版（`apps/desktop`） |
|---|---|---|
| **启动方式** | 浏览器打开即用，无需安装 | 安装 `v0.3.0` NSIS 安装包（内置 Python 3.13 与独立 Chromium） |
| **工作区与存储** | 每浏览器独立 `astep_session` Cookie 工作区，存服务端持久化卷（刷新与服务重启保留；换浏览器或无痕窗口为新工作区） | 全部项目文件保存在学生自选的本机目录，支持自定义沙盒目录 |
| **项目导入与导出** | 目录上传（`webkitdirectory`）导入已有项目、单文件上传素材、ZIP 打包下载导出 | 打开/新建/派生本地目录、导入多媒体素材、导出纯净静态站点目录 |
| **实时预览** | 受限 `iframe` 沙盒预览（允许脚本与同源静态素材，隔离外部网络） | 独立 `127.0.0.1:<port>` 本地回环预览服务（支持热刷新与同源 `localStorage` 隔离） |
| **外部工具联动** | 不适用（浏览器环境无法直接唤起本机软件） | 联动 VS Code / Cursor / Notepad / 自定义编辑器与外置浏览器，自动检测外部修改冲突 |
| **项目终端** | 受控项目终端：支持 `pwd`、`ls`/`dir`、`cd`、`clear`/`cls` 及 `git status`/`log --oneline`/`diff`/`add .`/`commit -m` | 真实交互式多标签 PowerShell / CMD（Windows ConPTY）+ 受控 `git.setup` 一键部署 |
| **API 密钥存储** | 每人独立保存在各自工作区的 `provider_secrets.json`（权限 `0600`） | 仅由 Rust 主进程存入 **Windows 凭据管理器**，运行时内存注入 |

---

## 如何使用（详细操作指南）

### 1. 首次进入与三栏工作台布局

工作台采用左、中、右三栏可调布局（所有分隔条均支持拖拽、双击复位及聚焦后 `←`/`→` 微调）：

- **左栏（资源管理器 / 版本管理）**：管理项目新建、打开/上传、派生、文件树、多媒体素材导入与 Git 状态/提交视图。
- **中栏（Monaco 编辑器 + 实时预览）**：支持 `仅代码` / `代码+预览` / `全屏预览` 三种视图、`自适应` / `1280` / `768` / `375` 视口切换、`Ctrl+S` 保存（写前自动生成快照）及底部**项目终端**抽屉。
- **右栏（AI 助教与记录）**：切换 `P01–P13` 课程项目、打开 **13 角色图谱**，在 **「角色协同」** 中多轮提问与审阅代码提案，在 **「记录与画像」** 中查看历史运行、学习画像及第 10 章全站发布检查。
- **顶部工具栏**：主题切换（`系统` / `亮色` / `暗色`）、**「快照与导出」**、**「模型与系统设置」** 与状态提示。

### 2. 切换课程项目（`P01–P13`）

启动时系统会静默装配并索引第 1–10 章教材知识库与 `P01–P13` 独立作业沙盒，开箱即用：

- **自动打开沙盒**：直接在右栏顶部项目下拉框中选择 `P01–P13`，工作台即会**自动打开**对应项目的独立沙盒（已移除旧版手动载入按钮）。
- **安全保存与保留**：切换前如果当前文件有未保存修改，系统会自动保存该文件；各项目沙盒相互独立，原有修改会完整保留，不会被覆盖或清空（若当前项目因未知外部修改处于暂停写入状态，系统会保留草稿并提示先处理冲突）。
- **按需重置**：只有当前已处于对应沙盒时，工具栏才会显示 **「重置 Pxx 沙盒」** / **「重置Pxx」** 按钮；确认重置前系统会自动保存安全快照。
- **从角色图谱快速跳转**：打开 **「13角色图谱」** 后，可按「全部角色 (13)」/「1–10章主责 (10)」/「跨章协同 (3)」筛选，点击卡片上的 **「切至 Pxx 并使用」** 即可一键切换至对应项目沙盒并启用该角色。
- 只读教材模板（如 `P08` `reduced-motion.css`、`P10` `bridge.js`、`P12` `vendor/bootstrap/bootstrap.min.css`）自动加锁保护。

### 3. 新建、导入、派生与导出项目

- **桌面端**：
  - 点击 **「＋新建」** 在自选目录创建独立项目（初始 `index.html`、`styles.css`、`main.js`）；点击 **「打开」** 登记已有本地项目。
  - 点击 **「派生」** 可将当前项目派生为独立副本（如 `P11` 从 `P02` 派生、`P12` 从 `P08` 派生），原项目保持不变。
  - 点击 **「＋素材」** 导入图片、音视频或字体（严格校验文件魔数签名），并在「快照与导出」或第 10 章「全站发布」中导出纯净静态站点。
  - 点击 **「编辑器」** / **「目录」** 可联动外置编辑器（VS Code / Cursor / Notepad / 自定义程序）与资源管理器；后台自动检测外部修改冲突，支持双栏 Diff 对比或放弃草稿重载。
- **网页端**：
  - 支持通过浏览器目录选择上传（`webkitdirectory`）导入已有前端项目，或单文件上传导入素材。
  - 支持在「快照与导出」与第 10 章「全站发布」中将静态站点或发布包打包为 **ZIP 下载**（含 `SOURCE_MANIFEST.json`）。

### 4. 配置大模型 API（可选）

不配置 API 同样可以完整使用编辑器、实时预览、终端、快照与静态导出。如需启用 AI 助教：

1. 点击顶部 **「模型与系统设置」** → **「模型 API 设置」**。
2. 填写 OpenAI 兼容的 **API 地址**（远程接口必须使用无凭据 `https://`；**桌面端**另支持本机回环 `http://127.0.0.1` / `localhost` / `[::1]` 网关）、**模型 ID** 与 **API 密钥**。
3. 支持多模型配置切换、**「保存并启用」** / **「保存模型设置」** 与连通性探测（可随时取消探测）。
4. 密钥隔离保存：桌面端存入 **Windows 凭据管理器**；网页端按浏览器工作区独立保存至 `provider_secrets.json`（文件权限 `0600`），且密钥不会写回前端或导出产物。

### 5. AI 助教与红蓝双栏 Diff 审阅

- **13 位专业角色**：含 10 位章节主责角色（`环境助手` / `语义结构` / `视觉设计` / `布局专家` / `动效特效` / `程序逻辑` / `DOM 操控` / `交互开发` / `响应式` / `整合发布`）与 3 位跨章协同角色（`答疑导师` / `独立审查` / `素材助手`）。
- **渐进式协作流**：学生提问 → 助教结合教材与当前项目给出只读答疑、诊断或设计建议（支持流式输出、代码块复制折叠与已核对的源码行号跳转）→ 确需改码时由学生点击 **「按此方案生成代码」** → 后端生成受控提案。
- **AST 二次裁决与逐项 Diff**：提案基于 `html5lib` / `tinycss2` / `esprima` 执行章节 AST 白名单校验（fail-closed 阻断越界特性与绕过写法）。学生必须在**红蓝双栏 Diff** 视图中逐项接受或拒绝（存在依赖的片段按最小关联块统一确认）；后端按最终选择重组代码并**再次通过 AST 校验**后，才保存写前快照并原子落盘。

### 6. Git、项目终端、快照、学习画像与第 10 章发布

- **Git 与项目终端**：
  - 桌面端内置真实多标签 PowerShell / CMD（Windows ConPTY，关闭即回收进程树），并保留第 1 章 **「一键部署 Git 环境」**（生成 `.gitignore`、`docs/learning-log.md` 与首次提交；无 Git 时自动降级本地安全快照）。
  - 网页端提供受限项目终端，支持 `pwd`、`ls`/`dir`、`cd`、`clear`/`cls` 及 `git status`、`git log --oneline`、`git diff`、`git add .`、`git commit -m "消息"`，不向学生开放服务器系统 Shell。
- **快照与恢复**：每次保存或恢复前自动保存内容地址快照；在 **「快照与导出」** 中可通过双栏红蓝 Diff 对比并一键恢复。
- **四维学习画像**：按[概念理解、代码实现、调试验证、AI 协作与审查](docs/LEARNING_PROFILE.md)分开记录行为分，支持关闭与彻底清空，绝不写入导出的静态站点。
- **第 10 章全站发布检查**：自动校验 `index.html`、站内相对断链、外网引用、疑似敏感密钥与 `unknown` 许可素材，通过后导出不含个人画像与凭据的纯净站点。

---

## 核心技术架构

| 层次 | 关键技术与安全边界 |
|---|---|
| **前端工作台** | React 19 + TypeScript + Monaco Editor + Vite；桌面端基于 Tauri 2（无边框主题标题栏、高分屏工作区防遮挡自适应，默认 `1200×700`、最小 `900×600`） |
| **受控智能体后端** | Python 3.13 + LangGraph 17 节点确定性编排 + SQLite FTS5 中文知识检索 + `html5lib` / `tinycss2` / `esprima` AST 硬裁决 |
| **运行隔离** | 桌面端 Python sidecar 与无头 Playwright Chromium 均由 `WindowsJob` 托管进程树清理；学生预览页面与主工作台严格隔离 |

---

## 开发、测试、打包与自托管部署

前置版本：Python `3.13`（`.venv` 隔离）、Node.js `24`、Rust MSVC（仅桌面打包需要）与 Playwright Chromium。

### 1. 初始化依赖与前端构建

```powershell
uv sync --frozen
npm.cmd ci --ignore-scripts
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe -m playwright install chromium
npm.cmd run build
```

### 2. 分层自动化测试与工作台 UI 验证

```powershell
# Rust 离线单元测试（设置本机 RUSTUP_HOME / CARGO_HOME 后执行）
cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline

# Python 全量自动化测试（含隔离 Chromium 用例）
$env:CODEBUDDY_SAFE_DELETE_ENABLED = "0"
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider

# 三栏工作台无窗口端到端 UI 验证（需先完成 npm.cmd run build）
.\.venv\Scripts\python.exe scripts/verify-workbench-ui.py
```

### 3. 网页版构建与 Docker Compose 自托管部署

```bash
# 本地构建网页工作台前端
npm run build:web

# Docker Compose 一键部署（先按需编辑 .env 中的访问码与模型配置）
cp apps/web/deploy.env.example .env
docker compose up -d --build
docker compose ps
```

更多域名/HTTPS 反向代理、上传限制与环境变量说明见 [apps/web/README.md](apps/web/README.md)。

### 4. Windows 桌面安装包构建

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1 `
  -NodeDir "<path-to-node>" `
  -RustBin "<path-to-rust-bin>" `
  -RustupHome "<path-to-rustup>" `
  -CargoHome "$PWD\.tools\cargo" `
  -BuildTools "<path-to-vs-buildtools>"
```

构建产物输出至：

- 安装包：`artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`
- 校验和：`artifacts/SHA256SUMS.txt`

---

## 文档导航

| 文档 | 说明 |
|---|---|
| [apps/web/README.md](apps/web/README.md) | 网页工作台能力说明、本地源码运行与 Docker Compose 部署指南 |
| [apps/showcase/README.md](apps/showcase/README.md) | 项目官网展示站构建与静态部署 |
| [docs/README.md](docs/README.md) | 文档总索引 |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | 桌面端用户手册：安装、三栏工作台、预览、终端与 Git、13 角色协作、红蓝 Diff 与发布 |
| [docs/BUILD_AND_DEV.md](docs/BUILD_AND_DEV.md) | 开发环境、目录结构、分层测试、Windows 打包与 RPC 同步规范 |
| [docs/ARCHITECTURE_AND_CONTRACTS.md](docs/ARCHITECTURE_AND_CONTRACTS.md) | 系统架构、信任边界、Tauri IPC、JSONL v1 方法、SQLite 存储与 17 节点状态机 |
| [docs/AGENT_DESIGN_AND_ARCHITECTURE.md](docs/AGENT_DESIGN_AND_ARCHITECTURE.md) | 智能体系统专项说明：10+3 角色、四意图、AST 裁决引擎与 FTS5 知识检索 |
| [docs/COURSE_MAINTENANCE.md](docs/COURSE_MAINTENANCE.md) | 课程包格式（`courses/frontend/package`）、内置装配与初始沙盒维护说明 |
| [docs/LEARNING_PROFILE.md](docs/LEARNING_PROFILE.md) | 四维学习画像评分与证据归因说明 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 架构决策记录（ADR-001 至 ADR-005） |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | 版本变更记录（`0.1.0` → `0.2.0` → `0.3.0`） |
| [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | 已知技术边界与待外部干净机/真实云端 API 实测清单 |
| [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md) | Python / npm / Cargo / Chromium 第三方依赖与许可清单 |

## TODO LIST

[ ] 视频直接、文案
[ ] 测试题目
[ ] 代码规范
[ ] 美育
[ ] 非专业课
[ ] 智能体角色
[ ] 挑战者杯
[ ] 
