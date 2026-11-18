# P3 接口与并行分工契约

更新：2026-11-17。本文件冻结 P3 的模块边界，供并行实现使用。凡与本文冲突的临时决定以本文为准；
确需修改必须先改本文并在提交说明中写原因。

## 1 为什么先冻结

P3 从 11 行 `graph.py` 探针扩到十七节点闭环，涉及 Python 策略层、编排层、SQLite、Rust 白名单、契约 schema。
若两条线同时改同一文件，合并必然冲突。因此按文件所有权切分，共享文件由主实施者串行处理。

## 2 文件所有权

| 归属 | 允许创建/修改 | 禁止触碰 |
|---|---|---|
| 主实施者（串行） | `app/main.py`、`app/storage.py`、`app/workspace.py`、`validators.py`、`packages/contracts/**`、`apps/desktop/src-tauri/src/main.rs`、`apps/desktop/src/**` | — |
| 策略线 | `app/policy/compiler.py`、`app/policy/css.py`、`app/policy/html.py`、`app/policy/patch.py`、`tests/test_policy_*.py`、`tests/fixtures/policy/**` | `app/policy/__init__.py`、`app/policy/js.py` |
| 编排线 | `app/runtime/**`、`app/roles/**`、`tests/test_runtime_*.py`、`tests/fixtures/runtime/**` | 上一行全部、`app/policy/**`、`app/storage.py` |
| 语料线 | `tests/fixtures/p3-corpus/**`、`docs/P3_CH03_CORPUS.md` | 任何 `.py`、课程包 `package/**` |

`app/policy/__init__.py` 是冻结契约，任何线不得修改签名；需要新导出由主实施者追加。

`app/policy/js.py` 由主实施者按 ch03 空规则实现（全阻断），不进入本轮并行。

## 3 策略接口

见 `services/agent/app/policy/__init__.py` 的模块文档。要点复述：

- `compile_policy(policy, course_version=, protected_files=) -> CompiledPolicy`
- `CompiledPolicy.judge_html/css/js(source, path="") -> Verdict`
- `CompiledPolicy.judge_paths(paths) -> Verdict`（只判写范围/受保护，不读内容）
- `CompiledPolicy.judge_change_set({path: 新字节或 None}) -> Verdict`（完整判定）
- `Verdict.status ∈ {pass, fail, unknown}`，`unknown` 同样阻断。
- 错误码必须稳定、可机读、可翻译成学生能懂的句子；同类问题不得每次不同码。

### 3.1 空规则语义

`css_rules.properties` 为空 ⇒ 任何 CSS 声明都拒绝（`CSS_POLICY_EMPTY` 或按属性给出 `CSS_PROPERTY_DENIED`）。
不得把空规则解释为"不限制"。这条直接决定 ch03 当前安装包的行为：AI 生成的 CSS 全部阻断。

### 3.2 必须覆盖的绕过

以下每一项都要有反例测试，并且**同时**有真实教材正例不误杀：

1. `display: var(--x)`、`display: var(foo, grid)`、自定义属性 `--x: grid`
2. 内联 `style="display:grid"`、`<style>` 块、`<link rel=stylesheet href=...>` 引用
3. 简写与长写：`flex`、`flex-flow`、`grid-area`、`gap`、`inset`
4. 大小写、CSS 转义（`d\69splay`）、注释插入（`dis/**/play`）
5. `@import`、`@media`、`@supports`、`@layer`、`@container`
6. `!important`、多值（`display: block grid`）、多余空白
7. 选择器注入：`body{...} @import` 混排、伪元素中的内容注入

### 3.3 教材矛盾 C17 与正例口径（已裁决）

第 3 章 13 个示例共用演示脚手架 `.sample { min-height: 32px; display: flow-root; }`，
而正文 3.8 只讲授 `none/block/inline/inline-block`。这是教材内部冲突，不是实现缺陷。

裁决：

- **策略保持严格**：`display` 只有四个值，`flow-root`、`min-height` 均不进入策略。
- **正例分两层**：`tests/fixtures/policy/positive_teaching/` 为剥离脚手架后的教学子集（18/18 必须 pass）；
  未剥离的原文件保留为 `C17` 已知偏差回归测试，断言 fail 且首条阻断来自 `min-height` /
  `flow-root`。任何放宽都会让该回归测试变红。
- 不得为了让教材示例整体通过而扩大白名单；教材侧修订（补讲或改示例）由教师决定。

### 3.4 `judge_html` 的 css 段

`judge_html` 的冻结位置参数只有 html 段，内联 `style` 与 `<style>` 所需的 css 段
必须由调用方以关键字 `css_rules=` 显式传入；`CompiledPolicy.judge_html` 与
`patch.judge_change_set` 均已传入。未传时按**空规则 fail-closed**，不回退任何全局表
（按 `policy_hash` 的全局登记表已删除，并发与恢复时会串策略）。

### 3.5 待裁决口径（不得单方面收紧）

| 项 | 现状 | 影响 |
|---|---|---|
| CSS `url()` | 只拒协议与协议相对，允许 `../images/…`、`/i/…` | 收紧会误杀 `poem.css`、`backgrounds.html` |
| `visibility` | 只开放 `hidden` | 显式 `visible` 被拒 |
| `font-weight` | 候选策略不限取值 | 与"只列正文出现值"原则不完全一致 |
| 多值属性（`background-repeat` 等） | 只登记正文出现的逗号组合 | 其他组合被拒 |
| `target` 属性 | 未开放 | 示例 3-11 原样文件 fail（教学子集已剔除） |

## 4 编排接口

`app/runtime/service.py` 暴露 `TaskService(work)`，方法（参数与返回值固定，主实施者据此注册方法）：

**入口与密钥**：`agent_request` 拒绝一切以下划线开头的参数，因此 UI 无法自带模型密钥。
`task.start` 由独立 Rust 命令 `task_start` 调用：该命令从系统凭据读取密钥、注入 `_host_nonce`
与 `_api_key`，Python 端再校验 nonce。其余 `task.*` 走通用 `agent_request`。密钥只存在于本次
请求与内存中的客户端实例，不写日志、不进 SQLite、不进 `runs.policy_snapshot`。

| 方法 | 输入 | 输出 |
|---|---|---|
| `start(project_id, installation_id, assignment_id, mode, intent, decisions={})` | 全部经类型校验 | `run_id`、`status`、`policy_hash`、`step` |
| `status(run_id)` | — | 状态、节点、预算用量、等待原因、错误码 |
| `cancel(run_id)` | — | 是否真的进入终态；迟到产物丢弃 |
| `decide(run_id, decision_id, value)` | 仅 `waiting_student` 可调用 | 新状态 |
| `proposal(run_id)` | — | diff、policy_hash、base_revision、proposal_id |
| `apply(run_id, proposal_id, confirm_token)` | token 由 UI 动作产生 | 应用结果、新 revision |
| `runs(project_id=None)`、`run(run_id)` | — | 历史记录 |

节点顺序（不得省略，不得由模型自由文本决定跳过）：

```
load_context → classify_intent → enforce_scope → retrieve → plan
→ optional_student_choice → specialist → validate_schema → validate_policy
→ stage → preview_test → present_proposal → await_apply
→ transactional_apply → verify → record_evidence → finish
```

诊断意图在 `validate_policy` 后直接 `record_evidence → finish`，不进入应用节点。
生成自修复 `validate_* → specialist` 最多两轮；角色转交最多两次且继承原权限。

### 4.1 状态

`queued running waiting_student waiting_apply validating applying completed failed cancelled interrupted`

可机读原因（不得并入普通 failed）：`policy_denied`、`provider_unavailable`、`revision_conflict`、
`budget_exceeded`、`schema_invalid`、`scope_denied`、`unknown_syntax`。

### 4.2 预算与取消

- 单 run 默认 12 次模型调用、30 次工具调用、2 轮自修复；超限停止并保留可查看结果。
- 取消必须中断模型请求、浏览器与后台任务，进入终态后拒绝写入迟到结果。
- 每个副作用（写文件、导出、Git 提交）需要独立幂等键；恢复时先核对操作日志与文件 hash，
  不得盲目重放。

## 5 SQLite v6（主实施者写迁移，编排线只依赖表名与列名）

```sql
runs(run_id TEXT PK, project_id TEXT, installation_id TEXT, assignment_id TEXT,
     mode TEXT, status TEXT, step TEXT, reason TEXT,
     policy_snapshot TEXT, policy_hash TEXT, course_version TEXT,
     base_revision TEXT, budget TEXT, result TEXT,
     created_at REAL, updated_at REAL,
     intent TEXT NOT NULL DEFAULT '', error_code TEXT, finished_at REAL)
run_events(seq INTEGER PK AUTOINCREMENT, run_id TEXT, node TEXT, kind TEXT, data TEXT, created_at REAL)
proposals(proposal_id TEXT PK, run_id TEXT, base_revision TEXT, changes TEXT,
          verdict TEXT, policy_hash TEXT, created_at REAL, applied_at REAL,
          operation_id TEXT, applied_revision TEXT, result TEXT, discarded_at REAL)
```

`policy_snapshot` 必须是不可变快照；`policy_hash` 进入所有裁决与本表索引。
`error_code` 存机器码大写形式（如 `POLICY_DENIED`），`reason` 存契约小写原因码。
提案取消写 `discarded_at` 而非物理删除，审计链不得断。

## 6 错误码

| 码 | 含义 | 是否阻断 |
|---|---|---|
| `POLICY_NOT_COMPILED` | 策略无法编译（缺字段/类型错） | 是 |
| `POLICY_EMPTY_RULE` | 该章节未开放对应语言 | 是 |
| `CSS_PROPERTY_DENIED` / `CSS_VALUE_DENIED` / `CSS_AT_RULE_DENIED` | 越界 | 是 |
| `CSS_UNKNOWN` | 解析器无法判定 | 是 |
| `HTML_TAG_DENIED` / `HTML_ATTRIBUTE_DENIED` / `HTML_URL_DENIED` | 越界 | 是 |
| `HTML_UNKNOWN` | HTML 非文本或超长，无法判定 | 是 |
| `JS_NODE_DENIED` / `JS_GLOBAL_DENIED` / `JS_MEMBER_DENIED` / `JS_UNKNOWN` | 越界或不可判定 | 是 |
| `PATCH_SCOPE_DENIED` / `PATCH_PROTECTED` | 写范围/受保护文件 | 是 |
| `PATCH_BASE_MISMATCH` | 基线不一致 | 是 |
| `BUDGET_EXCEEDED` / `STEP_LIMIT` | 预算 | 是 |

## 7 测试要求

- 每条线使用独立 `--basetemp`，不得共用；不得删除他人目录。
- 必须同时有正例集（真实教材 ch3 示例）与反例集；只有拒绝不算达标。
- 不得以"全部拒绝"通过越界测试。
- 不得修改 `tests/` 下他人线的文件。
- 浏览器测试（`test_browser.py`、`test_project_browser.py`）在沙箱内会超时，属环境限制；
  不要为通过而放宽断言或加 skip 掩盖。

## 8 真实语料位置（只读，禁止修改原教材）

- 正文：`D:/学习/前端教材/New/第三章/第三章 11-16.docx`（1685 块、35 标题，已验证可提取）
- 示例：`D:/学习/前端教材/New/第三章/ch3/*.html`、`ch3/css/*.css`（15 组，含 display.html）
- 对照：`D:/学习/前端教材/New/第三章/示例对照.txt`（示例 → 知识点编号）
- 教材目录：`D:/学习/前端教材/New/本科目录+ai.docx`

第 3 章正文出现 `display` 不等于允许 `flex`/`grid`：须逐条核对正文与示例，凡未在正文明确讲授的
取值一律拒绝，并在语料说明中给出原文定位。
