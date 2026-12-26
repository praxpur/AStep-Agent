# Scripts 目录说明

本目录存放项目构建、打包、课程夹具生成、探测及端到端验证脚本。

## 现行脚本（`scripts/`）

### 构建与打包

| 脚本 | 说明 |
|---|---|
| [build-windows.ps1](build-windows.ps1) | Windows 完整构建与打包入口：自动探测或通过 `-NodeDir`/`-RustBin`/`-RustupHome`/`-CargoHome` 复用 Rust/Node 工具链，执行 `npm ci --ignore-scripts`、生成 `artifacts/cargo-metadata.json`、调用 `package-sidecar.ps1`（完后自动清理 `build/` 临时目录）与 Tauri 构建，并将统一安装包与 `SHA256SUMS.txt` 输出到 `artifacts/` 根目录 |
| [package-sidecar.ps1](package-sidecar.ps1) | 使用 PyInstaller 将 `services/agent/main.py` 打包为 `apps/desktop/src-tauri/resources/agent/`（临时目录使用根下 `build/`），复制 `.tools/browsers` 到 `resources/browsers/` 并运行 `collect-licenses.py` |
| [collect-licenses.py](collect-licenses.py) | 离线汇总 Python、npm 与 Cargo（读取 `artifacts/cargo-metadata.json`）依赖信息及上游许可文本，生成 `apps/desktop/src-tauri/resources/licenses/`、`docs/THIRD_PARTY_INVENTORY.json` 与 `docs/THIRD_PARTY_LICENSES.md` |

### 课程夹具与资料工具

> **注意**：`create-course-fixture.py` 与 `fetch-url-source.py` 被 `tests/` 直接导入（`tests/test_courses.py`、`test_course_index.py`、`test_source_library.py`、`eval_search.py`、`test_fetch_url_source.py`），必须保留在 `scripts/` 根目录，切勿移动或改名。

| 脚本 | 说明 |
|---|---|
| [create-course-fixture.py](create-course-fixture.py) | 生成人工最小测试课程夹具（默认输出至 `tests/fixtures/courses/minimal-v1`），明确非教材正文 |
| [fetch-url-source.py](fetch-url-source.py) | 维护者离线网页抓取工具：仅允许公网 HTTPS、`text/html`、最多 3 次重定向、最大 8MiB |

### 探测与验证

| 脚本 | 说明 |
|---|---|
| [verify-workbench-ui.py](verify-workbench-ui.py) | Playwright 使用桌面生产构建、真实 Python 后端和受控 SSE 分片，验证三栏工作台、流式阅读与取消、Markdown 和代码高亮、诊断跳转与草稿重定位、逐项 Diff 审阅及窄栏布局。输出 `../monitor/reports/desktop-runs/workbench-ui-report.json` 和 `artifacts/screenshots/` 中的工作台及回答截图。 |
| [verify-packaged-sidecar.py](verify-packaged-sidecar.py) | 对已打包 `fla-agent.exe` 执行真实 stdio JSONL v1 会话、浏览器预览/逻辑沙箱及缺失浏览器降级（`BROWSER_UNAVAILABLE`）验证，结果写入 `../monitor/reports/desktop-runs/p7-packaged-smoke.json` |
| [probe-provider.py](probe-provider.py) | 通过环境变量（`FLA_API_BASE`、`FLA_MODEL`、`FLA_API_KEY`、`FLA_NATIVE_SCHEMA`）运行可选的真实模型 API 探测 |
| [verify-process-tree.py](verify-process-tree.py) | 记录并核验 Windows 进程树在应用退出后是否全部退出 |
| [verify-starter-policies.py](verify-starter-policies.py) | 只读巡检 P01–P13 起始项目：在临时 Workspace 中装配内置课程，从 `course_assignments` 取章节与受保护文件声明，编译章节策略后逐文件 `judge_change_set`，并核对媒体素材 / `.min.` 压缩库 / P08、P10、P12 只读模板的保护契约；数据只落 `%TEMP%`，有问题时逐条打印并以退出码 1 结束 |
