# 课程包审阅记录（P2-F）

本文件记录 `courses/frontend/package/`（course_id `frontend.textbook`，version `0.1.1-draft`）的整理依据、未消除的教材矛盾与全部映射改动。矛盾条目按 Gemini 草稿 `contradictions_and_issues` 原样抄录，**不做消除、不做裁决**；课程包内所有策略 `review_state` 均为 `needs_review`，未获人工审阅前不得视为教材定稿结论。

## 版本变更

### 0.1.1-draft（2026-11-17）

- 方案文档目录从 `D:/学习/大二（上）/Web前端/前端学习智能体开发方案/` 移动到
  `D:/Codes/Projects/FrontendLearningAgent/docs/planning/前端学习智能体开发方案/`。
- 同步更新 `sources/gemini-ch01-ch02-draft.md` 中记录的 3 条输入材料路径与 `manifest.json`
  中该来源的 `origin`，并重算 `sources/gemini-ch01-ch02-draft.md` 的 sha256。
- 课程包内容（章节、知识点、策略、项目）与 0.1.0-draft 完全一致，仅来源路径元数据变化；
  因此已安装的 0.1.0-draft 实例需要重新导入才能拿到新路径记录。
- `policy_approval` 仍为 `not_approved`，策略 `review_state` 仍为 `needs_review`：版本号变化
  不代表审阅通过，不放开任何 AI 写权限。

### 0.1.0-draft（P2-F 初版）

- 十章、60 知识点、10 策略、P01–P13 项目；ch01/ch02 正文可用，ch03–ch10 仅目录大纲。


## ch01 第1章  网站初识 矛盾与问题（原样抄录）

### C-CH01-01 · 目录与正文不一致

本科目录+ai.docx [P25] 与 [T1-R2] 写“项目一 创建网页及发布——李白简介”；第1章 -第一稿 - 11-4.docx [P11] 写“项目一 熟悉开发环境、创建网页——李白简介”，[P361] 写“项目一 创建并预览网页-李白简介”，正文实际步骤仅做本地Live Server预览与AI对比，不含公网发布步骤。

### C-CH01-02 · 正文章首目标与章节正文脱节

第1章 -第一稿 - 11-4.docx [P8] 能力目标写“通过Live Server或 Node实现网页预览”；1.4.1正文仅介绍Live Server，1.3.4仅一句话介绍Node.js定位，未给出Node本地预览操作。

### C-CH01-03 · 项目一内部引用/表格缺失

第1章 -第一稿 - 11-4.docx [P390] 引用“项目图1-4”，但前文仅见“项目图1-1”([P379])与“项目图1-2”([P383])，缺失图1-3、1-4；[P397] 写“对比表格压缩为 3 个维度”，但 [TABLE 3] 仅两行（结构完整性、语义化标签），缺第3维度；步骤1写“李白简介素材.txt”而旧素材实际文件名是 intrduction.txt（拼写错误）。

### C-CH01-04 · 旧初始代码泄漏答案且越纲含CSS

Old/ch1/项目一/素材/introduction-libai.html 与 答案/introduction-libai.html 完全相同（3243字节），内含<style>（border-bottom、float: right、margin等第3/4章内容）和alt="picture"。导入课程包时不能直接把该文件当作学生空白起点。

### C-CH01-05 · 素材版权与来源元数据缺失

Old/ch1/项目一/素材/intrduction.txt 包含具体媒体来源“2011年12月23日15:27 来源：海外网-《人民日报海外版》”，未附授权许可；images/libai.jpg、libai-1.png 无作者/许可说明，需按 03-数据接口知识库与记忆.md 标注 unknown 或替换授权素材。

## ch02 第2章  HTML标签 矛盾与问题（原样抄录）

### C-CH02-01 · 目录与正文项目数量及编号不一致

本科目录+ai.docx [P58]-[P59] 与 [T1-R3]-[T1-R4] 将第2章合并调整为2个项目：项目二（李白代表作品页，原二+三合并）和项目三（古诗词调查问卷（1）——表单）；第2章不再有项目五。但第2章 1026.docx 开头 [P14]-[P17] 及末尾 [P1985]-[P2171] 仍为旧4个项目（项目二、三、四、五）。项目二三 简版要求(1).docx 标题已是“项目二 李白代表作品页”。

### C-CH02-02 · 第2章P02项目表格范围表述冲突（特别留意）

1) 本科目录+ai.docx [P58]：“项目二 李白代表作品页——文本结构、作品导航与多媒体呈现（删除表格）”；2) 本科目录+ai.docx [T1-R3]：“项目二 | 李白代表作品页——文本结构、链接、多媒体、表格与框架（原二+三合并）”；3) 01-产品与十章教学设计.md §5 第2章：“表格独立练习，P02是否包含由课程包配置”；4) 项目二三 简版要求(1).docx [P25]-[P26] 与 1026.docx [P2073]-[P2074] 仍要求插入 id="themeIntro" 表格。

### C-CH02-03 · 正文教学规范与项目旧步骤/参考答案冲突

正文 2.6 [P1148] 禁止表格布局，2.6.2 [P1214] 禁用 cellpadding/cellspacing/align/bgcolor 等旧表现属性，2.7.3 [P1857] 明确布尔属性不写 multiple="true"。但 1026.docx 项目三 [P2074] 与简版要求 [P26] 仍要求用 HTML 属性设置 1px 边框（旧答案 border="1"）；1026.docx 项目四 [P2103] 仍要求“利用表格<table>标记，进行表单布局，利用表格的background属性设置tableBg.jpg”；Old/ch2/项目四/参考答案/questionnaire1.html 含 table[border,background]、td[align="center"]、select[multiple="true"]、缺 alt 的 img 及缺 label 的 email 输入；Old/ch2/项目三/参考答案/libai-representativeworks2.html 存在 <pre><h3> 嵌套、行内 style="font-size: 12px;"、img 缺 alt。

### C-CH02-04 · 目录与正文章节小节及AI专节不一致

1) 本科目录+ai.docx 无“2.1.1 HTML标签及解析”，1026.docx 正文多出该节，导致 2.1.2-2.1.4 顺延；2) 目录 2.5 无“2.5.3 超链接路径”与“2.5.5 target属性”，正文有此两节；3) 目录无“2.7.4 本地存储与浏览器接口”，正文有且标注为拓展内容；4) 1026.docx 项目四 [P2093] 仍写“针对2.8节进行实践练习”，而表单实际已是 2.7 节；5) 本科目录+ai.docx [P53] 保留“(正文提示：AI生成复杂表格结构，见2.9.2)”，但 1026.docx 正文已删除 2.9 节，且 2.4.3 目录(旧版目录+ai)中列出的 sandbox/loading="lazy"/allow 在 1026.docx 正文中并未讲述。

### C-CH02-05 · 跨章前置/越纲演示及正文笔误

1) 示例2-2提前使用表单checkbox；2) 示例2-8(08-images.html)与示例2-14/15/16使用<style> CSS（第3/4章内容）；3) 示例2-21(21-browser-apis.html)使用<script>、DOM、事件、localStorage、geolocation、WebSocket及Node服务端（第6-8章内容），且需严格只读隔离；4) 1026.docx [P117]/[P122]、[P148]/[P149] 存在重复段落，示例2-2编号重复，“2.7.2(7)”误写“见表2-6”（实际为表2-4）；5) Old/ch2/项目三/素材/李白代表作品素材.txt 与 Old/ch2/项目四/素材/调查问卷素材.txt 未见明确素材来源/许可元数据。

## 映射与改动清单

### 1. 知识点 ID

草稿 26 个 `knowledge_id` 全部满足契约 `^[a-z][a-z0-9_.-]{1,95}$`，**未做任何改名**，包内 id 与草稿逐一相同。新增的第3-10章单元为本次按目录新建（见第 5 节）。

### 2. 来源定位（Locator）

草稿的 `[P#]` 来自另一套抽取编号（含表格计数差异），包内改为本应用 `app.text_extract` 对同一 docx 的 `paragraph` 段落号（`{"kind":"paragraph","paragraph":N}`）。对应关系如下（每单元取小节起始段，必要时加一个关键段）：

| 单元 | kind | material_state | source_refs |
|---|---|---|---|
| ch01.1_1.web_elements | required | available | ch01.body@17, ch01.body@21 |
| ch01.1_2.web_composition | required | available | ch01.body@37, ch01.body@40 |
| ch01.2_1.web_concepts | required | available | ch01.body@53, ch01.body@57 |
| ch01.2_2.addressing_dns | required | available | ch01.body@72 |
| ch01.2_3.static_vs_dynamic | required | available | ch01.body@85 |
| ch01.2_4.web_workflow | required | available | ch01.body@90 |
| ch01.3.ecosystem | required | available | ch01.body@110 |
| ch01.4_1.editors_browsers | required | available | ch01.body@146 |
| ch01.4_2_and_1_6.git_archive | required | available | ch01.body@187, ch01.body@278 |
| ch01.5.human_ai_collab | required | available | ch01.body@223 |
| ch01.intro.media_literacy | required | available | ch01.body@13, ch01.body@14 |
| ch01.p01_practice.minimal_page | template | available | ch01.body@362 |
| ch02.1_1.tags_and_dom | required | available | ch02.body@22 |
| ch02.1_2_to_4.history_engines_standards | required | available | ch02.body@42, ch02.body@70 |
| ch02.2_1_to_2.structure_and_syntax | required | available | ch02.body@89, ch02.body@127 |
| ch02.2_3.head_metadata | required | available | ch02.body@174 |
| ch02.3_1.containers_id_class | required | available | ch02.body@246 |
| ch02.3_2.text_and_entities | required | available | ch02.body@339 |
| ch02.3_3.semantic_tags | required | available | ch02.body@602 |
| ch02.4_1.images | required | available | ch02.body@725 |
| ch02.4_2.audio_video | required | available | ch02.body@791 |
| ch02.4_3.iframe | required | available | ch02.body@907 |
| ch02.5.hyperlinks | required | available | ch02.body@1032 |
| ch02.6.tables | required | available | ch02.body@1210 |
| ch02.7_1_to_3.forms_controls_a11y | required | available | ch02.body@1619 |
| ch02.7_4.browser_apis_extension | elective | available | ch02.body@2012 |

### 3. 枚举映射

| 草稿字段 | 取值 | 契约字段 | 取值 |
|---|---|---|---|
| `material_status` | 正文 | `material_state` | available |
| `material_status` | 仅目录 | `material_state` | outline_only |
| `material_status` | 缺失 | `material_state` | missing |
| `nature` | 必学 | `kind` | required |
| `nature` | 选学 | `kind` | elective |
| `nature` | 教材预置模板 | `kind` | template |

第1-2章 26 个单元草稿均标“正文”，且对应 docx 已复制进包，故全部 `available`；第3-10章 34 个单元为本次按目录新建，一律 `outline_only`，未使用 `missing` 或 `partial` 等推测状态，也不写正文摘要。

### 4. 未写入策略的 needs_review 白名单项

按任务要求，草稿中 `status: needs_review` 的标签/属性/脚本候选**一律不写入 policy 白名单**，只在该单元 `summary` 末尾注明。受影响单元：

- ch01.1_2.web_composition：`img`/`a`/`form`
- ch01.2_1.web_concepts：属性 `id`
- ch01.p01_practice.minimal_page：`html`/`head`/`meta`/`title`/`body`/`h1`/`h2`/`p`/`img` 与 `lang`/`charset`/`src`/`alt`
- ch02.1_1.tags_and_dom：`html`/`head`/`body`/`h1`/`b`/`br`/`hr`
- ch02.2_1_to_2.structure_and_syntax：骨架标签、`div`/`label`/`input` 及布尔属性
- ch02.2_3.head_metadata：`meta` 的 `charset`/`name`/`content`/`http-equiv`/`itemprop`
- ch02.4_3.iframe：`iframe` 与 `sandbox`/`loading`/`allow`
- ch02.6.tables：`table` 系列标签与 `colspan`/`rowspan`/`scope`/`headers`
- ch02.7_1_to_3.forms_controls_a11y：`form` 系列标签与表单属性
- ch02.7_4.browser_apis_extension：全部 JS API 候选

因此 **ch01 的 `html_rules`/`css_rules`/`js_rules` 全为空**（草稿确认项为空，其余均 needs_review）；ch02 只登记草稿标 `extracted` 的 6 个单元（2.3.1、2.3.2、2.3.3、2.4.1、2.4.2、2.5）的标签与属性，`css_rules`/`js_rules` 为空（第2章禁 CSS/JS 生成）。ch03-ch10 正文未导入，三套规则一律留空，不凭常识补写。

### 5. 第3-10章与项目分配

第3-10章标题、小节与项目编号取自 `sources/toc.docx`（`本科目录+ai.docx`），仅登记 `outline_only` 单元，不编写正文。项目按目录归属：P04/P05→ch03，P06/P07→ch04，P08→ch05，P09→ch06，P10→ch07，P11→ch08，P12→ch09，P13→ch10，与夹具脚本 mapping `[1,2,2,3,3,4,4,5,6,7,8,9,10]` 一致。

### 6. 项目标题与草稿冲突的处理

- P02 采用目录章末条目“项目二 李白代表作品页——文本结构、作品导航与多媒体呈现（删除表格）”；目录项目表同时存在“表格与框架（原二+三合并）”表述，即矛盾 C-CH02-02，未做裁决，课程包不配置表格检查。
- P04-P13 标题取目录项目表中的新编号名称（如“项目四 杜甫个人成就页面（1）——字体、文本、颜色与背景”），P08 取“项目八 唐代诗人首页——CSS特效”。

### 7. 包结构与校验约束

契约 `validate_package` 要求课程目录内文件集合与 `manifest.file_hashes` 完全一致，且只允许元数据 JSON、`sources/` 来源、assignment starter、`assets/` 媒体/CSS/JS、`assignments/*/expected/*.json`。因此本文件与 `README.md` 放在 `courses/frontend/`，可导入的课程包根目录为 `courses/frontend/package/`；若把说明文档直接放进包根目录，导入会被 `COURSE_FILE_TYPE_DENIED` 拒绝。

第2章配套示例只复制 01-20 共 20 个 `.html`（未复制含 `<script>` 的 `21-browser-apis.html` 及 websocket 服务端目录），按 `Source` 逐条登记在 `sources/ch02-examples/`。
