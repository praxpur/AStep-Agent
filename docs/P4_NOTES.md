# P4（第 1–5 章完整能力）实施说明

## 1. 新增文件清单

1. `services/agent/app/git_assist.py`
2. `services/agent/app/p4_policies.py`
3. `services/agent/app/roles/p4_roles.py`
4. `tests/test_p4_chapters.py`
5. `docs/P4_NOTES.md`（本文件）

> 严格遵守并发文件所有权约束，未修改 `main.py`、`storage.py`、`workspace.py`、`policy/*`、`roles/__init__.py`、`roles/prompts.py`、`runtime/*`、`apps/desktop/*`、`packages/*`、`courses/frontend/package/*`、`docs/IMPLEMENTATION_STATUS.md` 及任何 P5 文件。

---

## 2. 模块能力与导出接口

### 2.1 `services/agent/app/git_assist.py`
- **`detect_git(project_root: Path | str | None = None) -> dict[str, Any]`**
  - 使用 `shutil.which("git")` 与 `subprocess.run(["git", "--no-optional-locks", ...], shell=False, timeout=5)` 执行白名单内的只读 Git 命令（`--version`、`rev-parse`、`symbolic-ref`、`status`、`log`、`diff`），绝不执行写操作或任意终端命令。
  - 若 `project_root` 自身非独立 Git 仓库（`rev-parse --show-toplevel` 不等于项目目录）或本机缺失 Git，返回 `git_available: False`、`fallback: "local_snapshots"`、`local_snapshots_supported: True` 与中文说明，保证本地工作台快照与恢复可独立使用。
- **`git_status_summary(project_root: Path | str) -> dict[str, Any]`**
  - 校验目录合法性，拒绝空路径、相对路径、`..` 路径穿越、UNC/设备路径以及符号链接/目录联接（抛出 `Fault("PATH_DENIED", ...)`）。
  - 返回分支、变更计数（`modified`/`added`/`deleted`/`untracked`/`renamed`/`other`）、条目清单、`diff_stat` 与最近一次提交摘要；非 Git 仓库或缺失 Git 时降级返回空摘要与 `fallback: "local_snapshots"`。

### 2.2 `services/agent/app/p4_policies.py`
- **`p4_policy_for(chapter_id: str, *, include_electives: bool = False) -> dict[str, Any]`**
  - `ch01`（`environment`）：`write_scopes=["index.html"]`、`html_rules` 仅开放最小 HTML5 页面骨架，`css_rules={}`、`js_rules={}`，禁止样式与脚本。
  - `ch02`（`semantic`）：`write_scopes=["index.html", "*.html"]`，开放 HTML5 语义标签、超链接、媒体（`img`/`audio`/`video`/`source`/`picture`/`iframe` 等）、表格（`table`/`thead`/`tbody`/`tfoot`/`tr`/`th`/`td`/`caption` 等）、表单与无障碍（`form`/`label`/`input`/`textarea`/`select`/`option`/`button`/`fieldset`/`legend` 等）及 `relative`/`fragment` URL；`css_rules={}`、`js_rules={}`，严格阻断 `<style>`、`style=`、`<script>`、`onclick`、`javascript:`。
    - 说明：课程策略白名单中按第 2 章教材范围包含 `iframe`，而冻结裁决模块 `app/policy/html.py` 中 `HARD_DENY_TAGS` 仍硬性拒绝 `<iframe>` 写入。
  - `ch03`（`visual`）：直接读取并复用 `tests/fixtures/p3-corpus/ch03.policy.candidate.json`。
  - `ch04`（`layout`）：在 `ch03` 基础上开放盒模型、尺寸/溢出、浮动定位与 Flex/Grid（`box-sizing`、`margin*`、`padding*`、`width`/`height`/`min-*`/`max-*`、`overflow*`、`float`/`clear`、`position`/`top`/`right`/`bottom`/`left`/`z-index`、`display` 开放 `flex`/`inline-flex`/`grid`/`inline-grid`/`flow-root`、`flex*`/`justify-content`/`align-*`/`order`、`grid*`/`gap`/`row-gap`/`column-gap`/`place-*` 等），`at_rules` 仅保留 `["import"]`（严禁 `@media`），`js_rules` 全拒绝。
  - `ch05`（`motion`）：在 `ch04` 基础上开放滤镜混合（`filter`/`backdrop-filter`/`mix-blend-mode`）、过渡（`transition*`）、变形（`transform*`/`perspective*`/`backface-visibility`）与关键帧动画（`animation*`/`will-change`、`at_rules` 开放 `keyframes`）；仅当 `include_electives=True` 时开放选学特性（`@starting-style` 与 `scroll-timeline*`/`animation-timeline`/`view-timeline*`/`transition-behavior`），默认关闭阻断；严禁 `@media`。
- **`compile_p4_policy(...) -> CompiledPolicy`**：便捷调用 `app.policy.compile_policy` 编译第 1–5 章策略（`ch05` 默认设置 `protected_files=("reduced-motion.css",)`）。
- **`REDUCED_MOTION_FILE`** / **`REDUCED_MOTION_TEMPLATE`**：第 5 章只读受保护减少动态 CSS 模板（`@media (prefers-reduced-motion: reduce)`）。
- **`build_p4_course_package(destination: Path | str, *, include_electives: bool = False) -> Path`**：基于 `courses/frontend/package` 在目标目录组装含第 1–5 章 P4 试行策略（`ch03` 保留 `id="ch03.policy"` 以匹配 `P04`/`P05`）、`P01–P07` 可写范围与 `P08` 只读模板 `reduced-motion.css` 的独立可导入课程包，并重算全量 `file_hashes`，不修改 `courses/frontend/package/` 原稿。
- 静态检查辅助（基于 `tinycss2` / `html5lib`）：
  - `check_no_media_queries(css_source, path="style.css")`
  - `check_ch04_layout_risks(css_source, *, path="style.css", viewport_width=375)`
  - `check_ch05_reduced_motion(html_source="", css_source="", *, protected_template_name=REDUCED_MOTION_FILE, project_files=None)`

### 2.3 `services/agent/app/roles/p4_roles.py`
- **`P4_ROLES: dict[str, RoleDefinition]`**：定义 `environment`、`semantic`、`layout`、`motion`、`asset` 五个角色；其中 `asset` 仅允许 `diagnostic_report` 与 `design_spec`，不允许输出 `patch_proposal`。
- **`P4_ROLE_PROMPTS: dict[str, str]`** 与 **`P4_COMMON_RULES`**：中文角色系统提示词，不含任何要求放宽或忽略规则的措辞。
- **`get_p4_role`**、**`p4_supports`**、**`build_p4_messages`**：复用 `app.roles.schemas`（`PatchProposal` / `DesignSpec` / `DiagnosticReport`）。

---

## 3. 离线测试验证记录

执行命令（`FakeModel` + 真实 `compile_policy` + 真实 `Workspace` + 真实 `CourseStore.import_directory`）：

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_p4_chapters.py --basetemp=.pytest-p4
```

实测结果：**15 passed in 18.11s**（退出码 0）。覆盖范围：
- `git_assist`：无 Git 时降级 `local_snapshots` 并验证 `Workspace` 快照恢复；非 Git 目录降级；真实 Git 仓库只读分支/状态/提交检测；路径穿越与非法目录拒绝；
- `p4_roles`：5 个角色与安全提示词校验、`asset` 不可产 `patch_proposal`；
- `p4_policies`：ch01–ch05 编译、独立课程包构建与 `CourseStore.import_directory` 导入校验；
- Ch01/P01：环境诊断、最小 HTML 生成、`style.css` / `<style>` / `<script>` 阻断；
- Ch02/P02/P03：语义 HTML5 / 表格 / 无障碍表单通过，`<style>`、`style=`、`<script>`、`onclick`、`javascript:` 严格阻断；
- Ch04/P06/P07：盒模型/浮动定位/Flex/Grid 通过，`@media` 与 JS 阻断，窄窗口固定宽溢出与浮动清除检查；
- Ch05/P08：滤镜混合/过渡/变形/`@keyframes` 通过，未开选学时 `@starting-style` 与 `animation-timeline` 阻断、开启后放行，受保护 `reduced-motion.css` 修改与删除阻断，`@media` 阻断，模板缺失/篡改检测；
- Ch03/P04/P05：通过 P4 组装课程包兼容编译运行。

---

## 4. 后续主协调者统一接线清单

1. **角色注册与提示合并**
   - `services/agent/app/roles/__init__.py`：将 `P4_ROLES` 合并进 `ROLES`（按需更新 `__all__`）。
   - `services/agent/app/roles/prompts.py`：将 `P4_ROLE_PROMPTS` 合并进 `ROLE_PROMPTS`。
   - `services/agent/app/roles/schemas.py`：将 `RoleName` Literal 扩展纳入 `environment`、`motion`、`asset`（以便跨角色 `Handoff.role` 校验支持 P4 角色）。
2. **协议 / RPC 入口接线**
   - `services/agent/app/main.py`：暴露 `git.detect`（调用 `git_assist.detect_git`）、`git.status`（调用 `git_assist.git_status_summary`），以及第 4/5 章静态检查辅助与选学开关参数（`include_electives`）。
3. **正式课程包合并**
   - 经教研审阅后，将 `p4_policy_for("ch01".."ch05")` 与 `P01–P08` `protected_files` / `reduced-motion.css` 模板合入 `courses/frontend/package/` 并更新 `manifest.json` 哈希。
4. **桌面端 UI 接线（`apps/desktop/*`、`packages/*`）**
   - 首页与工作台状态栏展示 `detect_git` 结果，并在 `fallback == "local_snapshots"` 时明确提示使用本地快照；
   - 第 5 章项目界面提供受保护文件只读标识（`reduced-motion.css`）与选学特性开关（默认关闭）。
