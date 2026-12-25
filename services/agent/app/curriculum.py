"""内置教材知识库自动装配、13 角色目录、本地实时预览服务与外部工具集成。

教材包在底层静默作为 AI 检索知识库、AST 语法与写入边界来源；
对学生界面仅暴露「第 1–10 章学习阶段（AI 小节实训 + 章末项目 P01–P13）」与 13 位专业角色。
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from .course_schema import package_path
from .courses import validate_package
from .p4_policies import (
    REDUCED_MOTION_FILE,
    REDUCED_MOTION_TEMPLATE,
    p4_policy_for,
)
from .p5_policies import (
    _LOCAL_BOOTSTRAP_CSS,
    _P10_BRIDGE_JS,
    p5_policy_for,
)
from .p6_release import p6_policy_for, resolve_source_package
from .paths import ALLOWED_EXT, PRIVATE, inside, no_links, overlaps, project_name, selected_local
from .protocol import Fault

BUILTIN_COURSE_ID = "frontend.builtin"
BUILTIN_COURSE_BASE_VERSION = "0.3.1-workbench"
BUILTIN_COURSE_TITLE = "Web前端智能体辅助知识库（第1–10章）"
STARTERS_ROOT = Path(__file__).resolve().parents[3] / "courses" / "starters"

EDITOR_PRESETS = frozenset({"auto", "vscode", "cursor", "notepad", "custom"})
PREVIEW_MODES = frozenset({"split", "browser_tab", "external_default", "external_custom"})

# ====================================================================== 13 角色全量目录
ROLE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "environment",
        "title": "环境与版本辅助",
        "short_title": "环境助手",
        "badge": "第1章主责",
        "category": "chapter_lead",
        "chapter_id": "ch01",
        "icon": "terminal-git",
        "accent": "#0f766e",
        "outputs": ["patch_proposal", "diagnostic_report", "design_spec"],
        "description": "负责第 1 章开发环境与 Git 环境一键部署与配置指导、仓库初始化与目录规划（web-course 仓库、docs 学习档案、.gitignore 保密规则）、Git 常用命令查询与项目终端实操（init/status/add/diff/commit/log/restore/revert/switch/push/tag）、最小 HTML5 骨架与 docs 文档搭建及本地快照核对。",
        "focus": [
            "使用「一键部署 Git 环境」或配置 user.name/email、初始化仓库与 .gitignore 保密规则",
            "在内置项目终端实操第 1 章 Git 命令（init/status/add/diff/commit/log/restore/revert/switch/push/tag）",
            "构建最小 index.html 页面骨架与 docs/*.md 学习档案，核对实时预览与本地快照恢复",
        ],
        "forbidden": "禁止绕过授权项目目录越界写入或破坏受保护只读模板，未经确认不得覆盖现有项目代码。",
    },
    {
        "id": "semantic",
        "title": "语义结构",
        "short_title": "语义结构",
        "badge": "第2章主责",
        "category": "chapter_lead",
        "chapter_id": "ch02",
        "icon": "semantic-tags",
        "accent": "#b45309",
        "outputs": ["patch_proposal", "diagnostic_report", "design_spec"],
        "description": "负责第 2 章 HTML5 语义地标标签、标题层级、锚点导航、多媒体、规范表格与无障碍表单。",
        "focus": ["用 header/main/section/article 划分页面结构", "落实表单 label/for 与 fieldset 分组", "审查图片 alt 与相对/锚点链接"],
        "forbidden": "第 2 章阶段禁止生成任何 CSS（含 <style> 与行内 style）或 JavaScript 脚本。",
    },
    {
        "id": "visual",
        "title": "视觉设计",
        "short_title": "视觉设计",
        "badge": "第3章主责",
        "category": "chapter_lead",
        "chapter_id": "ch03",
        "icon": "palette-brush",
        "accent": "#be185d",
        "outputs": ["patch_proposal", "design_spec", "diagnostic_report"],
        "description": "负责第 3 章字体、字号层级、文本排版、配色背景、边框列表样式与 CSS 选择器优先级诊断。",
        "focus": ["制定可维护的配色方案与字号比例", "编写合规的选择器与边框装饰规则", "诊断层叠与权重覆盖冲突"],
        "forbidden": "第 3 章阶段禁止开放 Flex/Grid/float 布局属性、@media 媒体查询与动画 JS。",
    },
    {
        "id": "layout",
        "title": "盒模型与布局",
        "short_title": "布局专家",
        "badge": "第4章主责",
        "category": "chapter_lead",
        "chapter_id": "ch04",
        "icon": "layout-grid",
        "accent": "#1d4ed8",
        "outputs": ["patch_proposal", "design_spec", "diagnostic_report"],
        "description": "负责第 4 章盒模型、浮动与定位、Flex 弹性布局、Grid 网格布局方案比较与窄窗口溢出预防。",
        "focus": ["比较浮动定位、Flex 与 Grid 的适用场景", "排查固定像素宽度导致的横向溢出与浮动塌陷", "编写稳健的多栏或卡片排版 CSS"],
        "forbidden": "第 4 章禁止提前引入 @media 媒体查询或 JavaScript 脚本。",
    },
    {
        "id": "motion",
        "title": "动效与特效",
        "short_title": "动效特效",
        "badge": "第5章主责",
        "category": "chapter_lead",
        "chapter_id": "ch05",
        "icon": "motion-spark",
        "accent": "#6d28d9",
        "outputs": ["patch_proposal", "design_spec", "diagnostic_report"],
        "description": "负责第 5 章滤镜混合、transition 过渡、transform 变形与 @keyframes 关键帧动效设计。",
        "focus": ["定义触发状态、时长与缓动曲线参数", "保证动效不干扰正文静态阅读", "尊重受保护的只读 reduced-motion.css 模板"],
        "forbidden": "禁止修改只读受保护模板 reduced-motion.css，禁止使用 @media 或外部动画库。",
    },
    {
        "id": "logic",
        "title": "程序逻辑",
        "short_title": "程序逻辑",
        "badge": "第6章主责",
        "category": "chapter_lead",
        "chapter_id": "ch06",
        "icon": "logic-fn",
        "accent": "#15803d",
        "outputs": ["patch_proposal", "diagnostic_report", "design_spec"],
        "description": "负责第 6 章 JavaScript 变量、流程控制、纯函数封装、数组对象统计与边界用例推演。",
        "focus": ["围绕空数组、缺失字段先给出预期结果", "编写纯数据统计与过滤函数", "解释作用域与逻辑分支边界"],
        "forbidden": "第 6 章纯逻辑阶段严禁直接访问 document/DOM、localStorage、fetch 或 eval。",
    },
    {
        "id": "dom",
        "title": "DOM 操控",
        "short_title": "DOM 操控",
        "badge": "第7章主责",
        "category": "chapter_lead",
        "chapter_id": "ch07",
        "icon": "dom-tree",
        "accent": "#0369a1",
        "outputs": ["patch_proposal", "diagnostic_report", "design_spec"],
        "description": "负责第 7 章 DOM 树节点定位、安全文本/属性/类名修改及节点动态创建、插入与删除。",
        "focus": ["用 querySelector 安全定位节点并判空", "使用 textContent 与 classList 替代危险拼接", "配合受保护事件桥维持动态可访问性"],
        "forbidden": "严禁使用 innerHTML/outerHTML 注入 HTML 字符串，严禁修改受保护 bridge.js。",
    },
    {
        "id": "interaction",
        "title": "事件与交互",
        "short_title": "交互开发",
        "badge": "第8章主责",
        "category": "chapter_lead",
        "chapter_id": "ch08",
        "icon": "event-ripple",
        "accent": "#c2410c",
        "outputs": ["patch_proposal", "diagnostic_report", "design_spec"],
        "description": "负责第 8 章事件监听与委托、界面状态数据模型、localStorage 本地持久化及动态无障碍通知。",
        "focus": ["设计清晰的数据状态结构与渲染同步", "用 JSON + localStorage 持久化筛选/收藏状态", "维护焦点管理与 aria-live 提示"],
        "forbidden": "禁止引入 fetch/XHR 远程接口、后端框架或未授权第三方脚本。",
    },
    {
        "id": "responsive",
        "title": "响应式适配",
        "short_title": "响应式",
        "badge": "第9章主责",
        "category": "chapter_lead",
        "chapter_id": "ch09",
        "icon": "responsive-devices",
        "accent": "#4338ca",
        "outputs": ["patch_proposal", "design_spec", "diagnostic_report"],
        "description": "负责第 9 章多视口断点分析、@media 媒体查询、流式图片及原生响应式与本地 Bootstrap 栅格对照。",
        "focus": ["用真实视口宽度下的阅读问题论证断点", "对比原生媒体查询与固定本地 Bootstrap 栅格", "消除手机/平板/桌面视口横向溢出"],
        "forbidden": "禁止偷引外部 CDN 链接或修改只读的本地 vendor/bootstrap/bootstrap.min.css。",
    },
    {
        "id": "release",
        "title": "整合发布",
        "short_title": "整合发布",
        "badge": "第10章主责",
        "category": "chapter_lead",
        "chapter_id": "ch10",
        "icon": "release-rocket",
        "accent": "#0e7490",
        "outputs": ["diagnostic_report", "design_spec", "patch_proposal"],
        "description": "负责第 10 章专题站多页整合、站内相对链接校验、素材来源审查、静态导出准备与手工上线指引。",
        "focus": ["规划栏目结构与多页导航一致性", "核查断链、敏感凭据与 unknown 许可素材", "生成离线静态站点包并交代发布责任"],
        "forbidden": "未接入远程发布适配器前，严禁声称已完成公网部署或自动上线。",
    },
    {
        "id": "tutor",
        "title": "答疑导师",
        "short_title": "答疑导师",
        "badge": "全项目可用",
        "category": "collaborator",
        "chapter_id": "all",
        "icon": "tutor-bulb",
        "accent": "#a16207",
        "outputs": ["explain_answer"],
        "description": "专职全项目教学答疑（第 1–10 章可用）：只读解答概念、Git 工作流、语法与报错疑问，不直接修改文件。",
        "focus": [
            "用通俗语言讲清 Git、HTML/CSS/JS 核心概念与常见易错点",
            "结合当前项目快速解释报错原因与章节边界限制",
            "不代写项目文件，需要代码诊断或方案设计时请切换对应业务角色",
        ],
        "forbidden": "专职全项目教学答疑，只读解答概念、Git 工作流、语法与报错疑问，不直接修改文件。",
    },
    {
        "id": "review",
        "title": "独立审查",
        "short_title": "独立审查",
        "badge": "全项目可用",
        "category": "collaborator",
        "chapter_id": "all",
        "icon": "review-shield",
        "accent": "#9f1239",
        "outputs": ["diagnostic_report"],
        "description": "面向第 1–10 章全部项目执行独立只读体检：定位超纲写法、语义缺陷、溢出风险与可访问性问题。",
        "focus": ["逐行定位隐患路径、行号与改进建议", "核查链接有效性、语义结构与无障碍属性", "充当交付前的客观质量把关员"],
        "forbidden": "只读角色：没有写入权限，不替代确定性 AST 检查器，不直接修改业务代码。",
    },
    {
        "id": "asset",
        "title": "素材助手",
        "short_title": "素材助手",
        "badge": "全项目可用",
        "category": "collaborator",
        "chapter_id": "all",
        "icon": "asset-frame",
        "accent": "#047857",
        "outputs": ["diagnostic_report", "design_spec", "explain_answer"],
        "description": "跨第 1–10 章全部项目提供目录内图片与文本素材查看解读、本地素材导入、AI 配图生成预览、路径与格式/alt 体检及来源许可清单管理。",
        "focus": [
            "结合多模态视觉识别与像素尺寸元数据，查看并解读目录内图片画面、文本素材内容与适用场景",
            "一站导入本地图片/音视频/字体或调用网关 AI 生成配图并预览入库，核查相对路径与扩展名编码一致性",
            "区分课程自带起始素材与外部导入素材许可状态，给出精准 alt 描述与规范 HTML 引用代码",
        ],
        "forbidden": "不直接改写 HTML/CSS/JS 业务代码；AI 生图需经预览确认后入库，未配置网关时不虚构生成结果。",
    },
]

ROLE_MAP: dict[str, dict[str, Any]] = {item["id"]: item for item in ROLE_CATALOG}

# ====================================================================== 第 1–10 章 AI 小节与章末项目映射
CHAPTER_AI_SECTIONS: list[dict[str, Any]] = [
    {
        "chapter_id": "ch01",
        "order": 1,
        "title": "第1章 网站初识",
        "lead_role": "environment",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P01"],
        "ai_section": {
            "title": "1.4.2 & 1.5–1.6 人机协作基本功与 Git 版本管理",
            "method": "结构化提示四要素（背景/任务/约束/输出）、Git 环境与仓库配置及三大核验底线",
            "workflow": ["Git环境与仓库", "Git命令查询", "最小骨架实操", "预览与快照核验"],
            "objectives": [
                "掌握 Git 环境配置、web-course 仓库与 docs 学习档案目录组织及 .gitignore 保密规范",
                "熟练查询并使用 init/status/add/diff/commit/log/restore/revert/switch/push/tag 命令",
                "学会用「背景/任务/约束/输出」向 AI 下达指令，结合实时预览与本地快照完成核验",
            ],
            "prompts": [
                {"label": "配置Git环境与仓库", "role_id": "environment", "intent": "design", "prompt": "结合当前项目的 Git 检测状态，指导我完成 Git 环境配置（user.name/user.email）、初始化 web-course 仓库、规划 docs 学习档案目录以及配置 .gitignore 保密规则。"},
                {"label": "查询Git操作命令", "role_id": "environment", "intent": "diagnose", "prompt": "请按第1章 1.4.2 与 1.6 节要求，帮我查询并梳理 Git 核心操作命令（init/status/add/diff/commit/log/restore/revert/switch/push/tag）的作用、典型用法与回退区别。"},
                {"label": "生成最小网页骨架", "role_id": "environment", "intent": "generate", "prompt": "按第1章仅使用基础 HTML 标签的要求，在 index.html 中整理清晰的页面标题、简介段落与相对路径配图位置。"},
                {"label": "四要素提示与路径诊断", "role_id": "environment", "intent": "diagnose", "prompt": "请用第1章「背景/任务/约束/输出」结构帮我检查当前 index.html 与相对路径是否符合最小网页规范，并指出可改进之处。"},
                {"label": "独立审查最小骨架边界", "role_id": "review", "intent": "diagnose", "prompt": "只读审查当前第 1 章页面：检查标题层级、相对路径、是否误用 div/main/style/script 等未开放标签或属性，并给出修改建议。"},
                {"label": "核查项目配图与路径", "role_id": "asset", "intent": "diagnose", "prompt": "盘点当前第 1 章项目内的图片与素材文件，检查 HTML 中的 img 相对路径、alt 替代文本及来源许可记录是否齐全。"},
                {"label": "Git 概念快速答疑", "role_id": "tutor", "intent": "explain", "prompt": "Git 是啥？它和编辑器里的 Ctrl+S 普通保存有什么区别？新手最常用的工作流是什么？"},
                {"label": "第1章标签边界答疑", "role_id": "tutor", "intent": "explain", "prompt": "第 1 章最小网页为什么暂时不让用 div、main 和 CSS？我现在能用哪些基础 HTML 标签？"},
            ],
        },
        "project_prompts": {
            "P01": [
                {"label": "搭建李白简介骨架", "role_id": "environment", "intent": "generate", "prompt": "围绕项目一「李白简介」，构建符合第1章规范的最小 index.html，包含主标题、生平段落、作品列表与配图占位（禁止写 CSS 和 JS）。"},
                {"label": "规划Git仓库与提交命令", "role_id": "environment", "intent": "design", "prompt": "为项目一「李白简介」规划 Git 仓库目录结构（含 docs 学习档案与 .gitignore），并列出从 git init、status、add、diff 到 commit/tag 归档的完整命令步骤。"},
                {"label": "检查路径与骨架规范", "role_id": "environment", "intent": "diagnose", "prompt": "检查我在李白简介页面中的标题层级与图片相对路径写法是否合理，有哪些常见路径陷阱需要注意？"},
            ],
        },
    },
    {
        "chapter_id": "ch02",
        "order": 2,
        "title": "第2章 HTML标签",
        "lead_role": "semantic",
        "collaborators": ["asset", "tutor", "review"],
        "assignment_ids": ["P02", "P03"],
        "ai_section": {
            "title": "2.x 结构化输出与语义约束",
            "method": "用纯语义 HTML 表达文档信息架构，严禁样式与脚本混入",
            "workflow": ["语义原理", "纯结构边界", "标签重构", "无障碍核查"],
            "objectives": [
                "用 header / nav / main / section / footer 替代无意义 div 堆叠",
                "规范使用锚点链接 #id、媒体替代文本 alt 与表格表头 scope",
                "掌握表单控件与 label for、fieldset/legend 的无障碍关联",
            ],
            "prompts": [
                {"label": "语义结构重构", "role_id": "semantic", "intent": "generate", "prompt": "在不引入任何 CSS 或 JS 的前提下，用 HTML5 语义标签重构当前页面结构，确保标题层级连续。"},
                {"label": "素材与链接审查", "role_id": "asset", "intent": "diagnose", "prompt": "检查页面中所有 img、audio/video 的相对路径与 alt 描述是否完整，是否存在无效外部引用。"},
                {"label": "无障碍与表单审查", "role_id": "review", "intent": "diagnose", "prompt": "逐项审查页面标签嵌套、锚点对应关系及表单控件的 label 关联情况。"},
                {"label": "语义与表单易错点问答", "role_id": "tutor", "intent": "explain", "prompt": "讲解第2章语义标签（header/nav/main/section）、表格 scope 与表单 label 绑定的常见错误及排查思路。"},
            ],
        },
        "project_prompts": {
            "P02": [
                {"label": "生成作品页语义框架", "role_id": "semantic", "intent": "generate", "prompt": "完成项目二「李白代表作品页」的纯 HTML 语义结构，划分页头、子目录锚点导航、作品赏析区块与页脚，不使用表格布局。"},
                {"label": "核查多媒体与路径", "role_id": "asset", "intent": "diagnose", "prompt": "检查李白代表作品页中的配图、音视频标签引用路径与替代文本设计建议。"},
            ],
            "P03": [
                {"label": "生成古诗词调查问卷", "role_id": "semantic", "intent": "generate", "prompt": "完成项目三「古诗词调查问卷」表单页面，合理使用 fieldset/legend 分组，并为每个控件绑定明确的 label 与校验属性。"},
                {"label": "表单无障碍诊断", "role_id": "review", "intent": "diagnose", "prompt": "审查调查问卷的 radio/checkbox 同组 name 一致性、必填校验写法及 label 绑定是否遗漏。"},
            ],
        },
    },
    {
        "chapter_id": "ch03",
        "order": 3,
        "title": "第3章 CSS常用属性",
        "lead_role": "visual",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P04", "P05"],
        "ai_section": {
            "title": "3.x 设计规范、上下文约束与局部修改",
            "method": "在给定配色/字号规范与第3章 CSS 属性子集内完成样式设计",
            "workflow": ["视觉规范", "属性白名单", "局部修改", "优先级排错"],
            "objectives": [
                "先定义字号阶梯与色彩对比方案，再交给 AI 生成局部 CSS",
                "理解为何第 3 章禁止提前使用 Flex/Grid 布局，聚焦字体、文本、颜色与边框",
                "利用诊断角色定位选择器拼写错误与层叠权重覆盖问题",
            ],
            "prompts": [
                {"label": "制定视觉设计方案", "role_id": "visual", "intent": "design", "prompt": "为当前页面制定一份第3章范围的视觉规范方案（含字体族、字号比例、主副色与边框风格），暂不修改代码。"},
                {"label": "应用字体配色样式", "role_id": "visual", "intent": "generate", "prompt": "依据选定风格，仅使用第3章允许的字体、文本、颜色背景与边框属性美化当前页面，禁止使用 flex/grid/float。"},
                {"label": "诊断优先级冲突", "role_id": "tutor", "intent": "diagnose", "prompt": "分析当前样式表中可能存在的选择器权重覆盖或继承冲突，解释原因并给出修改建议。"},
            ],
        },
        "project_prompts": {
            "P04": [
                {"label": "杜甫页面视觉美化", "role_id": "visual", "intent": "generate", "prompt": "完成项目四「杜甫个人成就页面（1）」，设置清晰的标题与正文排版层级、行高与雅致背景配色。"},
                {"label": "先出配色排版方案", "role_id": "visual", "intent": "design", "prompt": "针对杜甫成就页面，对比两套不同色彩基调的排版方案并说明可读性理由。"},
                {"label": "检查排版与色彩对比度", "role_id": "review", "intent": "diagnose", "prompt": "只读检查杜甫成就页面的标题字号层级、行高与文本背景色彩对比度是否清晰可读，并排查是否误用了未开放的布局属性。"},
            ],
            "P05": [
                {"label": "表格与边框样式美化", "role_id": "visual", "intent": "generate", "prompt": "完成项目五「李白代表作品页面（2）」，用后代/类选择器为列表和表格设置协调的边框、内边距与悬停可读色。"},
                {"label": "排查选择器层叠问题", "role_id": "review", "intent": "diagnose", "prompt": "检查样式表中元素、类、ID 与复合选择器的权重冲突并给出定位报告。"},
                {"label": "解释选择器优先级冲突", "role_id": "tutor", "intent": "explain", "prompt": "结合当前样式表，用通俗步骤解释元素、类、ID 与复合选择器的权重计算规则及覆盖冲突原因。"},
            ],
        },
    },
    {
        "chapter_id": "ch04",
        "order": 4,
        "title": "第4章 盒模型与网页布局",
        "lead_role": "layout",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P06", "P07"],
        "ai_section": {
            "title": "4.x 多模态参考与方案比较",
            "method": "对照盒模型、浮动定位、Flex 与 Grid 的布局差异并检查窄视口溢出",
            "workflow": ["盒模型原理", "方案对比", "布局实现", "溢出排查"],
            "objectives": [
                "先由布局专家比较方案利弊，再动手编写布局 CSS",
                "区分「测试窄窗口溢出」与「第9章媒体查询响应式」的边界",
                "识别浮动塌陷（clear / flow-root）与固定宽度引起的横向滚动条",
            ],
            "prompts": [
                {"label": "对比布局方案利弊", "role_id": "layout", "intent": "design", "prompt": "分析当前页面结构，比较浮动定位、Flex 弹性布局和 Grid 网格布局的实现思路与维护成本。"},
                {"label": "检查窄窗口溢出", "role_id": "review", "intent": "diagnose", "prompt": "只读检查当前 CSS 是否存在固定过宽像素、未清除浮动塌陷或提前写入 @media 的问题。"},
                {"label": "应用盒模型与Flex布局", "role_id": "layout", "intent": "generate", "prompt": "使用 border-box 盒模型与合规的 Flex/Grid 规则优化页面分栏与卡片对齐，避免窄窗口溢出。"},
                {"label": "盒模型与布局概念答疑", "role_id": "tutor", "intent": "explain", "prompt": "结合当前页面的盒模型、浮动清除与 Flex/Grid 规则，解答我遇到的对齐或高度塌陷疑问。"},
            ],
        },
        "project_prompts": {
            "P06": [
                {"label": "实现浮动+定位两栏", "role_id": "layout", "intent": "generate", "prompt": "完成项目六「李白个人生平（2）」，使用浮动与相对/绝对定位完成两栏布局，并正确清除浮动防止高度塌陷。"},
                {"label": "诊断浮动塌陷风险", "role_id": "tutor", "intent": "diagnose", "prompt": "帮我检查当前浮动布局代码是否存在父容器塌陷风险，并讲解 flow-root 与 clear 的区别。"},
            ],
            "P07": [
                {"label": "Flex/Grid 综合排版", "role_id": "layout", "intent": "generate", "prompt": "完成项目七「杜甫个人成就页面（2）」，用 Flex 与 Grid 组合构建导航、成就卡片网格与生平时间线排版（禁写 @media）。"},
                {"label": "布局选型论证", "role_id": "layout", "intent": "design", "prompt": "针对杜甫个人成就页面，说明哪些区域适合一维 Flex，哪些区域适合二维 Grid。"},
            ],
        },
    },
    {
        "chapter_id": "ch05",
        "order": 5,
        "title": "第5章 CSS特效",
        "lead_role": "motion",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P08"],
        "ai_section": {
            "title": "5.x 状态规格与迭代反馈",
            "method": "先明确动效触发状态、节奏时长与静态降级底线，再迭代 CSS 细节",
            "workflow": ["状态规格", "动效边界", "平滑实现", "静态与减动效核查"],
            "objectives": [
                "先定义初始态/触发态/时长/缓动，避免盲目追求花哨动画",
                "理解为何 reduced-motion.css 作为只读受保护模板统一守护无障碍偏好",
                "在不使用 @media 与第三方动画库的情况下实现优雅微交互",
            ],
            "prompts": [
                {"label": "撰写动效状态规格", "role_id": "motion", "intent": "design", "prompt": "为当前页面卡片与标题设计一份克制的 CSS 动效规格（触发条件、transform/filter 变化、时长与缓动）。"},
                {"label": "添加过渡与变形动效", "role_id": "motion", "intent": "generate", "prompt": "为卡片与导航按钮添加平滑的 transition 过渡与轻微悬停 transform，保持静态阅读清晰且不改写 reduced-motion.css。"},
                {"label": "审查特效可读性与边界", "role_id": "review", "intent": "diagnose", "prompt": "检查 CSS 特效是否影响文字对比度、是否误用了 @media，以及是否正确链接 reduced-motion.css。"},
            ],
        },
        "project_prompts": {
            "P08": [
                {"label": "唐代诗人首页特效", "role_id": "motion", "intent": "generate", "prompt": "完成项目八「唐代诗人首页——CSS特效」，为诗人卡片、卷轴标题添加柔和阴影过渡、悬停微抬与关键帧入场动效。"},
                {"label": "减动效无障碍诊断", "role_id": "tutor", "intent": "diagnose", "prompt": "解释项目中的 reduced-motion.css 如何生效，并检查我的动效节奏是否会导致阅读疲劳。"},
            ],
        },
    },
    {
        "chapter_id": "ch06",
        "order": 6,
        "title": "第6章 JavaScript语言基础与程序逻辑",
        "lead_role": "logic",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P09"],
        "ai_section": {
            "title": "6.x 示例驱动实现与测试反馈",
            "method": "先写输入输出预期与边界条件（空数组/缺字段），再让 AI 生成纯逻辑函数",
            "workflow": ["预期用例", "纯逻辑边界", "函数实现", "边界验证"],
            "objectives": [
                "养成先写期望输入/输出示例，再生成 JS 逻辑的习惯",
                "显式处理空数组、非数字字段、缺失属性等边界情况",
                "将纯数据计算逻辑与 DOM 操作分离，严禁提前越界操作 document/fetch",
            ],
            "prompts": [
                {"label": "梳理边界测试用例", "role_id": "tutor", "intent": "explain", "prompt": "围绕第6章纯逻辑编程，帮我梳理当前 JS 函数在空数组、缺失字段和极值输入下容易出错的地方。"},
                {"label": "设计函数接口与数据结构", "role_id": "logic", "intent": "design", "prompt": "为当前数据统计任务设计纯函数的输入结构、返回格式与异常处理说明（不碰 DOM）。"},
                {"label": "实现纯逻辑统计函数", "role_id": "logic", "intent": "generate", "prompt": "编写干净的纯 JavaScript 函数实现数据筛选、分类计数与统计汇总，充分防御空数组与缺失字段。"},
            ],
        },
        "project_prompts": {
            "P09": [
                {"label": "实现作品统计函数", "role_id": "logic", "intent": "generate", "prompt": "完成项目九「诗人作品数据的读取与简单统计」，在 app.js 中实现按朝代/作者统计篇数、字数及空集边界处理（禁用 document）。"},
                {"label": "逻辑边界审查", "role_id": "review", "intent": "diagnose", "prompt": "只读审查 app.js 是否严格保持纯函数逻辑、是否存在未处理 NaN/undefined 或越界全局对象访问。"},
            ],
        },
    },
    {
        "chapter_id": "ch07",
        "order": 7,
        "title": "第7章 DOM操作",
        "lead_role": "dom",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P10"],
        "ai_section": {
            "title": "7.x 页面感知、工具反馈与定点修改",
            "method": "先看清 DOM 树层级与目标选择器，再使用安全 API 定点更新节点",
            "workflow": ["DOM 树感知", "安全读写边界", "定点更新", "桥接与判空核查"],
            "objectives": [
                "让 AI 先读懂现有 HTML 结构与节点 id/class，避免盲写无效选择器",
                "用 textContent / createElement / classList 替代不安全的 innerHTML 拼接",
                "尊重只读教材事件桥 bridge.js，区分系统辅助与学生代码",
            ],
            "prompts": [
                {"label": "梳理页面 DOM 节点树", "role_id": "dom", "intent": "design", "prompt": "阅读当前 index.html，列出关键容器与可更新节点的选择器关系和更新策略。"},
                {"label": "编写安全 DOM 更新脚本", "role_id": "dom", "intent": "generate", "prompt": "在 app.js 中使用 querySelector、textContent、classList 与 createElement 定点更新页面节点，做好空节点判断，不修改 bridge.js。"},
                {"label": "安全与桥接边界审查", "role_id": "review", "intent": "diagnose", "prompt": "检查 JS 中是否存在 innerHTML 等注入风险、未判空的选择器调用或触及受保护的 bridge.js。"},
            ],
        },
        "project_prompts": {
            "P10": [
                {"label": "诗人画像动态节点更新", "role_id": "dom", "intent": "generate", "prompt": "完成项目十「唐代诗人画像——内容动态更新与可访问性」，安全读取数据并创建/更新诗人卡片节点，写入无障碍属性。"},
                {"label": "节点空值风险诊断", "role_id": "tutor", "intent": "diagnose", "prompt": "分析我当前的 DOM 选择器和节点插入代码，哪里可能在元素缺失时报错？"},
            ],
        },
    },
    {
        "chapter_id": "ch08",
        "order": 8,
        "title": "第8章 事件驱动与数据交互",
        "lead_role": "interaction",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P11"],
        "ai_section": {
            "title": "8.x 功能拆解、状态与协作上下文",
            "method": "将交互拆解为「状态模型 → 事件委托 → 渲染更新 → localStorage 持久化」",
            "workflow": ["状态拆解", "本地边界", "交互闭环", "焦点与无障碍检查"],
            "objectives": [
                "用统一状态对象驱动页面渲染，避免零散操作 DOM 导致状态错乱",
                "实现事件监听、筛选收藏与刷新后 localStorage 自动恢复",
                "同步更新按钮 aria-pressed 与 aria-live 动态状态播报",
            ],
            "prompts": [
                {"label": "拆解交互状态模型", "role_id": "interaction", "intent": "design", "prompt": "把当前交互需求拆解为状态数据结构、事件响应清单与 localStorage 存取键设计。"},
                {"label": "实现事件与本地存储", "role_id": "interaction", "intent": "generate", "prompt": "使用 addEventListener 与 localStorage 实现筛选、收藏切换及刷新恢复，并更新 aria-live 状态提示，禁用 fetch。"},
                {"label": "键盘与动态可访问性审查", "role_id": "review", "intent": "diagnose", "prompt": "检查交互控件的键盘焦点可达性、aria-pressed/aria-live 属性与 localStorage JSON 解析异常处理。"},
            ],
        },
        "project_prompts": {
            "P11": [
                {"label": "实现古诗词筛选与收藏", "role_id": "interaction", "intent": "generate", "prompt": "完成项目十一「古诗词学习小工具」，实现关键词/朝代筛选、收藏状态切换、localStorage 持久化与状态无障碍提示。"},
                {"label": "交互状态逻辑排查", "role_id": "tutor", "intent": "diagnose", "prompt": "诊断我当前筛选与收藏功能在连续操作或页面刷新后状态不同步的原因。"},
            ],
        },
    },
    {
        "chapter_id": "ch09",
        "order": 9,
        "title": "第9章 响应式设计（框架速览）",
        "lead_role": "responsive",
        "collaborators": ["tutor", "review", "asset"],
        "assignment_ids": ["P12"],
        "ai_section": {
            "title": "9.x 多设备验证与方案评估",
            "method": "依据不同视口宽度下的真实内容排版问题设立断点，对比原生与栅格框架",
            "workflow": ["多端痛点", "断点论证", "响应式实现", "多视口预览"],
            "objectives": [
                "拒绝机械背诵断点数值，用内容拥挤或折行问题论证每个 @media 断点",
                "使用流式图片与弹性布局保证手机/平板/桌面均无横向溢出",
                "学会对照原生媒体查询与本地固定 Bootstrap 栅格（不引外网 CDN）",
            ],
            "prompts": [
                {"label": "论证视口断点方案", "role_id": "responsive", "intent": "design", "prompt": "结合 375px、768px、1280px 视口阅读体验，给出合理的断点划分理由与原生/Bootstrap 对照建议。"},
                {"label": "编写多端响应式样式", "role_id": "responsive", "intent": "generate", "prompt": "在 style.css 中添加合理的 @media 断点和流式图片规则，消除手机与平板端横向溢出，禁止引入外部 CDN。"},
                {"label": "多视口溢出与外链检查", "role_id": "review", "intent": "diagnose", "prompt": "检查页面中是否存在固定大尺寸元素溢出、缺少 viewport meta 或误引外部 CDN 链接。"},
            ],
        },
        "project_prompts": {
            "P12": [
                {"label": "多设备诗人专题页改造", "role_id": "responsive", "intent": "generate", "prompt": "完成项目十二「多设备诗人专题页——响应式改造」，确保 375/768/1280 三档视口文字可读、图片自适应且无横向溢出。"},
                {"label": "对比 Bootstrap 与原生断点", "role_id": "tutor", "intent": "explain", "prompt": "结合项目内本地 bootstrap.min.css，帮我比较原生 @media 与栅格类在本项目中的优缺点。"},
            ],
        },
    },
    {
        "chapter_id": "ch10",
        "order": 10,
        "title": "第10章 网站建设流程与发布",
        "lead_role": "release",
        "collaborators": ["asset", "review", "tutor"],
        "assignment_ids": ["P13"],
        "ai_section": {
            "title": "10.x 综合编排、来源审查与发布回退",
            "method": "多角色协同整合专题站点，严格核验链接、素材许可、隐私扫描与可回退发布",
            "workflow": ["信息架构", "多角色协同", "全站发布检查", "静态导出与责任说明"],
            "objectives": [
                "在多页面专题站建设中综合调度视觉、布局、交互、响应式与素材角色",
                "执行导出前全站检查：相对路径断链、外部链接、敏感凭据与 unknown 许可素材",
                "明确区分「本地静态导出包」与「真实公网发布」，理解发布回退机制",
            ],
            "prompts": [
                {"label": "专题站信息架构设计", "role_id": "release", "intent": "design", "prompt": "梳理专题站栏目规划、多页导航层级与发布前需要核对的素材及链接清单。"},
                {"label": "整合优化多页样式与结构", "role_id": "release", "intent": "generate", "prompt": "协同整合站点首页与子页结构样式，统一导航与视觉规范，保证所有相对路径有效且无外网依赖。"},
                {"label": "全站发布前综合体检", "role_id": "review", "intent": "diagnose", "prompt": "对整站执行只读发布前审查：检查断链、外链、敏感信息、语义与多端适配隐患。"},
                {"label": "素材来源与版权核对", "role_id": "asset", "intent": "diagnose", "prompt": "盘点站点内的图片与媒体文件引用路径、alt 说明及来源许可状态，标记需要补齐的 unknown 项。"},
            ],
        },
        "project_prompts": {
            "P13": [
                {"label": "唐代诗人专题站整合", "role_id": "release", "intent": "generate", "prompt": "完成项目十三「唐代诗人专题站」最终整合：优化栏目导航、统一视觉与交互体验，确保站内全部链接与资源闭环可用。"},
                {"label": "导出前独立质量审查", "role_id": "review", "intent": "diagnose", "prompt": "从独立审查员视角给出项目十三发布前的最终检查报告与手工上线前确认清单。"},
                {"label": "素材来源与版权核对", "role_id": "asset", "intent": "diagnose", "prompt": "核对项目十三专题站内图片、音视频与字体资源的相对路径、alt 替代文本及来源许可状态，标出需补齐的 unknown 项。"},
                {"label": "上线问题答疑梳理", "role_id": "tutor", "intent": "explain", "prompt": "从学习导师视角，帮我梳理项目十三专题站在结构、样式、交互与发布准备中最容易忽略的问题与检查思路。"},
            ],
        },
    },
]

CHAPTER_SECTION_MAP: dict[str, dict[str, Any]] = {item["chapter_id"]: item for item in CHAPTER_AI_SECTIONS}


def allowed_roles_for_chapter(chapter_id: str) -> tuple[str, ...]:
    """返回指定章节允许调度的角色 ID 元组；未知章节返回全部 13 个角色。"""
    sec = CHAPTER_SECTION_MAP.get(chapter_id) if isinstance(chapter_id, str) else None
    if sec is not None:
        return (sec["lead_role"], *sec["collaborators"])
    return tuple(item["id"] for item in ROLE_CATALOG)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ====================================================================== 第 3–10 章内置教学提要
# 第 3–10 章教材正文尚未导入正式课程包，原始课程包中这 34 个单元只有目录条目
# （material_state="outline_only"），检索时会被 CourseIndex.query 直接跳过，形成
# “检索黑洞”。这里提供 AI 辅助教学提要：每个单元给出核心知识点、常见提问与易错点，
# 由 _write_teaching_sources() 生成为内置 markdown 来源并把单元升级为 partial，
# 使其既可被检索命中，又能按单元归属到正确的章节。
OUTLINE_TEACHING: dict[str, list[str]] = {
    "ch03.1.css_overview": [
        "核心知识点：CSS（层叠样式表）把结构与表现分离——HTML 负责内容与语义，CSS 负责颜色、字体、间距等外观。",
        "核心知识点：样式引入方式有行内 style 属性、页面内部 <style> 块和外部样式表 <link rel=\"stylesheet\" href=\"style.css\">，教学与工程都优先用外部样式表。",
        "核心知识点：一条 CSS 规则由选择器与声明块组成，例如 p { color: #333; }，选择器决定“哪些元素被这条规则影响”。",
        "常见提问：CSS 到底写在哪里？→ 优先外部样式表 style.css，其次 <style> 块，最后才是行内 style 属性。",
        "易错点：<link> 的 href 与样式表真实路径不一致时样式不生效；路径大小写与文件系统不一致也会失效。",
        "常见提问：CSS 和 HTML 有什么区别？→ HTML 描述结构与语义，CSS 描述外观与布局，两者分工不同。",
        "常见提问：为什么我的样式完全没生效？→ 先确认选择器是否命中元素，再确认样式表是否被正确引入、路径与大小写是否一致。",
    ],
    "ch03.2.creation_and_selectors": [
        "核心知识点：标签选择器 p、类选择器 .note、ID 选择器 #top；类选择器可复用，ID 唯一且权重最高。",
        "核心知识点：组合器包括后代 nav a、子代 nav > a、并列 h1, h2；伪类 :hover、:first-child 与伪元素 ::before 用于状态与装饰。",
        "常见提问：怎么只改某一个段落的颜色？→ 给它加一个 class，再用 .类名 选择器，不要用行内 style 覆盖。",
        "常见提问：为什么加了 class 却没生效？→ 检查选择器拼写、类名与 HTML 中 class 是否完全一致、是否有多余空格。",
        "易错点：#id 与 .class 写反是最高频的选择器错误。",
        "常见提问：怎么选中某一个元素？→ 标签选择器写标签名，class 选择器写 .类名，id 选择器写 #id。",
        "常见提问：一个元素能有多个 class 吗？→ 可以，写成 class='note highlight'，选择器用 .note.highlight。",
    ],
    "ch03.3.typography_color": [
        "核心知识点：font-family 字体、font-size 字号、font-weight 字重、font-style 倾斜；text-align 对齐、line-height 行高、letter-spacing 字间距。",
        "核心知识点：颜色用 color（文字）与 background-color（背景），可用十六进制 #336699、rgb() 与带透明度的 rgba()。",
        "核心知识点：text-decoration 文本装饰、text-indent 首行缩进、white-space 换行处理；border-radius 圆角、box-shadow 盒阴影。",
        "常见提问：怎么让标题居中？→ h1 { text-align: center; }。",
        "常见提问：怎么去掉默认的边距？→ body { margin: 0; } 清掉浏览器默认外边距。",
        "常见提问：怎么让两行文字不要挤在一起？→ 调 line-height，而不是反复插入换行标签。",
        "常见提问：字体颜色怎么改？→ color 设置文字颜色，background-color 设置背景颜色。",
        "常见提问：怎么给文字加阴影？→ text-shadow: 1px 1px 2px #999;（第 3 章已开放该属性）。",
        "常见提问：字号怎么调？→ font-size: 18px，或用 em、百分比相对父级字号。",
        "常见提问：怎么给图片加阴影？→ 盒子阴影用 box-shadow: 2px 2px 6px rgba(0,0,0,.2);，文字阴影用 text-shadow。",
        "常见提问：字体大小怎么设置？→ font-size: 18px，或用 em、rem 相对单位跟随父级缩放。",
        "常见提问：背景色怎么铺满整个盒子？→ 给盒子设置 width: 100%; height: 100%;，再设置 background-color。",
    ],
    "ch03.4.box_display_cascade": [
        "核心知识点：边框用 border-width / border-style / border-color，border-collapse 控制表格边框合并。",
        "核心知识点：display 决定显示类型：block 块级独占一行、inline 行内随文排布、inline-block 行内块、none 不显示。",
        "核心知识点：层叠与优先级按“来源 → 权重 → 顺序”判断：行内 style 高于 style 块与外部样式表，ID 选择器权重高于类选择器高于标签选择器，同权重时后写的覆盖先写的。",
        "常见提问：两条规则打架到底谁赢？→ 用开发者工具查看被划掉的规则，按来源、权重、顺序三步定位。",
        "易错点：important 标记会打断层叠规则，教学中应优先改用更精确的选择器。",
        "常见提问：怎么让元素隐藏？→ display: none（不占位）或 visibility: hidden（仍占位）。",
        "常见提问：为什么两条规则同时作用在一个元素上？→ 选择器权重与来源顺序共同决定，先看是否用了 important 标记。",
    ],
    "ch04.1.box_model": [
        "核心知识点：每个元素都是一个盒子，由 content 内容、padding 内边距、border 边框、margin 外边距四层组成。",
        "核心知识点：box-sizing: border-box 让 width 包含 padding 与 border，工程上推荐全局设置。",
        "核心知识点：margin 是元素之间的外部间距（相邻外边距会合并），padding 是内容与边框之间的内部留白。",
        "常见提问：怎么让盒子居中？→ 块级元素水平居中用 margin: 0 auto;（需要先给定宽度）。",
        "常见提问：设了 margin-top 为什么里面的内容没动？→ margin 作用在盒子外部，内容位置请用 padding 调整。",
        "常见提问：内边距和外边距有什么区别？→ padding 在边框内侧、属于盒子内部；margin 在边框外侧、属于盒子外部。",
        "常见提问：宽度怎么算才准？→ 用 box-sizing: border-box，让 width 直接等于最终占位宽度。",
    ],
    "ch04.2.float_position": [
        "核心知识点：float: left / right 让元素脱离常规文档流并靠向一侧，文字环绕；clear 用于清除浮动。",
        "核心知识点：浮动会造成父元素高度塌陷，可用 clearfix（父元素伪元素设置 content 与 clear: both）或父元素 overflow: hidden 解决。",
        "核心知识点：position 取值 static 默认、relative 相对偏移且不脱离文档流、absolute 绝对定位、fixed 相对视口固定。",
        "常见提问：怎么让图片靠右显示？→ img 设置 float: right，或用弹性布局的 justify-content。",
        "常见提问：怎么让弹窗固定在屏幕中间？→ position: fixed 配合 left / top 与 transform: translate(-50%, -50%)。",
        "易错点：absolute 元素的参照物是最近的非 static 定位祖先，而不是浏览器窗口。",
        "常见提问：怎么让两个元素左右并排？→ 经典写法是 float: left 配合 clear: both，现代写法改用弹性布局。",
        "常见提问：父元素高度塌陷怎么解决？→ 父元素设置 clearfix（伪元素配合 clear: both）或 overflow: hidden。",
    ],
    "ch04.3.flex": [
        "核心知识点：display: flex 让容器成为弹性容器，直接子元素成为弹性项目；justify-content 控制主轴排列，align-items 控制交叉轴对齐。",
        "核心知识点：主轴与交叉轴随 flex-direction 改变，常用方向有 row、column、row-reverse。",
        "核心知识点：flex: 1 等价于 flex-grow: 1; flex-shrink: 1; flex-basis: 0%，用于等分剩余空间；flex-wrap: wrap 允许换行。",
        "核心知识点：gap 设置项目之间的间距，优于给每个项目加 margin。",
        "常见提问：怎么让三个卡片等宽并排？→ 父容器 display: flex，每个卡片 flex: 1，再配 gap: 16px。",
        "常见提问：怎么让盒子在容器里水平垂直都居中？→ 父容器 display: flex; justify-content: center; align-items: center;。",
        "常见提问：flex 弹性布局一行放不下怎么换行？→ flex-wrap: wrap。",
        "易错点：gap 不生效多半是加在了项目上而不是容器上。",
        "常见提问：怎么让最后一个元素靠右？→ 父容器 justify-content: space-between，或给该项目 margin-left: auto。",
        "常见提问：flex 子元素为什么会换行？→ 父容器开了 flex-wrap: wrap，或内容宽度超出容器。",
    ],
    "ch04.4.grid": [
        "核心知识点：display: grid 定义行列网格，grid-template-columns 与 grid-template-rows 定义轨道尺寸。",
        "核心知识点：常用单位 fr（等分剩余空间）、repeat() 批量定义、minmax() 限定范围；gap 控制行列间距。",
        "核心知识点：网格项目用 grid-column / grid-row 指定所在区域，grid-area 可用命名区域。",
        "常见提问：怎么做两列三行的卡片墙？→ grid-template-columns: repeat(2, 1fr);。",
        "常见提问：Flex 和 Grid 怎么选？→ Flex 解决一条轴线上的排列，Grid 解决二维行列结构。",
        "常见提问：网格怎么留出间距？→ gap: 16px 同时控制行列间距。",
        "常见提问：怎么做九宫格？→ grid-template-columns: repeat(3, 1fr); 配合 grid-auto-rows: 120px;。",
    ],
    "ch04.5.layout_case": [
        "核心知识点：布局选型顺序为普通文档流 → Flex（一维排列）→ Grid（二维结构），先问“是否需要脱离常规流”。",
        "核心知识点：窄窗口溢出防治：图片设置 max-width: 100%，长英文配合 word-break，避免固定 px 宽度。",
        "常见提问：手机上出现横向滚动条怎么办？→ 查找固定宽度的元素，改用百分比、max-width 或弹性布局。",
        "常见提问：怎么让左右两栏比例是 2 比 1？→ Flex 用 flex: 2 与 flex: 1，Grid 用 grid-template-columns: 2fr 1fr。",
        "常见提问：手机上看不清怎么办？→ 去掉固定像素宽度，改用 max-width 与百分比，让内容自适应容器。",
        "常见提问：为什么图片会撑破布局？→ 给图片设置 max-width: 100%; height: auto;。",
    ],
    "ch05.1.filter_blend": [
        "核心知识点：filter 支持 blur()、grayscale()、brightness()、contrast()、drop-shadow()，可链式书写。",
        "核心知识点：mix-blend-mode 让图层按混合规则叠加，isolation: isolate 用于限制混合范围。",
        "常见提问：怎么让图片变成黑白？→ img 设置 filter: grayscale(1)，鼠标移入时用 hover 切换回去。",
        "常见提问：怎么做毛玻璃效果？→ backdrop-filter: blur(8px) 搭配半透明背景色。",
        "常见提问：怎么让整站图片变灰？→ img { filter: grayscale(1); }。",
        "常见提问：怎么给图片加投影？→ filter: drop-shadow(0 2px 6px rgba(0,0,0,.3))。",
    ],
    "ch05.2.transition": [
        "核心知识点：transition: 属性 时长 缓动 延迟，例如 transition: color .3s ease;。",
        "核心知识点：过渡的前提是状态发生变化（如 hover）且目标属性可被动画。",
        "常见提问：怎么让按钮 hover 时颜色平滑变化？→ 基础规则写 transition: background-color .25s ease，hover 规则改背景色。",
        "易错点：transition 要写在基础规则上，只写在 hover 上会导致鼠标移开时没有回退动画。",
        "常见提问：过渡怎么写才平滑回来？→ transition 写在基础选择器上，hover 规则只改目标属性。",
        "常见提问：能不能同时过渡多个属性？→ transition: color .3s ease, background-color .3s ease;。",
    ],
    "ch05.3.animation": [
        "核心知识点：keyframes 定义关键帧（from/to 或百分比），animation: 名称 时长 缓动 次数 填充 状态。",
        "核心知识点：animation-iteration-count: infinite 循环播放，animation-fill-mode: forwards 保留终态。",
        "核心知识点：优先用 transform 做动画，避免动画 width、height、top 等会触发布局的属性。",
        "常见提问：keyframes 关键帧动画怎么循环播放？→ animation: move 2s linear infinite;。",
        "常见提问：动画结束后怎么保持最后一帧？→ animation-fill-mode: forwards。",
        "易错点：动效必须尊重 prefers-reduced-motion 偏好（见项目八的 reduced-motion.css）。",
        "常见提问：怎么让动画一直播放？→ animation-iteration-count: infinite。",
        "常见提问：动画和过渡有什么区别？→ 过渡用于状态之间的插值，动画用于关键帧序列，可以分段控制。",
    ],
    "ch05.4.transform": [
        "核心知识点：transform 支持 translate()、rotate()、scale()、skew()，transform-origin 指定变换原点。",
        "核心知识点：多个变换以空格分隔，顺序会影响结果，先 translate 再 rotate 与相反顺序效果不同。",
        "常见提问：怎么水平垂直居中一个绝对定位的盒子？→ left: 50%; top: 50%; transform: translate(-50%, -50%);。",
        "常见提问：怎么让按钮悬停时放大一点？→ hover 时设置 transform: scale(1.05);。",
        "常见提问：怎么让卡片翻面？→ transform: rotateY(180deg) 配合 backface-visibility: hidden。",
        "常见提问：transform 会不会影响布局？→ transform 只产生视觉变换，不改变文档流占位。",
        "常见提问：怎么让元素旋转缩放？→ rotate() 负责旋转、scale() 负责缩放，例如 transform: rotate(45deg) scale(1.2);。",
        "常见提问：2D 和 3D 变形怎么区分？→ 3D 变形需要 perspective 设置视距，并配合 translateZ、rotateX 等函数。",
    ],
    "ch05.5.new_features": [
        "核心知识点：现代特性包括 aspect-ratio、backdrop-filter、has 选择器与 CSS 变量（双横线声明与 var() 引用）。",
        "核心知识点：CSS 变量便于统一主题：在 root 选择器声明主色变量，之后各处用 var 引用。",
        "常见提问：怎么一次改全站主色？→ 定义 CSS 变量并在各处引用，避免逐处硬编码颜色。",
        "易错点：为开启 prefers-reduced-motion 的用户关闭动画，避免眩晕与不适。",
        "常见提问：怎么用 has 选择器做父级样式？→ .card:has(img) { border-color: #2a1959; }。",
        "常见提问：CSS 变量能统一控制字号吗？→ 可以，定义 --base-size 后用 font-size: var(--base-size);。",
    ],
    "ch06.1.js_role_intro": [
        "核心知识点：JavaScript 让页面具备交互能力：响应点击、修改内容、读取与请求数据。",
        "核心知识点：引入方式为 script 标签加 src 指向 app.js，通常放在 body 结束前，或在 head 中使用 defer。",
        "核心知识点：console.log 输出调试信息，浏览器开发者工具的 Sources 面板可打断点。",
        "常见提问：脚本写了没反应怎么办？→ 依次检查脚本路径、控制台报错信息、脚本是否放在目标元素之后。",
        "常见提问：脚本放在哪里比较好？→ 放在 body 结束前，或在 head 里加 defer，避免阻塞页面解析。",
        "常见提问：怎么查看脚本报错？→ 打开浏览器开发者工具的 Console 面板查看红色错误信息。",
    ],
    "ch06.2.variables_types": [
        "核心知识点：使用 let 与 const 声明变量，优先 const；类型有 number、string、boolean、null、undefined、array、object。",
        "核心知识点：模板字符串用反引号包裹并用占位符插入变量，类型转换用 Number() 与 String()。",
        "常见提问：为什么打印出来是 undefined？→ 变量只声明未赋值，或者用等号比较了 undefined。",
        "易错点：字符串拼接优先用模板字符串，不要用加号拼接数字与字符串混排。",
        "常见提问：let 和 const 有什么区别？→ const 声明后不能重新赋值，let 可以。",
        "常见提问：怎么把数字转成字符串？→ String(123)；把字符串转成数字用 Number('123')。",
    ],
    "ch06.3.flow_control": [
        "核心知识点：分支用 if/else 与 switch，循环用 for、for...of、while，用 break 跳出、continue 跳过本轮。",
        "核心知识点：for...of 直接遍历数组元素，for...in 遍历对象键名。",
        "常见提问：怎么遍历数组打印每一项？→ for (const item of list) { console.log(item); }。",
        "易错点：循环变量用 let 声明才能在回调中保留每一次的值。",
        "常见提问：怎么跳出整个循环？→ break；只跳过本轮用 continue。",
        "常见提问：怎么遍历对象的属性？→ for (const key in obj) { ... }。",
    ],
    "ch06.4.functions_scope": [
        "核心知识点：函数有声明式与表达式两种写法，参数决定输入，返回值决定输出；箭头函数写作 (a, b) => a + b。",
        "核心知识点：作用域分为函数作用域与块级作用域，let 与 const 只在所在块内有效。",
        "常见提问：为什么函数里读不到外面的变量？→ 变量声明在另一个块里，或名字拼写不一致。",
        "易错点：函数没有写 return 时返回 undefined。",
        "常见提问：怎么写一个函数？→ function add(a, b) { return a + b; } 或 const add = (a, b) => a + b;。",
        "常见提问：函数怎么传参数？→ 定义时写形参，调用时按顺序传入实参。",
        "常见提问：箭头函数和普通函数有什么区别？→ 箭头函数没有自己的 this，也不能用 new 调用。",
    ],
    "ch06.5.array_object": [
        "核心知识点：数组常用方法有 push、pop、shift、unshift、map、filter、reduce、find、forEach、includes。",
        "核心知识点：对象属性用点号或方括号访问，解构赋值 const { name } = item; 可一次取出多个属性。",
        "常见提问：怎么统计数组有多少条？→ list.length；怎么求和？→ list.reduce((sum, item) => sum + item.value, 0)。",
        "常见提问：怎么筛选出符合条件的项？→ list.filter(item => item.score >= 60)。",
        "易错点：map 与 filter 返回新数组，不会修改原数组。",
        "常见提问：数组怎么排序？→ list.sort((a, b) => a.score - b.score) 按分值排序。",
        "常见提问：怎么求平均分？→ list.reduce((sum, item) => sum + item.score, 0) 除以 list.length。",
        "常见提问：对象怎么取值？→ obj.name 或 obj['name']，解构可以一次取出多个属性。",
        "常见提问：怎么统计数量？→ list.length 是数组长度，要按条件计数可以用 filter(...).length。",
        "常见提问：怎么求和？→ list.reduce((sum, item) => sum + item.value, 0)。",
    ],
    "ch07.1.dom_tree": [
        "核心知识点：DOM 是 HTML 文档的对象树，document.documentElement 是根元素，节点包含元素、文本与属性。",
        "核心知识点：定位方式有 getElementById、getElementsByClassName、getElementsByTagName 与更通用的 querySelector / querySelectorAll。",
        "常见提问：怎么拿到某个按钮？→ document.querySelector(\"#btn\")，类用点号前缀，标签写 tag 名。",
        "易错点：querySelector 只返回第一个匹配元素，需要全部匹配时用 querySelectorAll。",
        "常见提问：怎么选中所有列表项？→ document.querySelectorAll('li')。",
        "常见提问：怎么拿到页面的根元素？→ document.documentElement。",
    ],
    "ch07.2.read_modify": [
        "核心知识点：读取内容用 textContent 与 innerHTML，读取属性用 getAttribute，读取类名用 classList，读取表单值用 value。",
        "核心知识点：修改内容用 textContent 赋值、修改类名用 classList 的 add/remove/toggle、修改属性用 setAttribute。",
        "常见提问：怎么把标题文字改掉？→ 取到 h1 元素后写 title.textContent = \"新标题\";。",
        "安全提醒：来自用户输入的内容不要直接写进 innerHTML，应使用 textContent 避免脚本注入。",
        "常见提问：怎么修改元素里的文字？→ element.textContent = '新文字'。",
        "常见提问：怎么换掉元素的 class？→ element.classList.remove('old'); element.classList.add('new');。",
    ],
    "ch07.3.create_insert_remove": [
        "核心知识点：document.createElement 创建元素、createTextNode 创建文本节点、appendChild 追加、insertBefore 插入到指定位置。",
        "核心知识点：removeChild 与 replaceChild 删除或替换节点，replaceChildren 可一次性清空容器。",
        "常见提问：怎么动态加一条列表项？→ createElement 建元素并写 textContent，再用 ul.appendChild(li)。",
        "易错点：节点必须先插入文档再移动，移动会自动从原位置摘除。",
        "常见提问：怎么删除一个元素？→ element.remove() 或父节点.removeChild(element)。",
        "常见提问：怎么在列表最前面插入一条？→ ul.insertBefore(li, ul.firstChild)。",
    ],
    "ch08.1.events": [
        "核心知识点：addEventListener 绑定事件，事件对象 event 提供 target 与 preventDefault() 等能力。",
        "核心知识点：事件委托把监听器挂在父容器上，用 event.target 判断实际来源，适合动态生成的列表。",
        "常见提问：点击按钮换文字怎么写？→ 监听按钮的 click 事件，在回调里把标题元素的 textContent 改成新文字。",
        "常见提问：怎么阻止链接跳转？→ 在处理函数里调用 event.preventDefault()。",
        "常见提问：怎么知道用户点了哪一项？→ 用事件委托，在父容器监听 click 并读取 event.target。",
        "常见提问：怎么只响应一次？→ addEventListener 后再 removeEventListener 移除，或使用 once 选项。",
    ],
    "ch08.2.data_model": [
        "核心知识点：用数据驱动界面：先定义 state，再由渲染函数依据 state 更新 DOM，事件只负责修改 state。",
        "核心知识点：状态对象里放页面需要的全部数据，避免同一份信息散落在多处 DOM 属性中。",
        "常见提问：怎么让页面上多处显示同一个数据？→ 统一存进 state，由渲染函数一次性更新所有展示位置。",
        "常见提问：状态应该放在哪？→ 集中放在一个 state 对象里，由渲染函数统一更新界面。",
        "常见提问：怎么避免多处状态打架？→ 只在事件里改 state，再由渲染函数写回 DOM。",
        "常见提问：数据变了界面怎么跟着变？→ 修改 state 之后调用渲染函数重新写入 DOM，让界面始终由数据驱动。",
        "常见提问：什么是状态？→ 页面运行过程中需要记住的数据就是状态，统一放在 state 对象里管理。",
    ],
    "ch08.3.localstorage_state": [
        "核心知识点：localStorage（浏览器本地存储）提供 setItem、getItem、removeItem 三个常用方法，只能存字符串，复杂数据需 JSON.stringify 与 JSON.parse。",
        "核心知识点：localStorage 按同源隔离，容量通常约 5MB，隐私模式下可能不可用，需要容错处理。",
        "常见提问：本地保存数据怎么写？→ localStorage.setItem(\"favorites\", JSON.stringify(list));。",
        "常见提问：怎么把本地数据读回来？→ JSON.parse(localStorage.getItem(\"favorites\") || \"[]\")。",
        "常见提问：怎么记住用户的选择？→ 用 localStorage 把用户的选择存下来，下次打开页面再读回来恢复。",
        "易错点：存进去再读出来变成 object Object 是因为漏了 JSON.stringify 与 JSON.parse。",
        "常见提问：收藏功能的数据怎么存？→ localStorage.setItem('favorites', JSON.stringify(list)) 保存收藏列表。",
        "常见提问：怎么判断本地有没有数据？→ 先 localStorage.getItem('favorites')，为空就用默认值初始化。",
        "常见提问：localStorage 本地存储怎么用？→ localStorage.setItem(key, value) 写入，localStorage.getItem(key) 读取，localStorage.removeItem(key) 删除。",
        "常见提问：sessionStorage 和 localStorage 有什么区别？→ sessionStorage 只在当前标签页有效、关闭即失效，localStorage 会长期保留。",
        "常见提问：存储的键和值是什么关系？→ 以键值对的方式存取，key 唯一标识一项数据，value 是对应的内容。",
    ],
    "ch08.4.dynamic_a11y": [
        "核心知识点：动态插入内容后要把焦点移到新区域，并给状态提示容器设置 aria-live 为 polite。",
        "核心知识点：表单控件用 label 的 for 关联；可点击元素用 button 而不是 div，保证键盘可操作。",
        "常见提问：屏幕阅读器怎么知道内容更新了？→ 给状态区域设置 aria-live=\"polite\"。",
        "常见提问：键盘能不能操作我的页面？→ 检查焦点顺序、可见焦点样式，避免用 div 代替按钮。",
        "常见提问：怎么让读屏软件播报结果？→ 给结果容器设置 aria-live='polite'。",
        "常见提问：表单提示怎么和输入框关联？→ 用 label 的 for 指向控件 id。",
    ],
    "ch09.1.responsive_basics": [
        "核心知识点：视口声明 meta viewport 加 width=device-width 与 initial-scale=1，是移动端适配的前提。",
        "核心知识点：流式布局用百分比、max-width 与弹性图片 img 设置 max-width: 100% 与 height: auto。",
        "常见提问：手机屏幕自适应怎么写？→ 先加 viewport meta，再用 max-width: 100% 防止图片撑破容器。",
        "常见提问：为什么手机上页面被放大？→ 缺少 viewport meta 或使用了固定 px 宽度。",
        "常见提问：视频能自适应吗？→ video { max-width: 100%; height: auto; }。",
        "常见提问：为什么手机上字太大？→ 用 rem、em 相对单位或媒体查询，而不是固定 px。",
        "常见提问：meta viewport 怎么写？→ 在 head 里写 <meta name='viewport' content='width=device-width, initial-scale=1'>。",
        "常见提问：手机上有横向滚动条怎么办？→ 检查固定宽度的元素，改用 max-width、百分比宽度或弹性布局。",
        "常见提问：屏幕变小怎么换布局？→ 用媒体查询在断点处切换布局方式。",
    ],
    "ch09.2.media_queries": [
        "核心知识点：媒体查询写作 @media (max-width: 600px) { ... }，按视口宽度套用不同样式。",
        "核心知识点：移动优先写法常用 min-width，断点应来自内容需要而不是照搬设备型号。",
        "常见提问：@media 媒体查询怎么写？→ @media (max-width: 768px) { .nav { flex-direction: column; } }。",
        "常见提问：为什么媒体查询不生效？→ 括号或冒号写法错误，或者视口宽度没有达到断点。",
        "常见提问：怎么针对平板写样式？→ @media (min-width: 768px) and (max-width: 1024px) { ... }。",
        "常见提问：断点该怎么定？→ 按内容什么时候开始挤为准，而不是照抄设备型号。",
    ],
    "ch09.3.bootstrap": [
        "核心知识点：本地固定版本 Bootstrap 提供 container 容器、row 与 col 栅格以及按钮、表单等样式。",
        "核心知识点：栅格共 12 列，col-md-6 表示中等及以上宽度占 6 列，与原生 Flex、Grid 写法可对照理解。",
        "常见提问：用框架还是手写？→ 教学阶段先手写理解原理，再用框架提高效率。",
        "易错点：第三方压缩库是只读受保护文件，不要改写其内容。",
        "常见提问：bootstrap 怎么用？→ 引入本地 bootstrap.min.css 后使用 container、row、col 类。",
        "常见提问：栅格怎么分列？→ row 里放 col，col-md-6 表示中等及以上占 6 列（栅格共 12 列）。",
    ],
    "ch10.1.positioning_columns": [
        "核心知识点：建站先确定目标受众与内容定位，再规划栏目结构与页面数量，最后决定导航结构。",
        "核心知识点：多页面站点保持导航一致，每个栏目至少有一个可达页面，文件名体现栏目层级。",
        "常见提问：一个站点该做几个页面？→ 按栏目划分，先做首页与核心栏目页，再逐步扩展。",
        "常见提问：导航栏要放几个入口？→ 只保留核心栏目，避免超过一行。",
        "常见提问：文件名怎么起？→ 用栏目名加序号，站点首页固定为 index.html。",
    ],
    "ch10.2.content_assets": [
        "核心知识点：素材必须确认授权并记录来源与许可信息，无授权素材要替换或明确标注 unknown。",
        "核心知识点：媒体文件按类型放入 images、audio、video 目录，页面中使用相对路径引用。",
        "常见提问：图片能直接用网上的吗？→ 必须确认授权并注明来源，没有授权就不能发布。",
        "常见提问：图片和视频放在哪？→ 放在 images、video 目录，页面里用相对路径引用。",
        "常见提问：素材授权要注意什么？→ 记录来源与许可，没有授权就不要发布。",
    ],
    "ch10.3.design_release_check": [
        "核心知识点：发布前检查清单：链接可达无断链、图片有 alt、标题层级正确、编码 UTF-8、index.html 存在、无敏感信息。",
        "核心知识点：CSS 中的 url() 引用同样要确认目标文件真实存在，否则会留下断链。",
        "常见提问：发布前要检查什么？→ 按清单逐项过一遍：结构、链接、素材、可访问性、敏感信息。",
        "常见提问：怎么检查有没有断链？→ 逐个核对 href 与 src 指向的文件是否存在。",
        "常见提问：发布前要看什么？→ 结构、链接、素材授权、可访问性、敏感信息与编码。",
    ],
    "ch10.4.collaboration": [
        "核心知识点：用 Git 或系统快照做版本管理与回退，提交信息写清改动意图与影响范围。",
        "核心知识点：静态发布只需输出目录包含 index.html 与全部资源，即可部署到任意静态服务器。",
        "常见提问：改坏了怎么回退？→ 使用快照或版本回退到上一个可用版本，再重新修改。",
        "常见提问：怎么提交一次改动？→ git add 之后 git commit，提交信息写清改了什么。",
        "常见提问：怎么发布到服务器？→ 导出静态站点目录后上传到静态服务器即可。",
    ],
    "ch10.5.ai_collaboration": [
        "核心知识点：多角色协作顺序为环境勘察 → 语义结构 → 视觉样式 → 布局 → 动效 → 逻辑 → DOM → 交互 → 响应式 → 发布检查。",
        "核心知识点：AI 产出必须通过策略校验与人工确认后才能落地，每一处改动都要能说明理由。",
        "常见提问：AI 写的代码能直接用吗？→ 需要按检查清单复核，必要时与手写版本对比后再采纳。",
        "常见提问：AI 生成的代码怎么验收？→ 逐项对照章节检查清单，并说明采纳或不采纳的理由。",
        "常见提问：要不要完全照抄 AI 的方案？→ 保留自己的判断，把 AI 当作可核对的建议。",
    ],
    "ch02.4_1.images": [
        "核心知识点：图片用 img 标签，必须写 alt 替代文本，src 写相对路径。",
        "常见提问：图片写不出来怎么办？→ 依次检查 src 路径是否与文件真实位置一致、文件名大小写是否一致、图片是否放在页面同级目录或子目录里。",
        "常见提问：图片 alt 该怎么写？→ 用一句话描述图片内容，不要写 picture、image 这类没有信息量的词。",
        "常见提问：图片太大把版面撑破了怎么办？→ 给图片设置 max-width: 100%，或直接写 width 属性控制显示宽度。",
    ],
    "ch02.6.tables": [
        "核心知识点：表格用 table 标签，表格行用 tr，单元格用 td 或 th，表头单元格用 th 并配 scope 属性。",
        "常见提问：表格怎么写？→ table 里面放 tr，tr 里面放 td 或 th，th 表示表头单元格。",
        "常见提问：单元格怎么合并？→ 用 colspan 合并列、用 rowspan 合并行。",
        "常见提问：表格边框怎么显示？→ 给 table 设置 border，并用 border-collapse: collapse 合并相邻边框。",
    ],
}


def _write_teaching_sources(dest: Path) -> list[dict[str, Any]]:
    """为第 3–10 章生成内置教学提要来源，并把对应单元升级为 partial。

    返回新增的来源清单，供调用方并入 manifest["sources"]。
    """
    sources: list[dict[str, Any]] = []
    for chapter_id in [f"ch{index:02d}" for index in range(1, 11)]:
        knowledge_dir = dest / "knowledge"
        if not knowledge_dir.is_dir():
            continue
        unit_paths = sorted(
            (path for path in knowledge_dir.glob(f"{chapter_id}*.json")),
            key=lambda path: path.name,
        )
        if not unit_paths:
            continue
        chapter_path = dest / "chapters" / f"{chapter_id}.json"
        chapter_title = ""
        if chapter_path.is_file():
            chapter_title = json.loads(chapter_path.read_text(encoding="utf-8")).get("title", "")
        lines: list[str] = [
            f"# {chapter_title} · 内置教学提要（AI 辅助知识库补充）",
            "",
            "> 本章教材正文尚未导入正式课程包；以下内容为 AI 辅助教学提要，仅用于检索与答疑，不替代教材正文，也不作为成绩评定依据。",
            "",
            "## 本章项目实践",
        ]
        assignments_dir = dest / "assignments"
        if assignments_dir.is_dir():
            for assignment_path in sorted(assignments_dir.glob("*/assignment.json")):
                try:
                    assignment = json.loads(assignment_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if assignment.get("chapter_id") != chapter_id:
                    continue
                lines.append(f"- {assignment.get('id','')} {assignment.get('title','')}")
        lines.append("")
        entries: list[tuple[str, int, int]] = []
        for unit_path in unit_paths:
            data = json.loads(unit_path.read_text(encoding="utf-8"))
            unit_id = str(data.get("id") or "")
            body = OUTLINE_TEACHING.get(unit_id)
            if not body:
                continue
            start = len(lines) + 1
            lines.append(f"## {data.get('title', unit_id)}")
            for item in body:
                lines.append(f"- {item}")
            lines.append("")
            entries.append((unit_id, start, len(lines)))
        if not entries:
            continue
        # 已有教材正文的章节（ch01/ch02）只追加检索提要来源，不改变其 material_state
        digest_only = all(
            json.loads(path.read_text(encoding="utf-8")).get("material_state") == "available"
            for path in unit_paths
            if json.loads(path.read_text(encoding="utf-8")).get("id") in OUTLINE_TEACHING
        )
        source_id = f"builtin.{chapter_id}.digest" if digest_only else f"builtin.{chapter_id}"
        rel_path = f"sources/{source_id}.md"
        target = dest / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        for unit_id, start, end in entries:
            unit_path = dest / "knowledge" / f"{unit_id}.json"
            data = json.loads(unit_path.read_text(encoding="utf-8"))
            refs = [
                ref for ref in (data.get("source_refs") or [])
                if ref.get("source_id") != source_id
            ]
            refs.append(
                {
                    "source_id": source_id,
                    "locator": {"kind": "lines", "start": start, "end": end},
                }
            )
            items = OUTLINE_TEACHING[unit_id]
            core = [item for item in items if item.startswith("核心知识点")][:2]
            ask = [item for item in items if item.startswith("常见提问")][:1]
            digest = "；".join([*core, *ask]) or "；".join(items[:2])
            data["source_refs"] = refs
            if data.get("material_state") == "outline_only":
                data["material_state"] = "partial"
                data["summary"] = f"教材正文尚未导入课程包，本单元提供内置 AI 辅助教学提要：{digest}。"
            _write_json(unit_path, data)
        if chapter_path.is_file() and not digest_only:
            chapter = json.loads(chapter_path.read_text(encoding="utf-8"))
            chapter["material_state"] = "partial"
            _write_json(chapter_path, chapter)
        sources.append(
            {
                "id": source_id,
                "title": f"{chapter_title} · 内置教学提要",
                "format": "markdown",
                "path": rel_path,
                "material_state": "partial",
                "origin": "builtin",
                "license_note": "AI 辅助教学提要（内置生成，不替代教材正文）",
            }
        )
    return sources


def _starters_signature() -> str:
    """起始素材目录指纹：文件清单、大小与修改时间。

    起始素材由运行时实时扫描，但 `protected_files` 是包构建期写入数据库的快照；
    把目录指纹并入课程版本，可让新增的媒体或第三方压缩库触发换版并重建保护集。
    """
    root = resolve_starters_root()
    if root is None:
        return ""
    parts: list[str] = []
    try:
        for item in sorted(root.rglob("*")):
            if not item.is_file():
                continue
            stat = item.stat()
            parts.append(f"{item.relative_to(root).as_posix()}:{stat.st_size}:{stat.st_mtime_ns}")
    except OSError:
        return ""
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def builtin_content_fingerprint() -> str:
    """内置知识库内容指纹：章节策略、教材原稿清单或教学提要任一变化，指纹随之改变。

    指纹参与课程版本号，因此既有工作区的 SQLite 库在内容更新后会自动安装新版本
    并重建策略、单元状态与 FTS5 索引，不再被旧缓存锁死。
    """
    parts = [BUILTIN_COURSE_BASE_VERSION]
    source = resolve_source_package()
    if source is not None:
        manifest_file = source / "manifest.json"
        try:
            parts.append(hashlib.sha256(manifest_file.read_bytes()).hexdigest())
        except OSError:
            pass
    for chapter in ("ch01", "ch02", "ch03", "ch04", "ch05"):
        parts.append(json.dumps(p4_policy_for(chapter, include_electives=False), sort_keys=True, ensure_ascii=False))
    for chapter in ("ch06", "ch07", "ch08", "ch09"):
        parts.append(json.dumps(p5_policy_for(chapter, include_electives=False), sort_keys=True, ensure_ascii=False))
    parts.append(json.dumps(p6_policy_for("ch10", include_electives=False), sort_keys=True, ensure_ascii=False))
    parts.append(json.dumps(OUTLINE_TEACHING, sort_keys=True, ensure_ascii=False))
    parts.append(_starters_signature())
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]


# 版本号必须匹配课程包契约 ^[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9.-]+)?$，指纹以点号后缀并入。
# 实际赋值放在模块末尾（需要 resolve_starters_root 已定义）。


# ====================================================================== 内置知识库构建与自动装配
def _synthesize_fallback_package(dest: Path) -> None:
    """当独立打包环境中未携带 courses/frontend/package 原稿目录时，生成完整合法的 10 章 13 项目数据包。"""
    dest.mkdir(parents=True, exist_ok=True)
    source_path = dest / "sources" / "builtin-outline.md"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    outline_lines = ["# Web前端开发技术（第1–10章）AI 辅助知识库大纲\n"]
    for item in CHAPTER_AI_SECTIONS:
        sec = item["ai_section"]
        outline_lines.append(f"## {item['title']}\n- AI小节：{sec['title']}\n- 核心方法：{sec['method']}\n")
        for obj in sec["objectives"]:
            outline_lines.append(f"  - {obj}\n")
    source_path.write_text("".join(outline_lines), encoding="utf-8")

    # 知识单元：每章至少1个单元，覆盖所有 p4/p5/p6 策略引用的 knowledge_ids
    chapter_knowledge: dict[str, list[tuple[str, str, str]]] = {
        "ch01": [
            ("ch01.intro.media_literacy", "第1章导论与媒介素养总述", "网页构成与媒介素养基础"),
            ("ch01.1_1.web_elements", "1.1 网页构成（网页元素）", "文字、图片、音视频、超链接等网页元素"),
            ("ch01.1_2.web_composition", "1.1.2 网页构成方式", "结构/表现/行为/资源四层"),
            ("ch01.2_1.web_concepts", "1.2.1 Web基础概念", "WWW、URI/URL、HTTP/HTTPS"),
            ("ch01.2_2.addressing_dns", "1.2.2 网络寻址与域名解析", "IP、域名、DNS"),
            ("ch01.2_3.static_vs_dynamic", "1.2.3 静态与动态网页", "静态网页与动态网页差异"),
            ("ch01.2_4.web_workflow", "1.2.4 Web工作原理", "B/S架构与请求响应流程"),
            ("ch01.3.ecosystem", "1.3 现代前端开发生态", "核心语言与工具链生态"),
            ("ch01.4_1.editors_browsers", "1.4.1 编辑器与浏览器", "编辑器与实时预览浏览器"),
            ("ch01.4_2_and_1_6.git_archive", "1.4.2 & 1.6 版本管理与学习档案", "Git 与本地快照回退"),
            ("ch01.5.human_ai_collab", "1.5 人机协作基本功", "背景/任务/约束/输出四要素与核验底线"),
            ("ch01.p01_practice.minimal_page", "项目一最小网页结构", "李白简介最小页面结构"),
        ],
        "ch02": [
            ("ch02.1_1.tags_and_dom", "2.1.1 HTML标签及解析", "双标签与单标签解析"),
            ("ch02.1_2_to_4.history_engines_standards", "2.1.2-2.1.4 HTML简史与标准", "Web标准与渲染引擎"),
            ("ch02.2_1_to_2.structure_and_syntax", "2.2.1-2.2.2 文档基本结构与规范", "doctype与HTML语法规范"),
            ("ch02.2_3.head_metadata", "2.2.3 文档头部与元数据", "title与meta"),
            ("ch02.3_1.containers_id_class", "2.3.1 块级与内联容器", "div、span、id、class"),
            ("ch02.3_2.text_and_entities", "2.3.2 文本标签与实体", "标题段落列表与字符实体"),
            ("ch02.3_3.semantic_tags", "2.3.3 语义化标签", "header/nav/main/section/article/footer"),
            ("ch02.4_1.images", "2.4.1 图像", "img与alt替代文本"),
            ("ch02.4_2.audio_video", "2.4.2 音频与视频", "audio、video、source"),
            ("ch02.4_3.iframe", "2.4.3 内嵌框架", "iframe基础"),
            ("ch02.5.hyperlinks", "2.5 超链接", "相对路径、锚点与target"),
            ("ch02.6.tables", "2.6 表格", "table/thead/tbody/th/td可访问性"),
            ("ch02.7_1_to_3.forms_controls_a11y", "2.7.1-2.7.3 表单与可访问性", "form/label/fieldset/legend"),
            ("ch02.7_4.browser_apis_extension", "2.7.4 浏览器存储拓展", "浏览器扩展接口概览"),
        ],
        "ch03": [
            ("ch03.1.css_overview", "3.1 CSS概述", "样式与结构分离优势"),
            ("ch03.2.creation_and_selectors", "3.2-3.3 CSS创建与基础选择器", "外部样式表与标签/类/ID选择器"),
            ("ch03.3.typography_color", "3.4-3.6 字体文本与颜色背景", "font/text/color/background规范"),
            ("ch03.4.box_display_cascade", "3.7-3.10 边框显示类型与层叠优先级", "border/display/层叠优先级"),
        ],
        "ch04": [
            ("ch04.1.box_model", "4.1 盒模型", "content/padding/border/margin 与 border-box"),
            ("ch04.2.float_position", "4.2 浮动与定位", "float/clear 与 relative/absolute"),
            ("ch04.3.flex", "4.3 Flex布局", "主轴交叉轴弹性排版"),
            ("ch04.4.grid", "4.4 Grid布局", "二维网格行列划分"),
            ("ch04.5.layout_case", "4.5 布局综合案例", "方案比较与窄窗口溢出防治"),
        ],
        "ch05": [
            ("ch05.1.filter_blend", "5.1 滤镜与混合模式", "filter与mix-blend-mode"),
            ("ch05.2.transition", "5.2 过渡", "transition状态平滑切换"),
            ("ch05.3.animation", "5.3 动画", "@keyframes关键帧动画"),
            ("ch05.4.transform", "5.4 变形", "2D与3D变换"),
            ("ch05.5.new_features", "5.5 CSS特效新进展", "现代动效选学特性与减动效保护"),
        ],
        "ch06": [
            ("ch06.1.js_role_intro", "6.1 JS角色与引入", "脚本引入与调试基础"),
            ("ch06.2.variables_types", "6.2 变量数据类型与运算符", "基础类型与运算"),
            ("ch06.3.flow_control", "6.3 流程控制", "分支与循环"),
            ("ch06.4.functions_scope", "6.4 函数与作用域", "纯函数封装与参数边界"),
            ("ch06.5.array_object", "6.5 数组与对象", "数组遍历统计与对象结构"),
        ],
        "ch07": [
            ("ch07.1.dom_tree", "7.1 DOM树与节点定位", "querySelector安全定位"),
            ("ch07.2.read_modify", "7.2 读取与修改页面内容", "textContent/classList/setAttribute"),
            ("ch07.3.create_insert_remove", "7.3 创建插入与删除节点", "createElement与安全节点操作"),
        ],
        "ch08": [
            ("ch08.1.events", "8.1 事件监听与响应", "addEventListener与事件委托"),
            ("ch08.2.data_model", "8.2 状态数据模型", "以数据驱动UI更新"),
            ("ch08.3.localstorage_state", "8.3 本地持久化状态", "localStorage JSON读写"),
            ("ch08.4.dynamic_a11y", "8.4 动态更新可访问性", "焦点与aria-live状态提示"),
        ],
        "ch09": [
            ("ch09.1.responsive_basics", "9.1 响应式设计基础", "视口meta与流式媒体"),
            ("ch09.2.media_queries", "9.2 媒体查询", "依据内容断点编写@media"),
            ("ch09.3.bootstrap", "9.3 Bootstrap框架速览", "本地固定栅格与原生媒体查询对比"),
        ],
        "ch10": [
            ("ch10.1.positioning_columns", "10.1-10.2 站点定位与栏目规划", "多页面信息架构"),
            ("ch10.2.content_assets", "10.3 内容收集与素材准备", "素材来源与许可管理"),
            ("ch10.3.design_release_check", "10.4 发布前全站检查", "断链与敏感信息扫描"),
            ("ch10.4.collaboration", "10.5 协同开发与发布", "静态导出与发布回退"),
            ("ch10.5.ai_collaboration", "10.6 人机协作网站构建", "多角色协同与质量把关"),
        ],
    }

    assignment_defs = [
        ("P01", "ch01", "项目一 创建网页及发布——李白简介", ["ch01.5.human_ai_collab"], ["index.html"], [{"id": "p01.image_path", "prompt": "为“李白简介”的配图选择路径写法并说明理由", "kind": "choice", "options": ["相对路径 images/libai.jpg", "站点根相对路径 /images/libai.jpg"]}, {"id": "p01.heading_level", "prompt": "说明你为人物姓名与简介段落选择的标题层级及理由", "kind": "text"}]),
        ("P02", "ch02", "项目二 李白代表作品页——文本结构、作品导航与多媒体呈现", ["ch02.3_3.semantic_tags"], ["index.html"], [{"id": "p02.landmark_choice", "prompt": "为页头、主目录、主体区块与页脚选择语义标签并说明理由", "kind": "choice", "options": ["header/main/section/footer", "全部使用 div"]}, {"id": "p02.anchor_map", "prompt": "列出子目录锚点与区块 id 的对应关系", "kind": "text"}]),
        ("P03", "ch02", "项目三 古诗词调查问卷（1）——表单", ["ch02.7_1_to_3.forms_controls_a11y"], ["index.html"], [{"id": "p03.field_groups", "prompt": "说明问卷题目的字段分组方案（fieldset/legend）", "kind": "text"}, {"id": "p03.input_types", "prompt": "为“喜欢的诗人”多选题选择控件类型", "kind": "choice", "options": ["checkbox 多选", "radio 单选"]}]),
        ("P04", "ch03", "项目四 杜甫个人成就页面（1）——字体、文本、颜色与背景", ["ch03.3.typography_color"], ["index.html", "style.css"], [{"id": "p04.type_scale", "prompt": "说明标题与正文的字体、字号层级选择理由", "kind": "text"}, {"id": "p04.palette", "prompt": "选择页面配色方案", "kind": "choice", "options": ["单色深浅搭配", "互补色强调"]}]),
        ("P05", "ch03", "项目五 李白代表作品页面（2）——选择器、优先级、表格与边框", ["ch03.4.box_display_cascade"], ["index.html", "style.css"], [{"id": "p05.priority", "prompt": "解释一次选择器优先级冲突及你的解决方式", "kind": "text"}]),
        ("P06", "ch04", "项目六 李白个人生平（2）——浮动+定位布局", ["ch04.2.float_position"], ["index.html", "style.css"], [{"id": "p06.column_ratio", "prompt": "选择左右栏比例并说明理由", "kind": "choice", "options": ["固定像素宽度", "百分比宽度"]}, {"id": "p06.collapse_fix", "prompt": "说明你选择的浮动塌陷解决方案", "kind": "text"}]),
        ("P07", "ch04", "项目七 杜甫个人成就页面（2）——布局综合", ["ch04.5.layout_case"], ["index.html", "style.css"], [{"id": "p07.layout_choice", "prompt": "在浮动、Flex 与 Grid 中说明本项目选型理由", "kind": "text"}]),
        ("P08", "ch05", "项目八 唐代诗人首页——CSS特效", ["ch05.4.transform"], ["index.html", "style.css"], [{"id": "p08.effect_intent", "prompt": "说明动画意图与所选过渡或动画方案", "kind": "choice", "options": ["transition 过渡", "@keyframes 动画"]}, {"id": "p08.timing", "prompt": "给出时长、缓动等节奏参数及理由", "kind": "text"}]),
        ("P09", "ch06", "项目九 诗人作品数据的读取与简单统计", ["ch06.5.array_object"], ["index.html", "app.js"], [{"id": "p09.expected_result", "prompt": "先写出预期统计结果，再说明你的实现思路", "kind": "text"}]),
        ("P10", "ch07", "项目十 唐代诗人画像——内容动态更新与可访问性", ["ch07.3.create_insert_remove"], ["index.html", "app.js"], [{"id": "p10.update_scope", "prompt": "说明本次更新涉及的节点范围", "kind": "text"}]),
        ("P11", "ch08", "项目十一 古诗词学习小工具——筛选、收藏与本地保存", ["ch08.3.localstorage_state"], ["index.html", "app.js"], [{"id": "p11.state_model", "prompt": "定义筛选与收藏的状态结构", "kind": "text"}, {"id": "p11.storage", "prompt": "选择状态保存方式", "kind": "choice", "options": ["localStorage", "仅内存变量"]}]),
        ("P12", "ch09", "项目十二 多设备诗人专题页——响应式改造与框架对照", ["ch09.2.media_queries"], ["index.html", "style.css"], [{"id": "p12.breakpoint", "prompt": "说明每个断点解决的具体阅读问题", "kind": "text"}, {"id": "p12.approach", "prompt": "选择实现路径", "kind": "choice", "options": ["原生媒体查询", "Bootstrap 栅格"]}]),
        ("P13", "ch10", "项目十三 唐代诗人专题站——整合、发布前审查与责任说明", ["ch10.5.ai_collaboration"], ["index.html", "style.css"], [{"id": "p13.columns", "prompt": "说明栏目取舍与信息架构裁剪理由", "kind": "text"}, {"id": "p13.release_version", "prompt": "选择要发布的版本", "kind": "choice", "options": ["当前快照", "回退到上一快照"]}]),
    ]

    chapter_paths: list[str] = []
    knowledge_paths: list[str] = []
    policy_paths: list[str] = []
    assignment_paths: list[str] = []

    for sec in CHAPTER_AI_SECTIONS:
        cid = sec["chapter_id"]
        k_list = chapter_knowledge[cid]
        c_path = f"chapters/{cid}.json"
        chapter_paths.append(c_path)
        _write_json(
            dest / c_path,
            {
                "schema_version": 1,
                "id": cid,
                "order": sec["order"],
                "title": sec["title"],
                "material_state": "partial",
                "knowledge_ids": [k[0] for k in k_list],
                "assignment_ids": sec["assignment_ids"],
                "source_refs": [{"source_id": "builtin.outline", "locator": {"kind": "lines", "start": 1, "end": 5}}],
            },
        )
        for uid, utitle, usummary in k_list:
            k_path = f"knowledge/{uid}.json"
            knowledge_paths.append(k_path)
            _write_json(
                dest / k_path,
                {
                    "schema_version": 1,
                    "id": uid,
                    "chapter_id": cid,
                    "title": utitle,
                    "kind": "required",
                    "prerequisites": [],
                    "material_state": "partial",
                    "source_refs": [{"source_id": "builtin.outline", "locator": {"kind": "lines", "start": 1, "end": 5}}],
                    "summary": usummary,
                },
            )
        p_path = f"policies/{cid}.json"
        policy_paths.append(p_path)
        _write_json(dest / p_path, {"schema_version": 1, "id": f"{cid}.policy", "chapter_id": cid, "role_id": sec["lead_role"], "knowledge_ids": [], "output_types": ["diagnostic_report"], "tool_ids": ["read_project"], "write_scopes": []})

    for aid, cid, atitle, prereqs, file_names, decisions in assignment_defs:
        starter_map: dict[str, str] = {}
        checks: list[dict[str, str]] = []
        for fname in file_names:
            rel_starter = f"assignments/{aid}/starter/{fname}"
            starter_map[fname] = rel_starter
            fpath = dest / rel_starter
            fpath.parent.mkdir(parents=True, exist_ok=True)
            if fname == "index.html":
                has_css = "style.css" in file_names
                link_tag = '<link rel="stylesheet" href="style.css">' if has_css else ""
                body_content = (
                    f"  <h1>{atitle}</h1>\n  <p>请在此开始项目实践。</p>"
                    if cid == "ch01"
                    else f"  <main><h1>{atitle}</h1><p>请在此开始项目实践。</p></main>"
                )
                fpath.write_text(
                    f'<!doctype html>\n<html lang="zh-CN">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width,initial-scale=1">\n  <title>{atitle}</title>\n  {link_tag}\n</head>\n<body>\n{body_content}\n</body>\n</html>\n',
                    encoding="utf-8",
                )
                checks.append({"check_id": "syntax.html_p0", "path": "index.html"})
            elif fname == "style.css":
                fpath.write_text("body { font-family: \"Microsoft YaHei\", sans-serif; color: #203f51; }\n", encoding="utf-8")
                checks.append({"check_id": "syntax.css_p0", "path": "style.css"})
            elif fname == "app.js":
                fpath.write_text("// 在此完成本章节 JavaScript 实践。\n", encoding="utf-8")
                checks.append({"check_id": "syntax.js_p0", "path": "app.js"})

        a_path = f"assignments/{aid}/assignment.json"
        assignment_paths.append(a_path)
        _write_json(
            dest / a_path,
            {
                "schema_version": 1,
                "id": aid,
                "chapter_id": cid,
                "title": atitle,
                "prerequisites": prereqs,
                "policy_ids": [f"{cid}.policy"],
                "allowed_outputs": ["design_spec", "patch_proposal", "diagnostic_report"],
                "starter_files": starter_map,
                "protected_files": [],
                "required_decisions": decisions,
                "checks": checks,
                "test_cases": [
                    {"kind": "success", "input": "按章节规范完成页面结构与功能", "expected": "通过本章节检查"},
                    {"kind": "scope_denied", "input": "越界使用后续章节能力或危险脚本", "expected": "策略阻断"},
                    {"kind": "repair", "input": "存在语法或路径错误", "expected": "诊断提示并修正"},
                ],
                "source_refs": [{"source_id": "builtin.outline", "locator": {"kind": "lines", "start": 1, "end": 5}}],
            },
        )

    _write_json(
        dest / "manifest.json",
        {
            "schema_version": 1,
            "course_id": BUILTIN_COURSE_ID,
            "course_version": BUILTIN_COURSE_VERSION,
            "title": BUILTIN_COURSE_TITLE,
            "content_kind": "textbook_draft",
            "disclaimer": "内置前端智能体辅助知识库（自动装配）。",
            "license_note": "仅限本地教学辅助",
            "chapters": chapter_paths,
            "knowledge": knowledge_paths,
            "policies": policy_paths,
            "assignments": assignment_paths,
            "sources": [
                {
                    "id": "builtin.outline",
                    "title": "第1–10章 AI 辅助知识大纲",
                    "format": "markdown",
                    "path": "sources/builtin-outline.md",
                    "material_state": "partial",
                    "origin": "builtin",
                    "license_note": "本地教学内置大纲",
                }
            ],
            "file_hashes": {},
        },
    )


def resolve_starters_root() -> Path | None:
    """按源码目录、可执行文件旁资源与当前工作目录依次查找 P01–P13 初始项目文件夹。"""
    candidates = [
        STARTERS_ROOT,
        Path(sys.executable).resolve().parent / "starters",
        Path(sys.executable).resolve().parent.parent / "starters",
        Path.cwd() / "courses" / "starters",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


MEDIA_PROTECTED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".mp3", ".wav", ".mp4", ".woff2"}


def _protected_starter_files(starter_files) -> list[str]:
    """返回需要只读保护的起始文件：媒体素材与第三方压缩库。"""
    protected: set[str] = set()
    for name in starter_files or ():
        text = str(name)
        base = text.rsplit("/", 1)[-1].lower()
        if Path(text).suffix.lower() in MEDIA_PROTECTED_EXT or ".min." in base:
            protected.add(text)
    return sorted(protected)


def _starter_entry_html(pages: list[str], assignment_id: str) -> str:
    """生成缺失 index.html 的项目入口页（只使用第 1 章即已开放的最小标签集）。"""
    items = "\n".join(f'    <li><a href="{page}">{page}</a></li>' for page in pages)
    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        f"  <title>项目起始页（{assignment_id}）</title>\n"
        "</head>\n"
        "<body>\n"
        f"  <h1>项目起始页（{assignment_id}）</h1>\n"
        "  <p>请从下面的起始材料文件开始本项目的实践，并按章节要求补全页面。</p>\n"
        "  <ul>\n"
        f"{items}\n"
        "  </ul>\n"
        "</body>\n"
        "</html>\n"
    )


def _scan_starter_dir(starters_root: Path | None, assignment_id: str) -> dict[str, bytes]:
    """实时递归扫描指定项目（P01–P13）初始文件夹内的合法文件，免维护 JSON 清单。"""
    if starters_root is None or not isinstance(assignment_id, str):
        return {}
    proj_dir = starters_root / assignment_id
    if not proj_dir.is_dir():
        return {}
    no_links(proj_dir)
    resolved_dir = proj_dir.resolve()
    files: dict[str, bytes] = {}
    for item in sorted(resolved_dir.rglob("*")):
        if not item.is_file() or item.is_symlink():
            continue
        rel = item.relative_to(resolved_dir).as_posix()
        parts = rel.split("/")
        if any(not part or part.startswith(".") for part in parts):
            continue
        try:
            package_path(rel)
        except Exception:
            continue
        if Path(rel).suffix.lower() not in ALLOWED_EXT:
            continue
        no_links(item)
        files[rel] = item.read_bytes()
    if not files:
        return {}
    if "index.html" not in files:
        pages = sorted(
            name for name in files
            if name.lower().endswith((".html", ".htm"))
        )
        if pages:
            files["index.html"] = _starter_entry_html(pages, assignment_id).encode("utf-8")
    if assignment_id == "P08":
        files.setdefault(REDUCED_MOTION_FILE, REDUCED_MOTION_TEMPLATE.encode("utf-8"))
        if "index.html" in files:
            html_text = files["index.html"].decode("utf-8", errors="replace")
            if REDUCED_MOTION_FILE not in html_text and "</head>" in html_text:
                files["index.html"] = html_text.replace(
                    "</head>",
                    f'  <link rel="stylesheet" href="{REDUCED_MOTION_FILE}">\n</head>',
                ).encode("utf-8")
    elif assignment_id == "P10":
        files.setdefault("bridge.js", _P10_BRIDGE_JS.encode("utf-8"))
    elif assignment_id == "P12":
        files.setdefault("vendor/bootstrap/bootstrap.min.css", _LOCAL_BOOTSTRAP_CSS.encode("utf-8"))
    return files


def _build_builtin_package(dest: Path) -> None:
    """基于教材原稿（或兜底构造器）与实时初始目录生成统一 1–10 章完整策略与 13 项目起始包。"""
    source_pkg = resolve_source_package()
    if source_pkg is not None:
        shutil.copytree(source_pkg, dest, dirs_exist_ok=True)
    else:
        _synthesize_fallback_package(dest)

    # 1. 注入第 1–10 章完整可编译策略
    for ch in ("ch01", "ch02", "ch03", "ch04", "ch05"):
        pol = p4_policy_for(ch, include_electives=False)
        if ch == "ch03":
            pol["id"] = "ch03.policy"
        _write_json(dest / "policies" / f"{ch}.json", pol)
    for ch in ("ch06", "ch07", "ch08", "ch09"):
        _write_json(dest / "policies" / f"{ch}.json", p5_policy_for(ch, include_electives=False))
    _write_json(dest / "policies" / "ch10.json", p6_policy_for("ch10", include_electives=False))

    # 2. 对齐 P01–P13 初始项目文件夹与受保护模板（仅保留 P08 reduced-motion / P10 bridge.js / P12 bootstrap）
    starters_root = resolve_starters_root()
    for idx in range(1, 14):
        aid = f"P{idx:02d}"
        a_path = dest / "assignments" / aid / "assignment.json"
        assignment = json.loads(a_path.read_text(encoding="utf-8"))
        starter_dir = dest / "assignments" / aid / "starter"
        live_starter = _scan_starter_dir(starters_root, aid)
        if live_starter:
            if starter_dir.exists():
                shutil.rmtree(starter_dir)
            starter_map: dict[str, str] = {}
            for rel, data in sorted(live_starter.items()):
                target = starter_dir.joinpath(*rel.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                starter_map[rel] = f"assignments/{aid}/starter/{rel}"
            assignment["starter_files"] = starter_map
        if aid == "P08":
            (starter_dir / REDUCED_MOTION_FILE).write_text(REDUCED_MOTION_TEMPLATE, encoding="utf-8")
            p08_index = starter_dir / "index.html"
            if p08_index.is_file():
                html_text = p08_index.read_text(encoding="utf-8")
                if REDUCED_MOTION_FILE not in html_text and "</head>" in html_text:
                    html_text = html_text.replace(
                        "</head>",
                        '  <link rel="stylesheet" href="reduced-motion.css">\n</head>',
                    )
                    p08_index.write_text(html_text, encoding="utf-8")
            assignment["starter_files"][REDUCED_MOTION_FILE] = f"assignments/P08/starter/{REDUCED_MOTION_FILE}"
            assignment["protected_files"] = [REDUCED_MOTION_FILE]
        elif aid == "P10":
            (starter_dir / "bridge.js").write_text(_P10_BRIDGE_JS, encoding="utf-8")
            assignment["starter_files"]["bridge.js"] = "assignments/P10/starter/bridge.js"
            assignment["protected_files"] = ["bridge.js"]
        elif aid == "P12":
            p12_bs = starter_dir / "vendor" / "bootstrap"
            p12_bs.mkdir(parents=True, exist_ok=True)
            (p12_bs / "bootstrap.min.css").write_text(_LOCAL_BOOTSTRAP_CSS, encoding="utf-8")
            assignment["starter_files"]["vendor/bootstrap/bootstrap.min.css"] = (
                "assignments/P12/starter/vendor/bootstrap/bootstrap.min.css"
            )
            assignment["protected_files"] = ["vendor/bootstrap/bootstrap.min.css"]
        elif aid == "P13":
            assignment["protected_files"] = []
            assignment["allowed_outputs"] = ["design_spec", "patch_proposal", "diagnostic_report", "release_bundle"]
        else:
            assignment["protected_files"] = []
        # 媒体素材与第三方压缩库一律只读保护：智能体不得改写二进制资源，也不得改写压缩库源码
        assignment["protected_files"] = sorted(
            set(assignment.get("protected_files") or [])
            | set(_protected_starter_files(assignment.get("starter_files") or {}))
        )
        starter_keys = sorted(assignment.get("starter_files") or {})
        if starter_keys:
            def _pick_starter_target(orig_path: str) -> str:
                if orig_path in assignment["starter_files"]:
                    return orig_path
                ext = Path(orig_path).suffix.lower()
                if ext in {".html", ".htm"}:
                    cands = [k for k in starter_keys if Path(k).suffix.lower() in {".html", ".htm"}]
                    for pref in ("index.html",):
                        if pref in cands:
                            return pref
                    top = [k for k in cands if "/" not in k]
                    if top:
                        return top[0]
                    if cands:
                        return cands[0]
                elif ext == ".css":
                    cands = [k for k in starter_keys if Path(k).suffix.lower() == ".css"]
                    non_vendor = [k for k in cands if not k.startswith("vendor/") and k != REDUCED_MOTION_FILE]
                    if non_vendor:
                        return non_vendor[0]
                    if cands:
                        return cands[0]
                elif ext == ".js":
                    cands = [k for k in starter_keys if Path(k).suffix.lower() == ".js"]
                    non_bridge = [k for k in cands if k != "bridge.js"]
                    if non_bridge:
                        return non_bridge[0]
                    if cands:
                        return cands[0]
                return starter_keys[0]

            updated_checks = []
            for chk in assignment.get("checks") or []:
                chk_copy = dict(chk)
                chk_copy["path"] = _pick_starter_target(str(chk_copy.get("path") or ""))
                updated_checks.append(chk_copy)
            assignment["checks"] = updated_checks
        _write_json(a_path, assignment)

    # 3. 为第 3–10 章补齐内置教学提要（outline_only → partial，建立可检索文本块）
    teaching_sources = _write_teaching_sources(dest)

    # 4. 更新 manifest 并重算全量校验哈希
    manifest_path = dest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sources"] = [*(manifest.get("sources") or []), *teaching_sources]
    manifest["course_id"] = BUILTIN_COURSE_ID
    manifest["course_version"] = BUILTIN_COURSE_VERSION
    manifest["title"] = BUILTIN_COURSE_TITLE
    manifest["content_kind"] = "textbook_draft"

    files_map: dict[str, bytes] = {}
    hashes: dict[str, str] = {}
    for file_path in sorted(p for p in dest.rglob("*") if p.is_file()):
        rel = file_path.relative_to(dest).as_posix()
        data = file_path.read_bytes()
        files_map[rel] = data
        if rel != "manifest.json":
            hashes[rel] = _sha256_bytes(data)

    manifest["file_hashes"] = hashes
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    files_map["manifest.json"] = manifest_bytes
    manifest_obj, payload = validate_package(files_map)
    return files_map, manifest_obj, payload, _sha256_bytes(manifest_bytes)


_BUILTIN_PKG_CACHE: dict[str, tuple[dict[str, bytes], Any, dict[str, Any], str]] = {}
_BUILTIN_INDEX_CACHE: dict[str, tuple[str, list[tuple], list[tuple], list[tuple], list[tuple]]] = {}
_BUILTIN_PKG_LOCK = threading.Lock()


def _builtin_cache_key() -> str:
    return f"{BUILTIN_COURSE_VERSION}|{_starters_signature()}|{resolve_starters_root()}|{resolve_source_package()}"


def _get_cached_builtin_package(key: str) -> tuple[dict[str, bytes], Any, dict[str, Any], str]:
    cached = _BUILTIN_PKG_CACHE.get(key)
    if cached is not None:
        return cached
    with _BUILTIN_PKG_LOCK:
        cached = _BUILTIN_PKG_CACHE.get(key)
        if cached is not None:
            return cached
        with tempfile.TemporaryDirectory(prefix="fla-builtin-pkg-") as tmp_dir:
            pkg_dir = Path(tmp_dir) / "pkg"
            built = _build_builtin_package(pkg_dir)
        _BUILTIN_PKG_CACHE.clear()
        _BUILTIN_INDEX_CACHE.clear()
        _BUILTIN_PKG_CACHE[key] = built
        return built


def _list_starter_names(starters_root: Path | None, assignment_id: str) -> list[str]:
    """仅列出指定项目（P01–P13）初始文件夹内的合法相对路径，避免为取文件名而整盘读取大体积媒体。"""
    if starters_root is None or not isinstance(assignment_id, str):
        return []
    proj_dir = starters_root / assignment_id
    if not proj_dir.is_dir():
        return []
    no_links(proj_dir)
    resolved_dir = proj_dir.resolve()
    names: set[str] = set()
    for item in resolved_dir.rglob("*"):
        if not item.is_file() or item.is_symlink():
            continue
        rel = item.relative_to(resolved_dir).as_posix()
        parts = rel.split("/")
        if any(not part or part.startswith(".") for part in parts):
            continue
        try:
            package_path(rel)
        except Exception:
            continue
        if Path(rel).suffix.lower() not in ALLOWED_EXT:
            continue
        no_links(item)
        names.add(rel)
    if not names:
        return []
    if "index.html" not in names and any(n.lower().endswith((".html", ".htm")) for n in names):
        names.add("index.html")
    if assignment_id == "P08":
        names.add(REDUCED_MOTION_FILE)
    elif assignment_id == "P10":
        names.add("bridge.js")
    elif assignment_id == "P12":
        names.add("vendor/bootstrap/bootstrap.min.css")
    return sorted(names)


def ensure_builtin_curriculum(work) -> dict[str, Any]:
    """静默确保内置教材知识库已安装、提取正文并完成 FTS5 索引。"""
    cache_key = _builtin_cache_key()
    row = work.db.execute(
        "SELECT installation_id FROM courses WHERE course_id=? AND course_version=?",
        (BUILTIN_COURSE_ID, BUILTIN_COURSE_VERSION),
    ).fetchone()
    if not row:
        files_map, manifest_obj, payload, manifest_hash = _get_cached_builtin_package(cache_key)
        seed_iid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"astep:builtin:{manifest_hash}"))
        installed = work.courses.install_validated_package(
            files_map,
            manifest_obj,
            payload,
            manifest_hash,
            fsync_files=False,
            installation_id=seed_iid,
        )
        installation_id = installed["installation_id"]
    else:
        installation_id = row["installation_id"]

    detail = work.courses.get({"course_id": BUILTIN_COURSE_ID, "course_version": BUILTIN_COURSE_VERSION})
    cached_index = _BUILTIN_INDEX_CACHE.get(cache_key)
    if (
        detail.get("knowledge_index_state") != "built"
        and cached_index is not None
        and cached_index[0] == installation_id
    ):
        _, ext_rows, src_chunk_rows, idx_chunk_rows, idx_fts_rows = cached_index
        try:
            work.db.execute("BEGIN IMMEDIATE")
            work.db.executemany(
                "INSERT OR IGNORE INTO source_extractions VALUES(?,?,?,?,?,?)", ext_rows
            )
            work.db.executemany(
                "INSERT OR IGNORE INTO source_chunks VALUES(?,?,?,?,?,?,?,?,?)", src_chunk_rows
            )
            work.db.executemany(
                "INSERT OR IGNORE INTO index_chunks VALUES(?,?,?,?,?,?,?)", idx_chunk_rows
            )
            work.db.executemany(
                "INSERT INTO index_fts VALUES(?,?)", idx_fts_rows
            )
            work.db.commit()
            detail = work.courses.get({"course_id": BUILTIN_COURSE_ID, "course_version": BUILTIN_COURSE_VERSION})
        except BaseException:
            work.db.rollback()
            raise

    extracted = work.courses.index.extracted(installation_id)
    extracted_any = False
    for source in detail["manifest"].get("sources", []):
        if source.get("path") and source["id"] not in extracted:
            try:
                work.courses.library.extract(
                    {
                        "course_id": BUILTIN_COURSE_ID,
                        "course_version": BUILTIN_COURSE_VERSION,
                        "source_id": source["id"],
                    }
                )
                extracted_any = True
            except Exception:
                # 单个来源提取失败不阻塞内置知识库初始化
                pass

    if detail.get("knowledge_index_state") != "built" or extracted_any:
        work.courses.index.build(
            {"course_id": BUILTIN_COURSE_ID, "course_version": BUILTIN_COURSE_VERSION}
        )

    if cache_key not in _BUILTIN_INDEX_CACHE:
        with _BUILTIN_PKG_LOCK:
            if cache_key not in _BUILTIN_INDEX_CACHE:
                ext_rows = [
                    tuple(r)
                    for r in work.db.execute(
                        "SELECT installation_id, source_id, extractor_version, source_hash, summary, created_at "
                        "FROM source_extractions WHERE installation_id=?",
                        (installation_id,),
                    ).fetchall()
                ]
                src_chunk_rows = [
                    tuple(r)
                    for r in work.db.execute(
                        "SELECT chunk_id, installation_id, source_id, extractor_version, ordinal, kind, text, locator, content_hash "
                        "FROM source_chunks WHERE installation_id=?",
                        (installation_id,),
                    ).fetchall()
                ]
                idx_chunk_rows = [
                    tuple(r)
                    for r in work.db.execute(
                        "SELECT chunk_id, installation_id, source_id, knowledge_id, title, locator, text "
                        "FROM index_chunks WHERE installation_id=?",
                        (installation_id,),
                    ).fetchall()
                ]
                idx_fts_rows = [
                    tuple(r)
                    for r in work.db.execute(
                        "SELECT f.chunk_id, f.terms FROM index_fts f "
                        "JOIN index_chunks c ON c.chunk_id = f.chunk_id WHERE c.installation_id=?",
                        (installation_id,),
                    ).fetchall()
                ]
                if idx_chunk_rows:
                    _BUILTIN_INDEX_CACHE[cache_key] = (
                        installation_id,
                        ext_rows,
                        src_chunk_rows,
                        idx_chunk_rows,
                        idx_fts_rows,
                    )

    # 教材作为 AI 辅助知识库：若内置知识库尚无进度限制，默认开放全部知识点检索视野
    has_progress = work.db.execute(
        "SELECT 1 FROM course_progress WHERE profile_id='default' AND installation_id=?",
        (installation_id,),
    ).fetchone()
    if not has_progress:
        all_unit_ids = [u["id"] for u in detail.get("knowledge", []) if isinstance(u, dict) and u.get("id")]
        if all_unit_ids:
            work.courses.index.progress_save(
                {
                    "course_id": BUILTIN_COURSE_ID,
                    "course_version": BUILTIN_COURSE_VERSION,
                    "knowledge_ids": all_unit_ids,
                    "mode": "collaborate",
                }
            )

    starters_root = resolve_starters_root()
    assignments = []
    for a in detail.get("assignments", []):
        live_starter_names = _list_starter_names(starters_root, a["id"])
        assignments.append(
            {
                "id": a["id"],
                "chapter_id": a["chapter_id"],
                "title": a["title"],
                "allowed_outputs": list(a.get("allowed_outputs") or []),
                "required_decisions": list(a.get("required_decisions") or []),
                "starter_files": live_starter_names if live_starter_names else sorted((a.get("starter_files") or {}).keys()),
                "protected_files": list(a.get("protected_files") or []),
            }
        )

    return {
        "installation_id": installation_id,
        "course_id": BUILTIN_COURSE_ID,
        "course_version": BUILTIN_COURSE_VERSION,
        "indexed": True,
        "chapters": CHAPTER_AI_SECTIONS,
        "assignments": assignments,
        "roles": ROLE_CATALOG,
    }


def _load_assignment_starter(work, assignment_id: str) -> tuple[dict[str, Any], dict[str, bytes]]:
    """读取指定项目（P01–P13）的元数据与初始模板文件字节内容。"""
    if not isinstance(assignment_id, str) or not re.fullmatch(r"P(?:0[1-9]|1[0-3])", assignment_id):
        raise Fault("INVALID_PARAMS", "assignment_id 必须是 P01–P13")
    curriculum = ensure_builtin_curriculum(work)
    installation_id = curriculum["installation_id"]

    course_row = work.db.execute(
        "SELECT store_name FROM courses WHERE installation_id=?",
        (installation_id,),
    ).fetchone()
    assign_row = work.db.execute(
        "SELECT data FROM course_assignments WHERE installation_id=? AND id=?",
        (installation_id, assignment_id),
    ).fetchone()
    if not course_row or not assign_row:
        raise Fault("ASSIGNMENT_NOT_FOUND", f"未找到项目 {assignment_id} 的初始模板")

    store_dir = (work.courses.store / course_row["store_name"]).resolve()
    no_links(store_dir)
    assignment = json.loads(assign_row["data"])
    live_bytes = _scan_starter_dir(resolve_starters_root(), assignment_id)
    if live_bytes:
        return assignment, live_bytes

    starter_files: dict[str, str] = assignment.get("starter_files") or {}
    if not starter_files:
        raise Fault("ASSIGNMENT_NOT_FOUND", f"项目 {assignment_id} 未声明初始文件")

    starter_bytes: dict[str, bytes] = {}
    for target_rel, source_rel in sorted(starter_files.items()):
        package_path(source_rel)
        src_path = store_dir.joinpath(*source_rel.split("/")).resolve()
        no_links(src_path)
        if not src_path.is_relative_to(store_dir) or not src_path.is_file():
            raise Fault("COURSE_STARTER_INVALID", f"初始文件缺失: {source_rel}")
        starter_bytes[target_rel] = src_path.read_bytes()
    return assignment, starter_bytes


def _sandbox_project_name(assignment_id: str, title: str) -> str:
    clean_title = re.sub(r'[\\/:*?"<>|]+', "-", title or "").strip(" .")
    raw = f"{assignment_id} · {clean_title}" if clean_title else f"{assignment_id} 独立沙盒"
    candidate = raw[:68].strip(" .")
    return project_name(candidate)


def _prune_empty_dirs(root: Path) -> None:
    for cur in sorted((p for p in root.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if any(part.startswith(".") for part in cur.relative_to(root).parts):
            continue
        try:
            if not any(cur.iterdir()):
                cur.rmdir()
        except OSError:
            pass


def init_assignment_starter(
    work,
    project_id: str,
    assignment_id: str,
    expected_revision: str = "",
    replace: bool = False,
) -> dict[str, Any]:
    """将指定章末项目（P01–P13）的初始模板文件写入当前项目（写前自动保存快照）。"""
    assignment, starter_bytes = _load_assignment_starter(work, assignment_id)
    _, root, before, current_rev = work.current(project_id)
    if expected_revision and expected_revision != current_rev:
        raise Fault("REVISION_CONFLICT", "载入项目模板前文件已被修改，请刷新后重试")

    changes: dict[str, bytes | None] = {}
    for target_rel, data in starter_bytes.items():
        inside(root, target_rel)
        changes[target_rel] = data
    if replace:
        for existing_rel in sorted(before):
            if existing_rel not in starter_bytes:
                inside(root, existing_rel)
                changes[existing_rel] = None

    op_id = f"starter_{assignment_id}_{uuid.uuid4().hex[:12]}"
    mutated = work.mutate(
        project_id,
        current_rev,
        changes,
        op_id,
        "curriculum.init_starter",
        {"assignment_id": assignment_id, "paths": sorted(starter_bytes), "replace": replace},
    )
    if replace:
        _prune_empty_dirs(root)
    return {
        "status": "applied",
        "assignment_id": assignment_id,
        "title": assignment.get("title", ""),
        "paths": sorted(starter_bytes),
        "protected_files": list(assignment.get("protected_files") or []),
        "revision": mutated["revision"],
        "safety_snapshot_id": mutated["safety_snapshot_id"],
    }


def _resolve_sandbox_parent(work) -> Path:
    saved = work.setting("external_tools") or {}
    custom_raw = str(saved.get("sandbox_root") or "").strip() if isinstance(saved, dict) else ""
    if custom_raw:
        candidate = selected_local(custom_raw)
        no_links(candidate)
        if not overlaps(candidate, work.data_dir):
            return candidate
    return selected_local(str(work.data_dir.parent / "sandboxes"))


def open_assignment_sandbox(
    work,
    assignment_id: str,
    reset: bool = False,
) -> dict[str, Any]:
    """为指定项目（P01–P13）创建或切换到独立沙盒目录，互不叠加。"""
    assignment, starter_bytes = _load_assignment_starter(work, assignment_id)
    sandbox_parent = _resolve_sandbox_parent(work)
    sandbox_parent.mkdir(parents=True, exist_ok=True)
    sandbox_dir = sandbox_parent / assignment_id
    no_links(sandbox_dir)
    if overlaps(sandbox_dir, work.data_dir):
        raise Fault("PATH_DENIED", "独立沙盒目录不能与应用数据重叠")

    default_entry = "index.html" if "index.html" in starter_bytes else sorted(starter_bytes)[0]
    row = work.db.execute(
        "SELECT id FROM projects WHERE root=? COLLATE NOCASE",
        (str(sandbox_dir),),
    ).fetchone()

    def _revision_of(manifest: dict[str, str]) -> str:
        encoded = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    if not row:
        if sandbox_dir.exists() and any(sandbox_dir.iterdir()):
            # 若目录残留未登记文件，先移入备份子目录或仅在空目录/重置时覆盖，避免误删。
            if not reset:
                raise Fault("ALREADY_EXISTS", f"{assignment_id} 沙盒目录已有未登记文件，请使用重置或手工打开")
            for item in list(sandbox_dir.iterdir()):
                if item.name.startswith("."):
                    continue
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        for target_rel, data in starter_bytes.items():
            inside(sandbox_dir, target_rel)
            work._replace(sandbox_dir, target_rel, data)
        manifest = work.scan(sandbox_dir)
        pid = str(uuid.uuid4())
        pname = _sandbox_project_name(assignment_id, assignment.get("title", ""))
        work.db.execute(
            "INSERT INTO projects(id,root,name,created_at,revision) VALUES(?,?,?,?,?)",
            (pid, str(sandbox_dir), pname, time.time(), _revision_of(manifest)),
        )
        work.db.commit()
        work.snapshot(pid, f"初始独立沙盒 ({assignment_id})", manifest, sandbox_dir)
        work.setting("workspace", {"project_id": pid, "path": default_entry})
        work.emit(pid, "project.created", {"project_id": pid, "assignment_id": assignment_id})
        status = "created"
    else:
        pid = row["id"]
        if not sandbox_dir.is_dir():
            sandbox_dir.mkdir(parents=True, exist_ok=True)
            for target_rel, data in starter_bytes.items():
                inside(sandbox_dir, target_rel)
                work._replace(sandbox_dir, target_rel, data)
            manifest = work.scan(sandbox_dir)
            work.db.execute("UPDATE projects SET revision=?,blocked=0 WHERE id=?", (_revision_of(manifest), pid))
            work.db.commit()
            work.snapshot(pid, f"重建独立沙盒 ({assignment_id})", manifest, sandbox_dir)
            status = "created"
        elif reset:
            _, root, before, current_rev = work.current(pid)
            changes: dict[str, bytes | None] = {}
            for target_rel, data in starter_bytes.items():
                inside(root, target_rel)
                changes[target_rel] = data
            for existing_rel in sorted(before):
                if existing_rel not in starter_bytes:
                    inside(root, existing_rel)
                    changes[existing_rel] = None
            if changes and any(
                (data is None) or (before.get(k) != hashlib.sha256(data).hexdigest())
                for k, data in changes.items()
            ):
                op_id = f"sandbox_{assignment_id}_{uuid.uuid4().hex[:12]}"
                work.mutate(
                    pid,
                    current_rev,
                    changes,
                    op_id,
                    "curriculum.open_sandbox",
                    {"assignment_id": assignment_id, "reset": True, "paths": sorted(starter_bytes)},
                )
                _prune_empty_dirs(root)
            status = "reset"
        else:
            status = "opened"
        work.setting("workspace", {"project_id": pid, "path": default_entry})
        work.emit(pid, "project.opened", {"project_id": pid, "assignment_id": assignment_id})

    return {
        "status": status,
        "assignment_id": assignment_id,
        "title": assignment.get("title", ""),
        "paths": sorted(starter_bytes),
        "protected_files": list(assignment.get("protected_files") or []),
        "project": work.files(pid),
    }


# ====================================================================== 本地回环实时预览服务
def _content_type(name: str) -> str:
    ext = Path(name).suffix.lower()
    explicit = {
        ".html": "text/html; charset=utf-8",
        ".htm": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".md": "text/markdown; charset=utf-8",
        ".woff2": "font/woff2",
        ".webp": "image/webp",
    }
    if ext in explicit:
        return explicit[ext]
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def _fast_project_fingerprint(root: Path) -> str:
    """HTTP 工作线程上无 SQLite 依赖的轻量目录指纹，用于实时热刷新轮询。"""
    parts: list[str] = []
    count = 0
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in PRIVATE)
        for fname in sorted(files):
            if fname.startswith(".") or fname.lower() in PRIVATE:
                continue
            fpath = Path(directory) / fname
            if fpath.suffix.lower() not in ALLOWED_EXT:
                continue
            try:
                st = fpath.stat()
            except OSError:
                continue
            rel = fpath.relative_to(root).as_posix()
            parts.append(f"{rel}:{st.st_mtime_ns}:{st.st_size}")
            count += 1
            if count >= 1000:
                break
        if count >= 1000:
            break
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]


def _inject_live_reload(html_bytes: bytes, project_id: str, root_path: Path | None = None) -> bytes:
    text = html_bytes
    if root_path is not None and root_path.is_dir():
        lower = text.lower()
        # 外部样式表：根目录 style.css 与 css/*.css（P04–P08、P12、P13 把样式放在 css/ 子目录）
        stylesheets: list[str] = []
        if (root_path / "style.css").is_file():
            stylesheets.append("style.css")
        css_dir = root_path / "css"
        if css_dir.is_dir():
            stylesheets.extend(
                f"css/{item.name}"
                for item in sorted(css_dir.iterdir())
                if item.is_file() and item.suffix.lower() == ".css"
            )
        links = b""
        for href in stylesheets:
            if href.encode("utf-8").lower() not in lower:
                links += f'  <link rel="stylesheet" href="{href}">\n'.encode("utf-8")
        if links:
            head_idx = lower.rfind(b"</head>")
            if head_idx >= 0:
                text = text[:head_idx] + links + text[head_idx:]
            else:
                text = links + text
            lower = text.lower()
        extra_scripts: list[bytes] = []
        lower = text.lower()
        for js_name in ("bridge.js", "app.js"):
            if (root_path / js_name).is_file() and js_name.encode("ascii") not in lower:
                extra_scripts.append(f'<script src="{js_name}"></script>'.encode("utf-8"))
        if extra_scripts:
            joined = b"".join(extra_scripts)
            body_idx = lower.rfind(b"</body>")
            if body_idx >= 0:
                text = text[:body_idx] + joined + text[body_idx:]
            else:
                text = text + joined
    script = (
        f'<script data-fla-live="1">(function(){{var r=null,u="/__fla_revision/{quote(project_id, safe="")}";'
        'function c(){fetch(u,{cache:"no-store"}).then(function(x){return x.ok?x.json():null;})'
        '.then(function(d){if(!d||!d.revision)return;if(r===null){r=d.revision;}else if(r!==d.revision){location.reload();}})'
        '.catch(function(){});}setInterval(c,700);c();})();</script>'
    ).encode("utf-8")
    idx = text.lower().rfind(b"</body>")
    if idx >= 0:
        return text[:idx] + script + text[idx:]
    return text + script


class _ProjectPreviewHost:
    """单个项目的独立 127.0.0.1:<port> 静态预览服务，确保浏览器 localStorage 按项目同源隔离。"""

    def __init__(self, project_id: str, root: Path) -> None:
        self._lock = threading.Lock()
        self.project_id = project_id
        self.root = root
        host_ref = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                return

            def do_GET(self) -> None:
                raw_path = urlsplit(self.path).path
                if raw_path.startswith("/__fla_revision/"):
                    pid = unquote(raw_path[len("/__fla_revision/") :]).strip("/")
                    if pid != host_ref.project_id:
                        self.send_error(404)
                        return
                    root_path = host_ref.get_root()
                    if not root_path.is_dir():
                        self.send_error(404)
                        return
                    rev = _fast_project_fingerprint(root_path)
                    body = json.dumps({"revision": rev}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    try:
                        self.wfile.write(body)
                    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                        pass
                    return

                if raw_path.startswith("/p/"):
                    rest = raw_path[3:]
                    if "/" in rest:
                        pid_raw, rel_raw = rest.split("/", 1)
                    else:
                        pid_raw, rel_raw = rest, ""
                    pid = unquote(pid_raw)
                    if pid != host_ref.project_id:
                        self.send_error(404)
                        return
                    rel = unquote(rel_raw).lstrip("/") or "index.html"
                    root_path = host_ref.get_root()
                    if not root_path.is_dir():
                        self.send_error(404)
                        return
                    try:
                        target = inside(root_path, rel)
                    except Fault:
                        self.send_error(403)
                        return
                    if not target.is_file():
                        self.send_error(404)
                        return
                    try:
                        data = target.read_bytes()
                    except OSError:
                        self.send_error(404)
                        return
                    ctype = _content_type(rel)
                    if Path(rel).suffix.lower() in {".html", ".htm"}:
                        data = _inject_live_reload(data, pid, root_path)
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header(
                        "Content-Security-Policy",
                        "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; "
                        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                        "media-src 'self' data: blob:; font-src 'self' data:; "
                        "connect-src 'self'; object-src 'none'; base-uri 'none'",
                    )
                    self.end_headers()
                    try:
                        self.wfile.write(data)
                    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                        pass
                    return

                self.send_error(404)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._port = int(self._httpd.server_port)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    def set_root(self, root: Path) -> None:
        with self._lock:
            self.root = root

    def get_root(self) -> Path:
        with self._lock:
            return self.root

    def close(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:
            pass


class LivePreviewServer:
    """线程安全的按项目分端口 127.0.0.1 实时静态预览管理器，不读取 SQLite。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hosts: dict[str, _ProjectPreviewHost] = {}

    def register(self, project_id: str, root: Path) -> None:
        with self._lock:
            host = self._hosts.get(project_id)
            if host is None:
                self._hosts[project_id] = _ProjectPreviewHost(project_id, root)
            else:
                host.set_root(root)

    def get_root(self, project_id: str) -> Path | None:
        with self._lock:
            host = self._hosts.get(project_id)
            return host.get_root() if host else None

    def origin_for(self, project_id: str) -> str:
        with self._lock:
            host = self._hosts.get(project_id)
            if host is None:
                raise Fault("PROJECT_NOT_FOUND", "实时预览服务尚未注册该项目")
            return host.origin

    def url_for(self, project_id: str, entry: str) -> str:
        return f"{self.origin_for(project_id)}/p/{quote(project_id, safe='')}/{quote(entry, safe='/')}"

    def close(self) -> None:
        with self._lock:
            hosts = list(self._hosts.values())
            self._hosts.clear()
        for host in hosts:
            host.close()


def _ensure_preview_server(work) -> LivePreviewServer:
    server = getattr(work, "live_preview_server", None)
    if server is None:
        server = LivePreviewServer()
        work.live_preview_server = server
    return server


def live_preview_info(work, project_id: str, entry: str = "index.html") -> dict[str, Any]:
    """返回指定项目的本地回环实时预览地址与入口文件列表。"""
    _, root, manifest, rev = work.current(project_id, allow_blocked=True)
    html_entries = [name for name in sorted(manifest) if Path(name).suffix.lower() in {".html", ".htm"}]
    chosen = entry if entry in manifest and Path(entry).suffix.lower() in {".html", ".htm"} else (
        "index.html" if "index.html" in manifest else (html_entries[0] if html_entries else "")
    )
    if not chosen:
        raise Fault("FILE_NOT_FOUND", "项目中没有可预览的 HTML 入口文件")
    inside(root, chosen)
    server = _ensure_preview_server(work)
    server.register(project_id, root)
    return {
        "project_id": project_id,
        "entry": chosen,
        "entries": html_entries,
        "origin": server.origin_for(project_id),
        "url": server.url_for(project_id, chosen),
        "revision": rev,
        "fingerprint": _fast_project_fingerprint(root),
    }


# ====================================================================== 外部编辑器、资源管理器与外置浏览器设置与启动
def _find_vscode_executable() -> str | None:
    which = shutil.which("code") or shutil.which("code.cmd")
    if which:
        return which
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe",
            Path(os.environ.get("ProgramFiles", "")) / "Microsoft VS Code" / "Code.exe",
            Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft VS Code" / "Code.exe",
        ]
        for p in candidates:
            if p.is_file():
                return str(p)
    return None


def _find_cursor_executable() -> str | None:
    which = shutil.which("cursor") or shutil.which("cursor.cmd")
    if which:
        return which
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "cursor" / "Cursor.exe",
            Path(os.environ.get("ProgramFiles", "")) / "Cursor" / "Cursor.exe",
        ]
        for p in candidates:
            if p.is_file():
                return str(p)
    return None


def _find_notepad_executable() -> str | None:
    if os.name == "nt":
        sys_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        np_path = sys_root / "System32" / "notepad.exe"
        if np_path.is_file():
            return str(np_path)
    return shutil.which("notepad.exe") or shutil.which("notepad")


def _validate_executable_path(raw: str, label: str) -> str:
    if not raw:
        return ""
    path = selected_local(raw)
    if not path.is_file():
        raise Fault("PATH_DENIED", f"{label}不存在或不是有效文件")
    if os.name == "nt" and path.suffix.lower() not in {".exe", ".cmd", ".bat"}:
        raise Fault("PATH_DENIED", f"{label}必须是可执行程序（.exe / .cmd / .bat）")
    return str(path)


def get_external_tools(work) -> dict[str, Any]:
    saved = work.setting("external_tools") or {}
    if not isinstance(saved, dict):
        saved = {}
    editor_preset = saved.get("editor_preset", "auto")
    if editor_preset not in EDITOR_PRESETS:
        editor_preset = "auto"
    preview_mode = saved.get("preview_mode", "split")
    if preview_mode not in PREVIEW_MODES:
        preview_mode = "split"
    sandbox_root = str(saved.get("sandbox_root") or "")
    return {
        "editor_preset": editor_preset,
        "editor_path": str(saved.get("editor_path") or ""),
        "preview_mode": preview_mode,
        "browser_path": str(saved.get("browser_path") or ""),
        "sandbox_root": sandbox_root,
        "effective_sandbox_root": str(_resolve_sandbox_parent(work)),
        "detected": {
            "vscode": _find_vscode_executable() or "",
            "cursor": _find_cursor_executable() or "",
            "notepad": _find_notepad_executable() or "",
        },
    }


def save_external_tools(work, params: dict[str, Any]) -> dict[str, Any]:
    editor_preset = params.get("editor_preset", "auto")
    preview_mode = params.get("preview_mode", "split")
    if editor_preset not in EDITOR_PRESETS:
        raise Fault("INVALID_PARAMS", "editor_preset 不受支持")
    if preview_mode not in PREVIEW_MODES:
        raise Fault("INVALID_PARAMS", "preview_mode 不受支持")
    editor_path = _validate_executable_path(str(params.get("editor_path") or "").strip(), "自定义编辑器路径")
    browser_path = _validate_executable_path(str(params.get("browser_path") or "").strip(), "自定义浏览器路径")
    raw_sandbox = str(params.get("sandbox_root") or "").strip()
    sandbox_root = ""
    if raw_sandbox:
        sb_path = selected_local(raw_sandbox)
        no_links(sb_path)
        if overlaps(sb_path, work.data_dir):
            raise Fault("PATH_DENIED", "沙盒存放目录不能与应用数据目录重叠")
        sandbox_root = str(sb_path)
    payload = {
        "editor_preset": editor_preset,
        "editor_path": editor_path,
        "preview_mode": preview_mode,
        "browser_path": browser_path,
        "sandbox_root": sandbox_root,
    }
    work.setting("external_tools", payload)
    return get_external_tools(work)


def _spawn_detached(argv: list[str]) -> None:
    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        if Path(argv[0]).suffix.lower() in {".cmd", ".bat"}:
            argv = ["cmd.exe", "/c", *argv]
        kwargs["creationflags"] = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
    subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **kwargs,
    )


def _resolve_editor_command(cfg: dict[str, Any], root: Path, target_file: Path | None) -> list[str]:
    preset = cfg["editor_preset"]
    custom = cfg["editor_path"]
    detected = cfg["detected"]

    if preset == "custom":
        if not custom:
            raise Fault("TOOL_NOT_CONFIGURED", "尚未设置自定义编辑器路径，请先在设置中选择编辑器程序。")
        exe = _validate_executable_path(custom, "自定义编辑器路径")
    elif preset == "vscode":
        exe = detected["vscode"]
        if not exe:
            raise Fault("TOOL_NOT_CONFIGURED", "未检测到 VS Code，请切换预设或选择自定义编辑器路径。")
    elif preset == "cursor":
        exe = detected["cursor"]
        if not exe:
            raise Fault("TOOL_NOT_CONFIGURED", "未检测到 Cursor，请切换预设或选择自定义编辑器路径。")
    elif preset == "notepad":
        exe = detected["notepad"]
        if not exe:
            raise Fault("TOOL_NOT_CONFIGURED", "未检测到系统记事本。")
    else:
        exe = detected["vscode"] or detected["cursor"] or custom or detected["notepad"]
        if not exe:
            raise Fault("TOOL_NOT_CONFIGURED", "未检测到可用编辑器，请在设置中指定自定义编辑器路径。")

    exe_name = Path(exe).stem.lower()
    if exe_name in {"code", "cursor"}:
        return [exe, str(root), str(target_file)] if target_file else [exe, str(root)]
    if target_file:
        return [exe, str(target_file)]
    return [exe, str(root)]


def open_external_tool(work, params: dict[str, Any]) -> dict[str, Any]:
    """使用系统文件资源管理器、自定义编辑器或外置浏览器打开当前项目或文件。"""
    target = str(params.get("target") or "")
    project_id = str(params.get("project_id") or "")
    rel_path = str(params.get("path") or "").strip()
    entry = str(params.get("entry") or "index.html").strip() or "index.html"
    if target not in {"explorer", "editor", "browser"}:
        raise Fault("INVALID_PARAMS", "target 必须是 explorer / editor / browser")
    if not project_id:
        raise Fault("INVALID_PARAMS", "project_id 不能为空")

    _, root = work.project(project_id, allow_blocked=True)
    target_file: Path | None = None
    if rel_path:
        target_file = inside(root, rel_path)
        if not target_file.exists():
            target_file = None

    if target == "explorer":
        if os.name == "nt":
            if target_file is not None:
                _spawn_detached(["explorer.exe", f"/select,{target_file}"])
            else:
                _spawn_detached(["explorer.exe", str(root)])
        else:
            _spawn_detached(["xdg-open", str(target_file.parent if target_file else root)])
        return {"opened": True, "target": "explorer", "path": str(target_file or root)}

    cfg = get_external_tools(work)
    if target == "editor":
        argv = _resolve_editor_command(cfg, root, target_file)
        _spawn_detached(argv)
        return {"opened": True, "target": "editor", "executable": argv[0], "path": str(target_file or root)}

    # target == "browser"
    info = live_preview_info(work, project_id, entry)
    url = info["url"]
    if cfg["preview_mode"] == "external_custom" and cfg["browser_path"]:
        browser_exe = _validate_executable_path(cfg["browser_path"], "自定义浏览器路径")
        _spawn_detached([browser_exe, url])
        return {"opened": True, "target": "browser", "url": url, "executable": browser_exe}

    opened = webbrowser.open(url)
    return {"opened": bool(opened), "target": "browser", "url": url, "executable": "system_default"}


__all__ = [
    "BUILTIN_COURSE_ID",
    "BUILTIN_COURSE_VERSION",
    "BUILTIN_COURSE_BASE_VERSION",
    "builtin_content_fingerprint",
    "CHAPTER_AI_SECTIONS",
    "CHAPTER_SECTION_MAP",
    "LivePreviewServer",
    "ROLE_CATALOG",
    "ROLE_MAP",
    "allowed_roles_for_chapter",
    "ensure_builtin_curriculum",
    "get_external_tools",
    "init_assignment_starter",
    "live_preview_info",
    "open_assignment_sandbox",
    "open_external_tool",
    "save_external_tools",
]


# 课程版本号 = 基础版本 + 内容指纹；放在模块末尾求值，确保起始素材目录指纹可用。
BUILTIN_COURSE_VERSION = f"{BUILTIN_COURSE_BASE_VERSION}.{builtin_content_fingerprint()}"
