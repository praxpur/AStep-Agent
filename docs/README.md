# astep-agent 文档索引

本目录集中维护 astep-agent（分阶约束·渐进引导：多智能体协同的前端开发智能助学环境）`v0.3.0` 的技术文档、产品设计基线、第三方许可清单与阶段归档。

---

## 1. 活跃核心文档（`docs/`）

| 文档 | 适用读者 | 内容摘要 |
|---|---|---|
| [LEARNING_PROFILE.md](LEARNING_PROFILE.md) | 教师、学生、开发者 | 基于提问、诊断、设计、AI 生成与审查行为的四维画像评分规则 |
| [USER_GUIDE.md](USER_GUIDE.md) | 学生、教师、体验用户 | 安装与升级保留机制、三栏 IDE 工作台、项目资源管理器与独立沙盒、实时回环预览与外部编辑器联动、内置终端与第 1 章 Git 部署、13 角色图谱与多轮协同、红蓝双栏 Diff、学习画像与第 10 章静态发布检查/导出 |
| [BUILD_AND_DEV.md](BUILD_AND_DEV.md) | 开发者、构建与测试人员 | 锁定工具链版本、仓库目录树、前端/Rust/Python 分层测试命令、无窗口 UI 验证（`verify-workbench-ui.py`）、`build-windows.ps1` 可复现打包与 RPC 白名单维护红线 |
| [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md) | 架构师、核心研发、安全审计 | 进程与信任边界、6 项 Tauri IPC 命令、80 项 JSONL v1 后端方法目录、SQLite `v1`–`v9` 表结构与恢复机制、17 节点 LangGraph 编排与 AST/记忆契约 |
| [AGENT_DESIGN_AND_ARCHITECTURE.md](AGENT_DESIGN_AND_ARCHITECTURE.md) | 架构师、核心研发、项目评审与申报人员 | 基于最新代码的智能体系统专项说明：三层信任隔离、10+3 多角色与四意图、LangGraph 17 节点状态机、单调累积 AST 硬裁决引擎、模型与 FTS5 知识检索设计及现存边界 |
| [COURSE_MAINTENANCE.md](COURSE_MAINTENANCE.md) | 教研维护者、课程打包人员 | 课程包目录规范（`schema_version = 1`）、`courses/frontend/package/` 原稿与 `curriculum.py` 内置知识库装配机制、AST 策略回归测试与哈希重算流程 |
| [DECISIONS.md](DECISIONS.md) | 架构师、项目评审人员 | 关键技术决策记录：ADR-001（P0 基线）、ADR-002（P1 本地工作台）、ADR-003（P2–P7 课程/智能体/AST/记忆）、ADR-004（三栏 IDE 工作台重构与 HiDPI 自适应） |
| [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) | 项目管理者、验收人员 | 各阶段完成范围、P7+ 三栏工作台重构演进与最新分层自动化验证状态 |
| [AUDIT_AND_ROADMAP.md](AUDIT_AND_ROADMAP.md) | 架构师、核心研发、教研与验收人员 | 全仓库四维只读审计明细（智能体链路、AST 策略、教学与评测、桌面端与契约漂移）及五批优先级改进路线 |
| [CHANGELOG.md](CHANGELOG.md) | 所有用户与研发人员 | 版本变更历史（`0.1.0` → `0.2.0` → `0.3.0`） |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | 验收人员、用户 | 外部干净机/WebView2/真实云端 API/物理 IME/签名等待验证事项，以及教材覆盖与技术边界诚实说明 |
| [ATTRIBUTION.md](ATTRIBUTION.md) | 项目协作方 | 各研发阶段与模块的主要贡献模型及团队归属记录 |

---

## 2. 第三方组件许可清单

| 文件 | 内容说明 |
|---|---|
| [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) | 随构建脚本采集的 Python、npm 与 Cargo 第三方依赖许可汇总表 |
| [THIRD_PARTY_INVENTORY.json](THIRD_PARTY_INVENTORY.json) | 机器可读的第三方依赖版本与许可证元数据清单 |

---

## 3. 顶层规划与设计基线（`docs/planning/`）

| 文档 | 内容说明 |
|---|---|
| [planning/前端学习智能体开发方案/README.md](planning/前端学习智能体开发方案/README.md) | 顶层规划总览、已确认决策表、范围定义与官方技术参考 |
| [planning/前端学习智能体开发方案/01-产品与十章教学设计.md](planning/前端学习智能体开发方案/01-产品与十章教学设计.md) | 面向十章十三项目的教学流程、界面目标与 AI 角色设计 |
| [planning/前端学习智能体开发方案/02-架构与执行边界.md](planning/前端学习智能体开发方案/02-架构与执行边界.md) | 进程架构、工具隔离、章节策略、状态机与预览隔离边界 |
| [planning/前端学习智能体开发方案/03-数据接口知识库与记忆.md](planning/前端学习智能体开发方案/03-数据接口知识库与记忆.md) | 数据实体、通信协议、知识库检索、学习画像与模型适配设计 |
| [planning/前端学习智能体开发方案/04-开发流程与验收.md](planning/前端学习智能体开发方案/04-开发流程与验收.md) | P0–P7 阶段依赖、交付物与 36 项验收矩阵 |
| [planning/前端学习智能体开发方案/05-给6.1-sol的任务书.md](planning/前端学习智能体开发方案/05-给6.1-sol的任务书.md) | 初始阶段执行任务书与约束基线 |
| [planning/前端学习智能体开发方案/P1-外部模型只读审查提示词.md](planning/前端学习智能体开发方案/P1-外部模型只读审查提示词.md) | P1 阶段外部模型只读审查提示词归档 |
| [planning/前端学习智能体开发方案/P2-启动与外部模型任务单.md](planning/前端学习智能体开发方案/P2-启动与外部模型任务单.md) | P2 阶段启动与外部模型审查任务单归档 |

---

## 4. 历史阶段文档归档（`docs/archive/`）

`P0`–`P7` 实施过程中的阶段兼容性报告、旧版契约、早期用户手册与阶段验收报告已统一归档至 [archive/README.md](archive/README.md)，供追溯历史变更而不与当前 `v0.3.0` 三栏工作台文档混淆：

- **统一索引**：[archive/README.md](archive/README.md)
- **P0–P1 阶段**：[P0_COMPATIBILITY.md](archive/P0_COMPATIBILITY.md)、[P1_COMPATIBILITY.md](archive/P1_COMPATIBILITY.md)、[P1_CONTRACTS.md](archive/P1_CONTRACTS.md)、[P1_USER_GUIDE.md](archive/P1_USER_GUIDE.md)
- **P2 阶段**：[P2A_COMPATIBILITY.md](archive/P2A_COMPATIBILITY.md)、[P2_COMPATIBILITY.md](archive/P2_COMPATIBILITY.md)、[P2_COURSE_FORMAT.md](archive/P2_COURSE_FORMAT.md)
- **P3–P5 阶段**：[P3_CH03_CORPUS.md](archive/P3_CH03_CORPUS.md)、[P3_CONTRACTS.md](archive/P3_CONTRACTS.md)、[P4_NOTES.md](archive/P4_NOTES.md)、[P5_NOTES.md](archive/P5_NOTES.md)
- **P7 初始验收阶段**：[P7_ACCEPTANCE_REPORT.md](archive/P7_ACCEPTANCE_REPORT.md)

---

## 5. 仓库相关索引

- [项目主页 README](../README.md)
- [教材课程包说明](../courses/frontend/README.md)
- [构建与验收脚本说明](../scripts/README.md)
- [构建与测试产物说明](../artifacts/README.md)
