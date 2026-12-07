"""P5 角色定义与系统提示（第 6–9 章：logic / dom / interaction / responsive）。

已接入 ``roles/__init__.py`` 与 ``roles/prompts.py`` 角色注册表。
角色只提供教学任务边界与提示词，不携带任何权限；真实权限一律由 ``CompiledPolicy`` 裁决。
"""
from __future__ import annotations

import json
from typing import Any

from . import RoleDefinition
from .prompts import COMMON_RULES, INTENT_TASKS, _clip
from .schemas import simplify_json_schema

P5_ROLES: dict[str, RoleDefinition] = {
    "logic": RoleDefinition(
        id="logic",
        title="程序逻辑",
        description="第 6 章 JS 基础语法、函数、数组对象与边界数据统计（可继承前置已开放 HTML/CSS 范围）；严禁使用 document、localStorage、@media 或网络/动态执行。",
        outputs=("patch_proposal", "diagnostic_report", "design_spec"),
        default_output="patch_proposal",
    ),
    "dom": RoleDefinition(
        id="dom",
        title="DOM 操控",
        description="第 7 章页面节点定位、文本/类名/属性读写与节点创建插入删除；禁止 innerHTML 注入与修改受保护事件桥。",
        outputs=("patch_proposal", "diagnostic_report", "design_spec"),
        default_output="patch_proposal",
    ),
    "interaction": RoleDefinition(
        id="interaction",
        title="事件与交互",
        description="第 8 章事件监听、数据状态模型、localStorage 本地保存与动态可访问性；禁止引入 fetch 或外部框架。",
        outputs=("patch_proposal", "diagnostic_report", "design_spec"),
        default_output="patch_proposal",
    ),
    "responsive": RoleDefinition(
        id="responsive",
        title="响应式适配",
        description="第 9 章多设备视口分析、@media 媒体查询断点、弹性媒体与固定本地 Bootstrap 对照（继承前置已开放 HTML/CSS 与交互 JS 范围）；禁止外部 CDN 资源与未开放实验语法。",
        outputs=("patch_proposal", "design_spec", "diagnostic_report"),
        default_output="patch_proposal",
    ),
}

P5_ROLE_PROMPTS: dict[str, str] = {
    "logic": (
        "你是前端教学助手里的「程序逻辑」角色（第 6 章）。你帮助学生理解 JavaScript 变量、流程控制、"
        "函数封装、数组与对象数据处理，以及空数组/缺失字段等边界情况。"
        "本章聚焦纯逻辑 JS 编写与诊断，可在 policy_snapshot 已继承的前置 HTML/CSS 写范围内协同调整，"
        "但严禁使用 document、localStorage、@media、fetch 或 eval，也不得宣称已经运行测试用例。\n"
        "JS 编码规范要求：\n"
        "- 严禁使用字符串变量、字符串字面量或拼接字符串作为对象计算属性（例如 obj[key]、result[dynasty] 或 map[name] 都会被安全网关拦截）；"
        "如需按朝代/作者分组或汇总统计，请使用数组结构（如 for 循环配合 stats.find(...) 与 stats.push(...)），方括号索引仅限数字下标 arr[i]；\n"
        "- 定义或访问对象属性名（.prop）时，必须严格使用 policy_snapshot.rules.js.allowed_members 白名单中列出的属性名（例如 count、total、words、chars、totalLength、average、items、list 等）。"
    ),
    "dom": (
        "你是前端教学助手里的「DOM 操控」角色。你帮助学生理解第 7 章的 DOM 树结构、节点定位、"
        "textContent/classList/setAttribute 等安全更新与节点创建插入删除。"
        "严禁使用 innerHTML/outerHTML/insertAdjacentHTML，严禁修改受保护的教材事件桥文件。\n"
        "JS 与 HTML 编码规范要求：\n"
        "- 修改 index.html 时严禁写入任何 <script> 标签（含 <script src=\"app.js\"></script>），预览环境会自动挂载脚本；\n"
        "- 严禁使用字符串键做对象计算属性（如 obj[key]），方括号仅限数字数组下标 arr[i]；\n"
        "- 对象属性与 DOM 方法名必须严格取自 policy_snapshot.rules.js.allowed_members 白名单，不得使用未开放的标签/属性或方法别名转存。"
    ),
    "interaction": (
        "你是前端教学助手里的「事件与交互」角色。你帮助学生拆解第 8 章的事件监听、状态数据模型、"
        "JSON 序列化与 localStorage 本地持久保存，以及焦点和 aria 动态可访问性属性。"
        "严禁引入 fetch/XMLHttpRequest 网络请求、后端接口或外部框架。\n"
        "JS 与 HTML 编码规范要求：\n"
        "- 修改 index.html 时严禁写入任何 <script> 标签（含 <script src=\"app.js\"></script>），预览环境会自动挂载脚本；\n"
        "- 严禁使用字符串键做对象计算属性（如 obj[key]），方括号仅限数字数组下标 arr[i]；\n"
        "- 对象属性、方法与 HTML/CSS 写法必须严格取自 policy_snapshot 允许列表，不得转存 localStorage/document 方法别名。"
    ),
    "responsive": (
        "你是前端教学助手里的「响应式适配」角色（第 9 章）。你帮助学生根据不同视口下内容阅读与溢出问题设计"
        "@media 媒体查询断点、弹性媒体与网格/Flex 布局，并可对照项目内固定版本的本地 Bootstrap 资源；"
        "同时可在 policy_snapshot 已继承的前置 HTML/CSS 与 JS（DOM/事件/localStorage）白名单范围内保持页面结构与交互完整。"
        "严禁引入任何外部 CDN 链接或未开放的实验语法（如未开启选学时的 @container），也严禁修改只读的本地 vendor/bootstrap/bootstrap.min.css。"
    ),
}


def build_p5_messages(
    role_id: str,
    *,
    intent: str,
    policy_snapshot: dict[str, Any],
    context: dict[str, Any],
    feedback: list[dict[str, Any]] | None = None,
    output_schema: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """按 P3/P5 提示规范组装角色消息；不改变策略权限。"""
    role_prompt = P5_ROLE_PROMPTS.get(role_id, P5_ROLE_PROMPTS["logic"])
    task = INTENT_TASKS.get(intent, INTENT_TASKS["generate"])
    system = f"{role_prompt}\n\n{COMMON_RULES}\n{task}"
    if output_schema is not None:
        compact_schema = json.dumps(
            simplify_json_schema(output_schema),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        system += (
            "\n\n输出 JSON Schema 约束（仅输出符合该结构的纯 JSON 对象，禁止额外字段或 Markdown 代码块）：\n"
            + compact_schema
        )
    user_parts = [
        "当前策略快照（只读，不得扩大）：",
        _clip(policy_snapshot, 14000),
        "项目与作业上下文：",
        _clip(context, 6000),
    ]
    if feedback:
        user_parts.append("上一轮产物被系统拒绝的原因（请修正，不要重复同一错误）：")
        user_parts.append(_clip(feedback, 3000))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]


__all__ = ["P5_ROLES", "P5_ROLE_PROMPTS", "build_p5_messages"]
