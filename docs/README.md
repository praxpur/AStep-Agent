# astep-agent 文档索引

本目录集中维护 astep-agent（分阶约束·渐进引导：多智能体协同的前端开发智能助学环境）`v0.3.0` 的活跃技术文档与第三方许可清单。

---

## 1. 活跃核心文档（`docs/`）

| 文档 | 适用读者 | 内容摘要 |
|---|---|---|
| [LEARNING_PROFILE.md](LEARNING_PROFILE.md) | 教师、学生、开发者 | 基于提问、诊断、设计、AI 生成与审查行为的四维画像评分规则 |
| [USER_GUIDE.md](USER_GUIDE.md) | 学生、教师、体验用户 | 安装与升级保留机制、三栏 IDE 工作台、项目资源管理器与独立沙盒、实时回环预览与外部编辑器联动、内置终端与第 1 章 Git 部署、13 角色图谱与多轮协同、红蓝双栏 Diff、学习画像与第 10 章静态发布检查/导出 |
| [BUILD_AND_DEV.md](BUILD_AND_DEV.md) | 开发者、构建与测试人员 | 锁定工具链版本、仓库目录树、前端/Rust/Python 分层测试命令、无窗口 UI 验证（`verify-workbench-ui.py`）、`build-windows.ps1` 可复现打包与 RPC 白名单维护红线 |
| [ARCHITECTURE_AND_CONTRACTS.md](ARCHITECTURE_AND_CONTRACTS.md) | 架构师、核心研发、安全审计 | 进程与信任边界、11 项 Tauri IPC 命令、80 项 JSONL v1 后端方法目录、SQLite `v1`–`v10` 表结构与恢复机制、17 节点 LangGraph 编排与 AST/记忆契约 |
| [AGENT_DESIGN_AND_ARCHITECTURE.md](AGENT_DESIGN_AND_ARCHITECTURE.md) | 架构师、核心研发、项目评审与申报人员 | 基于最新代码的智能体系统专项说明：三层信任隔离、10+3 多角色与四意图、LangGraph 17 节点状态机、单调累积 AST 硬裁决引擎、模型与 FTS5 知识检索设计及现存边界 |
| [COURSE_MAINTENANCE.md](COURSE_MAINTENANCE.md) | 教研维护者、课程打包人员 | 课程包目录规范（`schema_version = 1`）、`courses/frontend/package/` 原稿与 `curriculum.py` 内置知识库装配机制、AST 策略回归测试与哈希重算流程 |
| [DECISIONS.md](DECISIONS.md) | 架构师、项目评审人员 | 关键技术决策记录：ADR-001（P0 基线）、ADR-002（P1 本地工作台）、ADR-003（P2–P7 课程/智能体/AST/记忆）、ADR-004（三栏 IDE 工作台重构与 HiDPI 自适应）、ADR-005（交互式系统终端） |
| [CHANGELOG.md](CHANGELOG.md) | 所有用户与研发人员 | 版本变更历史（`0.1.0` → `0.2.0` → `0.3.0`） |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | 验收人员、用户 | 外部干净机/WebView2/真实云端 API/物理 IME/签名等待验证事项，以及教材覆盖与技术边界诚实说明 |

---

## 2. 第三方组件许可清单

| 文件 | 内容说明 |
|---|---|
| [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) | 随构建脚本采集的 Python、npm 与 Cargo 第三方依赖许可汇总表 |
| [THIRD_PARTY_INVENTORY.json](THIRD_PARTY_INVENTORY.json) | 机器可读的第三方依赖版本与许可证元数据清单 |

---

## 3. 仓库相关索引

- [项目主页 README](../README.md)
- [网页版工作台 README](../apps/web/README.md)
- [官网展示站 README](../apps/showcase/README.md)
- [教材课程包说明](../courses/frontend/README.md)
- [构建与验收脚本说明](../scripts/README.md)
