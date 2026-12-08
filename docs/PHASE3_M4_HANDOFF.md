# 第三阶段（第 3 批）开发交接与 MiniMax M4 执行提示词

> **执行状态：已由 MiniMax M4 于 2026-12-07 在本仓库执行完毕**（基线 `0ed10d4` → 工作区改动）。下方 Prompt 保留为可复现的执行记录；第三节列出实际落地结果与实测数据。

- **基线提交**：`0ed10d4`（已完成第 1 批智能体链路修复、第 2 批 AST 策略安全加固与角色对齐）
- **参考审计原文**：`docs/AUDIT_AND_ROADMAP.md`（第三节 `3.1`–`3.3` 与第五节 `第 3 批`）
- **适用模型建议**：MiniMax M4（1M 上下文）。为节省积分/Token，建议将 `reasoning_effort` 设为 `medium` 或 `high`（避免默认 `max` 产生过长思考链），并优先通过 1 个临时巡检脚本批量收集 `P01..P13` 与 `ch03..ch10` 问题明细后再集中修改。

---

## 一、可直接复制给 MiniMax M4 的任务 Prompt

```text
你正在接手仓库 `FrontendLearningAgent`（当前基线 commit: 0ed10d4）的「第三阶段（第 3 批）修复：课程检索、教材正文补齐与起始沙盒清理」。

请先阅读以下基准文档（不要修改它们，直到全部验证通过后再按要求更新）：
- `docs/AUDIT_AND_ROADMAP.md`（重点阅读第三节 `3.1`–`3.3` 与第五节 `第 3 批`）
- `docs/KNOWN_LIMITATIONS.md`
- `services/agent/app/course_index.py`
- `services/agent/app/curriculum.py`
- `services/agent/app/knowledge.py`
- `services/agent/app/p4_policies.py`、`services/agent/app/p5_policies.py`、`services/agent/app/p6_release.py`
- `services/agent/app/paths.py`
- `tests/eval_search.py`

### 省 Token 与环境硬约束（务必遵守）
1. **环境**：Windows PowerShell 5.1（勿用 `&&`/`||` 串联命令，用 `;` 或换行；Python 固定用 `.\.venv\Scripts\python.exe`）。
2. **Pytest 规范**：运行 pytest 时必须带上：
   `$env:CODEBUDDY_SAFE_DELETE_ENABLED = "0"`
   `.\.venv\Scripts\python.exe -m pytest -q -o "cache_dir=$env:TEMP\fla-pytest-cache" --basetemp="$env:TEMP\fla-pytest-tmp" ...`
   严禁在仓库根目录生成 `.pytest_cache`、临时 `.db` 或其他垃圾文件。
3. **先巡检再动手**：不要逐个打开 `courses/starters/P01..P13/` 里的几十个文件浪费输入 Token。先写一个一次性只读 Python 脚本（放到 `$env:TEMP` 运行），一次性打印出 `P01..P13` 每个文件的 `judge_paths` / `judge_html` / `judge_css` / `judge_js` 失败明细和缺失 `index.html`/断链情况，再统一制定修改方案。

---

### 核心开发任务（必须全部闭环）

#### 任务 1：解决 `ch03–ch10` `outline_only` 检索黑洞（`3.1`）
- **现状问题**：`courses/frontend/package/` 中 `ch03–ch10`（共 8 章 34 个单元）标记为 `material_state="outline_only"`，而 `CourseIndex.query()`（`course_index.py:56`）直接跳过非 `available`/`partial` 单元，导致搜索 `"flex 弹性布局"`、`"keyframes 关键帧动画"`、`"localStorage 本地存储"`、`"@media 媒体查询"` 时 0 条 `ch03–ch10` 命中。
- **要求**：
  1. 在 `_build_builtin_package`（`curriculum.py`）中，针对 `ch03–ch10` 的 `outline_only` 单元，结合 `curriculum.py` 中已有的 `_CHxx_KNOWLEDGE` / 摘要 / 知识条目（或补全教学摘要与核心知识点 Markdown 正文作为 `partial` 增强检索源），确保 `ch03–ch10` 在内置课程包中具备有效 `partial`/`available` 状态与可检索文本块（`source_chunks`）。
  2. 保持 `courses/frontend/package/` 原始目录作为只读上游或清晰标注生成边界，避免破坏已有 `test_courses.py` 契约。
  3. 实测验证：在临时 `Workspace` 运行 `ensure_builtin_curriculum` + `knowledge.query` 搜索 `"flex 弹性布局"`、`"keyframes 关键帧动画"`、`"localStorage 本地存储"`、`"@media 媒体查询"` 均能准确命中对应章节单元。

#### 任务 2：修复 `CourseIndex` 切片归属失真、多版本主键冲突与评测集（`3.3`）
- **现状问题**：
  1. `course_index.py:28` 使用 `owners.setdefault(ref["source_id"], unit["id"])` 将整本 `ch01-body.docx` / `ch02-body.docx` 全部切片错误归属到第一个单元。
  2. `course_index.py:41` 构造 `chunk_id = "unit_meta:" + unit["id"]` 未包含 `installation_id`，同课程安装两个版本（如 `0.0.1-test` 与 `0.0.2-test`）触发 `sqlite3.IntegrityError: UNIQUE constraint failed: index_chunks.chunk_id`。
  3. `tests/eval_search.py` 仅测试 40 组字面关键词对，缺少口语化查询与跨章防误召回测试。
- **要求**：
  1. 修复 `unit_meta` 的 `chunk_id` 为包含 `installation_id` 的全局唯一键（如 `f"unit_meta:{installation}:{unit['id']}"`），同时检查 `index_fts` 清理与重建逻辑，彻底消除多版本索引主键冲突。
  2. 改进 `owners` / `source_id` 归属逻辑：结合单元 `locator` / 标题 / 段落范围或关键词匹配为共享同一 `source_id` 的切片分配更准确的所属 `unit_id`（至少不再全部硬塞给第 1 个单元），并确保多单元都能被正确召回。
  3. 优化 `knowledge.py` / `course_index.py` 分词与召回权重（例如结合单元标题/标签/同义词扩展或降低超短双字词跨章误召回），并扩充 `tests/eval_search.py`：保留原有基线外，新增至少 15–20 组口语化学生提问（如 `"怎么让盒子居中"`、`"点击按钮换文字"`、`"手机屏幕自适应怎么写"`、`"本地保存数据"` 等）及章节命中率断言。

#### 任务 3：系统整治 `courses/starters/P01..P13/` 起始沙盒与策略边界（`3.2`）
- **现状问题**（详见 `AUDIT_AND_ROADMAP.md` `3.2` 明细表）：
  - 57 个媒体文件 + `P01/introduction-libai.html` 触发 `PATCH_SCOPE_DENIED`。
  - `P01/intrduction.txt` 拼写错误、`P04/css/libai-achievement.css` 命名错位、缺 `index.html` 的项目为 **P01、P02、P04、P05、P06、P07**（`P03`、`P08`–`P13` 已有入口）、`P07/css/dufu-achievement.css` 引用缺失的 `.ttf` 字体（且 `.ttf` 不在 `paths.py:5` `ALLOWED_EXT`）。
  - 多个 starter HTML/CSS 含有 `http-equiv`、`<style>`、`http:`、`mailto:`、`<marquee>`、`@font-face`、`overflow`、`float` 等触发自身所在章节 AST 策略报错的内容；`P12`/`P13` 的 `css/bootstrap.min.css`、`js/bootstrap.bundle.min.js`、`js/jquery.slim.min.js` 未加入 `protected_files`。
  - `curriculum.py:1363` `_inject_live_reload` 仅检测根目录 `style.css`，遗漏 `P04..P08, P12..P13` 的 `css/*.css`。
- **要求**：
  1. **写范围与保护边界**：
     - 保持 `ch01 <= ch02 <= ... <= ch10` **严格单调累积继承不变**！
     - 为各项目合理配置 `write_scopes` 或 `protected_files`：媒体目录（如 `images/*`、`audio/*`、`video/*`）只读保护或按需开放，避免智能体修改二进制资源时报错；`P01` 需允许编辑其 HTML 文件；`P12`/`P13` 的第三方压缩库（`css/bootstrap.min.css`、`js/bootstrap.bundle.min.js`、`js/jquery.slim.min.js`）应统一列入 `protected_files`（只读保护，不走 AST 改写）。
  2. **修复 Starter 文件本身缺陷**：
     - 修正 `P01/intrduction.txt` -> `introduction.txt`（同步检查引用）；清理或重命名 `P04/css/libai-achievement.css`；
     - 解决 `P07` 缺失 `.ttf` 字体断链问题（例如移除失效 `@font-face` 或改为安全系统字体栈，若需支持字体后缀再审慎评估 `paths.py`）；
     - 妥善解决 `P01`、`P02`、`P04`、`P05`、`P06`、`P07` 缺失 `index.html` 与 `release_preflight_check` / `Workspace.export` 之间的契约矛盾（例如为缺少 `index.html` 的项目补齐入口或调整入口约定，确保导出与预检可走通）；
     - 清理 starter HTML/CSS 中违背对应章节 AST 策略的遗留写法（如 `http-equiv`、`http:` 外链、`<marquee>`、`@font-face` 等），**保证每个项目 `P01..P13` 的非受保护文本文件在其对应章节策略下 100% 通过 `judge_change_set`**。
  3. 修复 `_inject_live_reload`（`curriculum.py:1363`）以兼容 `css/*.css` 路径。

#### 任务 4：升级 `BUILTIN_COURSE_VERSION` 与缓存失效刷新（`3.1`）
- 在 `curriculum.py` 提升 `BUILTIN_COURSE_VERSION`（例如从 `0.3.0-workbench` 升至 `0.3.1-workbench` 或引入包内容指纹校验），确保已有工作区 SQLite 数据库在启动/加载时能自动刷新新策略、新单元状态和索引，而不是被旧缓存锁死。

---

### 绝对禁止破坏的不变量（Phase 1 & Phase 2 遗产）
1. `ch01..ch10`（`include_electives=False` 与 `True`）必须保持 **严格单调累积**（`ch01 <= ch02 <= ... <= ch10`）。
2. 所有章节 `html.tags` 与 `HARD_DENY_TAGS` 必须 **零交集**（严禁把 `iframe` 加回白名单）。
3. 所有章节 `ROLES[role_id].outputs <= set(policy["output_types"])`。
4. 不得弱化 `policy/css.py`、`policy/js.py`、`policy/html.py`、`policy/patch.py` 的任何安全防绕过检查（如 `url("../..")`、`@import` 外链、POL-03、`root_anchored=True`）。
5. 不得修改 `services/agent/app/validators.py`（`test_core.py` 依赖其 ES2019 校验行为）。

---

### 验收标准与收尾
1. 运行完整 Python 回归测试集（含 `test_core.py`、`test_courses.py`、`test_policy_*.py`、`test_p3_cases.py`、`test_p4_chapters.py`、`test_p5_chapters.py`、`test_p6_memory_and_release.py`、`test_p4_p5_wiring.py`、`test_runtime_*.py` 及 `tests/eval_search.py`），全部通过（0 failed）。
2. 编写并运行一次全量检查：验证 `P01..P13` 每个项目的非受保护文件均能通过对应章节 `judge_change_set`，验证 `ch03–ch10` 中文/口语检索命中，验证多版本课程索引不再报 `IntegrityError`。
3. 更新 `docs/AUDIT_AND_ROADMAP.md`（将「三、3.1–3.3」与「第 3 批」标记为已完成并附实测数据）与 `docs/KNOWN_LIMITATIONS.md` 中已解除的限制项。
4. 完成后输出修改文件清单、关键设计决策与精确测试结果。
```

---

## 二、执行前给用户的操作建议

1. **推荐先在外部终端或代理工具里配置 MiniMax M4**（例如 `api.minimax.io` 或 `api.minimaxi.com` 的 OpenAI/Anthropic 兼容端点），把上面代码块里的 Prompt 完整发给它。
2. **控制积分消耗的两个关键点**：
   - 如果客户端支持设置 `reasoning_effort`，建议设为 `medium`（仅在解决 `CourseIndex` 归属/检索算法时调 `high`）。
   - 如果 M4 第一轮修改完出现部分 `P01..P13` 测试不通过，要求它“只重跑失败的单个 pytest 文件”，不要每次微调都跑 13 分钟全量套件，能省下大量重试轮次与积分。
3. **本阶段完成后**：再把仓库重新 `git commit` 一次，并按需运行 `scripts/package-sidecar.ps1` 重新打包桌面端内置的 `fla-agent.exe`。

---

## 三、实际落地结果（MiniMax M4 于 2026-12-07 执行）

### 3.1 任务 1：第 3–10 章检索黑洞
- `services/agent/app/curriculum.py` 新增 `OUTLINE_TEACHING`（`34` 个单元的核心知识点／常见提问／易错点）与 `_write_teaching_sources()`，在 `_build_builtin_package()` 内生成 `sources/builtin.ch03.md` … `builtin.ch10.md` 共 `8` 个内置来源，单元由 `outline_only` 升级为 `partial` 并按行区间建立 `source_refs`。
- 实测：内置包单元状态 `available 26 / partial 34`，`knowledge.query` 的 `allowed_units` 由 `26` 升至 `60`；`flex 弹性布局`、`keyframes 关键帧动画`、`localStorage 本地存储`、`@media 媒体查询`、`怎么让盒子居中`、`点击按钮换文字`、`手机屏幕自适应怎么写`、`本地保存数据` 等均命中对应章节单元。

### 3.2 任务 2：切片归属、主键冲突与评测
- `course_index.py` 新增 `resolve_owner()` 与 `CourseIndex.source_refs()`：段落号精确匹配 → 行区间重叠 → 最近段落 → 单候选回退；多个候选且无法定位时留空，不再把整本正文记到某个单元名下。
- `unit_meta` 主键改为 `unit_meta:<installation_id>:<unit_id>`；召回条件收紧为“已授权单元 或 已授权来源的未归属切片”。
- 实测：内置教学提要切片分布在 `34` 个不同单元（未归属切片 `0`）；`tests/eval_search.py` 新增 `21` 组口语化查询，章节命中率 `21/21 = 1.0`，无关查询零召回（`artifacts/reports/p3-eval-colloquial.json`）；新增多版本索引回归测试，`0.0.1-test` 与 `0.0.2-test` 先后索引不再报 `IntegrityError`。

### 3.3 任务 3：起始沙盒与策略边界
- 整改 `P01..P13` 起始文件：清除 `http-equiv`、越章 `<style>`/CSS、`<iframe>`、`<marquee>`、`http:`/`mailto:` 外链、`@font-face` 断链字体、`overflow`/`overflow-wrap`/`float` 等越章属性与未开放 `data-*` 属性；`P01/intrduction.txt` → `introduction.txt`；删除 `P04/css/libai-achievement.css` 错名空文件；`P07` 字体改系统字体栈；`P01`/`P02`/`P04`/`P05`/`P06`/`P07` 的 `index.html` 由 `_scan_starter_dir()` 自动合成；媒体素材与第三方压缩库统一列入只读 `protected_files`。
- `ch01` 写范围新增 `*.html`（项目一需在第 1 章即可改写自己的页面）；`_inject_live_reload` 兼容 `css/*.css`。
- 实测：基于**已安装课程包**的 `course_assignments.protected_files` 复核，`13` 个项目、`35` 个非受保护文本文件全部通过对应章节 `judge_change_set`（`PROBLEMS = 0`）；改写前后 HTML 可见文本比对无教学内容丢失（`files_with_loss = 0`），解析错误与整改前一致（均为原文件既有问题）。

### 3.4 任务 4：版本与缓存失效
- `BUILTIN_COURSE_VERSION` 由 `0.3.0-workbench` 升级为 `0.3.1-workbench.<内容指纹>`；`curriculum.builtin_content_fingerprint()` 对 `ch01–ch10` 策略 JSON、教材原稿 `manifest.json` 与 `OUTLINE_TEACHING` 计算指纹，任一内容变化即换版，既有工作区自动重建策略、单元状态与索引。

### 3.5 新增与更新的测试
- `tests/eval_search.py`：`test_builtin_curriculum_colloquial_retrieval_hits_expected_chapter`（口语化章节命中率 + 无关查询防误召回）。
- `tests/test_course_index.py`：`test_two_course_versions_can_be_indexed_without_chunk_id_conflict`（多版本主键回归）。
- `tests/test_workbench_rearchitecture.py`：`test_all_starter_projects_pass_their_chapter_policy`（`P01..P13` 全量策略合规回归）+ 受保护文件契约更新（媒体/压缩库只读保护）。
