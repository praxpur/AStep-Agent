# 开发与可复现构建说明

版本：`0.3.0` · 目标平台：Windows x64 (`x86_64-pc-windows-msvc`)

---

## 1. 锁定技术栈与工具链版本

所有关键构建与运行时版本均通过锁文件（`package-lock.json`、`apps/desktop/src-tauri/Cargo.lock`、`uv.lock`、`requirements.lock`）固定：

| 组件 | 锁定版本 | 说明 |
|---|---|---|
| Python | `3.13.18` | `.python-version`，项目本地 `.venv` 隔离，不依赖用户系统全局 Python |
| Rust / Cargo | `1.99.1` (`stable-x86_64-pc-windows-msvc`) | `rust-toolchain.toml` |
| Node.js / npm | `24.22.1` / `11.20.0` | 仅开发与前端打包使用，最终安装包不需要 Node.js |
| Tauri / tauri-build | `2.12.6` / `2.7.5` | `apps/desktop/src-tauri/Cargo.toml` |
| React / TypeScript / Vite | `19.3.1` / `7.0.2` / `8.3.8` | `apps/desktop/package.json` |
| Monaco Editor / DOMPurify | `0.57.0` / `3.4.18` | ESM 本地 worker，不加载任何外部 CDN |
| LangGraph / Pydantic / httpx | `1.2.22` / `2.14.3` / `0.28.1` | `pyproject.toml` |
| Playwright / Chromium | `1.65.2` / `159.0.8154.6` (`chromium-1255`) | 随包分发到 `resources/browsers/` |
| AST 解析器 | `html5lib 1.1` / `tinycss2 1.5.1` / `esprima 4.0.1` | 确定性前端语法校验 |
| Sidecar 打包器 | `PyInstaller 6.22.3` (`--onedir`) | 输出 `fla-agent.exe` 与 `_internal/` |

---

## 2. 目录结构概览

```text
FrontendLearningAgent/
├── apps/desktop/              # React + TypeScript + Monaco 前端与 Tauri 2 Rust 主进程
│   ├── src/                   # main.tsx, course.tsx, agent.tsx, memory.tsx, errors.ts, style.css
│   └── src-tauri/             # Cargo.toml, tauri.conf.json, src/main.rs, src/credentials.rs
├── services/agent/            # Python 后端（stdio JSONL v1 协议、工作区、课程、策略、LangGraph 运行时）
│   ├── main.py                # 入口（服务循环 / --browser-worker / --p5-worker）
│   └── app/                   # browser.py, workspace.py, storage.py, courses.py, memory.py, p6_release.py, policy/, roles/, runtime/
├── courses/frontend/package/  # 第 1–10 章教材课程包原稿（0.1.1-draft）
├── packages/contracts/        # JSON Schema 契约（request.schema.json, courses-v1/）
├── scripts/                   # 构建、打包、许可采集与无窗口 UI 验收脚本
├── tests/                     # 分层 pytest 自动化测试（单元、集成、隔离浏览器、交付验收）
└── docs/                      # 设计、阶段记录、使用手册与验收报告
```

---

## 3. 日常开发与分层测试命令

> 说明：若本机未将 Rust 加入默认 `PATH`，可通过环境变量指向本地 Rust 工具链与仓库内缓存 `CARGO_HOME=.tools/cargo`。

### 3.1 前端类型检查与生产构建
```powershell
npm.cmd run build
```
等价执行 `npm run build -w apps/desktop`（`tsc --noEmit && vite build`），产物输出至 `apps/desktop/dist/`。

### 3.2 Rust 单元测试（离线模式）
```powershell
$env:CARGO_HOME = "$PWD\.tools\cargo"
cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline
```
运行 Windows Credential Manager 原生凭据往返单测（`credentials::tests::windows_credential_roundtrip`）。

### 3.3 Python 分层自动化测试
- **全量回归（含隔离 Chromium 浏览器用例）**：
  ```powershell
  $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
  .\.venv\Scripts\python.exe -m pytest -q
  ```
- **P7 交付与降级验收专项**：
  ```powershell
  $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
  .\.venv\Scripts\python.exe -m pytest -q tests/test_p7_delivery_and_acceptance.py
  ```
- **打包后独立 Sidecar 验证**（在完成 PyInstaller 打包后执行）：
  ```powershell
  $env:FLA_TEST_SIDECAR = "$PWD\apps\desktop\src-tauri\resources\agent\fla-agent.exe"
  $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\apps\desktop\src-tauri\resources\browsers"
  .\.venv\Scripts\python.exe -m pytest -q tests/test_stdio.py tests/test_p1_stdio.py
  ```

### 3.4 无窗口 React/Monaco 端到端 UI 验证
在完成 `npm.cmd run build` 后，可通过 Playwright 启动静态服务并注入 Tauri IPC 测试替身运行 UI 验证：
```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe scripts/verify-p1-ui.py
.\.venv\Scripts\python.exe scripts/verify-p2e-ui.py
.\.venv\Scripts\python.exe scripts/verify-p3-ui.py
.\.venv\Scripts\python.exe scripts/verify-p6-ui.py
.\.venv\Scripts\python.exe scripts/verify-p7-ui.py
```

---

## 4. 可复现 Windows 完整打包流程

### 4.1 构建前置要求
- VS Build Tools（含 MSVC x64 C++ 工具链，默认路径 `D:/appdata/BuildTools`）
- Rust 1.99.1 MSVC 与本仓库离线 Cargo 缓存（`.tools/cargo`）
- Node.js 24.x、项目 `.venv`（含 PyInstaller 6.22.3）以及 `.tools/browsers/chromium-1255`
- 联网环境首次需准备 Tauri NSIS 与 WebView2 bootstrapper 缓存（默认位于 `%LOCALAPPDATA%\tauri`）

### 4.2 一键构建脚本
1. **完整构建（Sidecar + 许可清单 + 前端 + Tauri NSIS 安装包）**：
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1 `
     -RustBin "<path-to-rust-bin>" `
     -CargoHome "$PWD\.tools\cargo" `
     -BuildTools "D:/appdata/BuildTools"
   ```
   该脚本会依次执行：
   - 导入 `vcvars64.bat` 编译环境；
   - `npm.cmd ci --ignore-scripts`；
   - `cargo.exe metadata --locked` 导出 Cargo 依赖清单到 `artifacts/cargo-metadata.json`；
   - 调用 `scripts/package-sidecar.ps1`：使用 PyInstaller 将 `services/agent/main.py` 打包为 `apps/desktop/src-tauri/resources/agent/fla-agent.exe`，复制 `.tools/browsers/chromium-*` 与 `ffmpeg-*` 到 `resources/browsers/`，并运行 `scripts/collect-licenses.py` 更新 `docs/THIRD_PARTY_INVENTORY.json`、`docs/THIRD_PARTY_LICENSES.md` 及 `resources/licenses/`；
   - 执行 `npm.cmd run desktop -- build` 并自动将生成的 NSIS 安装包统一归档到：
     `artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`（同时写入 `artifacts/SHA256SUMS.txt`）。

2. **生成校验和与发布清单**：
   使用 `Get-FileHash -Algorithm SHA256` 或发布归档脚本计算安装包 SHA-256 并记录到 `artifacts/P7-SHA256SUMS.txt` 与 `artifacts/p7-release-manifest.json`。

---

## 5. 架构与安全维护红线

- **白名单同步**：新增任何受控 RPC 方法时，必须同步更新 4 处：
  1. `services/agent/app/main.py`（`METHODS` 与 `dispatch`）
  2. `apps/desktop/src-tauri/src/main.rs`（`METHODS` 常量，涉及路径需进 `select_path` 授权检查）
  3. `packages/contracts/request.schema.json`
  4. 对应集成测试
- **隔离原则**：不得在 `apps/desktop/src-tauri/capabilities/workbench.json` 中开放 `shell`、`fs` 或 `http` 插件权限；学生 HTML/JS 永远只能在独立 `WindowsJob` 托管的 Playwright Chromium 子进程中运行，不得注入 Tauri 主 WebView。
- **密钥隔离**：模型 API 密钥仅由 Rust `credentials.rs` 写入 Windows 凭据管理器，并在 `provider_probe` / `task_start` 时通过 stdin 临时注入 Python 进程内存，禁止在日志、SQLite 或导出中落盘。
