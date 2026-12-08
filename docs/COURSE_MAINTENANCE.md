# 课程包维护与更新说明

适用格式：`schema_version = 1` · 契约文件：`packages/contracts/courses-v1/`

---

## 1. 原始教材包目录结构规范

原始教材课程包位于 `courses/frontend/package/`（`course_id = "frontend.textbook"`，当前版本 `0.1.1-draft`，`content_kind = "textbook_draft"`），以**纯数据目录**形式分发（首版不解压 `.zip` 归档，且绝不执行课程包内的任何脚本或代码）：

```text
course-package/
├── manifest.json          # 课程元信息、来源清单、章节/知识/策略/项目文件列表、全量 file_hashes
├── chapters/              # ch01.json .. ch10.json（必须包含顺序一致的 10 章）
├── knowledge/             # *.json 知识单元（含 kind、material_state、prerequisites、source_refs）
├── policies/              # ch01.json .. ch10.json 章节策略白名单
├── assignments/           # P01 .. P13 子目录（assignment.json + starter/ + expected/）
├── sources/               # 原始教材来源文件（.md/.txt/.docx/.pdf/.html）
└── assets/                # 课程媒体与固定本地资源（如图片、WOFF2、固定 Bootstrap CSS）
```

详细字段与限制见 [archive/P2_COURSE_FORMAT.md](archive/P2_COURSE_FORMAT.md)（单文件 ≤ 25 MiB、包总大小 ≤ 64 MiB、总文件数 ≤ 2000、JSON 元数据总计 ≤ 1 MiB、编译元数据 ≤ 1.5 MiB）。

---

## 2. 工作台内置课程装配机制（`curriculum.py`）

为了在不改写原始教材目录 `courses/frontend/package/`（保持 `ch03–ch10` 为 `outline_only`、策略 `needs_review` 原状）的前提下，让三栏 IDE 工作台开箱即用支持全十章 13 项目实践与 13 角色协作，`services/agent/app/curriculum.py` 提供了静默内置装配流程（`curriculum.bootstrap` → `ensure_builtin_curriculum`）：

1. **独立课程实例（`frontend.builtin@0.3.1-workbench.<内容指纹>`）**：
   - `BUILTIN_COURSE_ID = "frontend.builtin"`、`BUILTIN_COURSE_BASE_VERSION = "0.3.1-workbench"`、`BUILTIN_COURSE_TITLE = "Web前端智能体辅助知识库（第1–10章）"`；`BUILTIN_COURSE_VERSION` 为 `0.3.1-workbench.<内容指纹>`，指纹由 `curriculum.builtin_content_fingerprint()` 对 `ch01–ch10` 策略、教材原稿 `manifest.json` 与内置教学提要计算得出，内容变化即自动换版并重建索引（旧版本安装记录保留，不静默覆盖）。
   - `_build_builtin_package` 首先通过 `resolve_source_package()` 查找本地 `courses/frontend/package/` 并复制至临时工作目录；若处于未随附原始教材目录的独立环境，则由 `_synthesize_fallback_package` 自动合成符合 `schema_version = 1` 校验的 10 章 13 项目基础数据包。
2. **全十章策略与受保护模板注入（不修改原稿）**：
   - 第 1–5 章策略调用 `app/p4_policies.py` 的 `p4_policy_for(ch, include_electives=False)`（其中 `ch03` 复用第 3 章语料候选并对齐 `id="ch03.policy"`）；
   - 第 6–9 章策略调用 `app/p5_policies.py` 的 `p5_policy_for(ch, include_electives=False)`；
   - 第 10 章策略调用 `app/p6_release.py` 的 `p6_policy_for("ch10", include_electives=False)`；
   - 为 `P08` 写入只读受保护模板 `reduced-motion.css`、为 `P10` 写入只读事件桥 `bridge.js`、为 `P12` 写入本地固定离线资源 `vendor/bootstrap/bootstrap.min.css`，更新 `assignments/*/assignment.json` 的 `protected_files` 并重算全部 `file_hashes`，经 `validate_package` 严格验证后通过 `CourseStore.install_package_dir` 落入独立应用数据区 `course_store/`。
3. **静默文本提取、FTS5 建索引与即插即用初始项目目录（`courses/starters/P01..P13`）**：
   - `ensure_builtin_curriculum` 自动提取尚未提取的来源并构建 FTS5 索引（`han-bigram-identifier-v1`），在尚无进度记录时默认开放内置知识库检索视野；
   - `courses/starters/P01/`–`P13/` 为全课程 13 个项目的统一初始文件夹入口（随安装包打包至 `resources/agent/starters/`）。维护者可直接向对应 `Pxx/` 增删改 `index.html`、`style.css`、`app.js`、`images/*`、`docs/*` 等合法文件，**无需手工修改 `assignment.json` 或重算 `manifest.json` 哈希**；`_load_assignment_starter` 与 `curriculum.open_sandbox` / `curriculum.init_starter` 每次载入或重置沙盒时均实时递归扫描该目录热生效，并自动兜底 `P08`（`reduced-motion.css`）、`P10`（`bridge.js`）、`P12`（`vendor/bootstrap/bootstrap.min.css`）只读受保护模板。
   - 向工作台前端暴露 `CHAPTER_AI_SECTIONS`（第 1–10 章 AI 小节工作流与提示）、`ROLE_CATALOG`（13 位专业角色）及 `P01–P13` 元数据；学生点击载入或重置项目沙盒时，通过 `curriculum.open_sandbox` 在 `<data_dir>/sandboxes/P01..P13` 中按项目独立建仓并自动保存安全快照。

---

## 3. 正文维护与引用定位原则

1. **诚实标注材料状态（`material_state`）**：
   - `available`：确有已导入且可提取的正文来源，且 `source_refs` 指向有效 `locator`；
   - `partial`：文档提取存在局限（如 DOCX 页眉页脚/图片或 HTML 无精确行号）；
   - `outline_only`：仅有教材目录大纲，无正文内容；
   - `missing`：缺失正文。**严禁在维护课程包时由 AI 编造教材正文或伪造引用定位。**
2. **保留教材矛盾记录**：
   - 若教材不同版本、目录与正文、旧参考答案与新规范之间存在不一致，必须在 [../courses/frontend/REVIEW_NOTES.md](../courses/frontend/REVIEW_NOTES.md) 中原样记录，不得静默删改或掩盖。
3. **非教材夹具声明**：
   - 开发或测试用途的模拟课程包必须设置 `"content_kind": "maintainer_fixture"` 并写明 `disclaimer`，不得冒充正式教材。

---

## 4. 策略白名单更新与审阅流程

1. **审阅状态与权限隔离**：
   - 课程包内每条策略的 `review_state` 与数据库中的 `policy_approval` 相互独立；**课程导入后数据库 `policy_approval` 默认永远为 `not_approved`**，课程包本身无法自行提升 AI 写权限或增加应用工具。
2. **修改 AST 规则或课程策略后的必测项**：
   - 运行策略编译器、CSS/HTML/JS AST 裁决与越界反例+正例全集测试：
     ```powershell
     .\.venv\Scripts\python.exe -m pytest -q tests/test_policy_compiler.py tests/test_policy_css.py tests/test_policy_html.py tests/test_policy_patch.py tests/test_p4_chapters.py tests/test_p5_chapters.py
     ```
   - 确认正例不被误杀，且所有受控绕过（如 CSS `var()`/转义/内联样式、HTML `on*`/`javascript:`、JS 别名转存/计算属性拼接/`eval`/`fetch`）均被拒绝。
   - 若修改了提示词、`ROLE_CATALOG` 或角色输出 Schema，需同步运行 `tests/test_workbench_rearchitecture.py` 与角色相关评测。
3. **版本切换隔离（`CUR-02`）**：
   - 每次发布新版本课程包必须递增 `course_version` 并重算全量 `file_hashes`；同 `course_id + course_version` 若内容变化会被 `CourseStore.import_directory` 拒绝（`COURSE_VERSION_CONFLICT`）。
   - 已运行的旧智能体任务 (`runs`) 在创建时已快照 `policy_snapshot` 与 `policy_hash`，切换课程或更新策略版本**只影响之后的新任务，不改写旧任务历史裁决结果**。

---

## 5. 清单哈希重算与导入校验

每次修改课程包中的任意文件后，必须重新计算除 `manifest.json` 外所有文件的 SHA-256 并写入 `manifest.json["file_hashes"]`，然后运行内置校验：

```python
from pathlib import Path
from app.courses import capture_directory, validate_package

files = capture_directory(Path("courses/frontend/package"))
manifest, payload = validate_package(files)
print(manifest.course_id, manifest.course_version, len(payload["chapters"]), len(payload["assignments"]))
```

也可运行 `tests/test_courses.py`、`tests/test_workbench_rearchitecture.py` 与 `tests/test_p7_delivery_and_acceptance.py` 确认全量哈希、拓扑先修无环、内置知识库装配、十章十三项目一致性以及注册检查器 ID 白名单均通过。

---

## 6. 索引重建与版本兼容

- **索引重建**：导入新版本课程包后，旧版检索索引不会自动覆盖新版；工作台通过 `knowledge.index`（`CourseIndex.build`）对指定安装实例重建 FTS5 索引（`han-bigram-identifier-v1`）后方对新版本生效。已删除或旧版本未激活的资料不会混入当前版本检索结果。
- **HTML 课程资源与离线要求**：P12 响应式项目等课程配套外部框架（如 Bootstrap）必须以固定版本离线文件置于课程包或项目 `vendor/` 中，禁止配置运行时外部 CDN 下载。
- **跨阶段升级兼容**：课程元数据表与索引表随应用 SQLite schema 升级自动迁移（如 v3 课程表、v4 片段表、v5 索引表），迁移前自动备份 `.before-v{version}.sqlite`。
