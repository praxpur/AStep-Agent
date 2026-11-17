# 第1-2章课程整理草稿（AI生成，待审阅）

本文件为 Gemini 依据教材与方案文档整理的草稿，未经教材作者审阅，不得视为教材正文；下方为草稿原文（JSON）。

```json
{
  "draft_metadata": {
    "schema_status": "draft_pending_p2_schema",
    "installable": false,
    "notice": "本JSON为课程资料整理草稿，供主实施者审阅并在P2-A确定正式course-package schema后映射校验；当前不得声称可直接安装。",
    "scope_chapters": ["ch01", "ch02"],
    "remaining_chapters_status": "deferred_ch03_to_ch10",
    "authoritative_inputs": {
      "toc": "D:\\学习\\前端教材\\New\\本科目录+ai.docx",
      "ch01_body": "D:\\学习\\前端教材\\New\\第一章\\第1章 -第一稿 - 11-4.docx",
      "ch02_body": "D:\\学习\\前端教材\\New\\第二章\\第2章  HTML标签 - 1026.docx",
      "ch02_examples_dir": "D:\\学习\\前端教材\\New\\第二章\\第二章配套\\示例",
      "project_req_23": "D:\\学习\\前端教材\\New\\项目\\项目二三 简版要求(1).docx",
      "old_project_refs": [
        "D:\\学习\\前端教材\\Old\\ch1\\项目一",
        "D:\\学习\\前端教材\\Old\\ch2\\项目二",
        "D:\\学习\\前端教材\\Old\\ch2\\项目三",
        "D:\\学习\\前端教材\\Old\\ch2\\项目四"
      ],
      "agent_plan_docs": [
        "D:\\Codes\\Projects\\FrontendLearningAgent\\docs\\planning\\前端学习智能体开发方案\\01-产品与十章教学设计.md",
        "D:\\Codes\\Projects\\FrontendLearningAgent\\docs\\planning\\前端学习智能体开发方案\\02-架构与执行边界.md",
        "D:\\Codes\\Projects\\FrontendLearningAgent\\docs\\planning\\前端学习智能体开发方案\\03-数据接口知识库与记忆.md"
      ]
    },
    "extraction_notes": [
      "DOCX提取已过滤Word修订删除节点(w:del)与移出节点(w:moveFrom)，仅保留有效正文段落[P#]与表格[TABLE #]。",
      "未使用未经渲染的DOCX页码，所有正文定位采用文档标题路径与XML段/表索引。"
    ]
  },
  "chapters": [
    {
      "chapter_id": "ch01",
      "title_in_toc": "第 1 章 网站初识",
      "title_in_body": "第1章  网站初识",
      "source_locations": [
        {
          "source": "New/本科目录+ai.docx",
          "locator": "[P1]-[P27], [T1-R2], [T2-R2]"
        },
        {
          "source": "New/第一章/第1章 -第一稿 - 11-4.docx",
          "locator": "[P1]-[P442], [TABLE 1], [TABLE 3]"
        },
        {
          "source": "Old/ch1/项目一/",
          "locator": "项目一旧版素材与答案（对照）"
        }
      ],
      "ai_curriculum_spec": {
        "source": "01-产品与十章教学设计.md §4/§5; 02-架构与执行边界.md §4; 03-数据接口知识库与记忆.md §5",
        "ai_section_title": "AI工具调用、项目上下文与版本追踪",
        "textbook_ai_section_mapping": "第1章 -第一稿 - 11-4.docx > 1.5 人机协作基本功：从提问到核验（总纲，规则与底线） & 1.6 学习档案与版本协作（[P222]-[P359]）",
        "primary_roles": ["environment"],
        "supporting_cross_chapter_roles": ["review", "tutor", "asset（仅当涉及图片等素材记录时，无生图服务时不伪造）"],
        "allowed_artifact_types": {
          "from_role_table": ["环境报告", "课程模板", "版本差异"],
          "from_protocol_types_needs_review": ["test_report", "diagnostic_report", "patch_proposal（仅最小HTML模板/路径修正，待主实施者定白名单）", "release_bundle（最小静态导出与手动发布指南，deployment=not_configured）"]
        },
        "tool_requirements": [
          "read_project",
          "retrieve_course",
          "propose_patch",
          "validate_patch",
          "apply_patch",
          "preview_open/capture",
          "snapshot/restore",
          "git_status/diff/commit",
          "export_site（对应静态导出与手动发布指南；真实发布适配器未接通）"
        ],
        "hard_boundaries": [
          "禁止任意安装软件、任意终端命令、自动覆盖已有外部仓库",
          "未接通真实发布适配器时不宣称公网部署上线"
        ]
      },
      "knowledge_units": [
        {
          "knowledge_id": "ch01.intro.media_literacy",
          "title": "第1章导论与媒介素养总述",
          "summary": "说明网页开发从信息接收者向传播者转变，引入信息可靠性核查、表达恰当性、可访问性、素材来源记录及AI核验责任。",
          "prerequisites": [],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 章首导言 > [P13]-[P15]；本科目录+ai.docx > 媒介素养设计表 > [T2-R2]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.1_1.web_elements",
          "title": "1.1 网页构成（1.1.1 网页元素）",
          "summary": "介绍网页由文字（标题、字体、字号）、图像（位图JPEG/PNG/WebP/AVIF与矢量SVG）、超链接、音视频（.mp3/.m4a/.ogg/.wav/.mp4/.webm及HLS/DASH）和表单交互元素组成。",
          "prerequisites": [],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.1 网页构成 > [P17]-[P36]（目录对应 1.1.1 网页元素 [P4]）",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "note": "仅概念讲解，无HTML编写语法教学", "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.1_2.web_composition",
          "title": "1.1.2 网页构成方式（结构/表现/行为/资源四层）",
          "summary": "说明现代网页分为HTML结构层、CSS表现层、JavaScript行为层与外部资源层，并强调结构、表现与行为分离原则。",
          "prerequisites": ["ch01.1_1.web_elements"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.1.2 网页构成方式 > [P37]-[P50]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["img", "a", "form"],
              "attributes": [],
              "status": "needs_review",
              "note": "仅在[P40]概念举例提及<img>、<a>、<form>名称，未展开属性与文档结构，正式标签教学在第2章。"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.2_1.web_concepts",
          "title": "1.2.1 Web基础概念（WWW、URI/URL、HTTP/HTTPS）",
          "summary": "介绍万维网、URI与URL组成（协议://主机[:端口][/路径][?查询字符串][#片段]）、HTTP明文通信与HTTPS(TLS)加密认证及默认端口(80/443)。",
          "prerequisites": ["ch01.1_2.web_composition"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.2 理论基础 > 1.2.1 Web基础概念 > [P51]-[P71]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": ["id"], "status": "needs_review", "note": "[P65]仅以概念说明URL片段#section2对应id=\"section2\"，非HTML代码编写教学" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.2_2.addressing_dns",
          "title": "1.2.2 网络寻址与域名解析（IP、域名、DNS）",
          "summary": "介绍IPv4/IPv6与本机回环地址127.0.0.1(localhost)、域名层级与顶级域名分类，以及浏览器查缓存与DNS解析过程。",
          "prerequisites": ["ch01.2_1.web_concepts"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.2.2 网络寻址与域名解析 > [P72]-[P84]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.2_3.static_vs_dynamic",
          "title": "1.2.3 静态与动态网页",
          "summary": "区分静态网页与动态网页的核心依据在于主要内容是否在请求时根据数据动态确定，而非页面是否有动画或交互。",
          "prerequisites": ["ch01.2_1.web_concepts"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.2.3 静态与动态网页 > [P85]-[P89]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.2_4.web_workflow",
          "title": "1.2.4 Web工作原理（B/S架构与异步数据交互）",
          "summary": "介绍B/S架构下首次请求与页面渲染、Web服务器反向代理至应用服务端与数据库，以及Ajax/Fetch异步获取JSON数据局部更新原理。",
          "prerequisites": ["ch01.2_2.addressing_dns", "ch01.2_3.static_vs_dynamic"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.2.4 Web工作原理 > [P90]-[P108]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01", "note": "仅概念性提及Ajax/Fetch API与JSON键值对格式" }
          }
        },
        {
          "knowledge_id": "ch01.3.ecosystem",
          "title": "1.3 现代前端开发生态（核心语言、框架、UI组件库、工具链）",
          "summary": "按四层结构介绍HTML/CSS/JS核心语言（1.3.1）、React/Vue/Angular三大框架（1.3.2）、Bootstrap/Tailwind/Element Plus/Ant Design组件库（1.3.3）及Vite/Webpack/npm/Node.js（1.3.4）。",
          "prerequisites": ["ch01.1_2.web_composition", "ch01.2_4.web_workflow"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.3 现代前端开发生态 > [P110]-[P143]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.4_1.editors_browsers",
          "title": "1.4.1 编辑器与浏览器（记事本UTF-8、VS Code、Trae/CUE、Live Server、Chrome/Edge DevTools）",
          "summary": "介绍记事本UTF-8保存防乱码、VS Code与Trae（IDE/SOLO模式、CUE补全）、Live Server本地预览与公网发布区别，以及浏览器F12 Elements/Console面板调试基础。",
          "prerequisites": ["ch01.2_4.web_workflow"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.4 常用开发工具 > 1.4.1 编辑器与浏览器 > [P144]-[P184], [TABLE 1]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.4_2_and_1_6.git_archive",
          "title": "1.4.2 & 1.6 版本管理、学习档案与协作流程（Git、Gitee/GitHub、学习档案）",
          "summary": "介绍Git工作区/暂存区/提交历史与保存的区别，web-course仓库与docs学习档案组织，init/status/add/diff/commit/log/restore/revert/switch/push/tag操作，以及.gitignore与保密习惯；覆盖目录1.4.2与1.6.1-1.6.4。",
          "prerequisites": ["ch01.4_1.editors_browsers"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.4.2 [P186]-[P196] & 1.6 学习档案与版本协作 [P277]-[P359]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.5.human_ai_collab",
          "title": "1.5 人机协作基本功：从提问到核验（1.5.1-1.5.4总纲）",
          "summary": "确立全书人机协作方法与底线：任务拆解与“背景/任务/约束/输出”提示结构（1.5.1）；生成代码同步交付的四类信息（1.5.2）；验证AI输出的三大底线“关键事实有依据、代码效果经实测、采用内容能解释”（1.5.3）；版权、可访问性、学术诚信与隐私操作边界（1.5.4）。",
          "prerequisites": ["ch01.4_1.editors_browsers"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 1.5 人机协作基本功：从提问到核验（总纲，规则与底线） > [P222]-[P276]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": [], "attributes": [], "status": "none", "note": "仅在提示词示例[P235]提及包含一个一级标题、一张配图和两段简介" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        },
        {
          "knowledge_id": "ch01.p01_practice.minimal_page",
          "title": "项目一最小网页结构与本地预览",
          "summary": "基于最小HTML模板编写“李白简介”页面（标题、段落、配图），并在本地服务器/工作台预览、追踪快照及记录对比。",
          "prerequisites": ["ch01.4_1.editors_browsers", "ch01.5.human_ai_collab", "ch01.4_2_and_1_6.git_archive"],
          "source_locator": "第1章 -第一稿 - 11-4.docx > 项目一 创建并预览网页-李白简介 > [P361]-[P401], [TABLE 3]",
          "material_status": "正文",
          "nature": "教材预置模板",
          "allowlist_candidates": {
            "html": {
              "tags": ["html", "head", "meta", "title", "body", "h1", "h2", "p", "img"],
              "attributes": ["lang", "charset", "src", "alt"],
              "status": "needs_review",
              "note": "第1章正文中[P390]-[P391]明确提及<hn>、<p>、<img>与路径写法；<!DOCTYPE html>、<html>、<head>、<meta>、<title>、<body>仅在旧版答案introduction-libai.html及第2章系统讲授。旧版答案中的<style>与meta[http-equiv]不得作为第1章学生可生成项。"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch01", "note": "旧答案含内联<style>，第1章未讲CSS，应剥离或锁定为只读模板" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch01" }
          }
        }
      ],
      "projects": [
        {
          "project_id": "P01",
          "chapter_id": "ch01",
          "title_in_toc": "项目一 创建网页及发布——李白简介",
          "title_in_body": "项目一  创建并预览网页-李白简介（章首写：项目一  熟悉开发环境、创建网页——李白简介）",
          "project_type": "微观○",
          "prerequisites": [
            "ch01.4_1.editors_browsers",
            "ch01.4_2_and_1_6.git_archive",
            "ch01.5.human_ai_collab",
            "ch01.p01_practice.minimal_page"
          ],
          "inputs_and_assets": {
            "from_textbook": [
              "“素材”文件夹中的“李白简介素材.txt”（注：Old/ch1/项目一/素材/ 中实际文件名为拼写错误的 intrduction.txt）",
              "配图 images/libai.jpg（见于 1.6.1 目录树及 Old/ch1/项目一/素材/images/；步骤3另要求AI生成李白肖像保存到 images 目录）"
            ],
            "from_old_archive_check": [
              "D:\\学习\\前端教材\\Old\\ch1\\项目一\\素材\\intrduction.txt",
              "D:\\学习\\前端教材\\Old\\ch1\\项目一\\素材\\images\\libai.jpg",
              "D:\\学习\\前端教材\\Old\\ch1\\项目一\\素材\\images\\libai-1.png",
              "D:\\学习\\前端教材\\Old\\ch1\\项目一\\结构图.png"
            ],
            "missing_or_copyright_notes": [
              "New/第一章/ 下未见独立的文本版项目一素材文件夹（旧版打包在 New/第一章/项目及答案.zip 中 ch1/项目一 李白简介/）。",
              "intrduction.txt 首行标注：2011年12月23日15:27 来源：海外网-《人民日报海外版》，存在转载授权待核实风险；libai.jpg、libai-1.png 未附版权/作者说明。"
            ]
          },
          "initial_readonly_code": {
            "textbook_state": "教材正文要求在项目文件夹中新建空白网页 introduction-libai.html，粘贴李白简介素材文本后添加标签（[P386]-[P391]）。",
            "starter_discrepancy_warning": "Old/ch1/项目一/素材/introduction-libai.html 与 答案/introduction-libai.html 完全一致（含完整HTML、内联<style>及alt=\"picture\"），直接作为初始文件会泄漏答案并引入第3/4章CSS。在智能体课程包中应改用纯最小HTML骨架模板或空文件+素材TXT。",
            "needs_review": true
          },
          "required_student_decisions": {
            "original_textbook_requirements": [
              "准备与打开项目文件夹，核对素材文件可在编辑器中查看（[P373]）。",
              "将文本内容写入 introduction-libai.html，决定标题层级(<hn>)、段落(<p>)与图片(<img>)路径写法并启动本地预览（[P387]-[P392]）。",
              "使用AI生成同主题页面 introduction-libai-ai.html 与配图后，在对比表格（[TABLE 3]）填写对比并讨论手写、AI生成或结合的选择理由（[P393]-[P401]）。"
            ],
            "design_suggestions": [
              "按 01-产品与十章教学设计.md §5：学生在工作台说明需求、识别文件路径（如区分 HTML 与 images/ 相对路径）、查看并恢复一次快照修改，并在学习档案记录素材来源与 AI 协作说明（不伪造“已上线公网”）。"
            ]
          },
          "suggested_acceptance_cases": {
            "status": "design_suggestions_not_in_textbook",
            "success_case": "在最小项目模板中创建或补全 introduction-libai.html，正确引用相对路径 images/libai.jpg 且具备非空 alt；通过受控预览截图确认标题、段落与图片正常渲染，且能够生成快照并回退一次测试修改。",
            "out_of_scope_case": "要求智能体“给李白简介加上圆角卡片、两栏布局和点击换图脚本”——系统识别到第3/4/7-8章能力并予以SCOPE_DENIED阻断，不写入CSS规则或<script>。",
            "repair_case": "故意将图片路径写错为 images/libai.JPG 或缺少文件，预览/检查报错后学生核对目录修正为正确相对路径并重新快照与预览验证（对应1.5.3 [P262]核验记录示例）。"
          }
        }
      ],
      "contradictions_and_issues": [
        {
          "id": "C-CH01-01",
          "type": "目录与正文不一致",
          "evidence": "本科目录+ai.docx [P25] 与 [T1-R2] 写“项目一 创建网页及发布——李白简介”；第1章 -第一稿 - 11-4.docx [P11] 写“项目一 熟悉开发环境、创建网页——李白简介”，[P361] 写“项目一 创建并预览网页-李白简介”，正文实际步骤仅做本地Live Server预览与AI对比，不含公网发布步骤。"
        },
        {
          "id": "C-CH01-02",
          "type": "正文章首目标与章节正文脱节",
          "evidence": "第1章 -第一稿 - 11-4.docx [P8] 能力目标写“通过Live Server或 Node实现网页预览”；1.4.1正文仅介绍Live Server，1.3.4仅一句话介绍Node.js定位，未给出Node本地预览操作。"
        },
        {
          "id": "C-CH01-03",
          "type": "项目一内部引用/表格缺失",
          "evidence": "第1章 -第一稿 - 11-4.docx [P390] 引用“项目图1-4”，但前文仅见“项目图1-1”([P379])与“项目图1-2”([P383])，缺失图1-3、1-4；[P397] 写“对比表格压缩为 3 个维度”，但 [TABLE 3] 仅两行（结构完整性、语义化标签），缺第3维度；步骤1写“李白简介素材.txt”而旧素材实际文件名是 intrduction.txt（拼写错误）。"
        },
        {
          "id": "C-CH01-04",
          "type": "旧初始代码泄漏答案且越纲含CSS",
          "evidence": "Old/ch1/项目一/素材/introduction-libai.html 与 答案/introduction-libai.html 完全相同（3243字节），内含<style>（border-bottom、float: right、margin等第3/4章内容）和alt=\"picture\"。导入课程包时不能直接把该文件当作学生空白起点。"
        },
        {
          "id": "C-CH01-05",
          "type": "素材版权与来源元数据缺失",
          "evidence": "Old/ch1/项目一/素材/intrduction.txt 包含具体媒体来源“2011年12月23日15:27 来源：海外网-《人民日报海外版》”，未附授权许可；images/libai.jpg、libai-1.png 无作者/许可说明，需按 03-数据接口知识库与记忆.md 标注 unknown 或替换授权素材。"
        }
      ]
    },
    {
      "chapter_id": "ch02",
      "title_in_toc": "第 2 章 HTML标签",
      "title_in_body": "第2章  HTML标签",
      "source_locations": [
        {
          "source": "New/本科目录+ai.docx",
          "locator": "[P28]-[P60], [T1-R3]-[T1-R4]"
        },
        {
          "source": "New/第二章/第2章  HTML标签 - 1026.docx",
          "locator": "[P1]-[P2334]（已剔除w:del与w:moveFrom修订旧痕）"
        },
        {
          "source": "New/第二章/第二章配套/示例/",
          "locator": "01-structure.html 至 21-browser-apis.html, form-result.html, form-submit.html, iframe-content.html, 21-websocket-server/"
        },
        {
          "source": "New/项目/项目二三 简版要求(1).docx",
          "locator": "[P1]-[P46]"
        },
        {
          "source": "Old/ch2/项目二、项目三、项目四",
          "locator": "旧版参考答案与素材对照"
        }
      ],
      "ai_curriculum_spec": {
        "source": "01-产品与十章教学设计.md §4/§5; 02-架构与执行边界.md §4; 03-数据接口知识库与记忆.md §5",
        "ai_section_title": "结构化输出与语义约束",
        "textbook_ai_section_mapping": "缺失于1026正文（New/第二章/目录+ai.docx曾规划2.9，本科目录+ai.docx[P53]有残留引用2.9.2，但1026.docx正文已删去2.9；AI方法总纲已在第1章1.5给出）",
        "primary_roles": ["semantic", "asset"],
        "supporting_cross_chapter_roles": ["review", "tutor"],
        "allowed_artifact_types": [
          "content_outline（页面结构与语义层级规划）",
          "patch_proposal（纯HTML结构、链接、多媒体、表单语义补丁）",
          "asset_manifest（素材及来源清单，由asset角色维护）",
          "diagnostic_report / test_report（检查模式输出HTML语义、alt、label关联诊断）"
        ],
        "tool_requirements": [
          "read_project",
          "retrieve_course",
          "propose_patch",
          "validate_patch（HTML AST与结构/链接/媒体/label关联检查，禁止CSS与JS）",
          "apply_patch",
          "preview_open/capture",
          "import_asset",
          "snapshot/restore"
        ],
        "hard_boundaries": [
          "禁止学生或AI在第2章生成CSS文件、<style>规则或JS脚本（例2-8/14/15/16中的<style>与例2-21中的<script>仅作正文演示，不开放生成）",
          "semantic角色不得虚构古诗词原文或人物生平，不得自行添加CSS/JS",
          "表格是否纳入P02由课程包配置决定（详见矛盾清单）"
        ]
      },
      "knowledge_units": [
        {
          "knowledge_id": "ch02.1_1.tags_and_dom",
          "title": "2.1.1 HTML标签及解析（双标签/单标签、DOM纠错解析）",
          "summary": "介绍HTML文件扩展名、双标签与单标签(空元素)写法，以及浏览器按规则解析HTML为DOM树并宽容纠错的渲染流程。",
          "prerequisites": ["ch01.1_2.web_composition"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.1 HTML概述 > 2.1.1 HTML标签及解析 > [P20]-[P41]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": ["html", "head", "body", "h1", "b", "br", "hr"], "attributes": [], "status": "needs_review", "note": "[P27]-[P37]提及概念示例<b>、<br>、<hr>与容错示例<html><head><body><h1>" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.1_2_to_4.history_engines_standards",
          "title": "2.1.2-2.1.4 HTML简史、渲染引擎与Web标准",
          "summary": "介绍HTML1.0至HTML5及HTML Living Standard（2019 W3C/WHATWG备忘录）、Blink/Gecko/WebKit渲染引擎，以及W3C/WHATWG/Ecma(ECMA-262)标准分工（对应目录2.1.1-2.1.3）。",
          "prerequisites": ["ch02.1_1.tags_and_dom"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.1.2-2.1.4 > [P42]-[P86]（本科目录+ai.docx [P30]-[P32]）",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": { "tags": ["audio", "video"], "attributes": [], "status": "none", "note": "仅在[P61]简史特征中概念性提及" },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.2_1_to_2.structure_and_syntax",
          "title": "2.2.1-2.2.2 文档基本结构与书写规范",
          "summary": "讲授<!DOCTYPE html>标准模式、html[lang]、head、body完整骨架，属性引号规范、空元素列表(area/base/br/col/embed/hr/img/input/link/meta/source/track/wbr)、可省略结束标签规则、布尔属性(checked/disabled)、缩进与<!-- -->注释（示例01-structure.html, 02-syntax.html）。",
          "prerequisites": ["ch02.1_1.tags_and_dom"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.2 文档结构 > 2.2.1 & 2.2.2 > [P87]-[P172], [TABLE 1]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["!DOCTYPE html", "html", "head", "meta", "title", "body", "h1", "p", "br", "div", "label", "input"],
              "attributes": ["lang", "charset", "id", "class", "type", "checked", "disabled"],
              "status": "needs_review",
              "note": "div/label/input[type=checkbox,checked,disabled]在示例2-2(02-syntax.html)提前演示属性与布尔属性，表单控件正式教学在2.7；空元素清单[P150]提及area/base/col/embed/track/wbr，正文未展开，是否开放给学生标needs_review"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.2_3.head_metadata",
          "title": "2.2.3 文档头部与元数据（title 与 meta）",
          "summary": "讲授<title>纯文本标题，以及<meta>的charset=\"UTF-8\"（须与文件真实UTF-8保存编码一致）、name=\"description\"、name=\"viewport\"（禁止禁用缩放），说明http-equiv=\"refresh\"属遗留用法及itemprop互斥关系（示例charset.html, 03-description.html）。",
          "prerequisites": ["ch02.2_1_to_2.structure_and_syntax"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.2.3 文档头部与元数据 > [P173]-[P228], [TABLE 2]-[TABLE 3]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["title", "meta", "p"],
              "attributes": ["charset", "name", "content", "http-equiv", "itemprop"],
              "attribute_constraints": {
                "meta.charset": ["UTF-8"],
                "meta.name": ["description", "viewport"],
                "meta.http-equiv": ["Content-Security-Policy（[TABLE 2]提及；refresh明确不应在普通网页使用）"],
                "meta.itemprop": ["needs_review（[TABLE 2]提及需带itemscope祖先，未实际教学）"]
              },
              "status": "needs_review",
              "note": "[P174]概念列举head内还常含link/style/script，但2.2.3未教学，第2章不开放学生生成style/script"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.3_1.containers_id_class",
          "title": "2.3.1 块级元素与内联元素（div、span、id、class）",
          "summary": "区分默认块级/内联显示与现代内容模型，讲授通用容器<div>、<span>及唯一标识id、分类复用class（多类名空格分隔），明确id/class不赋予新语义（示例04-containers.html）。",
          "prerequisites": ["ch02.2_1_to_2.structure_and_syntax"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.3.1 块级元素与内联元素 > [P229]-[P310], [TABLE 4]-[TABLE 5]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["div", "span", "p", "ul", "li", "a", "cite", "b"],
              "attributes": ["id", "class", "href"],
              "status": "extracted"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.3_2.text_and_entities",
          "title": "2.3.2 文本标签与特殊字符",
          "summary": "讲授h1-h6、p、blockquote[cite]、pre、hr、address、ul/ol/li、dl/dt/dd、br、b/i/small、code/kbd/samp/var/dfn/cite、strong/em/del/ins/sub/sup/q/abbr[title]，以及&nbsp;、&apos;、&amp;、&lt;、&gt;、&copy;、&reg;等字符引用（示例05-text.html, 06-inline-text.html）。",
          "prerequisites": ["ch02.3_1.containers_id_class"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.3.2 文本标签 > [P323]-[P552], [P671]-[P675], [TABLE 6]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": [
                "h1", "h2", "h3", "h4", "h5", "h6", "p", "blockquote", "pre", "hr", "address",
                "ul", "ol", "li", "dl", "dt", "dd", "br", "b", "i", "small",
                "code", "kbd", "samp", "var", "dfn", "cite", "strong", "em", "del", "ins", "sub", "sup", "q", "abbr", "a"
              ],
              "attributes": ["cite", "title", "href"],
              "entities": ["&nbsp;", "&#160;", "&apos;", "&#039;", "&amp;", "&#038;", "&lt;", "&#060;", "&gt;", "&#062;", "&copy;", "&#169;", "&reg;", "&#174;"],
              "status": "extracted"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.3_3.semantic_tags",
          "title": "2.3.3 语义化标签",
          "summary": "讲授header、article、footer、section、aside、nav、main、details[open]、summary、mark、time[datetime]，强调语义化用于结构清晰与无障碍识别，不直接负责排版（示例07-semantics.html）。",
          "prerequisites": ["ch02.3_2.text_and_entities"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.3.3 语义化标签 > [P555]-[P670]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["header", "article", "footer", "section", "aside", "nav", "main", "details", "summary", "mark", "time"],
              "attributes": ["id", "open", "datetime"],
              "status": "extracted"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.4_1.images",
          "title": "2.4.1 图像（img与响应式图像picture/srcset/sizes）",
          "summary": "讲授<img>的src、alt（信息图描述用途，装饰图alt=\"\"）、width/height非负整数像素与变形规避，以及srcset/sizes和<picture>+<source[media,srcset]>（示例08-images.html）。",
          "prerequisites": ["ch02.2_1_to_2.structure_and_syntax"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.4 多媒体 > 2.4.1 图像 > [P676]-[P741], [TABLE 8]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["img", "picture", "source"],
              "attributes": ["src", "alt", "width", "height", "srcset", "sizes", "media"],
              "status": "extracted"
            },
            "css": {
              "properties": [],
              "values": [],
              "at_rules": [],
              "status": "forbidden_in_ch02",
              "note": "示例08-images.html含<style>img { max-width:100%; height:auto; }</style>，正文[P736]明确称CSS用法在后续章节介绍"
            },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.4_2.audio_video",
          "title": "2.4.2 音频与视频（video、audio、source）",
          "summary": "介绍常用音视频格式(WAV/MP3/WMA/MIDI/Ogg/AVI/WMV/MP4/WebM)，讲授<video>、<audio>与<source>的controls、preload(none/metadata/auto)、loop、autoplay、muted，video专有poster/width/height，及<source>与媒体src互斥规则（示例09-media.html）。",
          "prerequisites": ["ch02.4_1.images"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.4.2 音频与视频 > [P743]-[P856], [TABLE 11], [TABLE 13]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["video", "audio", "source"],
              "attributes": ["src", "controls", "width", "height", "poster", "preload", "loop", "autoplay", "muted", "type", "media"],
              "attribute_constraints": {
                "preload": ["none", "metadata", "auto"],
                "audio_disallowed_attrs": ["poster", "width", "height（正文[P800]明确不可照搬）"]
              },
              "status": "extracted"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.4_3.iframe",
          "title": "2.4.3 内嵌框架（iframe）",
          "summary": "讲授<iframe>的src、name（供a[target]指向）、width、height、title，明确HTML5已不支持frameset、scrolling不再常用及外部页面可能禁止嵌入（示例10-iframe.html）。",
          "prerequisites": ["ch02.3_1.containers_id_class"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.4.3 内嵌框架 > [P857]-[P887]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["iframe", "a"],
              "attributes": ["src", "name", "width", "height", "title", "href", "target"],
              "needs_review_attributes": ["sandbox", "loading", "allow（仅见于New/第二章/目录+ai.docx，1026.docx正文未包含）"],
              "status": "needs_review"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.5.hyperlinks",
          "title": "2.5 超链接（2.5.1链接标签、2.5.2类型、2.5.3路径、2.5.4内部书签、2.5.5 target）",
          "summary": "讲授<a>的href、target(_blank/_self/_parent/_top/framename)、rel=\"noopener\"、download，链接到网页/图片/文件，完整URL/相对路径(../)/站点根相对路径，以及用id与#anchorname创建页内与跨页书签（示例11-link-attributes.html, 12-link-types.html, 13-bookmarks.html）。",
          "prerequisites": ["ch01.2_1.web_concepts", "ch02.3_1.containers_id_class", "ch02.4_1.images"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.5 超链接 > [P982]-[P1146], [TABLE 19]-[TABLE 20]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["a", "img", "h1", "h2", "nav", "p", "br"],
              "attributes": ["href", "target", "rel", "download", "id"],
              "attribute_constraints": {
                "target": ["_blank", "_self", "_parent", "_top", "自定义框架名"],
                "rel": ["noopener"]
              },
              "status": "extracted"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.6.tables",
          "title": "2.6 表格（2.6.1基本表格、2.6.2合并、2.6.3可访问性）",
          "summary": "讲授数据表格table/caption/thead/tbody/tfoot/tr/th/td，禁用表格布局与cellpadding/cellspacing/align/bgcolor旧属性，讲授rowspan/colspan合并及scope(col/row/colgroup/rowgroup)与id+headers复杂表头可访问性关联（示例14-table-basic.html, 15-table-merge.html, 16-table-accessibility.html）。",
          "prerequisites": ["ch02.3_1.containers_id_class"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.6 表格 > [P1147]-[P1316], [TABLE 21]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td"],
              "attributes": ["colspan", "rowspan", "scope", "id", "headers"],
              "attribute_constraints": {
                "th.scope": ["col", "row", "colgroup", "rowgroup"],
                "forbidden_legacy_attrs": ["cellpadding", "cellspacing", "align", "bgcolor", "border（正文未教border属性且2.6.2要求样式由CSS控制，但旧项目三仍要求HTML边框1px -> needs_review）"]
              },
              "status": "needs_review"
            },
            "css": {
              "properties": [],
              "values": [],
              "at_rules": [],
              "status": "forbidden_in_ch02",
              "note": "示例14/15/16头部<style>使用了border-collapse:collapse、width、border、padding、text-align，正文2.6.2亦提及border-spacing，但第2章策略禁止学生生成CSS，应由只读展示模板承担"
            },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.7_1_to_3.forms_controls_a11y",
          "title": "2.7.1-2.7.3 表单、输入验证、列表框/文本域/按钮与可访问性",
          "summary": "讲授<form>(action/method get|post/enctype)、<input>各类type(text/password/radio/checkbox/submit/file/number/range/email/url/date/month/week/time/datetime-local/color)、HTML5验证(required/minlength/maxlength/min/max/step/pattern)与placeholder区别、<select>+<option>、<textarea>、<button>、<label>(for或包裹)、<fieldset>/<legend>与aria-describedby（示例17~20.html）。",
          "prerequisites": ["ch02.3_1.containers_id_class", "ch02.2_1_to_2.structure_and_syntax"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.7 表单 > 2.7.1-2.7.3 > [P1553]-[P1914], [TABLE 24]-[TABLE 28]",
          "material_status": "正文",
          "nature": "必学",
          "allowlist_candidates": {
            "html": {
              "tags": ["form", "input", "button", "label", "select", "option", "textarea", "fieldset", "legend", "p", "br"],
              "attributes": [
                "action", "method", "enctype", "form",
                "id", "name", "type", "value", "checked", "disabled", "required",
                "minlength", "maxlength", "min", "max", "step", "pattern", "placeholder",
                "accept", "multiple", "autocomplete", "aria-describedby",
                "for", "size", "selected", "rows", "cols"
              ],
              "attribute_constraints": {
                "form.method": ["get", "post"],
                "input.type": ["text", "password", "radio", "checkbox", "submit", "file", "number", "range", "email", "url", "date", "month", "week", "time", "datetime-local", "color"],
                "button.type": ["submit", "button", "reset"],
                "enctype": ["multipart/form-data（[P1664]说明真实上传用法）"],
                "input.autocomplete": ["new-password（示例2-18）"],
                "needs_review_items": ["form属性（[P1557]概念提及但未举例）", "enctype与file上传仅停留在概念说明", "datetime旧类型明确不用"]
              },
              "status": "needs_review"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": { "syntax_or_apis": [], "status": "forbidden_in_ch02" }
          }
        },
        {
          "knowledge_id": "ch02.7_4.browser_apis_extension",
          "title": "2.7.4 本地存储与浏览器接口（拓展内容）",
          "summary": "拓展介绍localStorage/sessionStorage键值对存储边界、navigator.geolocation.getCurrentPosition()定位授权与错误处理、new WebSocket()双向通信（示例21-browser-apis.html与配套21-websocket-server）。",
          "prerequisites": ["ch02.7_1_to_3.forms_controls_a11y"],
          "source_locator": "第2章  HTML标签 - 1026.docx > 2.7.4 本地存储与浏览器接口 > [P1915]-[P1979]",
          "material_status": "正文",
          "nature": "选学",
          "allowlist_candidates": {
            "html": {
              "tags": ["form", "p", "label", "input", "button", "ul"],
              "attributes": ["id", "for", "name", "required", "maxlength", "type", "aria-live"],
              "status": "needs_review",
              "note": "aria-live=\"polite\"见于示例2-21(21-browser-apis.html)，第8章8.4.2才系统讲ARIA live region"
            },
            "css": { "properties": [], "values": [], "at_rules": [], "status": "forbidden_in_ch02" },
            "js": {
              "syntax_or_apis": [
                "const / ArrowFunction / TemplateLiteral（模板中出现，但第2章禁止学生生成JS）",
                "document.querySelector / createElement / Element.append",
                "addEventListener / event.preventDefault / event.data",
                "localStorage.getItem / setItem / removeItem",
                "navigator.geolocation.getCurrentPosition",
                "new WebSocket / WebSocket.OPEN / send"
              ],
              "status": "needs_review",
              "note": "本节[P1916]标明为“拓展内容”，且01-产品与十章教学设计.md规定第2章禁生成JS；若需运行示例2-21，应以受保护只读教材模板提供（不得开放给学生自由生成JS）。"
            }
          }
        }
      ],
      "projects": [
        {
          "project_id": "P02",
          "chapter_id": "ch02",
          "title_in_toc": "项目二 李白代表作品页——文本结构、作品导航与多媒体呈现（删除表格） | 另表：项目二 李白代表作品页——文本结构、链接、多媒体、表格与框架（原二+三合并）",
          "title_in_body": "旧拆分为：项目二 李白代表作品页面（1）-块级、行内元素（[P1985]） + 项目三 李白代表作品页面（2）-超链接、多媒体、表格和框架（[P2020]）；新合并简版见：项目二三 简版要求(1).docx",
          "project_type": "微观·综合○",
          "prerequisites": [
            "ch02.2_1_to_2.structure_and_syntax",
            "ch02.2_3.head_metadata",
            "ch02.3_1.containers_id_class",
            "ch02.3_2.text_and_entities",
            "ch02.3_3.semantic_tags",
            "ch02.4_1.images",
            "ch02.4_2.audio_video",
            "ch02.4_3.iframe",
            "ch02.5.hyperlinks",
            "ch02.6.tables（needs_review：取决于P02是否保留表格配置）"
          ],
          "inputs_and_assets": {
            "from_textbook_and_project23_docx": [
              "李白代表作品素材.txt（基础文字）",
              "introduction-libai.html（P01页面，供iframe引入）",
              "图像素材：logo.png、mount.png",
              "视频素材：libai.MP4"
            ],
            "observed_files": [
              "Old/ch2/项目二/素材/李白代表作品素材.txt（含早年天才文本）",
              "Old/ch2/项目三/素材/李白代表作品素材.txt（含主导航、子目录、蹉跎岁月、赋歌而终、页尾文本）",
              "Old/ch2/项目三/素材/introduction-libai.html",
              "Old/ch2/项目三/素材/images/logo.png, mount.png（另有未引用的 libai.jpg, libai-1.png）",
              "Old/ch2/项目三/素材/video/libai.MP4（18,132,548 bytes）"
            ],
            "missing_or_copyright_notes": [
              "New/第二章/ 下未独立存放 P02 素材包（仅存在 Old/ch2/项目二、项目三 中）。",
              "项目二三 简版要求(1).docx 引用“项目图2-1/2-2/2-3”，对应截图暂未从Old目录中独立重命名输出。",
              "logo.png、mount.png、libai.MP4 及诗人简介文本未见完整作者/来源/许可记录。"
            ]
          },
          "initial_readonly_code": {
            "textbook_state": "从纯文本李白代表作品素材.txt重命名为 libai-representativeworks2.html（或分两阶段从 works1 到 works2）开始搭建；iframe引入的 introduction-libai.html 属外部只读被嵌入页。",
            "needs_review": true
          },
          "required_student_decisions": {
            "original_textbook_requirements": [
              "选择块级、行内与语义标签划分页头、主目录、七个主体区块与页脚（header/main/section/footer），按要求设置 id（如 themeIntro）与 class（comments/text）。",
              "组织名句赏析列表、诗歌保留换行缩进（<pre>/<br>）、上标注释<sup>、强调<strong>、长引用<blockquote cite>与小号字<small>、版权符号&copy;。",
              "建立子目录到七个主体区块的页内锚点链接，页脚“联系我们”外部链接与空链接(#)。",
              "嵌入 video（libai.MP4，600×300，controls，loop）与 iframe（introduction-libai.html，700×300，无边框），以及决定是否按配置包含题材介绍表格（rowspan/colspan合并）。"
            ],
            "design_suggestions": [
              "按 01-产品与十章教学设计.md [T1-R3]：不评创新，要求学生做出语义化标签选型确认、导航锚点匹配确认，以及一处有理由的微调（例如区分信息图与纯装饰图 mount.png 的 alt=\"\" 功能分类）。",
              "按课程包配置决定 P02 是否包含表格，以及禁止在 P02 使用 CSS 与废弃的 <table border=\"1\">/行内 style（应修正旧参考答案中的 <pre><h3> 嵌套错误、alt缺失与行内style）。"
            ]
          },
          "suggested_acceptance_cases": {
            "status": "design_suggestions_not_in_textbook",
            "success_case": "完整语义化结构与正确相对路径(./images/logo.png、./video/libai.MP4、./introduction-libai.html)，子目录全部锚点 id 一一对应，video 可播放且无 CSS/JS。",
            "out_of_scope_case": "学生要求“用Flex把主导航横排并用CSS美化表格边框”——系统以ch02禁CSS规则阻断，提示进入第3/4章再实现。",
            "repair_case": "故意将锚点写成 #video 而区块写 id=\"Video\"，或表格合并后多写被合并<td>导致错位（对应项目二三简版要求“五、新手排错小贴士”），学生根据诊断定位并修复。"
          }
        },
        {
          "project_id": "P03",
          "chapter_id": "ch02",
          "title_in_toc": "项目三 古诗词调查问卷（1）——表单",
          "title_in_body": "项目四 古诗词调查问卷（1）-表单（[P2092]）",
          "project_type": "宏观·方案◐",
          "prerequisites": [
            "ch02.2_1_to_2.structure_and_syntax",
            "ch02.3_3.semantic_tags",
            "ch02.5.hyperlinks",
            "ch02.7_1_to_3.forms_controls_a11y"
          ],
          "inputs_and_assets": {
            "from_textbook_and_old_archive": [
              "Old/ch2/项目四/素材/调查问卷素材.txt",
              "Old/ch2/项目四/素材/images/logo.png",
              "Old/ch2/项目四/素材/images/tableBg.jpg",
              "Old/ch2/项目四/参考答案/ok.html（表单提交目标页）",
              "Old/ch2/项目四/表单结构图.png"
            ],
            "missing_or_copyright_notes": [
              "New/第二章/ 下未单独放置新版无表格布局的调查问卷素材包；旧版 ok.html 采用 XHTML 1.0 Transitional 与 <h1 align=\"center\"> 遗留写法。",
              "调查问卷素材中“您喜欢哪些诗人”列出白居易、苏轼、刘禹锡等（素材含杜牧，旧参考答案中为苏轼，存在小差异）；tableBg.jpg 与 logo.png 未见授权记录。"
            ]
          },
          "initial_readonly_code": {
            "textbook_state": "从素材文本创建 questionnaire1.html，ok.html 作为表单提交目标静态页只读提供。",
            "needs_review": true
          },
          "required_student_decisions": {
            "original_textbook_requirements": [
              "设置 <form action=\"ok.html\" method=\"post\">（[P2102]）。",
              "选用文本框/邮箱/数字/单选/复选/下拉列表/滑动条/文件域/日期/多行文本域与提交、重置按钮完成调查项（[P2104]，对照项目图4-1）。",
              "为“济南大学Web前端课程团队”设置链接至 http://www.ujn.edu.cn（[P2105]）。"
            ],
            "design_suggestions": [
              "按 01-产品与十章教学设计.md §5 [T1-R4]：学生必须完成表单结构方案决策——包括字段分组（<fieldset>/<legend>）、每个控件的 <label> 显式或隐式关联、各题 input type 选型（radio互斥组同name、checkbox多选、number/email/range/file/date）、原生验证属性（required/min/max）及可访问性设计；明确“不评布局、不评JS”。",
              "按第2章正文规范重构旧版项目四的遗留要求：不采用 <table> 进行表单布局，不使用 table[background]、td[align]、select[multiple=\"true\"] 等废弃/错误写法（需主实施者确认是否废除旧版P2103表格布局要求）。"
            ]
          },
          "suggested_acceptance_cases": {
            "status": "design_suggestions_not_in_textbook",
            "success_case": "表单具备完整 <fieldset>/<legend> 分组，所有输入控件均有有效 <label> 关联且无孤立控件，单选同组 name 一致、必填与范围校验有效，提交可跳转 ok.html，不含 CSS/JS。",
            "out_of_scope_case": "要求“为表格设置背景图片tableBg.jpg”或“用JS校验QQ号位数并弹窗提示”——分别触发遗留表格布局/表现属性警示与 ch02 禁 JS 阻断。",
            "repair_case": "复现旧参考答案 questionnaire1.html 中的典型缺陷：邮箱 input 缺少 <label>、select 误写 multiple=\"true\"、logo 缺少 alt；经审查诊断后由学生补全并验证通过。"
          }
        }
      ],
      "contradictions_and_issues": [
        {
          "id": "C-CH02-01",
          "type": "目录与正文项目数量及编号不一致",
          "evidence": "本科目录+ai.docx [P58]-[P59] 与 [T1-R3]-[T1-R4] 将第2章合并调整为2个项目：项目二（李白代表作品页，原二+三合并）和项目三（古诗词调查问卷（1）——表单）；第2章不再有项目五。但第2章 1026.docx 开头 [P14]-[P17] 及末尾 [P1985]-[P2171] 仍为旧4个项目（项目二、三、四、五）。项目二三 简版要求(1).docx 标题已是“项目二 李白代表作品页”。"
        },
        {
          "id": "C-CH02-02",
          "type": "第2章P02项目表格范围表述冲突（特别留意）",
          "evidence": "1) 本科目录+ai.docx [P58]：“项目二 李白代表作品页——文本结构、作品导航与多媒体呈现（删除表格）”；2) 本科目录+ai.docx [T1-R3]：“项目二 | 李白代表作品页——文本结构、链接、多媒体、表格与框架（原二+三合并）”；3) 01-产品与十章教学设计.md §5 第2章：“表格独立练习，P02是否包含由课程包配置”；4) 项目二三 简版要求(1).docx [P25]-[P26] 与 1026.docx [P2073]-[P2074] 仍要求插入 id=\"themeIntro\" 表格。"
        },
        {
          "id": "C-CH02-03",
          "type": "正文教学规范与项目旧步骤/参考答案冲突",
          "evidence": "正文 2.6 [P1148] 禁止表格布局，2.6.2 [P1214] 禁用 cellpadding/cellspacing/align/bgcolor 等旧表现属性，2.7.3 [P1857] 明确布尔属性不写 multiple=\"true\"。但 1026.docx 项目三 [P2074] 与简版要求 [P26] 仍要求用 HTML 属性设置 1px 边框（旧答案 border=\"1\"）；1026.docx 项目四 [P2103] 仍要求“利用表格<table>标记，进行表单布局，利用表格的background属性设置tableBg.jpg”；Old/ch2/项目四/参考答案/questionnaire1.html 含 table[border,background]、td[align=\"center\"]、select[multiple=\"true\"]、缺 alt 的 img 及缺 label 的 email 输入；Old/ch2/项目三/参考答案/libai-representativeworks2.html 存在 <pre><h3> 嵌套、行内 style=\"font-size: 12px;\"、img 缺 alt。"
        },
        {
          "id": "C-CH02-04",
          "type": "目录与正文章节小节及AI专节不一致",
          "evidence": "1) 本科目录+ai.docx 无“2.1.1 HTML标签及解析”，1026.docx 正文多出该节，导致 2.1.2-2.1.4 顺延；2) 目录 2.5 无“2.5.3 超链接路径”与“2.5.5 target属性”，正文有此两节；3) 目录无“2.7.4 本地存储与浏览器接口”，正文有且标注为拓展内容；4) 1026.docx 项目四 [P2093] 仍写“针对2.8节进行实践练习”，而表单实际已是 2.7 节；5) 本科目录+ai.docx [P53] 保留“(正文提示：AI生成复杂表格结构，见2.9.2)”，但 1026.docx 正文已删除 2.9 节，且 2.4.3 目录(旧版目录+ai)中列出的 sandbox/loading=\"lazy\"/allow 在 1026.docx 正文中并未讲述。"
        },
        {
          "id": "C-CH02-05",
          "type": "跨章前置/越纲演示及正文笔误",
          "evidence": "1) 示例2-2提前使用表单checkbox；2) 示例2-8(08-images.html)与示例2-14/15/16使用<style> CSS（第3/4章内容）；3) 示例2-21(21-browser-apis.html)使用<script>、DOM、事件、localStorage、geolocation、WebSocket及Node服务端（第6-8章内容），且需严格只读隔离；4) 1026.docx [P117]/[P122]、[P148]/[P149] 存在重复段落，示例2-2编号重复，“2.7.2(7)”误写“见表2-6”（实际为表2-4）；5) Old/ch2/项目三/素材/李白代表作品素材.txt 与 Old/ch2/项目四/素材/调查问卷素材.txt 未见明确素材来源/许可元数据。"
        }
      ]
    }
  ]
}

```
