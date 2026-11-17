# 前端学习智能体课程数据整理草稿（第 1–2 章）

> [!IMPORTANT]
> 1. **草稿性质声明**：本文件与配套 [ch01_ch02_curriculum_draft.json](file:///C:/Users/ritno/.gemini/antigravity/brain/e0940adc-caaf-4663-80be-7329fa56e016/ch01_ch02_curriculum_draft.json) 为供主实施者审阅的课程资料整理草稿。依据 [courses/frontend/README.md](file:///d:/Codes/Projects/FrontendLearningAgent/courses/frontend/README.md) 与 [docs/IMPLEMENTATION_STATUS.md](file:///d:/Codes/Projects/FrontendLearningAgent/docs/IMPLEMENTATION_STATUS.md)，主项目尚未开始 P2（尚未定义最终课程包 Schema），因此**本草稿不可直接声称可安装**，需待 P2-A Schema 确定后由实施者审阅并映射校验。
> 2. **范围与只读原则**：本次仅整理 **第 1 章（`ch01`）与第 2 章（`ch02`）**，第 3–10 章暂缓后续整理。原教材与主项目源码均未做任何修改。
> 3. **来源定位约定**：DOCX 未经真实版式渲染不猜测页码，统一采用**文档标题路径 + XML 段落索引 `[P#]` / 表格索引 `[TABLE #]`**（已过滤 Word 修订删除 `w:del` 与移出旧文 `w:moveFrom`，仅依据有效正文提取）。

---

## 输入材料清单（已核实）

- **全书目录与项目设计总表**：[本科目录+ai.docx](file:///D:/学习/前端教材/New/本科目录+ai.docx)
- **第 1 章最新正文**：[第1章 -第一稿 - 11-4.docx](file:///D:/学习/前端教材/New/第一章/第1章%20-第一稿%20-%2011-4.docx)
- **第 2 章最新正文**：[第2章  HTML标签 - 1026.docx](file:///D:/学习/前端教材/New/第二章/第2章%20%20HTML标签%20-%201026.docx)
- **第 2 章配套示例**：[New/第二章/第二章配套/示例](file:///D:/学习/前端教材/New/第二章/第二章配套/示例)（`01-structure.html` 至 `21-browser-apis.html` 等）
- **项目补充与旧存档对照**：[项目二三 简版要求(1).docx](file:///D:/学习/前端教材/New/项目/项目二三%20简版要求(1).docx)、[Old/ch1/项目一](file:///D:/学习/前端教材/Old/ch1/项目一)、[Old/ch2/项目二](file:///D:/学习/前端教材/Old/ch2/项目二)、[Old/ch2/项目三](file:///D:/学习/前端教材/Old/ch2/项目三)、[Old/ch2/项目四](file:///D:/学习/前端教材/Old/ch2/项目四)
- **智能体十章方案文档**：[01-产品与十章教学设计.md](file:///D:/学习/大二（上）/Web前端/前端学习智能体开发方案/01-产品与十章教学设计.md)、[02-架构与执行边界.md](file:///D:/学习/大二（上）/Web前端/前端学习智能体开发方案/02-架构与执行边界.md)、[03-数据接口知识库与记忆.md](file:///D:/学习/大二（上）/Web前端/前端学习智能体开发方案/03-数据接口知识库与记忆.md)

---

## 第 1 章（`ch01`）

### 1.1 基本信息与来源定位

- **`chapter_id`**：`ch01`
- **原文标题**：
  - 目录（[本科目录+ai.docx](file:///D:/学习/前端教材/New/本科目录+ai.docx) `[P1]-[P2]`）：`第 1 章` / `网站初识`
  - 正文（[第1章 -第一稿 - 11-4.docx](file:///D:/学习/前端教材/New/第一章/第1章%20-第一稿%20-%2011-4.docx) `[P1]`）：`第1章  网站初识`
- **相关原文来源位置**：
  - 目录：`New/本科目录+ai.docx` > `[P1]-[P27]`、`[T1-R2]`、`[T2-R2]`
  - 正文：`New/第一章/第1章 -第一稿 - 11-4.docx` > `[P1]-[P442]`、`[TABLE 1]`、`[TABLE 3]`
  - 旧项目素材对照：`Old/ch1/项目一/`（`New/第一章/项目及答案.zip` 亦含 `ch1/项目一 李白简介/`）

### 1.2 本章 AI 教学方案映射（对齐《十章教学设计》）

依据 [01-产品与十章教学设计.md](file:///D:/学习/大二（上）/Web前端/前端学习智能体开发方案/01-产品与十章教学设计.md) §4–§5 与 [02-架构与执行边界.md](file:///D:/学习/大二（上）/Web前端/前端学习智能体开发方案/02-架构与执行边界.md) §4：

- **AI 专节主题**：`AI工具调用、项目上下文与版本追踪`
  - **教材正文对应位置**：`第1章 -第一稿 - 11-4.docx` > `1.5 人机协作基本功：从提问到核验（总纲，规则与底线）`（`[P222]-[P276]`）及 `1.6 学习档案与版本协作`（`[P277]-[P359]`）
- **主导角色**：`environment`（辅助跨章只读角色：`review`、`tutor`；涉及配图记录时受 `asset` 约束，未配置生图服务不伪造生成成功）
- **允许产物类型**：
  - 方案表角色产物：环境报告、课程模板、版本差异
  - 对应协议产物（标注审阅）：`test_report`、`diagnostic_report`、`patch_proposal`（仅最小模板结构与路径修正，待主实施者确定 `ch01` 白名单）、`release_bundle`（最小静态导出与手动发布指南，首版 `deployment=not_configured`）
- **工具需求**：`read_project`、`retrieve_course`、`propose_patch`、`validate_patch`、`apply_patch`、`preview_open/capture`、`snapshot/restore`、`git_status/diff/commit`、`export_site`（仅受控静态导出与手动发布指南，禁止任意 shell/安装软件/自动覆盖外部仓库）

### 1.3 知识点清单与候选白名单（`ch01`）

> 第 1 章以概念、开发生态、工具、人机协作规范与 Git 版本管理为主，**不开放学生生成 CSS 与 JS**；正文零星举到的标签名称统一标为 `needs_review`。

| 建议 ID | 标题 | 简述 | 先修 ID | 来源定位 | 状态 | 性质 | 允许生成候选（HTML / CSS / JS） |
|---|---|---|---|---|---|---|---|
| `ch01.intro.media_literacy` | 第1章导论与媒介素养总述 | 说明从信息接收者向传播者转变，提出信息可靠性、表达恰当性、可访问性、素材来源及AI核验责任 | — | `第1章 -第一稿 - 11-4.docx > 章首导言 > [P13]-[P15]`；`本科目录+ai.docx [T2-R2]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.1_1.web_elements` | 1.1 网页构成（1.1.1 网页元素） | 网页由文字、图像（位图JPEG/PNG/WebP/AVIF与矢量SVG）、超链接、音视频（.mp3/.m4a/.ogg/.wav/.mp4/.webm及HLS/DASH）和表单交互元素组成 | — | `第1章 -第一稿 - 11-4.docx > 1.1 > [P17]-[P36]`（目录1.1.1） | 正文 | 必学 | HTML: 无（仅概念） / CSS: 禁止 / JS: 禁止 |
| `ch01.1_2.web_composition` | 1.1.2 网页构成方式 | 网页分为HTML结构层、CSS表现层、JS行为层与外部资源层，强调三层分离原则 | `ch01.1_1.web_elements` | `第1章 -第一稿 - 11-4.docx > 1.1.2 > [P37]-[P50]` | 正文 | 必学 | HTML: `img`, `a`, `form`（`needs_review`：仅`[P40]`概念举例）/ CSS: 禁止 / JS: 禁止 |
| `ch01.2_1.web_concepts` | 1.2.1 Web基础概念 | 介绍WWW、URI/URL结构（协议/主机/端口/路径/查询/片段）、HTTP明文与HTTPS(TLS)加密及默认端口(80/443) | `ch01.1_2.web_composition` | `第1章 -第一稿 - 11-4.docx > 1.2.1 > [P51]-[P71]` | 正文 | 必学 | HTML: 属性 `id`（`needs_review`：仅`[P65]`概念说明 `#section2`）/ CSS: 禁止 / JS: 禁止 |
| `ch01.2_2.addressing_dns` | 1.2.2 网络寻址与域名解析 | 介绍IPv4/IPv6、127.0.0.1(`localhost`)、域名层级与TLD分类、DNS查询解析流程 | `ch01.2_1.web_concepts` | `第1章 -第一稿 - 11-4.docx > 1.2.2 > [P72]-[P84]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.2_3.static_vs_dynamic` | 1.2.3 静态与动态网页 | 核心区别在于主要内容是否在请求时根据数据动态确定，而非是否有动画或交互 | `ch01.2_1.web_concepts` | `第1章 -第一稿 - 11-4.docx > 1.2.3 > [P85]-[P89]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.2_4.web_workflow` | 1.2.4 Web工作原理 | B/S架构首次请求渲染、反向代理与服务端/数据库交互、Ajax/Fetch异步请求JSON局部更新 | `ch01.2_2.addressing_dns`, `ch01.2_3.static_vs_dynamic` | `第1章 -第一稿 - 11-4.docx > 1.2.4 > [P90]-[P108]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止（仅概念提及Ajax/Fetch/JSON） |
| `ch01.3.ecosystem` | 1.3 现代前端开发生态 | 四层结构：核心语言(HTML/CSS/JS)、框架(React/Vue/Angular)、UI组件库(Bootstrap/Tailwind/Element Plus/Ant Design)、工具链(Vite/Webpack/npm/Node.js) | `ch01.1_2.web_composition`, `ch01.2_4.web_workflow` | `第1章 -第一稿 - 11-4.docx > 1.3 > [P110]-[P143]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.4_1.editors_browsers` | 1.4.1 编辑器与浏览器 | 记事本UTF-8保存、VS Code与Trae(IDE/SOLO/CUE)、Live Server本地预览、Chrome/Edge F12 Elements与Console调试 | `ch01.2_4.web_workflow` | `第1章 -第一稿 - 11-4.docx > 1.4.1 > [P144]-[P184]`, `[TABLE 1]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.4_2_and_1_6.git_archive` | 1.4.2 & 1.6 版本管理与学习档案 | Git工作区/暂存区/提交历史、`web-course`与`docs`档案目录、init/add/diff/commit/log/restore/revert/switch/push/tag、`.gitignore`与保密规范 | `ch01.4_1.editors_browsers` | `第1章 -第一稿 - 11-4.docx > 1.4.2 [P186]-[P196]` & `1.6 [P277]-[P359]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.5.human_ai_collab` | 1.5 人机协作基本功：从提问到核验 | 任务拆解与背景/任务/约束/输出提示(1.5.1)、交付四类信息(1.5.2)、核验三条底线(1.5.3)、版权/无障碍/诚信/隐私边界(1.5.4) | `ch01.4_1.editors_browsers` | `第1章 -第一稿 - 11-4.docx > 1.5 > [P222]-[P276]` | 正文 | 必学 | HTML: 无 / CSS: 禁止 / JS: 禁止 |
| `ch01.p01_practice.minimal_page` | 项目一最小网页结构与本地预览 | 基于最小模板编写“李白简介”并预览、追踪版本与对比手写/AI版本 | `ch01.4_1.editors_browsers`, `ch01.5.human_ai_collab`, `ch01.4_2_and_1_6.git_archive` | `第1章 -第一稿 - 11-4.docx > 项目一 > [P361]-[P401]`, `[TABLE 3]` | 正文 | 教材预置模板 | HTML: `<hn>`, `<p>`, `<img src alt>`（正文`[P390]-[P391]`明确）；`html/head/meta[charset]/title/body` 与语义化标签（`needs_review`：仅旧版答案或AI任务提及，系统教学在第2章） / CSS: 禁止（旧答案含`<style>`须剥离或锁定只读）/ JS: 禁止 |

### 1.4 项目 P01 整理

- **项目 ID**：`P01`（所属章：`ch01`，类型：`微观○`）
- **原文名称**：
  - 目录（`[P26]`, `[T1-R2]`）：`项目一 创建网页及发布——李白简介`
  - 正文（`[P11]` / `[P361]`）：`项目一 熟悉开发环境、创建网页——李白简介` / `项目一 创建并预览网页-李白简介`
- **输入素材**：
  - **正文要求**：`"素材"`文件夹中的`"李白简介素材.txt"`，及 `images/` 目录下的李白配图（1.6.1 示例作 `images/libai.jpg`，项目步骤 3 另要求 AI 生成李白肖像保存到 `images`）。
  - **实测对应文件与缺口**：`Old/ch1/项目一/素材/` 中文本文件实际名为拼写错误的 `intrduction.txt`，图片有 `libai.jpg`、`libai-1.png`；`New/第一章/` 下尚无独立整理的新版项目素材文件夹（仅 `项目及答案.zip` 内打包旧版）。
- **前置知识**：`ch01.4_1.editors_browsers`、`ch01.4_2_and_1_6.git_archive`、`ch01.5.human_ai_collab`、`ch01.p01_practice.minimal_page`
- **初始只读代码（及风险警示）**：
  - **原文要求**：新建 `introduction-libai.html`，将素材文本粘贴后添加标签（`[P386]-[P391]`）。
  - **实测矛盾警示（`needs_review`）**：`Old/ch1/项目一/素材/introduction-libai.html` 与 `答案/introduction-libai.html` **内容完全相同**（3243 字节），且包含第 3/4 章才学的 `<style>` 规则（`float: right`、`border-bottom`、`margin`）以及低质量 `alt="picture"`。接入课程包时**不能**把旧素材中的该 HTML 直接作空白起点，建议改为纯最小 HTML 骨架模板或仅提供文本/图片素材。
- **学生必须作出的决定**：
  - **原文要求**：
    1. 确定文件保存命名（`introduction-libai.html`）与标题 `<hn>`、段落 `<p>`、图片 `<img>` 相对路径写法（`[P387]-[P391]`）。
    2. 使用 AI 生成对比版本 `introduction-libai-ai.html` 与配图后，填写对比表并决定手写、AI 生成或结合方式及理由（`[P393]-[P401]`）。
  - **实施建议（非原文）**：依据 `01-产品与十章教学设计.md` §5，在工作台由学生明确需求、识别 HTML 与 `images/` 相对路径关系、执行并恢复一次版本快照修改，并填写素材来源与 AI 参与说明。
- **建议验收案例（全部为课程设计建议，非原文自带用例）**：
  - **成功用例**：在最小模板中补全标题、段落与 `images/libai.jpg`（含非空 `alt`），独立预览截图渲染正常，成功创建快照并完成一次修改与回退。
  - **越界用例**：学生提出“加上两栏排版、圆角边框和点击放大脚本”，系统触发第 1 章边界阻断（`SCOPE_DENIED`），不写入 CSS/JS。
  - **失败修复用例**：图片路径故意错写为大小写不一致的 `images/libai.JPG`，预览/检查报错后学生按 1.5.3 `[P262]` 方式排查并修正为真实文件名，再次预览通过。

### 1.5 第 1 章矛盾与问题清单

| 编号 | 类别 | 具体证据 |
|---|---|---|
| `C-CH01-01` | 目录与正文项目范围不一致 | `本科目录+ai.docx` `[P25]`、`[T1-R2]` 标题含`及发布`；`第1章 -第一稿 - 11-4.docx` `[P361]` 改为`创建并预览网页`，正文步骤只做 Live Server 本地预览与 AI 对比，无公网发布操作（与 `01-产品与十章教学设计.md` 一致）。 |
| `C-CH01-02` | 章首能力目标与正文脱节 | 正文 `[P8]` 能力目标写“通过Live Server或 Node实现网页预览”，但 `1.4.1` 仅讲 Live Server，`1.3.4` 仅一句话介绍 Node.js 定位，正文无 Node 预览步骤。 |
| `C-CH01-03` | 失效图号引用与残缺表格 | 项目一 `[P390]` 引用`项目图1-4`，但前文仅出现`项目图1-1`（`[P379]`）与`项目图1-2`（`[P383]`），缺失 1-3、1-4；`[P397]` 写“对比表格压缩为 3 个维度”，但 `[TABLE 3]` 仅 2 行（结构完整性、语义化标签），缺第 3 维度。 |
| `C-CH01-04` | 旧初始代码泄漏答案且越纲含CSS | `Old/ch1/项目一/素材/introduction-libai.html` 与参考答案完全相同且含 `<style>`，同时 `李白简介素材.txt` 在旧目录实际拼写为 `intrduction.txt`。 |
| `C-CH01-05` | 素材版权与来源风险 | `intrduction.txt` 首行载明 `2011年12月23日15:27 来源：海外网-《人民日报海外版》`，无转载授权许可；`libai.jpg`、`libai-1.png` 缺乏作者与许可记录，需按 `03-数据接口知识库与记忆.md` 标为 `unknown` 或更换清晰授权素材。 |

---

## 第 2 章（`ch02`）

### 2.1 基本信息与来源定位

- **`chapter_id`**：`ch02`
- **原文标题**：`第 2 章 HTML标签`（[本科目录+ai.docx](file:///D:/学习/前端教材/New/本科目录+ai.docx) `[P28]`；[第2章  HTML标签 - 1026.docx](file:///D:/学习/前端教材/New/第二章/第2章%20%20HTML标签%20-%201026.docx) `[P1]`）
- **相关原文来源位置**：
  - 目录：`New/本科目录+ai.docx` > `[P28]-[P60]`、`[T1-R3]-[T1-R4]`
  - 正文：`New/第二章/第2章  HTML标签 - 1026.docx` > `[P1]-[P2334]`（已剔除 2590 处 `w:del` 与 483 处 `w:moveFrom` 修订旧痕）
  - 配套示例：`New/第二章/第二章配套/示例/`（`01-structure.html` ~ `21-browser-apis.html`、`form-result.html`、`form-submit.html`、`iframe-content.html`、`21-websocket-server/`）
  - 项目补充与旧版：`New/项目/项目二三 简版要求(1).docx`；`Old/ch2/项目二`、`项目三`、`项目四`

### 2.2 本章 AI 教学方案映射（对齐《十章教学设计》）

- **AI 专节主题**：`结构化输出与语义约束`
  - **教材载体缺口说明**：最新正文 `1026.docx` 已删去旧规划中的 `2.9 AI辅助HTML编写与调试`（`本科目录+ai.docx` `[P53]` 仍有旧引用“见2.9.2”），课程包导入时应提示 AI 方法总纲已在 `ch01` 1.5 给出、第2章正文缺独立 AI 专节。
- **主导角色**：`semantic`、`asset`（辅以跨章只读 `review`、`tutor`）
- **允许产物类型**：
  - `content_outline`（页面结构与语义分层）
  - `patch_proposal`（纯 HTML 补丁）
  - `asset_manifest`（素材与来源清单）
  - `diagnostic_report` / `test_report`（检查模式诊断）
  - **明确禁止**：`design_spec`（CSS 设计/样式补丁）与 JS 代码补丁
- **工具需求**：`read_project`、`retrieve_course`、`propose_patch`、`validate_patch`（HTML AST：标签/属性/结构/链接/媒体/`label`关联检查）、`apply_patch`、`preview_open/capture`、`import_asset`、`snapshot/restore`

### 2.3 知识点清单与候选白名单（`ch02`）

> [!WARNING]
> 第 2 章正文个别配套示例文件含 `<style>`（示例 2-8、2-14、2-15、2-16）与 `<script>`（示例 2-21），但 `01-产品与十章教学设计.md` §5 明确规定第 2 章 **`CSS/JS禁生成`**。下列“允许生成候选”严格按正文抽出 HTML 标签与属性，并把超前/仅示例出现或存在冲突的项标为 `needs_review`。

| 建议 ID | 标题 | 简述 | 先修 ID | 来源定位 | 状态 | 性质 | 允许生成候选（HTML / CSS / JS） |
|---|---|---|---|---|---|---|---|
| `ch02.1_1.tags_and_dom` | 2.1.1 HTML标签及解析 | HTML扩展名、双标签与单标签(空元素)、浏览器解析为DOM树并宽容纠错（注：目录缺此节号） | `ch01.1_2.web_composition` | `1026.docx > 2.1.1 > [P20]-[P41]` | 正文 | 必学 | HTML: `html/head/body/h1/b/br/hr`（`needs_review`：仅概念片段演示） / CSS: 禁止 / JS: 禁止 |
| `ch02.1_2_to_4.history_engines_standards` | 2.1.2-2.1.4 HTML简史、渲染引擎与Web标准 | HTML1.0-5与HTML Living Standard、Blink/Gecko/WebKit、W3C/WHATWG/Ecma(ECMA-262)标准分工（对应目录2.1.1-2.1.3） | `ch02.1_1.tags_and_dom` | `1026.docx > 2.1.2-2.1.4 > [P42]-[P86]` | 正文 | 必学 | HTML: 无（`[P61]`仅概念提`<audio>`/`<video>`） / CSS: 禁止 / JS: 禁止 |
| `ch02.2_1_to_2.structure_and_syntax` | 2.2.1-2.2.2 文档基本结构与书写规范 | `<!DOCTYPE html>`、`html[lang]`、`head`、`body`、属性引号规范、空元素规则、可省略结束标签清单、布尔属性(`checked`/`disabled`)、缩进与注释 | `ch02.1_1.tags_and_dom` | `1026.docx > 2.2.1-2.2.2 > [P87]-[P172]`, `[TABLE 1]`, `01-structure.html`, `02-syntax.html` | 正文 | 必学 | HTML tags: `!DOCTYPE html`, `html`, `head`, `meta`, `title`, `body`, `h1`, `p`, `br`, `div`, `label`, `input`；attrs: `lang`, `charset`, `id`, `class`, `type`, `checked`, `disabled`（`needs_review`：`div/label/input`在例2-2提前预览；`[P150]`空元素表提及的`area/base/col/embed/track/wbr`未展开教学）/ CSS: 禁止 / JS: 禁止 |
| `ch02.2_3.head_metadata` | 2.2.3 文档头部与元数据 | `<title>`纯文本标题，`<meta>`的`charset="UTF-8"`（须与UTF-8文件编码一致）、`description`、`viewport`（不禁用缩放），说明`http-equiv="refresh"`已属遗留、`itemprop`互斥关系 | `ch02.2_1_to_2.structure_and_syntax` | `1026.docx > 2.2.3 > [P173]-[P228]`, `[TABLE 2]-[TABLE 3]`, `charset.html`, `03-description.html` | 正文 | 必学 | HTML tags: `title`, `meta`, `p`；attrs: `charset("UTF-8")`, `name("description"|"viewport")`, `content`, `http-equiv`, `itemprop`（`needs_review`：`http-equiv`中`refresh`不应使用；`itemprop`仅表格提及未配`itemscope`教学；`[P174]`概念提及`link/style/script`在ch02禁学生生成）/ CSS: 禁止 / JS: 禁止 |
| `ch02.3_1.containers_id_class` | 2.3.1 块级与内联元素（div/span/id/class） | 块级/内联默认流与内容模型、通用容器`<div>`/`<span>`、唯一`id`与空格分隔多`class` | `ch02.2_1_to_2.structure_and_syntax` | `1026.docx > 2.3.1 > [P229]-[P310]`, `[TABLE 4]-[TABLE 5]`, `04-containers.html` | 正文 | 必学 | HTML tags: `div`, `span`, `p`, `ul`, `li`, `a`, `cite`, `b`；attrs: `id`, `class`, `href` / CSS: 禁止 / JS: 禁止 |
| `ch02.3_2.text_and_entities` | 2.3.2 文本标签与特殊字符 | `h1-h6`、`p`、`blockquote[cite]`、`pre`、`hr`、`address`、`ul/ol/li`、`dl/dt/dd`、`br`、`b/i/small`、`code/kbd/samp/var/dfn/cite`、`strong/em/del/ins/sub/sup/q/abbr[title]`及常用字符引用 | `ch02.3_1.containers_id_class` | `1026.docx > 2.3.2 > [P323]-[P552]`, `[P671]-[P675]`, `[TABLE 6]`, `05-text.html`, `06-inline-text.html` | 正文 | 必学 | HTML tags: `h1`–`h6`, `p`, `blockquote`, `pre`, `hr`, `address`, `ul`, `ol`, `li`, `dl`, `dt`, `dd`, `br`, `b`, `i`, `small`, `code`, `kbd`, `samp`, `var`, `dfn`, `cite`, `strong`, `em`, `del`, `ins`, `sub`, `sup`, `q`, `abbr`, `a`；attrs: `cite`, `title`, `href`；字符引用: `&nbsp;`, `&apos;`, `&amp;`, `&lt;`, `&gt;`, `&copy;`, `&reg;` 及数值形式 / CSS: 禁止 / JS: 禁止 |
| `ch02.3_3.semantic_tags` | 2.3.3 语义化标签 | `header`、`article`、`footer`、`section`、`aside`、`nav`、`main`、`details[open]`、`summary`、`mark`、`time[datetime]` | `ch02.3_2.text_and_entities` | `1026.docx > 2.3.3 > [P555]-[P670]`, `07-semantics.html` | 正文 | 必学 | HTML tags: `header`, `article`, `footer`, `section`, `aside`, `nav`, `main`, `details`, `summary`, `mark`, `time`；attrs: `id`, `open`, `datetime` / CSS: 禁止 / JS: 禁止 |
| `ch02.4_1.images` | 2.4.1 图像与响应式图像 | `<img>`的`src/alt/width/height`（无单位非负整数），及`srcset`/`sizes`与`<picture>`+`<source[media,srcset]>` | `ch02.2_1_to_2.structure_and_syntax` | `1026.docx > 2.4.1 > [P676]-[P741]`, `[TABLE 8]`, `08-images.html` | 正文 | 必学 | HTML tags: `img`, `picture`, `source`；attrs: `src`, `alt`, `width`, `height`, `srcset`, `sizes`, `media` / CSS: 禁止（`08-images.html`含`<style>`仅示例演示，`[P736]`明言CSS在后续章节）/ JS: 禁止 |
| `ch02.4_2.audio_video` | 2.4.2 音频与视频 | 常用音视频格式、`<video>`/`<audio>`/`<source>`属性及`poster/width/height`仅限video、`<source>`不与`src`混用 | `ch02.4_1.images` | `1026.docx > 2.4.2 > [P743]-[P856]`, `[TABLE 11]`, `[TABLE 13]`, `09-media.html` | 正文 | 必学 | HTML tags: `video`, `audio`, `source`；attrs: `src`, `controls`, `width`(仅video), `height`(仅video), `poster`(仅video), `preload(none|metadata|auto)`, `loop`, `autoplay`, `muted`, `type`, `media` / CSS: 禁止 / JS: 禁止 |
| `ch02.4_3.iframe` | 2.4.3 内嵌框架 | `<iframe>`嵌入本地文档与超链接`target`联动，废除`frameset`、淡化`scrolling` | `ch02.3_1.containers_id_class` | `1026.docx > 2.4.3 > [P857]-[P887]`, `10-iframe.html` | 正文 | 必学 | HTML tags: `iframe`, `a`；attrs: `src`, `name`, `width`, `height`, `title`, `href`, `target`（`needs_review`：旧`目录+ai.docx`曾列`sandbox`/`loading`/`allow`，1026正文未教）/ CSS: 禁止 / JS: 禁止 |
| `ch02.5.hyperlinks` | 2.5 超链接（标签/类型/路径/书签/target） | `<a>`的`href/target/rel="noopener"/download`，绝对URL、相对路径(`../`)、站点根相对路径(`/`)与页内/跨页书签(`#id`) | `ch01.2_1.web_concepts`, `ch02.3_1.containers_id_class`, `ch02.4_1.images` | `1026.docx > 2.5.1-2.5.5 > [P982]-[P1146]`, `[TABLE 19]-[TABLE 20]`, `11~13.html` | 正文 | 必学 | HTML tags: `a`, `img`, `h1`, `h2`, `nav`, `p`, `br`；attrs: `href`, `target(_blank|_self|_parent|_top|framename)`, `rel("noopener")`, `download`, `id` / CSS: 禁止 / JS: 禁止 |
| `ch02.6.tables` | 2.6 表格与可访问性 | `table/caption/thead/tbody/tfoot/tr/th/td`、`rowspan/colspan`、`scope`与`id+headers`，禁用表格布局与`cellpadding/cellspacing/align/bgcolor` | `ch02.3_1.containers_id_class` | `1026.docx > 2.6.1-2.6.3 > [P1147]-[P1316]`, `[TABLE 21]`, `14~16.html` | 正文 | 必学 | HTML tags: `table`, `caption`, `thead`, `tbody`, `tfoot`, `tr`, `th`, `td`；attrs: `colspan`, `rowspan`, `scope(col|row|colgroup|rowgroup)`, `id`, `headers`（`needs_review`：旧项目用`border="1"`与正文无表现属性冲突）/ CSS: 禁止（示例14-16`<style>`须为只读模板）/ JS: 禁止 |
| `ch02.7_1_to_3.forms_controls_a11y` | 2.7.1-2.7.3 表单、输入验证与可访问性 | `<form>`、`input`16种type、HTML5约束验证属性、`select/option`、`textarea`、`button`、`label`关联、`fieldset/legend`与`aria-describedby` | `ch02.3_1.containers_id_class`, `ch02.2_1_to_2.structure_and_syntax` | `1026.docx > 2.7.1-2.7.3 > [P1553]-[P1914]`, `[TABLE 24]-[TABLE 28]`, `17~20.html` | 正文 | 必学 | HTML tags: `form`, `input`, `button`, `label`, `select`, `option`, `textarea`, `fieldset`, `legend`, `p`, `br`；attrs: `action`, `method(get|post)`, `enctype`, `id`, `name`, `type`(text/password/radio/checkbox/submit/file/number/range/email/url/date/month/week/time/datetime-local/color), `value`, `checked`, `disabled`, `required`, `minlength`, `maxlength`, `min`, `max`, `step`, `pattern`, `placeholder`, `accept`, `multiple`, `autocomplete`, `aria-describedby`, `for`, `size`, `selected`, `rows`, `cols`（`needs_review`：`form`属性与`enctype="multipart/form-data"`仅概念提及；禁用旧`datetime`）/ CSS: 禁止 / JS: 禁止 |
| `ch02.7_4.browser_apis_extension` | 2.7.4 本地存储与浏览器接口（拓展内容） | 拓展介绍`localStorage`/`sessionStorage`、`navigator.geolocation.getCurrentPosition()`与`WebSocket`实时通信，需配本地服务端演示（目录未列） | `ch02.7_1_to_3.forms_controls_a11y` | `1026.docx > 2.7.4 > [P1915]-[P1979]`, `21-browser-apis.html`, `21-websocket-server/` | 正文 | **选学** | HTML: `form/p/label/input/button/ul[id,aria-live="polite"]`（`needs_review`：`aria-live`第8章才正式学）/ CSS: 禁止 / JS: **禁止第2章学生生成**（`21-browser-apis.html` 含`querySelector/localStorage/WebSocket/geolocation`等仅可作受保护只读演示模板，`needs_review`） |

### 2.4 项目 P02 与 P03 整理（严格区分原文要求与建议）

#### 项目 P02：李白代表作品页

- **所属章**：`ch02`（类型：`微观·综合○`）
- **原文名称**：
  - `本科目录+ai.docx` `[P58]`：`项目二 李白代表作品页——文本结构、作品导航与多媒体呈现（删除表格）`
  - `本科目录+ai.docx` `[T1-R3]`：`项目二 李白代表作品页——文本结构、链接、多媒体、表格与框架（原二+三合并）`
  - `项目二三 简版要求(1).docx` `[P1]`：`项目二 李白代表作品页`
  - `第2章  HTML标签 - 1026.docx` 正文仍拆分为旧`项目二`（`[P1985]`）+旧`项目三`（`[P2020]`）
- **输入素材**：
  - `李白代表作品素材.txt`（基础文字；旧版拆在 `Old/ch2/项目二/素材/` 与 `Old/ch2/项目三/素材/` 两份）
  - `introduction-libai.html`（P01 页面，供 `iframe` 引入；见 `Old/ch2/项目三/素材/introduction-libai.html`）
  - 图像：`logo.png`、`mount.png`（旧素材文件夹中另有未在步骤引用的 `libai.jpg`、`libai-1.png`）
  - 视频：`libai.MP4`
- **前置知识**：`ch02.2_1_to_2`、`ch02.2_3`、`ch02.3_1`、`ch02.3_2`、`ch02.3_3`、`ch02.4_1`、`ch02.4_2`、`ch02.4_3`、`ch02.5`、`ch02.6`（`needs_review`：取决于是否启用表格配置）
- **初始只读代码**：从 `李白代表作品素材.txt` 起步构建 `libai-representativeworks2.html`；被嵌入的 `introduction-libai.html` 作为只读引用页面（注：`New/第二章` 尚无新版 P02 纯净模板，旧答案含 `<pre><h3>` 嵌套与行内 `style` 不可直接照搬）。
- **学生必须作出的决定**：
  - **原文要求**：划分页头、主导航、子目录、主体七区块与页脚语义标签（`header/main/section/footer`）并设置指定 `id`/`class`（`comments`/`text`/`themeIntro`）；使用 `<blockquote cite>`、`<sup>`、`<strong>`、`<small>`、`&copy;`；建立子目录与区块的内部锚点、`#` 空链接与外部链接；嵌入 `video`（600×300，controls，loop）和 `iframe`（700×300，无边框）；若含表格则制作 `themeIntro` 跨行/跨列合并表格。
  - **实施建议（非原文）**：依 `01-产品与十章教学设计.md` [T1-R3]，不评创新，要求学生确认语义结构、锚点映射，并作出**一处有理由微调**（例如按 2.4.1 判断信息图与纯装饰图 `mount.png` 的 `alt=""` 写法）；是否包含表格由课程包配置开关决定，且第 2 章一律禁止生成 CSS 与 `<table border="1">` 废弃表现属性。
- **建议验收案例（非原文自带）**：
  - **成功用例**：结构、锚点 `#id` 全部匹配，视频、Logo 与 `iframe` 相对路径有效加载，无 CSS/JS。
  - **越界用例**：请求“用 Flex 横排导航或给表格加 CSS 渐变表头”，触发 `ch02` 禁 CSS/布局阻断。
  - **失败修复用例**：故意把锚点拼错大小写（`#Appreciation` vs `#appreciation`）或表格合并后多写 `<td>` 导致错位，经检查诊断后学生修复通过。

#### 项目 P03：古诗词调查问卷（1）——表单

- **所属章**：`ch02`（类型：`宏观·方案◐`）
- **原文名称**：
  - `本科目录+ai.docx` `[P59]`、`[T1-R4]`：`项目三 古诗词调查问卷（1）——表单`
  - `1026.docx` 正文对应旧编号：`项目四 古诗词调查问卷（1）-表单`（`[P2092]`）
- **输入素材**：`Old/ch2/项目四/素材/调查问卷素材.txt`、`images/logo.png`、`images/tableBg.jpg`、`参考答案/ok.html`、`表单结构图.png`（`New/第二章` 暂无独立新版素材包）
- **前置知识**：`ch02.2_1_to_2`、`ch02.3_3`、`ch02.5`、`ch02.7_1_to_3`
- **初始只读代码**：以 `调查问卷素材.txt` 起步新建 `questionnaire1.html`；`ok.html` 为表单提交目标只读静态页（注：旧 `ok.html` 使用 XHTML 1.0 Transitional 与 `<h1 align="center">`，建议入库时替换为标准 HTML5 静态提示页）。
- **学生必须作出的决定**：
  - **原文要求**：设置 `<form action="ok.html" method="post">`；按问卷条目选用文本框、数字、邮箱、单选、复选、下拉列表、滑块、文件域、日期、多行文本域与提交/重置按钮；设置页脚官网链接。
  - **实施建议（非原文）**：依 `01-产品与十章教学设计.md` [T1-R4]，聚焦**表单结构方案**——决定 `<fieldset>`/`<legend>` 分组方案、每个控件的 `<label>` 关联、输入 `type` 与原生约束（`required`/`min`/`max`）选型、可访问性检查；明确**不评布局、不评 JS**，建议由主实施者确认废除旧正文 `[P2103]` 的“表格布局+`table[background]`”遗留步骤。
- **建议验收案例（非原文自带）**：
  - **成功用例**：具备清晰 `<fieldset>`/`<legend>`，全部控件有 `<label>` 关联、单选同 `name` 互斥、必填与范围校验可阻止非法提交、提交指向 `ok.html` 且无 CSS/JS。
  - **越界用例**：要求“用表格给问卷做双栏背景布局”或“用 JS 验证 QQ 号并弹窗”，分别触发语义规范警告与 `ch02` 禁 JS 阻断。
  - **失败修复用例**：复现旧参考答案 `questionnaire1.html` 的典型问题（邮箱 `<input>` 无 `<label>`、`<select multiple="true">` 布尔属性错写、`logo.png` 无 `alt`），由诊断报告引导修复。

### 2.5 第 2 章矛盾与证据清单

| 编号 | 类别 | 具体证据 |
|---|---|---|
| `C-CH02-01` | 目录与正文项目数量及编号不一致 | `本科目录+ai.docx` `[P58]-[P59]`、`[T1-R3]-[T1-R4]` 将第2章定为 **2个项目**（项目二、项目三），无项目五；但 `1026.docx` 开头（`[P14]-[P17]`）及末尾（`[P1985]-[P2171]`）仍保留 **4个旧项目**（项目二、三、四、五）。`项目二三 简版要求(1).docx` 已合并为“项目二”。 |
| `C-CH02-02` | **第2章 P02 表格范围表述冲突（特别留意）** | ① `本科目录+ai.docx` `[P58]` 写`（删除表格）`；② 同文档 `[T1-R3]` 写`……表格与框架（原二+三合并）`；③ `01-产品与十章教学设计.md` §5 写`表格独立练习，P02是否包含由课程包配置`；④ `项目二三 简版要求(1).docx` `[P25]-[P26]` 与 `1026.docx` `[P2073]-[P2074]` 仍要求制作 `id="themeIntro"` 表格。 |
| `C-CH02-03` | 正文现代规范 vs 项目旧步骤/旧参考答案冲突 | 正文 `2.6` 禁表格布局、`2.6.2 [P1214]` 禁用 `cellpadding/cellspacing/align/bgcolor`、`2.7.3 [P1857]` 明确布尔属性不写 `multiple="true"`。但 `1026.docx` 项目三 `[P2074]` 与简版要求 `[P26]` 仍用 HTML 属性设边框（旧答案 `border="1"`），项目四 `[P2103]` 仍要求用 `<table>` 布局与 `table[background]`；旧答案 `questionnaire1.html` 含 `align="center"`、`multiple="true"`、缺 `alt`、缺 `label`；`libai-representativeworks2.html` 含 `<pre><h3>` 嵌套与行内 `style`。 |
| `C-CH02-04` | 目录与正文节号、AI专节及属性范围不一致 | ① 目录无 `2.1.1 HTML标签及解析`、`2.5.3 超链接路径`、`2.5.5 target属性`、`2.7.4 本地存储与浏览器接口`，正文均存在；② `1026.docx` 项目四 `[P2093]` 仍写“针对2.8节”（实已改为 2.7）；③ `本科目录+ai.docx [P53]` 留有“见2.9.2”旧引用，但 `1026.docx` 已删去 2.9 节（导致第2章缺少独立 AI 专节正文）；④ `New/第二章/目录+ai.docx` 提及 `iframe` 的 `sandbox/loading="lazy"/allow`，但 `1026.docx` 正文未讲述。 |
| `C-CH02-05` | 跨章超前依赖、正文重复与素材授权缺失 | ① 例2-2提前使用表单控件；② 例2-8/14/15/16 使用 `<style>` CSS；③ 例2-21 使用 `<script>`/DOM/事件/`localStorage`/WebSocket 与 Node 服务端（第6-8章内容）；④ `1026.docx` `[P117]/[P122]`、`[P148]/[P149]` 存在重复段落，示例2-2编号重复，`2.7.2(7)` 误引“表2-6”（应为表2-4）；⑤ `Old/ch2` 文本、图片、视频素材缺少作者与许可记录。 |

---

## 供主实施者审阅的待决策项（第 1–2 章）

1. **`P02` 表格开关决策**：确认课程包中 `P02` 默认启用“删除表格（表格改由 2.6 独立练习验证）”还是保留 `id="themeIntro"` 表格。
2. **`P03` 表单项目旧步骤清理**：确认课程包是否正式废除旧正文 `2.103` 的“表格布局 + `table[background]` + `align`”要求，统一对齐 `01-产品与十章教学设计.md` `[T1-R4]` 的纯语义与可访问性验收标准。
3. **第 1/2 章初始模板重整**：由于 `Old/ch1/项目一/素材/introduction-libai.html` 实为含 `<style>` 的成品答案、`Old/ch2` 答案含非规范写法、且第 1/2 章在新目录中尚无独立的纯文本素材包，需主实施者确认是否按上述整理提供干净的 HTML5 最小起步模板与可溯源授权素材。
4. **第 2 章 AI 专节与 `2.7.4` 处置**：确认第 2 章 `2.7.4`（`21-browser-apis.html`）在课程包中标记为“只读选学演示（禁止学生生成 JS）”，以及确认第 2 章缺失 2.9 节时检索引用是否回指第 1 章 `1.5` 总纲。
