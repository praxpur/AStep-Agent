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

---

*注：后续阶段（P3 AI 智能体闭环及后续章节扩展）启动时，将在此继续追加记录。*
