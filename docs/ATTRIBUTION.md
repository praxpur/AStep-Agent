# 项目协作与研发归属记录 (Project Attribution)

本文档记录本项目（FrontendLearningAgent）各阶段的规划设计与工程实施分工：

---

## 阶段分工与研发归属

| 阶段 / 模块 | 负责模型 / 团队 | 核心产出与成果 |
|---|---|---|
| **项目设计与顶层规划** | **GPT 6 Astra** | 完成全书十章教学设计（`01-产品与十章教学设计.md`）、架构与执行安全边界（`02-架构与执行边界.md`）、数据接口/知识库/画像体系（`03-数据接口知识库与记忆.md`）、开发流程与 36 项验收矩阵（`04-开发流程与验收.md`）以及任务书编撰。 |
| **P0 技术基线** | **GPT 6 Sol** | 锁定 Tauri 2 + React + Python + Playwright Chromium 独立沙箱基线；完成 stdio 协议、单进程/工作台生命周期控制、安全退出与打包可行性验证。 |
| **P1 本地项目工作台** | **GPT 6 Sol** | 完成本地工作台 0.2.0：Monaco 编辑器集成、外部编辑冲突检测、安全快照与原子 diff/恢复、素材签名导入、SQLite v2 事务迁移、持久化事件流续读、Windows 本地系统安全凭据管理。通过 60 项源码与集成测试。 |
| **P2 课程与知识体系** | **Kimi-k3（主控）**<br>+ **4 × DeepSeek v4 Flash 1017（子智能体）** | **P2-A 至 P2-F 完整实施落地**：<br>1. **P2-A**：课程包 Schema v1（Pydantic）、目录包安全导入验签、防路径穿越/防符号链接逃逸、SQLite v3 增量迁移；<br>2. **P2-B/C**：纯标准库文本/DOCX/PDF/HTML 结构化文本层提取器（过滤 `w:del` 修订、保留真实段落/表格/行号坐标，防 XML 实体与代码执行）；<br>3. **P2-D**：基于 SQLite FTS5 的中文全文检索（`han-bigram-identifier-v1`），评测 Recall@5 达 100%，无关查询 0 泄漏；<br>4. **P2-E**：React 课程查看器界面（`course.tsx`）、Tauri Rust 桥接命令、选学/进度模式切换；<br>5. **P2-F**：全书十章十三项目课程草稿包（`courses/frontend/package/`，v0.1.0-draft），全套 165 项自动化测试全部通过。 |
| **教材深度解构与数据供给** | **Antigravity<br>(Gemini 3.8 Flash)** | 深度解析教材原稿，提取第 1–2 章有效正文并剔除修订干扰；梳理 26 个知识点、HTML/CSS 初始白名单规范；总结 10 项核心教材矛盾并形成 [REVIEW_NOTES.md](../courses/frontend/REVIEW_NOTES.md)；产出审阅草稿供 P2-F 成功导入。 |
| **P3 后端闭环与第 3 章语料** | **先期并行开发线**<br>（语料线 / 策略线 / 编排线） | 完成 `app/policy/`（`compile_policy`、CSS/HTML/JS/Patch AST 裁决）、第 3 章真实语料提取（73 项 CSS 候选属性、18 正例/12 反例、C17 矛盾裁决）、17 节点 LangGraph 编排内核（`app/runtime/`）、SQLite v6 与 `task.*` 后端方法注册。 |
| **P3 前端闭环加固 + P4/P5 并发实施 + P6 记忆与第 10 章发布** | **Antigravity<br>(Gemini 4 Hydrogen)**<br>（主控 + P4/P5 并行子智能体） | 1. **P3 前端与加固**：接入 React 任务/提案 diff/审批面板（`agent.tsx`）与课程包导入（`course.tsx`）；修复多步 `decide()` 连续流转、`load_context` 文件摘录、`policy.tool_ids` 节点级准入、`CompatibleChatClient` `native_schema=False` 与 Rust 180s 超时；补齐 P04/P05 案例与无窗口 UI 验收（`verify-p3-ui.py`）。<br>2. **P4（第 1–5 章）**：并发实现只读 Git 检测与无 Git 快照降级（`git_assist.py`）、第 1–5 章策略/选学门控与只读 `reduced-motion.css` 模板保护（`p4_policies.py`）、`environment`/`semantic`/`layout`/`motion`/`asset` 角色（`p4_roles.py`）与章节测试（`test_p4_chapters.py`）。<br>3. **P5（第 6–9 章）**：并发修复 `compiler.py` JS 大小写并升级 `policy/js.py` 分级门控与 POL-03 反绕过；实现隔离浏览器 JS 用例执行、三档视口响应式检查与 `localStorage` 隔离工具（`p5_browser_tools.py`）；实现 ch06–09 策略与 P11/P12 独立派生（`p5_policies.py`）、`p5_roles.py` 与测试（`test_p5_chapters.py`）；完成主干 RPC/前端接线与全量回归（提交 `53d7d3d`）。<br>4. **P6（记忆归因与第 10 章发布 P13）**：实现 SQLite v7 与 `memory.py`（MEM-01/02/03 归因与防复活清空）、`p6_release.py`/`p6_roles.py`（全站检查、纯静态导出与外部适配器 `not_configured`）、12 项 `memory.*`/`release.*` 接口与前端「学习记忆与发布」视图（`memory.tsx`）；全仓实测 461 passed / 1 skipped、Rust 1 passed、P1/P2-E/P3/P6 无窗口 UI 全部通过。 |

---

*注：后续进入 P7（Windows 干净环境实机安装与最终交付验收）时，将在此继续追加记录。*
