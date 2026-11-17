# 课程包维护与更新说明

适用格式：`schema_version = 1` · 契约文件：`packages/contracts/courses-v1/`

---

## 1. 目录结构规范

课程包以**纯数据目录**形式分发（首版不解压 `.zip` 归档，且绝不执行课程包内的任何脚本或代码）：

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

详细字段与限制见 [P2_COURSE_FORMAT.md](P2_COURSE_FORMAT.md)（单文件 ≤ 25 MiB、包总大小 ≤ 64 MiB、总文件数 ≤ 2000、JSON 元数据总计 ≤ 1 MiB、编译元数据 ≤ 1.5 MiB）。

---

## 2. 正文维护与引用定位原则

1. **诚实标注材料状态（`material_state`）**：
   - `available`：确有已导入且可提取的正文来源，且 `source_refs` 指向有效 `locator`；
   - `partial`：文档提取存在局限（如 DOCX 页眉页脚/图片或 HTML 无精确行号）；
   - `outline_only`：仅有教材目录大纲，无正文内容；
   - `missing`：缺失正文。**严禁在维护课程包时由 AI 编造教材正文或伪造引用定位。**
2. **保留教材矛盾记录**：
   - 若教材不同版本、目录与正文、旧参考答案与新规范之间存在不一致，必须在 `REVIEW_NOTES.md` 中原样记录，不得静默删改或掩盖。
3. **非教材夹具声明**：
   - 开发或测试用途的模拟课程包必须设置 `"content_kind": "maintainer_fixture"` 并写明 `disclaimer`，不得冒充正式教材。

---

## 3. 策略白名单更新与审阅流程

1. **审阅状态与权限隔离**：
   - 课程包内每条策略的 `review_state` 与数据库中的 `policy_approval` 相互独立；**课程导入后数据库 `policy_approval` 默认永远为 `not_approved`**，课程包本身无法自行提升 AI 写权限或增加应用工具。
2. **修改 AST 规则或课程策略后的必测项**：
   - 运行策略编译器、CSS/HTML/JS AST 裁决与越界反例+正例全集测试：
     ```powershell
     .\.venv\Scripts\python.exe -m pytest -q tests/test_policy_compiler.py tests/test_policy_css.py tests/test_policy_html.py tests/test_policy_patch.py tests/test_p4_chapters.py tests/test_p5_chapters.py
     ```
   - 确认正例不被误杀，且所有受控绕过（如 CSS `var()`/转义/内联样式、HTML `on*`/`javascript:`、JS 别名转存/计算属性拼接/`eval`/`fetch`）均被拒绝。
   - 若修改了提示词或角色输出 Schema，需同步运行受影响角色的回归评测。
3. **版本切换隔离（`CUR-02`）**：
   - 每次发布新版本课程包必须递增 `course_version` 并重算全量 `file_hashes`；同 `course_id + course_version` 若内容变化会被 `CourseStore.import_directory` 拒绝（`COURSE_VERSION_CONFLICT`）。
   - 已运行的旧智能体任务 (`runs`) 在创建时已快照 `policy_snapshot` 与 `policy_hash`，切换课程或更新策略版本**只影响之后的新任务，不改写旧任务历史裁决结果**。

---

## 4. 清单哈希重算与导入校验

每次修改课程包中的任意文件后，必须重新计算除 `manifest.json` 外所有文件的 SHA-256 并写入 `manifest.json["file_hashes"]`，然后运行内置校验：

```python
from pathlib import Path
from app.courses import capture_directory, validate_package

files = capture_directory(Path("courses/frontend/package"))
manifest, payload = validate_package(files)
print(manifest.course_id, manifest.course_version, len(payload["chapters"]), len(payload["assignments"]))
```

也可运行 `tests/test_courses.py` 与 `tests/test_p7_delivery_and_acceptance.py` 确认全量哈希、拓扑先修无环、十章十三项目一致性以及注册检查器 ID 白名单均通过。

---

## 5. 索引重建与版本兼容

- **索引重建**：导入新版本课程包后，旧版检索索引不会自动覆盖新版；用户在「课程」标签页点击 **「建立索引」**（调用 `knowledge.index`）后，FTS5 索引（`han-bigram-identifier-v1`）才会对新版本安装副本生效。已删除或旧版本未激活的资料不会混入当前版本检索结果。
- **HTML 课程资源与离线要求**：P12 响应式项目等课程配套外部框架（如 Bootstrap）必须以固定版本离线文件置于课程包或项目 `vendor/` 中，禁止配置运行时外部 CDN 下载。
- **跨阶段升级兼容**：课程元数据表与索引表随应用 SQLite schema 升级自动迁移（如 v3 课程表、v4 片段表、v5 索引表），迁移前自动备份 `.before-v{version}.sqlite`。
