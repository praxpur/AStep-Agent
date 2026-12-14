# 开发与可复现构建说明

版本：`0.3.0` · 目标平台：Windows x64 (`x86_64-pc-windows-msvc`)

---

## 1. 锁定技术栈与工具链版本

所有关键构建与运行时版本均通过锁文件（`package-lock.json`、`apps/desktop/src-tauri/Cargo.lock`、`uv.lock`、`requirements.lock`）固定：

| 组件 | 锁定版本 | 依据 / 说明 |
|---|---|---|
| Python | `3.13.18` | `.python-version`，项目本地 `.venv` 隔离，不依赖系统全局 Python |
| Rust / Cargo | `1.99.1` (`stable-x86_64-pc-windows-msvc`) | `rust-toolchain.toml` |
| Node.js / npm | `24.22.1` / `11.20.0` | 仅开发与前端打包使用，最终安装包不需要 Node.js |
| Tauri / tauri-build | `2.12.6` / `2.7.5` | `apps/desktop/src-tauri/Cargo.toml` |
| React / TypeScript / Vite | `19.3.1` / `7.0.2` / `8.3.8` | `apps/desktop/package.json` |
| Monaco Editor / DOMPurify | `0.57.0` / `3.4.18` | ESM 本地 worker，不加载任何外部 CDN；`package.json` `overrides` 锁定安全版本；`vite.config.ts` 将 Monaco / React 拆为独立 chunk 并裁剪无用语言定义 |
| LangGraph / Pydantic / httpx | `1.2.22` / `2.14.3` / `0.28.1` | `pyproject.toml` |
| Playwright / Chromium | `1.65.2` / `159.0.8154.6` (`chromium-1255`) | 随包分发到 `apps/desktop/src-tauri/resources/browsers/` |
| AST 解析器 | `html5lib 1.1` / `tinycss2 1.5.1` / `esprima 4.0.1` | 确定性前端语法与章节策略裁决 |
| Sidecar 打包器 | `PyInstaller 6.22.3` (`--onedir`) | 输出 `fla-agent.exe` 与 `_internal/` |
| SQLite Schema | `v7` (`SCHEMA_VERSION = 7` + FTS5) | `services/agent/app/storage.py` |

---

## 2. 目录结构概览

> 注：前端已完成三栏 IDE 工作台重构，早期 `course.tsx` 视图已移除，课程知识库由后端 `curriculum.py` 静默装配；资源管理器与角色图标分别拆分至 `explorer.tsx` 与 `role_icons.tsx`。

```text
FrontendLearningAgent/
├── apps/desktop/                    # React 19 + TS 7 + Monaco 前端与 Tauri 2 Rust 主进程
│   ├── index.html                   # 桌面应用入口与浅/深色 SVG 图标引用
│   ├── package.json                 # @fla/desktop 前端构建与 Tauri CLI 脚本
│   ├── src/
│   │   ├── main.tsx                 # 三栏工作台主框架、无边框标题栏、实时预览、双栏 DiffViewer 与设置弹窗
│   │   ├── explorer.tsx             # 左栏 VS Code 风格侧栏（活动栏、资源管理器、版本管理视图）
│   │   ├── terminal.tsx             # 多标签交互式终端（PowerShell / CMD，对接 Rust `terminal_*` 命令）
│   │   ├── agent.tsx                # 右栏 AgentPanel（13 角色图谱协同、多轮上下文、决策与提案审批）
│   │   ├── memory.tsx               # RecordsMemoryRelease（协同记录、MEM-01..03 学习画像、Ch10 全站检查与导出）
│   │   ├── role_icons.tsx           # 13 位专业角色的主题色板与矢量 SVG 头像组件
│   │   ├── errors.ts                # 统一中文错误码格式化（formatRpcError）
│   │   ├── types.ts                 # 前后端 TypeScript 数据契约与 rpc() 封装
│   │   └── style.css                # 亮/暗双主题 CSS 变量、三栏网格与双栏 Diff 样式
│   └── src-tauri/
│       ├── Cargo.toml               # Rust 依赖锁定与 crate 配置
│       ├── tauri.conf.json          # 窗口尺寸（1200×700, min 900×600, decorations: false）、CSP 与 NSIS 配置
│       ├── capabilities/workbench.json # 仅授权事件监听（无 shell / fs / http 插件权限）
│       ├── icons/                   # 浅色底多尺寸 icon.ico 与各尺寸 PNG 图标
│       └── src/
│           ├── main.rs              # 6 项 Tauri 命令、71 项白名单、Windows Job 托管、HiDPI 工作区窗口自适应与单测
│           └── credentials.rs       # Windows Credential Manager 原生读写删与单测
├── services/agent/                  # Python 3.13 受控后端（stdio UTF-8 JSONL v1）
│   ├── main.py                      # 启动入口（服务循环 / --browser-worker / --p5-worker）
│   └── app/
│       ├── main.py                  # 73 项 RPC 方法白名单（METHODS）与 dispatch 分发
│       ├── curriculum.py            # 内置第 1–10 章知识库静默装配、13 角色目录、P01–P13 沙盒、实时回环预览与外部工具
│       ├── git_assist.py            # Git 只读检测/状态、Ch01 一键部署、项目根沙盒化终端执行（30s 超时）
│       ├── workspace.py             # 项目读写、内容地址快照、事务日志与崩溃恢复
│       ├── storage.py               # SQLite v1–v7 增量迁移、自动升级前备份与回滚
│       ├── courses.py / knowledge.py # 课程包安全导入、FTS5 han-bigram-identifier-v1 检索
│       ├── memory.py / p6_release.py # MEM-01..03 公平归因记忆与 Ch10 发布前全站检查/静态导出
│       ├── p4_policies.py / p5_policies.py # 第 1–9 章策略构造与 P11/P12 副本派生
│       ├── browser.py / p5_browser_tools.py / winjob.py # 嵌套 Windows Job 托管的隔离 Playwright Chromium 工具
│       ├── providers.py             # 模型 URL（HTTPS 与本机回环 HTTP）校验与结构化探测
│       ├── policy/                  # html5lib / tinycss2 / esprima AST 策略编译与 fail-closed 裁决
│       ├── roles/                   # 13 角色提示词、JSON Schema 与分章扩展定义
│       └── runtime/                 # 17 节点 LangGraph 状态机、预算控制、staging 暂存与多轮上下文
├── courses/frontend/package/        # 第 1–10 章教材课程包原稿（frontend.textbook 0.1.1-draft，哈希锁定）
├── packages/contracts/              # request.schema.json（73 项方法枚举）与 courses-v1/ 课程包 Schema
├── scripts/                         # 构建、打包、许可收集、工作台 E2E 与说明文档
│   ├── README.md                    # 活跃脚本与归档脚本说明
│   ├── build-windows.ps1            # Windows 完整一键打包脚本
│   ├── package-sidecar.ps1          # PyInstaller sidecar + Chromium + 许可采集脚本
│   ├── verify-workbench-ui.py       # 当前三栏 IDE 工作台无窗口端到端 UI 验收脚本
│   └── archive/                     # P0–P7 历史阶段 UI/证据归档脚本
├── tests/                           # 分层 pytest 自动化测试套件
├── docs/                            # 活跃技术文档、design planning/、第三方许可及阶段归档 archive/
└── artifacts/                       # 交付安装包（根）、SHA256SUMS.txt、cargo-metadata.json 与分类报告目录
    ├── README.md                    # 工件目录索引
    ├── reports/                     # JUnit XML、UI 验证 JSON 等测试报告
    ├── screenshots/                 # 无窗口 UI 验收截图
    └── releases/archive/            # 历史阶段安装包、manifest 与历史校验和
```

---

## 3. 日常开发与分层测试命令

### 启动桌面开发版

在仓库根目录运行 `npm.cmd run dev:desktop`。首次启动需要编译 Rust，此后保持开发窗口和终端打开，保存源码即可验证效果。

| 修改位置 | 开发窗口行为 |
|---|---|
| `apps/desktop/src/` 中的 React、TypeScript 或 CSS | Vite 更新窗口界面 |
| `services/agent/` 下的 Python 源码 | 自动重启源码后台并重新连接，编辑器草稿按原有机制恢复。正在运行的 AI 请求会中断 |
| `apps/desktop/src-tauri/` 中的 Rust 或 Tauri 配置 | Tauri 按需重新编译并重启窗口 |

开发版使用 `.tools/dev-workbench/` 中的数据库和练习沙盒，并使用单独的 Windows 模型凭据。项目依赖通过 `uv sync --frozen` 和 `npm.cmd ci --ignore-scripts` 安装，开发版的独立 Chromium 仍从 `.tools/browsers/` 加载。退出开发时关闭窗口或在启动终端按 `Ctrl+C`。需要分发给学生或验证安装升级时，再构建 Windows 安装包。

### 3.1 前端类型检查与生产构建
在仓库根目录 `d:\Codes\Projects\FrontendLearningAgent` 执行：

```powershell
npm.cmd run build
```

等价执行 `npm run build -w apps/desktop`（`tsc --noEmit && vite build`），产物输出至 `apps/desktop/dist/`。

### 3.2 Rust 单元测试（离线模式，3 项单测）
Rust 单元测包含 3 项测试用例：
1. `credentials::tests::windows_credential_roundtrip`（`apps/desktop/src-tauri/src/credentials.rs`：Windows 凭据管理器原生增删改查往返测试）；
2. `tests::work_area_centers_and_fits_above_taskbar_on_1280x800_hidpi`（`apps/desktop/src-tauri/src/main.rs`：1280×800 200% HiDPI 工作区居中与防任务栏遮挡测试）；
3. `tests::work_area_clamps_tall_window_on_1080p_150pct`（`apps/desktop/src-tauri/src/main.rs`：1080p 150% 缩放超高窗口自动钳制测试）。

若本机未将 Rust 或 MSVC 工具链加入全局 `PATH`（例如复用本机 `D:/Codes/Projects/readest/.build-tools` 中的 Rust `1.99.1` 编译器），需同时设置 `$env:PATH`、`$env:RUSTUP_HOME`、`$env:RUSTUP_TOOLCHAIN`（因仓库 `rust-toolchain.toml` 指定 `1.99.1`，而 `.build-tools/rustup` 内完整编译器位于 `stable-x86_64-pc-windows-msvc`）并导入 VS Build Tools 的 `vcvars64.bat`：

```powershell
$ReadestTools = "D:\Codes\Projects\readest\.build-tools"
$env:RUSTUP_HOME = "$ReadestTools\rustup"
$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-msvc"
$env:CARGO_HOME = "$PWD\.tools\cargo"
$env:PATH = "$ReadestTools\rustup\toolchains\stable-x86_64-pc-windows-msvc\bin;$ReadestTools\cargo\bin;$env:PATH"
$VcVars = "D:/appdata/BuildTools/VC/Auxiliary/Build/vcvars64.bat"
if (Test-Path -LiteralPath $VcVars) {
  cmd /c "`"$VcVars`" >nul && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process") }
  }
}
cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline
```

### 3.3 Python 分层自动化测试
`pyproject.toml` 与 `tests/conftest.py` 已配置测试结束后自动清理 `%TEMP%` 下的临时目录；建议配合 `-p no:cacheprovider` 运行 `pytest` 以避免留下 `.pytest_cache/`。若运行在带批量删除拦截保护的沙盒终端（如 `safe-delete`），需设置 `$env:CODEBUDDY_SAFE_DELETE_ENABLED = "0"` 以便临时清理与导入回滚测试正常执行：

- **全量回归（含隔离 Chromium 浏览器用例）**：
  ```powershell
  $env:CODEBUDDY_SAFE_DELETE_ENABLED = "0"
  $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
  ```
- **工作台重构与交付专项回归**：
  ```powershell
  $env:CODEBUDDY_SAFE_DELETE_ENABLED = "0"
  $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider `
    tests/test_workbench_rearchitecture.py tests/test_p7_delivery_and_acceptance.py
  ```
- **打包后独立 Sidecar 验证**（在执行 PyInstaller 打包后运行）：
  ```powershell
  $env:FLA_TEST_SIDECAR = "$PWD\apps\desktop\src-tauri\resources\agent\fla-agent.exe"
  $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\apps\desktop\src-tauri\resources\browsers"
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider `
    tests/test_stdio.py tests/test_p1_stdio.py
  ```

### 3.4 三栏 IDE 工作台无窗口端到端 UI 验证
重构后的三栏 IDE 工作台由 `scripts/verify-workbench-ui.py` 负责端到端无窗口验收（历史 `P0–P7` 阶段 UI 验证脚本已归档至 `scripts/archive/`）。在完成 `npm.cmd run build` 后执行：

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe scripts/verify-workbench-ui.py
```

脚本在临时目录中运行桌面端生产构建与真实 Python 后端分发器，通过测试桥模拟 Tauri 调用，使用固定的 `FakeModel` 回复和测试剪贴板。验证覆盖课程装配、主题切换、编辑与预览、终端、角色图谱、快照对比、全站检查、模型设置、智能体回答和 Diff 逐项审阅，以及 `1200×700`、`900×600` 两档窗口的布局。测试不会调用外部模型，也不覆盖原生 WebView2 或系统剪贴板权限。

回答区测试在默认 `416px` 和最窄 `280px` 侧栏验证 Markdown、代码高亮、折叠、行号、复制及失败回退，并检查诊断行号是否经后端核对。报告保存在 `artifacts/reports/workbench-ui-report.json`，截图保存在 `artifacts/screenshots/`，包括 `answer-light.png`、`answer-dark.png`、`answer-markdown.png`、`answer-diagnosis.png` 和 `answer-workbench.png`。可用 `FLA_UI_ARTIFACTS` 指定其他输出目录。

流式测试使用 `httpx.MockTransport` 向生产模型客户端逐段发送 SSE 数据，启用后台任务并由界面断言控制下一段释放。检查 `stream-0.png` 到 `stream-5.png` 可对照从部分结论到完整答复的过程。另有长消息测试覆盖滚动暂停、恢复和取消，诊断测试检查完成校验前没有定位按钮。

源码定位测试从全屏预览进入编辑器，核对选中区域、焦点和顶部提示。在草稿开头插入一行后再次定位，随后验证重复及缺失证据会停止跳转，切换文件后草稿仍在。对应截图为 `source-preview.png`、`source-jump.png`、`source-draft.png`、`source-moved.png`。

---

## 4. 可复现 Windows 完整打包流程

### 4.1 构建前置要求
- Visual Studio Build Tools（含 MSVC x64 C++ 工具链，默认路径 `D:/appdata/BuildTools`）
- Rust `1.99.1` MSVC 与本仓库离线 Cargo 缓存（`.tools/cargo`）
- Node.js `24.22.1`、项目 `.venv`（含 `PyInstaller 6.22.3`）以及 `.tools/browsers/chromium-1255`
- 联网环境首次需准备 Tauri NSIS 与 WebView2 bootstrapper 缓存（默认位于 `%LOCALAPPDATA%\tauri`）

### 4.2 一键构建脚本
`scripts/build-windows.ps1` 支持直接运行（若本机默认 `PATH` 缺少可用 `rustc`/`cargo`/`npm`，脚本会自动探测并只读复用 `D:/Codes/Projects/readest/.build-tools` 与本仓库 `.tools/cargo`），也可显式传入路径参数：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1 `
  -NodeDir "<path-to-node>" `
  -RustBin "<path-to-rust-bin>" `
  -RustupHome "<path-to-rustup>" `
  -CargoHome "$PWD\.tools\cargo" `
  -BuildTools "D:/appdata/BuildTools"
```

该脚本依次执行：
1. 导入 `vcvars64.bat` 编译环境；
2. 执行 `npm.cmd ci --ignore-scripts`；
3. 执行 `cargo.exe metadata --locked` 导出 Cargo 依赖清单到 `artifacts/cargo-metadata.json`；
4. 调用 `scripts/package-sidecar.ps1`：使用 PyInstaller 将 `services/agent/main.py` 打包为 `apps/desktop/src-tauri/resources/agent/fla-agent.exe`，复制 `.tools/browsers/chromium-*` 与 `ffmpeg-*` 到 `resources/browsers/`，运行 `scripts/collect-licenses.py` 更新 `docs/THIRD_PARTY_INVENTORY.json`、`docs/THIRD_PARTY_LICENSES.md` 及 `resources/licenses/`，随后自动清理临时 `build/` 目录；
5. 执行 `npm.cmd run desktop -- build` 构建桌面端与 NSIS 安装包，统一移动归档为：
   - 安装包：`artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`
   - 校验文件：`artifacts/SHA256SUMS.txt`

---

## 5. 架构与安全维护红线

- **RPC 白名单同步检查清单**：
  - 当前 Python 后端共注册 **73 项**方法（[services/agent/app/main.py](../services/agent/app/main.py) 中的 `METHODS` 及 [packages/contracts/request.schema.json](../packages/contracts/request.schema.json) 的 `enum`）；
  - Rust 主进程 `agent_request` 白名单（[apps/desktop/src-tauri/src/main.rs](../apps/desktop/src-tauri/src/main.rs) 中的 `METHODS`）包含 **71 项**方法——其中 **`provider.config.save`** 与 **`system.shutdown`** 仅限 Rust 主进程内部调用（分别由 `provider_save_config` 和 `Agent::stop` 发起），严禁暴露给前端 `agent_request`；
  - Rust `tauri::generate_handler!` 共注册 **6 项** Tauri IPC 命令：`agent_request`、`select_path`、`provider_save_config`、`agent_restart`、`task_start`、`window_control`；
  - 涉及磁盘路径授权的方法（`project.create`、`project.derive`、`project.open`、`asset.import`、`export.site`、`release.export`、`course.import`）必须经 `select_path` 签发 5 分钟单次 `location_token` 并由 Rust 注入 `_authorized_path` 与 `_host_nonce`（`custom_editor` / `custom_browser` 仅返回可执行文件路径，不签发授权 token）；
  - 新增或调整任何方法时，必须同步更新 Python `METHODS` & `dispatch`、Rust `METHODS`（及 `select_path`/`agent_request`）、`packages/contracts/request.schema.json` 与对应集成测试。
- **能力与运行时隔离原则**：
  - 不得在 [apps/desktop/src-tauri/capabilities/workbench.json](../apps/desktop/src-tauri/capabilities/workbench.json) 中开放 `shell`、`fs` 或 `http` 插件权限；
  - 学生 HTML/JS 代码与逻辑沙箱评测永远只能在独立 `WindowsJob` 托管的 Playwright Chromium 子进程中运行，不得将任意项目脚本注入 Tauri 主 WebView。
- **密钥隔离原则**：
  - 模型 API 密钥仅由 Rust `credentials.rs` 写入 Windows 凭据管理器，仅在 `provider.probe`（经 `agent_request`）与 `task_start`（Tauri 命令）时通过 stdin 临时注入 Python 进程内存并校验 `_host_nonce`，严禁落盘至 SQLite、日志或静态导出产物。

> 完整架构图、73 项方法明细及 SQLite v7 表结构请见 [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md)。
