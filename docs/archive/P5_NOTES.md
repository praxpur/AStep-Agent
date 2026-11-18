# P5（第 6–9 章完整能力）实施说明与接线清单

## 1. 已实现模块与导出接口

### 1.1 `services/agent/app/policy/js.py`（升级）
- **保留 P3 兼容性**：当 `rules["node_types"]` 为空时返回 `POLICY_EMPTY_RULE`。
- **永久硬边界（不受课程包配置影响）**：
  - `HARD_DENY_TYPES`: `WithStatement`、`DebuggerStatement`、`Import`、`ImportExpression`、`ImportDeclaration`。
  - `HARD_DENY_NAMES`: `eval`、`Function`、`importScripts`、`Worker`、`SharedWorker`、`WebSocket`、`XMLHttpRequest`、`fetch`、`sessionStorage`、`indexedDB`、`window`、`self`、`parent`、`top`、`frames`、`globalThis`、`Reflect`、`Proxy`、`WebAssembly`、`SharedArrayBuffer`、`Atomics`、`__proto__`、`prototype`、`constructor`、`navigator`、`location`、`alert`。
- **分级门控全局（POL-03）**：
  - `document`（第 7/8 章）、`localStorage`（第 8 章）以及标准安全全局（`Math`、`Number`、`String`、`Boolean`、`Array`、`Object`、`JSON`、`parseInt`、`parseFloat`、`isNaN`、`isFinite`、`console` 等）仅当在 `rules["globals"]` 中显式列出时放行；第 6 章未列出即阻断。
- **反绕过规则（POL-03）**：
  - `member_access == "listed"` 时，点访问 `.prop` 必须在 `allowed_members` 中（第 7/8 章未列出 `innerHTML` / `outerHTML` / `insertAdjacentHTML`，且硬黑名单名永不放行）。
  - 计算属性 `obj[expr]` 仅允许对非全局/非受控对象做安全局部索引（如 `arr[0]`、`arr[i]`、`arr[arr.length - 1]`），阻断 `document["querySelector"]`、`localStorage["setItem"]`、`obj["constructor"]`、字符串字面量、字符串拼接（含多轮变量污点追踪）与模板字符串访问。
  - 阻断对受控全局 `document` / `localStorage` 进行别名转存、解构、传参、返回或方法引用转存（如 `const d = document`、`const q = document.querySelector`、`fn(document)`、`{ ls: localStorage }`）。

### 1.2 `services/agent/app/p5_browser_tools.py`（新建）
复用 `browser.py` 同款隔离机制（`WindowsJob` + 独立 Playwright Chromium 子进程 + 临时 `127.0.0.1` 内存服务 + `connect-src 'none'` + `--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1`），绝不使用 Node 执行生成 JS：
- `run_logic_cases(js_source: str, cases: list[dict], *, timeout: int = 8) -> dict`：在隔离页面执行纯逻辑 JS 并逐条检验用例，返回 `status` / `passed` / `total` / `results`；死循环超时后强杀整个工作进程树并抛出 `Fault("TOOL_TIMEOUT", ...)`。
- `capture_responsive(files: dict[str, bytes], *, entry="index.html", viewports=((375, 812), (768, 1024), (1280, 800)), timeout=15) -> dict`：对手机/平板/桌面视口分别截图，校验 `scrollWidth <= clientWidth`（`overflow_x` / `all_no_overflow`），统计 `blocked_requests`、`blocked_urls`、`csp_violations` 与 `loaded_assets`。
- `verify_storage_isolation(files: dict[str, bytes], *, entry="index.html", storage_state=None, test_mode=False, timeout=12, actions=None) -> dict`：验证第 8 章 `localStorage` 交互写入、刷新持久化及跨上下文隔离；`test_mode=True` 在独立空 context 执行，绝不污染传入的真实 `storage_state`。

### 1.3 `services/agent/app/p5_policies.py`（新建）
- `p5_policy_for(chapter_id: str, *, include_electives: bool = False) -> dict`：生成 `ch06`（`logic`）、`ch07`（`dom`）、`ch08`（`interaction`）、`ch09`（`responsive`）四章符合 `course_schema.Policy` 与 `compile_policy()` 的候选策略。第 9 章默认仅开放 `@media`，`include_electives=True` 时开放 `@container` 与 `container-type` / `container-name` / `container`。
- `compile_p5_policy(chapter_id: str, *, include_electives: bool = False, course_version: str = "0.5.0-p5", protected_files=()) -> CompiledPolicy`：直接编译为不可变 `CompiledPolicy`。
- `derive_project_plan(...)` / `derive_project_copy(...)`：支持 `P11` 从 `P02` 派生、`P12` 从 `P08` 派生独立项目副本（复制文件、可选快照与 `assets` 来源记录），绝不修改源项目目录与 `revision`。
- `build_p5_course_package(destination: Path, *, include_electives: bool = False, course_version: str | None = None) -> Path`：基于原课程包在目标路径构建可导入的 P5 课程包（含 `ch06`–`ch09` 策略、`P10` 只读 `bridge.js`、`P12` 固定本地 `vendor/bootstrap/bootstrap.min.css`，重算 `file_hashes` 并通过 `validate_package`）。

### 1.4 `services/agent/app/roles/p5_roles.py`（新建）
- 导出 `P5_ROLES: dict[str, RoleDefinition]`、`P5_ROLE_PROMPTS: dict[str, str]` 与 `build_p5_messages(...)`，覆盖 `logic`、`dom`、`interaction`、`responsive` 四个角色。

---

## 2. 实测验证命令与结果

1. **P5 专项与策略补丁回归**：
   ```powershell
   $env:PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
   .venv\Scripts\python.exe -m pytest -q tests/test_p5_chapters.py tests/test_policy_patch.py --basetemp=.pytest-p5
   ```
   结果：**55 passed in 56.89s**（覆盖 JS AST 分级与 POL-03 反绕过、`run_logic_cases` 通过/失败/死循环强杀、`capture_responsive` 三档视口与外部 CDN 拦截、`verify_storage_isolation` 与 `test_mode=True` 零污染、P11/P12 项目派生、`TaskService + FakeModel + compile_policy + Workspace` 端到端 P09–P12 成功与越界阻断流程，以及 P3 原全部策略测试）。

2. **策略编译、浏览器与运行时集成回归**：
   ```powershell
   $env:PLAYWRIGHT_BROWSERS_PATH="$PWD/.tools/browsers"
   .venv\Scripts\python.exe -m pytest -q tests/test_policy_compiler.py tests/test_browser.py tests/test_project_browser.py tests/test_runtime_policy_integration.py --basetemp=.pytest-p5-reg
   ```
   结果：**42 passed in 42.72s**。

---

## 3. 待主协调者后续统一接线清单

1. **`services/agent/app/roles/__init__.py`、`roles/prompts.py`、`roles/schemas.py`**：
   - 将 `P5_ROLES` 合并入 `ROLES`，将 `P5_ROLE_PROMPTS` 合并入 `ROLE_PROMPTS`，并在 `schemas.py` 的 `RoleName` Literal 中补入 `"logic"`、`"dom"`、`"interaction"`、`"responsive"`。
2. **`services/agent/app/main.py`**：
   - 在 `METHODS` / `WORKSPACE_METHODS` 中按需暴露 `logic.run_cases`、`preview.responsive`、`preview.storage_verify`（调用 `p5_browser_tools.py`）与 `project.derive_plan` / `project.derive`（调用 `p5_policies.derive_project_plan` / `derive_project_copy`），并在冻结打包分支确认 `--worker` / 模块入口可解析。
3. **`services/agent/app/workspace.py` / `runtime/service.py`**：
   - 若需在 `TaskService.preview_test` 或独立校验阶段自动触发 `run_logic_cases` / `capture_responsive`，接入 `p5_browser_tools`；在 `Workspace.dispatch` 接入项目派生方法。
4. **`courses/frontend/package/`**：
   - 审阅后将 `p5_policies.p5_policy_for("ch06".."ch09")` 策略与 `P09`–`P12` 的 `protected_files` / `bridge.js` / 本地固定 `vendor/bootstrap/bootstrap.min.css` 落盘到正式课程包并更新 `manifest.json` 哈希。
5. **前端 UI（`apps/desktop/`）**：
   - 展示 P09 逻辑用例执行结果卡、P10 只读事件桥提示、P11 交互状态与 `test_mode` 隔离预览开关、P12 三档视口截图/溢出对比卡片以及 P11/P12 项目派生向导入口。
