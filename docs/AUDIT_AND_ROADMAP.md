# 全面代码审计与优先级改进路线（Audit & Roadmap）

版本基线：`v0.3.0` · 审计基线：基于仓库代码、测试用例、课程包及运行产物只读核验

本文档完整记录对 `Frontend Learning Agent` 仓库四个维度的深度技术审计结果及五批优先级改进路线。所有文件路径、行号与计数均基于只读实测与逐行核验。

> **状态总览**
> - **一、智能体与大模型链路的核心体验短板**：已完成并验证
> - **二、AST 策略引擎安全漏洞与规则不一致**：已完成并验证
> - **三、教学内容、课程检索与评测闭环短板**：3.1–3.3 已完成并验证；3.4–3.6 待后续分批修复
> - **四、桌面端工程、开发体验与契约漂移**：待后续分批修复

---

## 一、智能体与大模型链路的核心体验短板

> **当前状态：已完成并验证**（前端 `npm.cmd run build` 通过、11 份 Python 回归测试集 155 passed / 0 failed / 0 skipped、`scripts/verify-workbench-ui.py` 无头 Playwright 端到端 10 项全过，`native_gui_tested=false`）

### 1.1 全量覆写与输入上下文盲截断（`PatchChange` / `apply.py` / `_read_excerpts`）

- **仅支持全量覆写 Schema**：`services/agent/app/roles/schemas.py:31-32,42-45` 中 `PatchChange(StrictModel)`（`extra="forbid"`）仅接受 `content: str | None`（“文件的完整内容”），缺少局部增量 `diff`/`edit`/`hunk` 字段。同时 JSON Schema 允许 `content` 为 `None`，但 `services/agent/app/policy/patch.py:121-124` 会在策略校验阶段以 `PATCH_DESTRUCTIVE_DENIED` 拒绝 `None` 或纯空白内容。
- **提示词强制整文件输出**：`services/agent/app/roles/prompts.py:50` 的 `INTENT_TASKS["generate"]` 强制模型“每项填写该文件的完整内容”。
- **底层原子整文件替换**：`services/agent/app/runtime/service.py:1578-1589` 与 `services/agent/app/runtime/apply.py:182-189` 通过 `_changes_from_validated` 将 `content` 编码为完整 UTF-8 字节，并经 `services/agent/app/workspace.py:88-98,109-138` 的 `Workspace.mutate` -> `_replace` 原子替换整个文件。
- **上下文截断导致盲目覆写**：`services/agent/app/runtime/service.py:1777-1823` 的 `_read_excerpts` 跳过 `> 32,768` 字节的文件（`service.py:1810`）、最多读取 `6` 个文件 / 总计 `10,000` 字符（`service.py:1802`）、单文件截断至 `3,000` 字符（`service.py:1817-1820`），且 `services/agent/app/roles/prompts.py:127` 进一步将其裁剪至 `18,000` 字符。学生文件超过 `3 KB`（或 `32 KB`）时，模型根本看不到文件尾部却必须输出整文件 `content`，显著推高 Token 消耗与延迟，并存在静默删除或截断未见代码的风险。

### 1.2 同步无流式调用、取消卡槽位与吞掉 4xx/5xx 报错

- **同步阻塞、无流式进度事件**：`services/agent/app/runtime/model.py:19,133-141,154-169` 中 `CompatibleChatClient._post` 使用同步 `httpx.Client`（`DEFAULT_TIMEOUT = 150.0`），`_payload` 未发送 `"stream": True`；`TaskService.specialist_async`（`services/agent/app/runtime/service.py:639-649`）通过 `asyncio.to_thread(...)` 执行 `_complete_model`。模型生成期间前端收不到任何局部 Token/字符进度（仅在调用前发 `node.start`、完成后发 `specialist.drafted`）。
- **协作式取消无法释放并发槽位**：`TaskService.cancel`（`services/agent/app/runtime/service.py:255-273`）仅置位 `threading.Event` 并将数据库任务标记为 `cancelled`，既不取消 `_active_task`，也不中止/关闭进行中的 `httpx.Client` 请求（`model.py:187-228` 内无取消检查）。而 `services/agent/app/main.py:52,58` 与 `service.py:1090-1092`（`require_background_slot`）在 `_active_task` 未 `.done()` 前会以 `BUSY` 拒绝新任务，`main.py:355`（`drain`，`service.py:1110-1112`）也会等待 `_active_task`。用户取消任务后仍会被阻塞，直到上游 HTTP 返回或触发 `150s` 超时。
- **吞掉上游 HTTP 错误正文**：`CompatibleChatClient._post`（`model.py:192-218`）在 `401/403`、`429`、`>=500`、`>=400` 分支均未读取 `response.read()` 即抛出 `ProviderError`，彻底丢失上游 JSON 错误明细（例如 strict schema 触发 HTTP 400 的字段错误、上下文超限或限流原因）。同类遗漏同样存在于 `services/agent/app/providers.py:90-95`（`probe`）与 `services/agent/app/image_generation.py:55-56,73-74`（`generate_image`）。

### 1.3 `native_schema=False` 缺少提示词 Schema 注入与 Strict Schema 摩擦

- **未向非原生网关注入 Schema**：`services/agent/app/runtime/model.py:154-169` 在 `native_schema=False` 时仅省略 `response_format`，从未把 JSON Schema 注入 `messages`；`services/agent/app/runtime/service.py:695-703` 的 `_specialist_steps` 也只把 `json_schema(output)` 传给 `model.complete(messages, schema=...)`，未传入 `build_messages(...)`。
- **提示词规则与输入参数脱节**：`services/agent/app/roles/prompts.py:36,48-71,97-149` 中 `COMMON_RULES` 要求模型“符合给定的 JSON Schema”，但 `build_messages` 未接收 `schema` 或 `output_type` 参数；`INTENT_TASKS` 也未给出确切字段结构（如 `PatchChange` 的 `{path, content, rationale}`、`handoff` 的 `{role, reason}`、`DiagnosticReport.summary` / `Finding` 的 `{code, message, path, line, hint, evidence}`、`DesignSpec.summary`）。`native_schema=False` 网关在第 1 轮只能猜测字段名，白白浪费 `services/agent/app/runtime/budget.py:16` 设定的 `repair_limit=2` 自修复预算。
- **独立角色构建器与探活接口同样缺失**：`services/agent/app/roles/p4_roles.py:14,90,118-154,166` 导入并导出了 `json_schema`，但 `build_p4_messages` 从未使用；`services/agent/app/roles/p5_roles.py:81-105` 的 `build_p5_messages` 同样未注入 Schema（且 `p4_roles`/`p5_roles` 的 `build_*_messages` 及 `services/agent/app/roles/p6_roles.py:1-38` 当前均未被 `service.py:695` 调用）。`services/agent/app/providers.py:66,71-75,113` 的 `probe` 在 `native_schema=False` 时也未注入 `ProbeResult.model_json_schema()`。
- **Strict `response_format` 兼容性风险**：`json_schema("patch_proposal")`（`schemas.py:42-65,159-160`）导出的 `PatchChange` 仅将 `["path"]` 放入 `required`（因 `content`/`rationale` 存在默认值），且 `content` 与 `handoff` 同时携带 `anyOf` 与 `default`，部分严格校验 `response_format`（`model.py:166`，`"strict": True`）的 OpenAI 兼容网关会以 HTTP 400 拒绝。

### 1.4 生图接口仅支持 `b64_json`

- `services/agent/app/image_generation.py:81`：强制假设响应结构为 `payload["data"][0]["b64_json"]`，若网关返回 `url` 而非 `b64_json` 则直接失败。

### 1.5 Handoff 跨角色流转丢失上下文与 `validate_policy` 修复门控不一致

- **移交理由与摘要丢失**：`services/agent/app/runtime/service.py:707-729` 在 `handoff` 循环中切换 `role_id` 重建 `messages` 时，未将前序草案的 `summary` 与 `handoff.reason` 传递给下游角色的 `context`/`feedback`，导致接收角色不知为何被转交。
- **`validate_policy` 门控差异**：`services/agent/app/runtime/service.py:808-812` 在 `hasattr(self.model, "remaining")`（`FakeModel`）时跳过自修复分支，与 `validate_schema`（`service.py:761`）不一致。

---

## 二、AST 策略引擎安全漏洞与规则不一致

> **当前状态：已完成并验证**（`ch01..ch10` Python 策略不变式与安全核验 `ALL_PYTHON_CHECKS_PASSED`；12 份 Python 回归测试集 **336 passed, 1 skipped** [`test_courses.py` 目录联接权限跳过], **0 failed**）

### 2.1 `css.py` `@import` 与 `url()` 校验绕过漏洞

- **已实测绕过用例**：在 `.venv` 中实测调用 `judge_css` 检查 `@import "https://evil.com/a.css";`、`@import "../../secret.css";`、`url("../../secret.png")` 以及 `url("/abs/path.png")`，**全部返回 `PASS`**。
- **代码定位与成因**（`services/agent/app/policy/css.py:37-47,50-71,229-242` 及 `services/agent/app/p4_policies.py:410,745`）：
  1. `_at_rule`（`css.py:236`）调用 `_unknown_in(rule.prelude)` 检查 `@import` 参数，但 `_unknown_reason`（`css.py:50-71`）仅检查 `url` 与 `function` 类型 token，直接忽略了 `string` 类型 token。
  2. `_external_reason`（`css.py:37-47`）仅检测 `//` 与 `scheme:`，缺少 `services/agent/app/policy/html.py:36-48` 已实现的 `..`、前导 `/` 与 `\` 本地路径穿越校验。

### 2.2 `esprima 4.0.1` 阻断现代 JS 与 `async/await`

- **已实测阻断行为**（`services/agent/app/policy/js.py:21,181-189`、`services/agent/app/p5_policies.py:36-80`）：在 `.venv`（`esprima==4.0.1`）中实测：
  1. ES2020+ 常用语法（可选链 `a?.b`、空值合并 `a ?? b` / `a ??= 1`、数字分隔符 `1_000`、类字段 `class A { x = 1; }`）直接触发解析异常，`judge_js` 返回 `UNKNOWN (JS_UNKNOWN)`，并经 `services/agent/app/policy/__init__.py:69-71`（`Verdict.blocked`）阻断。
  2. `async function f() { return await g(); }` 可被解析，但产生 `AwaitExpression` 节点；该节点缺失于 `_SAFE_JS_NODES`（`p5_policies.py:36-80`），被 `js.py:294-295` 以 `JS_NODE_DENIED` 拒绝。

### 2.3 `iframe` 章节白名单与 `HARD_DENY_TAGS` 冲突

- `services/agent/app/p4_policies.py:70,588,655-656` 在 `ch02` 的 `html_rules.tags` 中允许 `"iframe"`（经单调累加策略实测扩散至 `ch02..ch10`）。
- 与之冲突的是，`services/agent/app/policy/html.py:21,122-124` 将 `"iframe"` 列入 `HARD_DENY_TAGS`，导致实际校验时一律返回 `HTML_TAG_DENIED: "标签 <iframe> 永不开放"`。

### 2.4 `p5_roles` / `p4_roles` 与单调累积策略脱节

- **过时模块注释**：`services/agent/app/roles/p5_roles.py:3` 仍保留过时文档字符串“独立模块存放，后续由主协调者统一接入”，实际早已在 `services/agent/app/roles/__init__.py:63,68,71` 接入。
- **角色描述滞后于单调继承**：
  - `roles/p5_roles.py:17,48`（`logic`，ch06）仍指示“你只编写纯逻辑 JS 提案或诊断报告”，未反映 `p5_policies.py:644-646`（`ch06`）已单调继承 `ch01–ch05` 的 `write_scopes`（`index.html`、`*.html`、`*.css`、`*.md`、`*.txt`）及 `html_rules`/`css_rules`。
  - `roles/p5_roles.py:39,73-77`（`responsive`，ch09）仅覆盖 CSS `@media` 与 Bootstrap，遗漏已继承的 `ch06–ch08` JS 权限（`document`、`localStorage`、`*.js`，见 `p5_policies.py:766,775`）。
- **角色允许输出与章节 `output_types` 不一致**：
  - `P5_ROLES["responsive"].outputs`（`p5_roles.py:39`）包含 `"diagnostic_report"`，但 `p5_policies.py:757`（`ch09.output_types`）未包含。
  - `P4_ROLES["environment"].outputs`（`p4_roles.py:21`）包含 `"design_spec"`，但 `p4_policies.py:466`（`ch01.output_types`）未包含。

---

## 三、教学内容、课程检索与评测闭环短板

> **当前状态：3.1–3.3 已于第三批完成并验证；3.4–3.6 待后续分批修复**
>
> **行号口径**：3.1–3.3 的「整改前实测」描述与行号均基于基线 commit `0ed10d4`；第三批修复后的实现位置见各节末尾的「第三批修复结果」块（按函数名引用，不受行号漂移影响）。

### 3.1 `ch03–ch10` `outline_only` 导致的检索静默黑洞与缓存锁死

- **课程包正文覆写边界**（`courses/frontend/package/manifest.json:4-8`，`frontend.textbook@0.1.1-draft`；见 `courses/frontend/README.md:5-8`、`courses/frontend/REVIEW_NOTES.md:117,134`、`docs/KNOWN_LIMITATIONS.md:26`）：
  - `ch01–ch02`（共 `26` 个单元）为 `available`（含 `.docx`/`.html` 教材正文），而 `ch03–ch10`（共 `8` 章 `34` 个单元，如 `chapters/ch03.json:6`、`knowledge/ch04.3.flex.json:10`）仍标记为 `outline_only`（仅含 `toc.undergraduate` 目录条目），且原始包策略规则为空、`policy_approval="not_approved"`（`services/agent/app/courses.py:130`）。
  - `services/agent/app/curriculum.py:586-824,883-1010`：`_build_builtin_package` 在 `resolve_source_package()` 成功时拷贝 `courses/frontend/package/`（`885-887`），仅用 `p4_policy_for`/`p5_policy_for`/`p6_policy_for`（`include_electives=False`）替换 `policies/ch01..ch10.json` 并用 `courses/starters/` 替换 `assignments/Pxx/starter/`；而 `_synthesize_fallback_package`（`586-824`，包含单行 `partial` 摘要与 `builtin-outline.md`）仅在 `resolve_source_package()` 返回 `None` 时才会运行（`888-889`）。
- **实测检索黑洞（整改前实测，第三批已修复）**：因为 `_build_builtin_package` 保留了 `courses/frontend/package/` 中 `ch03–ch10` 单元的 `material_state="outline_only"`，虽然 `curriculum.py:1051-1066` 将全部 `60` 个单元写入 `course_progress`，但 `CourseIndex.query()`（`services/agent/app/course_index.py:56`）会直接跳过非 `available`/`partial` 单元（`if data["material_state"] not in {"available","partial"}: continue`）。在临时 `Workspace` 运行 `ensure_builtin_curriculum` + `knowledge.query` 实测确认：`allowed_units=26`（仅含 ch01–ch02），搜索 `"flex 弹性布局"`、`"keyframes 关键帧动画"`、`"localStorage 本地存储"` 与 `"@media 媒体查询"` 时 **0 条 `ch03–ch10` 命中**（仅误召回共享“布局/动画/本地/媒体”双字词的 ch01/ch02 片段）。
- **既有 SQLite 库不自动刷新（整改前实测，第三批已通过版本指纹修复）**：整改前 `ensure_builtin_curriculum` 按 `(BUILTIN_COURSE_ID, BUILTIN_COURSE_VERSION)`（`0.3.0-workbench`）缓存安装包，若不提升版本号，既有工作区数据库不会更新策略或单元元数据（仅 `courses/starters/` 在 `1071,1116` 实时重扫）。

### 3.2 `P01..P13` 初始沙盒与策略/命名/字体冲突实测明细

在 `.venv` 中直接针对 `courses/starters/P01..P13/` 运行各章 `p4_policy_for`/`p5_policy_for`/`p6_policy_for`（`protected_files=()`）只读核验，结果如下：

1. **写入范围不匹配（共 `58` 个文件触发 `judge_paths` -> `PATCH_SCOPE_DENIED`）**：
   - `p4_policies.py:476,711,731,762`、`p5_policies.py:644,682,722,766`、`p6_release.py:83`：`write_scopes` 从未包含 `images/*`、`audio/*`、`video/*` 或任何媒体文件后缀，导致全部 **`57`** 个起始媒体文件被拒（`P01`: 2、`P02`: 5、`P03`: 2、`P04`: 4、`P05`: 5、`P06`: 6、`P07`: 10、`P08`: 12、`P12`: 11）。
   - `P01/introduction-libai.html`（`ch01`）：`PATCH_SCOPE_DENIED`（`ch01` `write_scopes=['index.html', 'docs/*.md', '*.md', '*.txt']`，见 `p4_policies.py:476`），导致智能体无法修改 `P01` 唯一的 HTML 文件。
2. **文件拼写错误、命名错位、缺口与断链**：
   - `courses/starters/P01/intrduction.txt`：文件名拼写错误（见 `courses/frontend/REVIEW_NOTES.md:35`）。
   - `courses/starters/P04/css/libai-achievement.css`：`P04`（“杜甫个人成就页面（1）”）目录下残留李白命名 CSS 文件。
   - `P01, P02, P04, P05, P06, P07` 均缺少 `index.html`（而 `release_preflight_check` 在 `p6_release.py:153,220` 与 `Workspace.export` 在 `workspace.py:250` 均强制要求 `index.html`；`curriculum.py` 的 `_inject_live_reload` 仅检测根目录 `style.css`，而 `P04..P08, P12..P13` 将样式置于 `css/*.css`）。
   - `courses/starters/P07/css/dufu-achievement.css:3`：`url("../font/三极行楷简体-粗.ttf")` 引用缺失的 `font/三极行楷简体-粗.ttf`（且 `.ttf` 未被列入 `services/agent/app/paths.py:6` 的 `ALLOWED_EXT`）。
   - `courses/starters/P09/app.js`、`P10/app.js`、`P11/app.js`：仅为 2 行占位注释（`// 起始脚本：具体逻辑待教材正文确认后补全，当前不包含任何函数。`）。
3. **逐项目 AST（`judge_html` / `judge_css` / `judge_js`）违规实测**（全量 `PatchChange` 若未重写或剔除起始模板代码将被直接拦截）：

| 项目 | 章节 | 实测结果与明细 |
|---|---|---|
| `P01` | `ch01` | `introduction-libai.html` 失败（`2` 项：`HTML_ATTRIBUTE_DENIED` `http-equiv`、`HTML_TAG_DENIED` `<style>`）；`intrduction.txt` 通过 |
| `P02` | `ch02` | `introduction-libai.html` 失败（`2` 项：`http-equiv`、`<style>`）；`libai-representativeworks1.html` 失败（`1` 项：`http-equiv`）；`李白代表作品素材.txt` 通过 |
| `P03` | `ch02` | `index.html` 与 `调查问卷素材.txt` 通过（仅 2 张图片受 `write_scopes` 拦截） |
| `P04` | `ch03` | `dufu-achievement.html` 失败（`4` 项：`http-equiv`、3 处 `HTML_URL_DENIED` `http:`）；`css/libai-achievement.css` 与 `css/main.css` 通过 |
| `P05` | `ch03` | `css/main.css` 失败（`2` 项：`CSS_PROPERTY_DENIED` `overflow-x` L8、`overflow` L16）；`introduction-libai.html` 失败（`2` 项：`http-equiv`、`CSS_PROPERTY_DENIED` `float` L21）；`libai-representativeworks2.html` 失败（`3` 项：`http-equiv`、`HTML_TAG_DENIED` `<iframe>` 来自 `html.py:21`、`HTML_URL_DENIED` `http:`）；`css/libai-representative.css` 通过 |
| `P06` | `ch04` | `libai-experience1.html` 失败（`4` 项：`http-equiv`、`HTML_TAG_DENIED` `<marquee>`、2 处 `HTML_URL_DENIED` `http:`）；`css/libai-experience.css` 与 `css/main.css` 通过 |
| `P07` | `ch04` | `css/dufu-achievement.css` 失败（`1` 项：`CSS_AT_RULE_DENIED` `@font-face` L1）；`dufu-achievement1.html` 失败（`5` 项 = `3` fail + `2` notice：`CSS_PROPERTY_DENIED` `overflow-wrap` L31、`HTML_URL_DENIED` `mailto:` 与 `http:`，外加 2 条 `HTML_EXTERNAL_SHEET` notice）；`css/main.css` 通过 |
| `P08` | `ch05` | `index.html` 失败（`4` 项 = `2` fail + `2` notice：`HTML_URL_DENIED` `mailto:` 与 `http:`，外加 2 条 notice）；`reduced-motion.css` 未通过 `judge_css`（`CSS_AT_RULE_DENIED` `@media` L2，运行时 via `curriculum.py:931` 设为受保护文件）；`css/index.css` 与 `css/main.css` 通过 |
| `P09` | `ch06` | 全部文件通过（`app.js` 为 2 行占位注释） |
| `P10` | `ch07` | 全部文件通过（`P10/bridge.js` 运行时 via `curriculum.py:935` 设为受保护文件） |
| `P11` | `ch08` | 全部文件通过 |
| `P12` | `ch09` | `index.html` 失败（`4` 项 = `2` fail + `2` notice：`HTML_TAG_DENIED` `<script>` x2 L37-38 + 2 条 notice）；`css/bootstrap.min.css` 失败（`688` 项：`-ms-flex*`、`-webkit-*`、`data:` URL、CSS 自定义属性）；`js/bootstrap.bundle.min.js` 失败（`4,461` 项）；`js/jquery.slim.min.js` 失败（`2,743` 项）；`css/bjy.css` 与 `vendor/bootstrap/bootstrap.min.css`（via `curriculum.py:943` 受保护）通过。注：`P12` 未保护 `css/bootstrap.min.css`、`js/bootstrap.bundle.min.js` 与 `js/jquery.slim.min.js` |
| `P13` | `ch10` | `index.html` 失败（`58` 项 = `56` fail + `2` notice：`38` 项 `HTML_TAG_DENIED` [36 个 `{http://www.w3.org/2000/svg}svg/title/rect/text` + 2 个 `<script>`]、`13` 项 `HTML_ATTRIBUTE_DENIED` [`data-toggle`/`data-target`/`data-ride`/`data-slide-to`/`data-slide`]、`5` 项 `CSS_PROPERTY_DENIED` [`text-anchor`/`*-user-select`]）；`css/bootstrap.min.css`（`688` 项）、`js/bootstrap.bundle.min.js`（`4,461` 项）、`js/jquery.slim.min.js`（`2,743` 项）均失败；`css/main.css` 通过；`P13` 的 `protected_files=[]`（`curriculum.py:945`、`p6_release.py:308`） |

**第三批修复结果（已完成并验证）**：

- **只读保护边界**：媒体素材（`images/*`、`audio/*`、`video/*`）与第三方 `.min.` 压缩库统一列入各 assignment 的 `protected_files`（只读），`P01..P13` 合计 `68` 个受保护条目；智能体改写这些文件时拒绝码由 `PATCH_SCOPE_DENIED` 变为 `PATCH_PROTECTED`。**受保护文件整体绕过 AST 裁决**——`P12`/`P13` 的 bootstrap 压缩包数千项 AST 违规之所以「消失」，是因为它们被列为只读、不再进入裁决流程，而不是被修复；这两条是独立问题线。
- **写范围**：`p4_policies.py` 的 `ch01` 增加 `*.html`，使项目一在第 1 章即可改写自己的页面（`fnmatch` 语义下 `*.html` 同样命中子目录路径；标签白名单仍受 `ch01` 的 `html_rules` 约束，`<style>`、`<iframe>` 依旧被拒）。
- **命名与断链**：`P01/intrduction.txt` 更名为 `introduction.txt`；删除 `P04/css/libai-achievement.css`（李白命名残留在杜甫项目中的空文件）；`P07/css/dufu-achievement.css` 移除 `@font-face` 与断链的 `.ttf` 引用，改用系统字体栈。
- **项目入口**：`P01`、`P02`、`P04`、`P05`、`P06`、`P07` 缺 `index.html` 的问题由 `curriculum._scan_starter_dir()` 在扫描时合成入口页解决（磁盘目录仍只保留原始素材文件，沙盒、导出与发布预检拿到的是带 `index.html` 的完整起始项目）。
- **AST 冲突整治**：清除 `http-equiv`、越章 `<style>` 与越章 CSS 属性、`<iframe>`、`<marquee>`、`http:`/`mailto:` 外链、`@font-face` 断链字体与未开放的 `data-*` 属性；`P05`/`P07`/`P13` 的内联样式按章节策略逐条过滤后恢复（丢弃 `overflow-wrap` 等越章声明）。实测 `P01..P13` 全部非受保护文本文件在本章策略下 `100%` 通过 `judge_change_set`（常驻巡检脚本 `scripts/verify-starter-policies.py` 输出 `projects=13 checked_files=35 problems=0`）。
- **预览注入**：`_inject_live_reload` 兼容 `css/*.css`，为 `P04–P08`、`P12`、`P13` 把样式放在子目录的项目补齐预览用 `<link>`。

### 3.3 `CourseIndex` `source_id` 归属失真、`unit_meta` 主键冲突与检索评测单薄

- **纯词法检索与失真评测基线（整改前实测）**（`services/agent/app/knowledge.py:3-32`、`services/agent/app/course_index.py:26-44,66-69`）：`INDEX_VERSION = "han-bigram-identifier-v1"` 仅在 SQLite FTS5 上对汉字二元组与小写 ASCII 标识符做 `OR` + `bm25` 匹配；`tests/eval_search.py:12,17-43` 仅测 40 组字面关键词对（如 `("圆角","圆角")`），对学生口语提问（如 `"怎么让盒子居中"`、`"点击按钮换文字"`）极易召回失败或因双字词碰撞错召他章内容。
- **`source_id` 单一归属失真（整改前实测）**：`course_index.py:26-28` 使用 `owners.setdefault(ref["source_id"], unit["id"])`，将 `ch01.body`（`sources/ch01-body.docx`）的全部 `391` 个切片统一归属给 `ch01.1_1.web_elements`，将 `ch02.body`（`sources/ch02-body.docx`）的全部 `1,214` 个切片统一归属给 `ch02.1_1.tags_and_dom`。
- **`unit_meta` 多版本主键冲突（整改前实测）**：`services/agent/app/storage.py:28` 定义 `index_chunks.chunk_id` 为全局 `PRIMARY KEY`，但 `course_index.py:41` 构造 `chunk_id="unit_meta:"+unit["id"]` 时未包含 `installation_id`。在临时 `Workspace` 实测先后索引同课程两个版本（`0.0.1-test` 后再索引 `0.0.2-test`）即触发 `sqlite3.IntegrityError: UNIQUE constraint failed: index_chunks.chunk_id`（亦记录于 `docs/KNOWN_LIMITATIONS.md:56` 与 `docs/archive/P2_COMPATIBILITY.md:27`）。

**第三批修复结果（已完成并验证，2026-12-07）**：

- **教学提要补齐（3.1）**：`services/agent/app/curriculum.py` 新增 `OUTLINE_TEACHING`（`ch03`–`ch10` 共 `34` 个单元的核心知识点／常见提问／易错点）与 `_write_teaching_sources()`，在 `_build_builtin_package()` 内生成 `sources/builtin.ch03.md` … `sources/builtin.ch10.md` 共 `8` 个内置来源，并把对应单元的 `material_state` 由 `outline_only` 升级为 `partial`、`source_refs` 指向各章教学提要的行区间（`kind="lines"`）。实测内置包单元状态由 `available 26 / outline_only 34` 变为 **`available 26 / partial 34`**，`knowledge.query` 的 `allowed_units` 由 `26` 升至 `60`（以上为**含教材原稿**环境的实测；离线打包环境走 `_synthesize_fallback_package` 兜底包，单元为 `partial 60` / `allowed_units 60`，差异见 `docs/KNOWN_LIMITATIONS.md`）。
- **切片归属修正（3.3）**：`course_index.py` 新增 `resolve_owner()` 与 `CourseIndex.source_refs()`，按定位器段落号精确匹配 → 行区间重叠匹配 → 最近段落回退，把共享来源的切片分派给真正引用它的单元。实测内置教学提要的 `34` 个来源切片由原先“全部落到首个单元”改为**分布在 `34` 个不同单元**；`toc.undergraduate` 切片亦由单一归属改为跨 `34` 个单元分布。召回条件同时收紧为 `i.knowledge_id IN (已授权单元) OR (i.knowledge_id IS NULL AND i.source_id IN (已授权来源))`，使进度门控对切片同样生效。
- **多版本主键修复（3.3）**：`chunk_id` 改为 `f"unit_meta:{installation}:{unit['id']}"`，并新增回归测试 `tests/test_course_index.py::test_two_course_versions_can_be_indexed_without_chunk_id_conflict`（同课程 `0.0.1-test` 与 `0.0.2-test` 先后索引，`20` 条 `unit_meta` 主键互不冲突，不再触发 `IntegrityError`）。
- **口语化评测扩充（3.3）**：`tests/eval_search.py` 的 `COLLOQUIAL_QUERIES` 扩展到 `81` 组真实学生口语提问（覆盖 ch01–ch10 全部十章：ch01–ch02 为教材正文，ch03–ch10 为内置教学提要），并新增**首位精度**断言（阈值 `0.8`）与前 5 命中章节命中率断言（阈值 `0.9`）、`16` 组无关查询零召回断言；产物写入 `artifacts/reports/p3-eval-colloquial.json`。实测**前 5 命中章节命中率 `0.988`（80/81）、首位命中 `0.914`（74/81）**，唯一前 5 未命中项为 `localStorage 本地存储`（ch02 教材正文的「浏览器存储拓展」客观上更密集，属真实跨章重叠）。
- **标题匹配归属（3.3）**：`course_index.py` 新增 `match_by_title()` 与 `CourseIndex.title_index()`，对没有定位器的切片（如教材目录表格条目）按标题文字找回所属单元，多候选无法定位时宁可留空，不再把整本目录记到某个单元名下。
- **缓存失效刷新（3.1）**：`BUILTIN_COURSE_VERSION` 由 `0.3.0-workbench` 升级为 `0.3.1-workbench.<内容指纹>`，指纹覆盖 `ch01–ch10` 策略 JSON、教材原稿 `manifest.json` 与 `OUTLINE_TEACHING`（`curriculum.builtin_content_fingerprint()`），任一内容变化即产生新版本号，既有工作区 SQLite 库会自动安装新版本并重建策略、单元状态与 FTS5 索引。

### 3.4 `P09` 以外缺乏自动功能评分

- `services/agent/app/course_checks.py:4`（`REGISTRY`）仅注册 `syntax.html_p0`、`syntax.css_p0`、`syntax.js_p0` 与 `browser.screenshot`；全部 `P01..P13` 的 `assignment.json` `checks` 仅配置语法检查（无 `browser.screenshot`，无功能/DOM/视觉评分量规），`test_cases`（`services/agent/app/course_schema.py:142-146`、`curriculum.py:787-791`）均为自然语言描述而非可执行断言。
- 仅 `P09`（`ch06`）具备可执行功能评测 `logic.run_cases`（`main.py:144-153`、`services/agent/app/p5_browser_tools.py:141-205`、`p5_policies.py:641` 的 `run_logic_cases`）。`P01–P08` 与 `P10–P13` 均无自动化功能或视觉评分量规（`preview.responsive` 在 `main.py:117-131` 仅检横向溢出与截图；`preview.storage_verify` 在 `main.py:132-143` 仅检 `localStorage` 持久化与隔离；见 `docs/KNOWN_LIMITATIONS.md`）。

### 3.5 `memory.py` 与 `TaskService` 归因未闭环

- `services/agent/app/memory.py:112-130,165-176` 仅在 `actor == "student"` 且 `outcome == "success"` 时更新 `learning_state`，仅在 `actor == "student"` 且 `outcome == "error"` 且跨 `>= 2` 个不同任务时生成 `memory_candidates`。
- 但 `TaskService.record_evidence`（`services/agent/app/runtime/service.py:1035-1047`）将 `generate` 记为 `actor="agent"`、将 `diagnose`/`design`/`explain` 记为 `outcome="observed"`，`_fail`（`service.py:1216-1226`）记为 `actor="agent"`/`"environment"`。因此若不手工调用 `memory.record` RPC，自动任务永远不会推动学生掌握度更新或生成薄弱点候选。

### 3.6 `release_preflight_check` 漏检 CSS `url()` 与外部适配器未接入

- **外部适配器未接入**：`services/agent/app/p6_release.py:53-75` 的 `external_adapters_status` 硬编码 `AssetSearch.search` 与 `Deployment.publish` 为 `"not_configured"`，并返回 `MANUAL_PUBLISH_GUIDE`（`p6_release.py:46-50`、`KNOWN_LIMITATIONS.md:47-49`）；`ImageGenerate.generate` 仅在配置模型网关后为 `"available_on_request"`。
- **发布预检漏检 CSS `url()`**：`services/agent/app/p6_release.py:153-198,220,231` 的 `release_preflight_check` 校验 HTML `href`/`src`、敏感模式、UTF-8 编码与 `index.html` 存在性，但不检查 CSS `url(...)` 引用（`P07` 的断链字体已在第三批移除，该结论现以 `P12`/`P13` 的 `css/bootstrap.min.css` 中 `url(...)` 引用为例；这两个文件现为受保护只读文件，不走 AST 改写，与本条是两条独立问题线），且对 `<a>` 标签上的 `http://`/`https://` 仅标为 `external_ref_check = "warn"`（第 231 行），仍返回 `status="pass"`。

---

## 四、桌面端工程、开发体验与契约漂移

> **当前状态：待后续分批修复**

### 4.1 前端巨石文件、Monaco 实时教学辅助缺失与 >13.5 MB 包体

- **巨石文件耦合**：`apps/desktop/src/main.tsx` 高达 `3,134` 行（`Workbench` 单组件包含 35+ state/ref hooks，并揉合 `DiffViewer`、Monaco 生命周期、定时轮询、分栏拖拽及所有模态框）、`apps/desktop/src/agent.tsx` `2,074` 行、`apps/desktop/src/style.css` `3,690` 行。
- **Monaco 无实时章节 AST 诊断与语言映射错配**：
  - `ensureMonacoEnhancements`（`main.tsx:144-197`）仅注册静态 46 个 HTML 标签补全（无视章节策略无条件推荐 `<style>`），`main.tsx:1276-1299` 仅实现 `>` 正则自动闭合标签；整个 `apps/desktop/src/*.tsx` 中**零 `monaco.editor.setModelMarkers` 或 `probe.validate` 调用**，学生手动改代码时得不到 `CompiledPolicy` 实时诊断提示。
  - `language()`（`main.tsx:223-235`）将 `.ts`/`.tsx`/`.jsx` 映射为 `'plaintext'`，却在 `apps/desktop/vite.config.ts:5` 保留 `'typescript'` 且在 `main.tsx:9` 导入 `tsWorker`。
- **Monaco 构建包体 > 13.5 MB**（`apps/desktop/dist/assets/`）：`ts.worker-CVbFdYz4.js` `6,927,851` B（~6.61 MiB）、`monaco-B_eEPS1J.js` `4,053,943` B（~3.87 MiB；`vite.config.ts:49` 将 `chunkSizeWarningLimit` 设为 `4200` 屏蔽体积告警），外加 `css.worker`（`1,078,350` B）、`html.worker`（`743,449` B）、`json.worker`（`433,200` B）、`editor.worker`（`303,840` B），仅 Monaco 与 worker 资源即超过 `13.5 MB`。

### 4.2 `snapshots` 弹窗不可达、无障碍/响应式不足与终端剥离 ANSI 颜色

- **`snapshots` 弹窗完全不可达**：`main.tsx:631,2813-2965` 实现了 `dialog === 'snapshots'`（作为 `snapshot.create`、`snapshot.diff`、`snapshot.restore`、`export.site` 与 `events` 日志的唯一前端 UI 入口），但 `apps/desktop/src/*.tsx` 中没有任何位置调用 `setDialog('snapshots')`。
- **无障碍与响应式缺口**：弹窗（`main.tsx:714-730,746-753,2306-2319`）处理了焦点恢复与 `Escape` 关闭，但缺少模态框 `Tab`/`Shift+Tab` 焦点陷阱与点击遮罩关闭；`main.tsx:709,1068,1936` 与 `apps/desktop/src/memory.tsx:357` 仍使用阻塞式 `window.confirm(...)`；`style.css:531` 硬编码三栏 `ide-grid` 且无 `<900px` 窄屏 `@media` 断点（`style.css` 仅 `.sbs-diff-shell` `820px` [2717 行] 与 `.role-map-grid` `1280px`/`720px` [2783,2789 行] 存在媒体查询），当 `apps/desktop/src-tauri/src/main.rs:215-218` 在小屏或高 DPI 下将 `min_size` 降至 `900x600` 以下时会严重挤压 `.center-pane`。
- **轮询冗余**：`main.tsx:1304` 每 3 秒轮询 `checkExternal()`，`agent.tsx:512-515` 尽管存在 `agent-event` Tauri 推送仍每 500ms 轮询 `task.status`（第 1 批将顺带修正 `agent.tsx` 轮询状态同步）。
- **终端剥离 ANSI 颜色**：`apps/desktop/src/terminal.tsx:84-206`（`parseAnsiScreen`）虽定义了 `StyledSpan`/`ANSI_16`/`xterm256Color`（`54-80`），却在 `129-134` 直接剥离 `\x1b[...m` SGR 控制序列并全部渲染为单色 `[{ text: l }]`（`205`），同时忽略光标上下移动（`A`/`B`）与备用屏幕（alt-screen），且每次输出块均重解析最高 `120 KB` 缓冲（`337,599-602`）。

### 4.3 开发体验、硬编码路径、Windows 锁死与 `terminal.rs` 零单测

- **开发 vs 打包 sidecar 路径细节**：`apps/desktop/src-tauri/src/main.rs:231-239` 已通过 `tauri::is_dev()` 启动 `Sidecar::Development(root)`（`main.rs:52-58` 调用 `.venv/Scripts/python.exe` 或 `.venv/bin/python` 运行 `services/agent/main.py`），并配合 `apps/desktop/src-tauri/tauri.dev.conf.json:1-9`（`bundle.resources: null`）与 `scripts/dev-windows.ps1:43-44`（`apps/desktop/package.json:12` `npm run dev:desktop`）。残留摩擦：(a) 直接执行 `npm run desktop -- dev` 会绕过 `tauri.dev.conf.json` 而读取 `tauri.conf.json:43-47` 的 `bundle.resources`；(b) `main.rs:237` 在 `Sidecar::Packaged` 硬编码 `"agent/fla-agent.exe"`；(c) `main.rs:53-55` 强依赖仓库根 `.venv`（无 `VIRTUAL_ENV`/`PATH` 回退），且 `main.rs:232` 对目录层级做 `expect` 断言。
- **脚本硬编码本机路径**：`scripts/build-windows.ps1:6,13,24-36,40-44,47` 硬编码 `$BuildTools = "D:/appdata/BuildTools"` 与 `$ReadestTools = "D:/Codes/Projects/readest/.build-tools"`；`scripts/dev-windows.ps1:1` 默认 `$BuildTools = "D:/appdata/BuildTools"`；`docs/BUILD_AND_DEV.md:121-126,180,186,194` 文档亦记录了这些本机路径。
- **Windows 平台锁死**：
  - `services/agent/app/winjob.py:4-32`：`WindowsJob` 在 `os.name != "nt"` 时为空操作（第 7 行），导致 Linux/macOS 下 `--browser-worker`/`--p5-worker` Chromium 进程树失去进程组回收保障。
  - `apps/desktop/src-tauri/src/credentials.rs:2-21`：仅实现 Windows `CredReadW`/`CredWriteW`/`CredDeleteW`，`#[cfg(not(windows))]` 返回 `Err("PLATFORM_UNSUPPORTED")`；`main.rs:138` 硬编码 `"windows-credential:primary"`，`main.tsx:2494,2561` 硬编码 Windows 凭据管理器文案。
  - `apps/desktop/src-tauri/src/terminal.rs:14-332,349-456`：仅实现 Windows ConPTY + `powershell.exe`/`cmd.exe`，`#[cfg(not(windows))]` 返回 `Err("当前平台暂不支持内置 ConPTY 终端")`（`385,408`）。
  - `services/agent/app/curriculum.py:1581-1625,1684-1687,1750-1756`：包含 Windows `.exe/.cmd/.bat` 检测、`explorer.exe` 与 `CREATE_NO_WINDOW | DETACHED_PROCESS`。
- **`terminal.rs` 零自动化测试**：`apps/desktop/src-tauri/src/terminal.rs`（`457` 行）不含任何 `#[cfg(test)]` 测试（整个 Rust 工程仅 3 个单元测试：`credentials.rs:22-25` 1 个、`main.rs:243-261` 2 个）；`scripts/verify-workbench-ui.py:369-378` 在浏览器回退模式（`terminal.exec`）下运行，导致 ConPTY IPC（`terminal_create`/`terminal_write`/`terminal_resize`/`terminal_close`）完全无自动化测试覆盖。

### 4.4 文档与契约计数漂移（实测核对）

| 审计项 | 代码/Schema 实测值与位置 | 文档现状与缺口 |
|---|---|---|
| **Tauri IPC 命令数** | **`11` 个**（`apps/desktop/src-tauri/src/main.rs:242`：`agent_request`、`select_path`、`provider_save_config`、`agent_restart`、`task_start`、`image_generate`、`window_control`、`terminal::terminal_create`、`terminal::terminal_write`、`terminal::terminal_resize`、`terminal::terminal_close`） | [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md)（L18, 65, 67）与 [BUILD_AND_DEV.md](BUILD_AND_DEV.md)（L52, 213）仍写 **`6` 个**（遗漏 `image_generate` 与 4 个 `terminal_*`，且图/树遗漏 `terminal.rs`/`terminal.tsx`） |
| **Python `METHODS`** | **`77` 项**（`services/agent/app/main.py:24-32`：73 + 4 个 `IMAGE_METHODS`：`image.generate`、`image.chunk`、`image.discard`、`image.import`） | 文档（`ARCHITECTURE_AND_CONTRACTS.md:5,21,71,80,89,91`、`BUILD_AND_DEV.md:57,71,211-212,222`）仍写 **`73` 项** |
| **Rust `METHODS` 白名单** | **`74` 项**（`apps/desktop/src-tauri/src/main.rs:17`；`py - rs = {'image.generate', 'provider.config.save', 'system.shutdown'}`） | 文档仍写 **`71` 项** |
| **`request.schema.json` `enum`** | **`73` 项**（`packages/contracts/request.schema.json:22-96` 遗漏全部 4 个 `IMAGE_METHODS`：`image.chunk`、`image.discard`、`image.generate`、`image.import`） | 契约自身已落后于 Python `77` 项 |
| **`system.health` `capabilities`** | **`76` 项**（`services/agent/app/main.py:290` `sorted(METHODS - {"system.shutdown"})`），且仍硬编码 `"phase": "P3"` | 文档仍写 **`72` 项** |
| **CSP 与超时清单** | `tauri.conf.json:26` 已包含 `http://127.0.0.1:*`（`img-src`）；`main.rs:79` 已将 `image.generate` 列入 180s 超时 | `ARCHITECTURE_AND_CONTRACTS.md:48` CSP 遗漏 `http://127.0.0.1:*`；`:71` 超时列表遗漏 `image.generate` |

---

## 五、优先级改进路线（第 1 批 ~ 第 5 批任务）

### 第 1 批：智能体与大模型链路体验修复（已完成并验证）

- **增量补丁与截断保护**：在 `services/agent/app/roles/schemas.py` 新增 `PatchEdit` 并为 `PatchChange` 增加 `edits` 局部精确替换通道（与 `content` 互斥）；扩大 `services/agent/app/runtime/service.py` `_read_excerpts` 读取上限（`256 KiB` / `8` 文件 / `12,000` 字符单文件 / `28,000` 总字符）并在 `build_messages` 显式标记 `truncated_files`，禁止输出 `…（已截断）` 占位符并阻断对截断文件的盲目整文件覆写。
- **流式输出、立即取消与槽位释放**：在 `services/agent/app/runtime/model.py` 实现 SSE 流式解析与节流 `on_progress` 回调（兼容非流式 JSON 与不支持 `stream: true` 网关的 400 自动回退）；引入 `ModelCancelledError` 并在 `TaskService.cancel` 立即关闭模型客户端、取消 `_active_task` 并释放并发槽位。
- **错误清洗透传与非原生 Schema 注入**：导出 `extract_upstream_error`（严密脱敏 `api_key`、`sk-`、`Bearer` 与敏感字段）统一用于 `model.py`、`providers.py` 与 `image_generation.py`；在 `native_schema=False` 时向提示词自动注入精简 JSON Schema（含 `probe`）。
- **生图 `url` 兜底与 Handoff 传承**：`image_generation.py` 支持安全受限的 `url` 图像下载与魔数校验（跨源不转发 `Authorization`）；`service.py` 与 `prompts.py` 传递 `handoff_notes`（前序角色摘要与移交原因）。
- **前端实时流式反馈**：更新 `apps/desktop/src/agent.tsx`，修复 `waitForAgent` 轮询期间未更新 React 状态的问题并展示 `stream_progress` 已接收字符数与末尾片段预览。
- **本批验证记录**：`npm.cmd run build`（`tsc --noEmit && vite build`）通过；11 份 Python 测试集（`test_core.py`、`test_runtime_model.py`、`test_runtime_state.py`、`test_runtime_flow.py`、`test_image_generation.py`、`test_p3_cases.py`、`test_p4_chapters.py`、`test_p5_chapters.py`、`test_p6_memory_and_release.py`、`test_p4_p5_wiring.py`、`test_workbench_rearchitecture.py`）`155 passed, 0 failed, 0 skipped`；`scripts/verify-workbench-ui.py` 无头 Playwright 端到端 10 项全过（`1200x700` 与 `900x600` 无横向溢出，`native_gui_tested=false`）。

### 第 2 批：AST 策略引擎安全加固与角色对齐（已完成并验证）

- **CSS `@import` 与 `url()` 路径安全加固**：修改 `services/agent/app/policy/css.py`、`services/agent/app/policy/patch.py` 与 `tests/test_policy_css.py`；新增 `_squeeze` 控制字符清洗，增强 `_external_reason`（校验反斜杠 `\`、多层 URL 解码、`..` 越界穿越及协议外链，并在 `root_anchored=True` 时拦截前导 `/` 绝对路径，由 `patch.py` `judge_change_set` 强制开启 `root_anchored=True`）；修复 `_Judge._at_rule` 对 `@import` 字符串字面量 token 与前导扩展参数（如 `layer()`/`supports()`/未开放媒体条件）的校验。
- **ES2020+ 常用语法与 `async/await` 支持**：修改 `services/agent/app/policy/js.py`、`services/agent/app/p5_policies.py` 与 `tests/test_p5_chapters.py`；在 `judge_js` 解析前加入保持原始行号的纯 Python 词法规范化器 `_normalize_es2020_for_esprima`（支持可选链 `?.`/`?.[`/`?.(`、空值合并与逻辑赋值 `??`/`??=`/`||=`/`&&=`、数字分隔符 `1_000`，同时跳过注释/字符串/正则与模板字面量静态块并递归处理 `${...}`）；在 `_SAFE_JS_NODES` 加入 `AwaitExpression` 与 `LabeledStatement`；扩展 `_is_string_expr` 覆盖 `LogicalExpression` 与 `ConditionalExpression` 污点传播，保持 POL-03 反绕过阻断能力。
- **消除 `iframe` 策略矛盾**：修改 `services/agent/app/p4_policies.py` 与 `tests/test_p4_chapters.py`；从 `ch02` 的 `html_rules` 移除 `"iframe"` 标签与 `"allowfullscreen"` 属性（保留 `ch02.4_3.iframe` 知识单元说明），确保 `ch01..ch10` 与 `HARD_DENY_TAGS` 零交集。
- **角色提示词与章节单调策略对齐**：修改 `services/agent/app/p4_policies.py`、`services/agent/app/p5_policies.py`、`services/agent/app/roles/p4_roles.py`、`services/agent/app/roles/p5_roles.py`、`tests/test_p4_chapters.py` 与 `tests/test_p5_chapters.py`；清理 `p5_roles.py` 过时模块注释，更新 `logic`（ch06）与 `responsive`（ch09）职责及提示词以匹配单调累积权限边界；对齐 `ch01`/`ch02` 及 `ch06..ch09` 的 `output_types` 与主责角色 `outputs`；为 `build_p4_messages` 与 `build_p5_messages` 增加可选 `output_schema` 参数。
- **本批验证记录**：跨 `ch01..ch10`（`include_electives=False/True`）Python 策略单调性、`HARD_DENY_TAGS` 互斥、`output_types` 覆盖、CSS 绕过阻断、ES2020+ 正反用例及提示词安全检查全部通过（`ALL_PYTHON_CHECKS_PASSED`）；12 份 Python 测试集（`test_core.py`、`test_policy_compiler.py`、`test_policy_html.py`、`test_policy_css.py`、`test_policy_patch.py`、`test_runtime_state.py`、`test_p3_cases.py`、`test_p4_chapters.py`、`test_p5_chapters.py`、`test_p6_memory_and_release.py`、`test_p4_p5_wiring.py`、`test_courses.py`）实测 **336 passed, 1 skipped**（`tests/test_courses.py` 目录联接权限跳过）, **0 failed**。

### 第 3 批：课程检索、教材正文补齐与起始沙盒清理（已完成并验证）

- **教学提要与检索打通**：为 `ch03–ch10` 的 `34` 个 `outline_only` 单元装配内置 AI 辅助教学提要（`8` 个 `builtin.chXX` markdown 来源），单元升级为 `partial` 且带行区间定位，检索黑洞消除（实测 `allowed_units` `26 → 60`）。
- **索引归属与主键修复**：`CourseIndex` 切片按定位器归属到真实单元，`unit_meta` 主键纳入 `installation_id`，多版本课程索引不再冲突。
- **口语化评测扩充**：`tests/eval_search.py` 扩展至 `81` 组口语化学生提问（覆盖 `ch01–ch10`）与首位/前 5 章节命中率断言，实测前 5 命中 `80/81 (0.988)`、首位命中 `73/81 (0.901)`、`16` 组无关查询零召回。
- **起始沙盒系统整治**：`P01..P13` 全部非受保护文本文件在本章策略下 `100%` 通过 `judge_change_set`；媒体素材与第三方压缩库统一只读保护；`P01`/`P02`/`P04`/`P05`/`P06`/`P07` 补齐 `index.html` 入口（由 `_scan_starter_dir()` 自动合成）；修正 `P01/intrduction.txt` 拼写、清理 `P04/css/libai-achievement.css` 错名文件、`P07` 断链字体改为系统字体栈。
- **版本与指纹失效**：`BUILTIN_COURSE_VERSION` 升级为 `0.3.1-workbench.<内容指纹>`，策略、原稿清单、教学提要与起始素材目录任一变化即自动换版并重建索引。
- **本批验证记录**：内置包复检 `TOTAL_PROBLEM_FILES = 0`；新增常驻巡检脚本 `scripts/verify-starter-policies.py`（只读，从已安装课程包的 `course_assignments` 取章节与受保护声明逐文件裁决，正向 `SUMMARY projects=13 checked_files=35 problems=0` 退出码 0，注入 `<script>` 的负向用例退出码 1）；口语化评测 `81` 组（见上）；已清理验收中发现的 `P13/index.html` 占位符残留与 `px` 单位问题及 `P07`/`P08` 重复 `<link>` 引用；**像素级渲染验证**：安装 Playwright Chromium 后在 `375/768/1280` 三档宽度对整改前后 `15` 个起始页面逐页比较滚动宽度，结果为 `12` 页持平、`1` 页改善（`P08/index.html` 由 `825px` 降至 `388px`，`768px` 档归零）、`2` 页小幅增加（`P02` `29px`、`P06` `93px`，根因是第 1/2 章不开放 CSS 导致原 `float:right` 绕排写法失效、以及 `lang` 修正为 `zh-CN` 后中文字体度量变化；教材固定宽度插图属原设计，响应式改造是第 9 章项目 `P12` 的教学目标）；`ch01 <= ch02 <= … <= ch10` 单调累积、`HARD_DENY_TAGS` 零交集、`output_types` 对齐等第 1/2 批不变量未被破坏。

### 第 4 批：教学评测闭环、记忆归因与静态发布门禁（待后续分批修复）

- 在 `course_checks.py` 与 `P01..P13` `assignment.json` 中引入除 `P09` 之外的可执行 DOM/交互/视觉评分量规与自动化截图核验。
- 打通 `TaskService.record_evidence` / `_fail` 与 `memory.py` 的归因口径，让智能体辅导过程中的诊断与修改证据能合理驱动学生掌握度与薄弱项识别。
- 补齐 `p6_release.py` `release_preflight_check` 对 CSS `url(...)` 本地资源的断链检查及外链发布门禁规则，明确外部素材/部署适配器的接入接口。

### 第 5 批：桌面端解耦、跨平台开发体验与契约同步（待后续分批修复）

- 拆分 `main.tsx`、`agent.tsx`、`style.css` 巨石模块；为 Monaco 接入基于当前章节 `CompiledPolicy` 的 `setModelMarkers` 实时错误波浪线与按章标签补全，修复 `.ts/.tsx/.jsx` 语言映射并做编辑器/Worker 按需动态拆包以降低 >13.5 MB 首包体积。
- 恢复 `dialog === 'snapshots'` UI 入口，补齐模态框焦点陷阱、移除阻塞式 `window.confirm`、增加 `<900px` 窄屏响应式布局，并实现 `terminal.tsx` 彩色 SGR ANSI 渲染与增量解析。
- 解除 `scripts/build-windows.ps1` / `dev-windows.ps1` 本机硬编码工具路径，补齐 `terminal.rs` Rust 单元测试与非 Windows 进程组/降级兼容（`winjob.py`、`credentials.rs`、`terminal.rs`）。
- 同步 `packages/contracts/request.schema.json`（补齐 `IMAGE_METHODS` 至 77 项）、Rust `METHODS`、`system.health` `"phase"` 字段，以及 `docs/ARCHITECTURE_AND_CONTRACTS.md` 与 `docs/BUILD_AND_DEV.md` 中的命令数（11）、方法数（77/74/77/76）、CSP 与超时清单。
