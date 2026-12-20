# astep-agent

**分阶约束·渐进引导：多智能体协同的前端开发智能助学环境**

版本：`v0.3.0` · 目标平台：Windows 10 / 11（x64）

**astep-agent** 是面向《Web 前端开发》十章十三项目教学与自学的离线优先桌面工作台。学生围绕任务提问后，助教默认先给出只读答疑、诊断或设计建议，仅在确需改动时附带具体修改方案，由学生自主决定是否生成代码提案；提案需在红蓝双栏 Diff 视图中逐项接受或拒绝，经后端重组并通过当前章节 AST 规则二次复核后才安全写入。软件基于 **Tauri 2 + React 19 + Monaco Editor** 与 **Python 3.13 + LangGraph + SQLite FTS5 + 隔离 Playwright Chromium** 构建，所有项目文件均保存在本机目录，学生页面代码在独立预览环境中运行。

> **离线与无外部条件可用性**：即使未配置大模型 API、未安装 Git、或处于完全断网环境，本机项目管理、Monaco 代码编辑、实时回环预览、项目内置终端、内容地址快照对比恢复、多媒体导入、第 10 章全站检查与静态站点导出均可完整使用。

---

## 核心架构与能力概览

| 维度 | 核心能力与安全边界 |
|---|---|
| **三栏可调 IDE 工作台** | 无边框自定义标题栏（`系统` / `亮色` / `暗色` 三态主题、窗口控制、高分屏工作区防遮挡自适应，默认 `1200×700`、最小 `900×600`），左中右三栏及中央代码/预览分栏均支持拖拽调节、双击复位与键盘 `←`/`→` 微调。 |
| **静默内置十章十三项目知识库** | 启动时由 `curriculum.bootstrap` 自动装配并索引第 1–10 章教材知识库与 `P01–P13` 独立作业沙盒（支持一键载入/重置与 `P11`/`P12` 项目派生，互不覆盖）；只读教材模板（如 `P08` `reduced-motion.css`、`P10` `bridge.js`、`P12` 本地 `bootstrap.min.css`）自动加锁保护。 |
| **13 位专业 AI 角色与多轮协同** | 内置 10 位章节主责角色（`环境助手`/`语义结构`/`视觉设计`/`布局专家`/`动效特效`/`程序逻辑`/`DOM 操控`/`交互开发`/`响应式`/`整合发布`）与 3 位跨章协同角色（`答疑导师`/`独立审查`/`素材助手`），提供每页 9 卡的 **13角色图谱**、推荐协同指令、自动携带多轮上下文（`新对话` 可重置）、`waiting_student` 关键决策断点与 17 节点 LangGraph 受控编排。 |
| **实时回环预览与外部工具联动** | 按项目分配独立 `127.0.0.1:<port>` 本地预览服务，实现 `localStorage` 同源隔离与保存后自动热刷新（`自适应` / `1280` / `768` / `375` 视口切换）；同时支持联动外置编辑器（`VS Code` / `Cursor` / `Notepad` / 自定义程序）与外置浏览器，并在后台自动检测外部修改冲突。 |
| **第 1 章一键 Git 部署与项目终端** | 内置项目根路径沙盒化 **项目终端**（`PS>` 输入、历史上下键、内置 `cd`/`pwd`/`cls` 与 Git 快捷指令）与第 1 章 **一键部署 Git 环境**（`git init`、`user.name`/`email`、`.gitignore`、`docs/learning-log.md` 与首次提交）；本机无 Git 时自动降级为内容地址本地安全快照（`blobs/`）。 |
| **AST 策略裁决与红蓝双栏 Diff** | 结合 `html5lib` / `tinycss2` / `esprima` 执行章节 AST 白名单校验（fail-closed 阻断未知语法、越界特性与绕过写法）。AI 提案在红蓝双栏 Diff 视图中支持逐项审阅：独立改动可逐行接受或拒绝，存在依赖的片段按最小关联块统一确认；后端依据勾选结果重组代码并再次通过 AST 校验后，才保存写前安全快照并原子落盘（全部拒绝则保留原代码）。外部冲突与快照恢复同样支持双栏对比。 |
| **四维学习画像与第 10 章发布** | [概念理解、代码实现、调试验证、AI 协作与审查](docs/LEARNING_PROFILE.md)分开计分，按证据在本机推荐练习。支持关闭和删除。静态站点导出不含个人画像。 |
| **凭据与运行进程隔离** | 支持标准 `HTTPS` Chat Completions 接口与本机回环 `http://127.0.0.1` / `localhost` 网关；API 密钥仅由 Rust 主进程存入 **Windows 凭据管理器**，运行时经内存临时注入；Python sidecar 与 Playwright Chromium 均由 `WindowsJob` 托管进程树清理。 |

---

## 文档导航

| 文档 | 说明 |
|---|---|
| [apps/web/README.md](apps/web/README.md) | 可实际学习和编辑项目的网页版，以及 Docker Compose 部署指南 |
| [apps/showcase/README.md](apps/showcase/README.md) | 项目官网、工作台演示与静态服务器部署 |
| [docs/README.md](docs/README.md) | 文档总索引（活跃文档、架构设计基线、第三方许可与阶段归档说明） |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | 终端用户手册：安装、三栏工作台、实时预览、终端与 Git、13 角色协作、红蓝 Diff、学习画像与发布 |
| [docs/BUILD_AND_DEV.md](docs/BUILD_AND_DEV.md) | 开发环境、目录结构、分层测试命令（Rust / pytest / 无窗口 UI）、Windows 打包与安全红线 |
| [docs/ARCHITECTURE_AND_CONTRACTS.md](docs/ARCHITECTURE_AND_CONTRACTS.md) | 权威系统架构、进程信任边界、11 项 Tauri IPC 命令、80 项 JSONL v1 方法、SQLite v9 与 17 节点状态机 |
| [docs/COURSE_MAINTENANCE.md](docs/COURSE_MAINTENANCE.md) | 教材课程包格式（`courses/frontend/package`）、内置课程装配及策略校验维护说明 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 架构决策记录（ADR-001 至 ADR-004） |
| [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) | 各阶段实施状态、工作台重构交付进展与实测证据汇总 |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | 版本变更记录（`0.1.0` → `0.2.0` → `0.3.0`） |
| [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | 已知技术边界与待外部干净机/真实云端 API 实测清单 |
| [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md) | 项目各阶段协作与研发归属记录 |
| [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md) | Python / npm / Cargo / Chromium 第三方依赖与许可清单 |
| [docs/planning/前端学习智能体开发方案/README.md](docs/planning/前端学习智能体开发方案/README.md) | 顶层产品、十章教学与架构设计方案（规划基线） |
| [docs/archive/README.md](docs/archive/README.md) | P0–P7 历史阶段验收报告、阶段兼容性与旧契约归档索引 |

---

## 开发、测试与可复现打包

前置锁定版本：Windows x64、Python `3.13.18`（`.venv` 隔离）、Node.js `24.22.1`、Rust `1.99.1` MSVC、VS C++ Build Tools 与 WebView2（成品安装包自带 Python sidecar 与独立 Chromium，不要求学生预装上述环境）。

### 1. 初始化依赖与前端构建

```powershell
uv sync --frozen
npm.cmd ci --ignore-scripts
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe -m playwright install chromium
npm.cmd run build
```

### 2. 分层自动化测试与无窗口工作台 E2E 验证

为避免在仓库或系统 `%TEMP%` 遗留测试缓存与临时目录，`pyproject.toml` 与 `tests/conftest.py` 已配置自动清理测试临时目录；如需完全不生成 `.pytest_cache`，可加上 `-p no:cacheprovider`：

```powershell
# Rust 离线单元测试（含 Windows 凭据读写与 HiDPI 工作区窗口钳制 3 项单测；可复用本机 Readest 工具链）
$env:RUSTUP_HOME = "D:\Codes\Projects\readest\.build-tools\rustup"
$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-msvc"
$env:CARGO_HOME = "$PWD\.tools\cargo"
$env:PATH = "D:\Codes\Projects\readest\.build-tools\rustup\toolchains\stable-x86_64-pc-windows-msvc\bin;$env:PATH"
cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline

# Python 全量自动化测试（含隔离 Chromium 浏览器用例）
$env:CODEBUDDY_SAFE_DELETE_ENABLED = "0"
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider

# 三栏 IDE 工作台无窗口端到端 UI 验证（需先完成 npm.cmd run build）
.\.venv\Scripts\python.exe scripts/verify-workbench-ui.py
```

### 3. Windows 安装包一键构建

```powershell
# 默认自动探测并复用 D:/Codes/Projects/readest/.build-tools 中的 Rust/Node，也可显式传入参数：
powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1 `
  -NodeDir "<path-to-node>" `
  -RustBin "<path-to-rust-bin>" `
  -RustupHome "<path-to-rustup>" `
  -CargoHome "$PWD\.tools\cargo" `
  -BuildTools "D:/appdata/BuildTools"
```

构建脚本会依次完成 MSVC 编译环境导入、`npm ci --ignore-scripts`、Cargo 依赖元数据采集、PyInstaller sidecar 与独立 Chromium 打包、第三方许可收集及 Tauri NSIS 打包，最终输出统一安装包与校验文件：

- 安装包：`artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`
- 校验和：`artifacts/SHA256SUMS.txt`

> 完整工具链路径参数、RPC 白名单同步规范与打包细节请见 [docs/BUILD_AND_DEV.md](docs/BUILD_AND_DEV.md)；当前环境尚未覆盖的外部真机实测与功能边界请见 [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)。
