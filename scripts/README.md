# Scripts 目录说明

本目录存放项目构建、打包、课程夹具生成、探测及端到端验证脚本。历史阶段的旧版发布/UI 脚本已归档至 `scripts/archive/`。

## 现行脚本（`scripts/`）

### 构建与打包

| 脚本 | 说明 |
|---|---|
| [build-windows.ps1](build-windows.ps1) | Windows 完整构建与打包入口：自动探测或通过 `-NodeDir`/`-RustBin`/`-RustupHome`/`-CargoHome` 复用 Rust/Node 工具链，执行 `npm ci --ignore-scripts`、生成 `artifacts/cargo-metadata.json`、调用 `package-sidecar.ps1`（完后自动清理 `build/` 临时目录）与 Tauri 构建，并将统一安装包与 `SHA256SUMS.txt` 输出到 `artifacts/` 根目录 |
| [package-sidecar.ps1](package-sidecar.ps1) | 使用 PyInstaller 将 `services/agent/main.py` 打包为 `apps/desktop/src-tauri/resources/agent/`（临时目录使用根下 `build/`），复制 `.tools/browsers` 到 `resources/browsers/` 并运行 `collect-licenses.py` |
| [collect-licenses.py](collect-licenses.py) | 离线汇总 Python、npm 与 Cargo（读取 `artifacts/cargo-metadata.json`）依赖信息及上游许可文本，生成 `apps/desktop/src-tauri/resources/licenses/`、`docs/THIRD_PARTY_INVENTORY.json` 与 `docs/THIRD_PARTY_LICENSES.md` |
| [finalize-p7-evidence.py](finalize-p7-evidence.py) | 汇总 `artifacts/reports/` 下的 P7 测试/冒烟/UI 报告与 `artifacts/releases/archive/` 中的历史安装包状态，生成 P7 阶段发布清单与校验文件 |

### 课程夹具与资料工具

> **注意**：`create-course-fixture.py` 与 `fetch-url-source.py` 被 `tests/` 直接导入（`tests/test_courses.py`、`test_course_index.py`、`test_source_library.py`、`eval_search.py`、`test_fetch_url_source.py`），必须保留在 `scripts/` 根目录，切勿移动或改名。

| 脚本 | 说明 |
|---|---|
| [create-course-fixture.py](create-course-fixture.py) | 生成人工最小测试课程夹具（默认输出至 `tests/fixtures/courses/minimal-v1`），明确非教材正文 |
| [create-p3-course-fixture.py](create-p3-course-fixture.py) | 基于 `courses/frontend/package/` 与第 3 章候选策略组装独立试行课程包并重算 `file_hashes`（不修改原课程包） |
| [fetch-url-source.py](fetch-url-source.py) | 维护者离线网页抓取工具：仅允许公网 HTTPS、`text/html`、最多 3 次重定向、最大 8MiB |

### 探测与验证

| 脚本 | 说明 |
|---|---|
| [verify-workbench-ui.py](verify-workbench-ui.py) | 当前 `v0.3.0` 三栏 IDE 工作台的无窗口 Playwright E2E 验证脚本：连接真实 Python 后端验证项目编辑/实时预览、内置终端、13 角色图谱、快照红蓝 Diff、Ch10 检查与学习记忆、模型设置及视口无溢出；输出 `artifacts/reports/workbench-ui-report.json` 与 `artifacts/screenshots/workbench-ui-view.png` |
| [verify-packaged-sidecar.py](verify-packaged-sidecar.py) | 对已打包 `fla-agent.exe` 执行真实 stdio JSONL v1 会话、浏览器预览/逻辑沙箱及缺失浏览器降级（`BROWSER_UNAVAILABLE`）验证，结果写入 `artifacts/reports/p7-packaged-smoke.json` |
| [probe-provider.py](probe-provider.py) | 通过环境变量（`FLA_API_BASE`、`FLA_MODEL`、`FLA_API_KEY`、`FLA_NATIVE_SCHEMA`）运行可选的真实模型 API 探测 |
| [smoke-desktop.py](smoke-desktop.py) | 通过 CDP（`127.0.0.1:19222`）对中文路径桌面样机执行文本输入、独立 Chromium 截图及工作线程检查 |
| [verify-process-tree.py](verify-process-tree.py) | 记录并核验 Windows 进程树在应用退出后是否全部退出 |
| [verify-starter-policies.py](verify-starter-policies.py) | 只读巡检 P01–P13 起始项目：在临时 Workspace 中装配内置课程，从 `course_assignments` 取章节与受保护文件声明，编译章节策略后逐文件 `judge_change_set`，并核对媒体素材 / `.min.` 压缩库 / P08、P10、P12 只读模板的保护契约；数据只落 `%TEMP%`，有问题时逐条打印并以退出码 1 结束 |

---

## 历史归档脚本（`scripts/archive/`）

以下 8 个脚本为重构前（P0–P7 旧三标签工作台时期）的阶段性验证与清单脚本，保留仅供历史参考：

| 脚本 | 原阶段 | 说明 |
|---|---|---|
| [finalize-p0-evidence.py](archive/finalize-p0-evidence.py) | P0 | 旧版 P0 安装包与 `release-manifest.json` 生成脚本 |
| [finalize-p1-evidence.py](archive/finalize-p1-evidence.py) | P1 | 旧版 P1（`0.2.0`）安装包与 `p1-release-manifest.json` 生成脚本 |
| [verify-ui.py](archive/verify-ui.py) | P1 / P2-E | 旧版无窗口 UI 串联脚本（依次调用 `verify-p1-ui.py` 与 `verify-p2e-ui.py`） |
| [verify-p1-ui.py](archive/verify-p1-ui.py) | P1 | 旧版工作台 UI 验证脚本 |
| [verify-p2e-ui.py](archive/verify-p2e-ui.py) | P2-E | 旧版独立 `#panel-course` 课程页 UI 验证脚本 |
| [verify-p3-ui.py](archive/verify-p3-ui.py) | P3 | 旧版 P04/P05 闭环与策略拒绝 UI 验证脚本 |
| [verify-p6-ui.py](archive/verify-p6-ui.py) | P6 | 旧版学习记忆与发布审查视图 UI 验证脚本 |
| [verify-p7-ui.py](archive/verify-p7-ui.py) | P7 | 旧版无障碍、键盘与缩放 UI 验证脚本 |
