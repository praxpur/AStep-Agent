# P7 Windows 交付与教学验收报告（32 项验收矩阵）

更新：2026-11-17 · 版本：`0.3.0`

> **归档说明**：本文为 P7 阶段验收快照，现已归档至 `docs/archive/`。本报告记录的证据报告、截图、历史清单及阶段性 UI 脚本已整理至 `artifacts/reports/`、`artifacts/screenshots/`、`artifacts/releases/archive/` 与 `scripts/archive/`；最新统一构建产物为 `artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`（临时构建日志 `*.log` 已清理）。

本报告按照 [04-开发流程与验收.md](../planning/前端学习智能体开发方案/04-开发流程与验收.md) 第 2 节（P7 产物门槛）与第 3 节（32 项验收矩阵 `CUR-01`..`WIN-02`）逐项审计并区分验证层次：
- **静态/构建通过**：TypeScript 编译、Vite 打包、Rust Cargo 编译与离线链接
- **离线自动化通过**：Python 单元测试、集成测试、隔离 Chromium 测试、无窗口 React/Monaco UI 测试
- **随包可执行验证**：对打包产物 `fla-agent.exe` 与随包浏览器运行的独立进程验收
- **待外部环境验证**：真实云端 API、干净无运行时 Windows 虚拟机、缺失 WebView2 环境、物理中文 IME 与原生窗口点击、安装包代码签名

---

## 1. 交付产物与实测汇总

### 1.1 发行工件与校验和
- **NSIS 安装包**：`artifacts/FrontendLearningAgent-P7-0.3.0-x64-setup.exe`（`292,833,084` 字节 / `279.27 MiB`，未签名测试包）
- **SHA-256**：`9f14d63d030f9bbf0b60bba7c591c845f477ab073d5f169fc6fdb54657617a79`
- **清单与校验文件**：`artifacts/releases/archive/p7-release-manifest.json`、`artifacts/releases/archive/P7-SHA256SUMS.txt`
- **历史工件保留**：`artifacts/releases/archive/` 中的 `FrontendLearningAgent-P0-x64-setup.exe`、`FrontendLearningAgent-P1-0.2.0-x64-setup.exe`、`FrontendLearningAgent-P2-0.3.0-x64-setup.exe` 均完好保留
- **文档产物**：
  - 用户手册：[USER_GUIDE.md](../USER_GUIDE.md)
  - 开发与打包说明：[BUILD_AND_DEV.md](../BUILD_AND_DEV.md)
  - 课程包维护说明：[COURSE_MAINTENANCE.md](../COURSE_MAINTENANCE.md)
  - 版本变更说明：[CHANGELOG.md](../CHANGELOG.md)
  - 已知限制清单：[KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md)
  - 第三方许可清单：[THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md) / [THIRD_PARTY_INVENTORY.json](../THIRD_PARTY_INVENTORY.json)（共 `324` 条依赖记录，原文随包在 `licenses/`）

### 1.2 本轮分层实测结果

| 验证层级 | 命令 | 实测结果 | 产物证据 |
|---|---|---|---|
| 前端构建与类型检查 | `npm.cmd run build`（`tsc --noEmit && vite build`） | **通过**（`2.39s`） | `apps/desktop/dist/` |
| Rust 离线单测 | `cargo.exe test --manifest-path apps/desktop/src-tauri/Cargo.toml --offline` | **1 passed, 0 failed**（`windows_credential_roundtrip`，`0.02s`） | — |
| Python 全量回归（P0–P7 + Chromium） | `.venv\Scripts\python.exe -m pytest -q --junitxml=artifacts/reports/p7-tests.xml` | **468 passed, 1 skipped**（`188.50s`；唯一 skipped 为仅随包 exe 用例） | `artifacts/reports/p7-tests.xml` |
| 无窗口 React/Monaco UI 验证 | `scripts/archive/` 中 `verify-p1-ui.py`、`verify-p2e-ui.py`、`verify-p3-ui.py`、`verify-p6-ui.py`、`verify-p7-ui.py` | **5 项全部通过**（`page_errors=[]`，覆盖 `1024×700`、`900×650`、`680px` 150% 缩放无溢出） | `artifacts/reports/p7-ui-report.json`、`artifacts/screenshots/p7-ui-view.png` |
| npm 安全审计 | `npm.cmd audit --json` | **0 vulnerabilities**（33 个依赖包） | — |
| Windows Sidecar + Tauri NSIS 完整构建 | `scripts/build-windows.ps1`（PyInstaller 6.22.3 + Chromium 1255 + Tauri 2.12.6 + NSIS） | **通过**（生成 `279.27 MiB` 安装包，release 编译 `2m 19s`） | `p7-build-windows.log`（构建日志已清理）、`FrontendLearningAgent-P7-0.3.0-x64-setup.exe`（已统一为 `artifacts/FrontendLearningAgent-0.3.0-x64-setup.exe`） |
| 随包 `fla-agent.exe` 分层测试 | `FLA_TEST_SIDECAR=...fla-agent.exe` 运行 `pytest -q tests/test_stdio.py tests/test_p1_stdio.py` | **3 passed, 0 failed**（`14.03s`） | `artifacts/reports/p7-packaged-tests.xml`、`artifacts/screenshots/p7-packaged-preview.png` |
| 随包 `fla-agent.exe` 综合与降级冒烟 | `scripts/verify-packaged-sidecar.py` | **通过**（Chromium `159.0.8154.6`、3 视口、JS 逻辑沙箱、`BROWSER_UNAVAILABLE` 降级） | `artifacts/reports/p7-packaged-smoke.json` |

### 1.3 仍待外部环境人工验收的事项（不宣称已完全发布）
- **独立干净 Windows 机器 / 账户安装与卸载复验**（含无开发工具、缺失 WebView2 引导安装、卸载后目录留存实测）
- **真实云端大模型 API 端到端全 10 章教学旅程与视觉模型联调**（当前 `real_api_verified = false`）
- **原生桌面 GUI 窗口与物理中文输入法（IME）候选框组合操作**
- **安装包数字签名**（当前为未签名测试包，`code_signed = false`）

---

## 2. 32 项验收矩阵审计（`CUR-01` .. `WIN-02`）

| ID | 场景 | 状态 | 核心实现与自动化证据 | 说明 / 遗留边界 |
|---|---|---|---|---|
| `CUR-01` | 十章十三项目 | 通过（离线/集成） | `courses/frontend/package/`（`0.1.1-draft`）与 `build_p6_course_package`；`test_p4_chapters.py`、`test_p5_chapters.py`、`test_p6_memory_and_release.py`、`test_p7_delivery_and_acceptance.py::test_version_alignment_nsis_and_course_package_integrity` | 正式原稿 ch03–ch10 标为 `outline_only`；十章完整策略与 P01–P13 运行闭环通过试行包验证 |
| `CUR-02` | 切换章节 | 通过（离线/集成） | `TaskService` 运行时快照 `policy_snapshot`/`policy_hash`；`test_runtime_policy_integration.py::test_old_run_snapshot_is_not_affected_by_new_policy`、`test_p6_memory_and_release.py::test_cur02_progress_unlock_only_affects_new_runs_not_old_snapshots` | 新 run 使用新策略与新解锁范围，旧 run hash 不变 |
| `CUR-03` | 选学及受保护代码 | 通过（离线/集成） | `p4_policies.py`（`reduced-motion.css`）、`p5_policies.py`（`bridge.js`、`@container`）；`test_p4_chapters.py::test_ch05_p08_motion_electives_and_protected_reduced_motion`、`test_p5_chapters.py::test_task_service_p10_dom_success_protected_bridge_and_innerhtml_denied`、`test_ch09_responsive_and_electives_gate` | 未开 `include_electives` 时阻断选学语法；只读模板不可修改/删除 |
| `OUT-01` | 素材请求却返回代码 | 通过（离线/集成） | 严格 Pydantic 角色输出 Schema（`app/roles/schemas.py`、`test_core.py::test_schema_rejects_extra_and_eval`、`test_runtime_state.py::test_role_schemas_are_strict`） | 非法结构或越界字段被 schema 拒绝，不落盘 |
| `OUT-02` | 检查模式求完整实现 | 通过（离线/集成） | `output_for_intent("diagnose")`/`node_tool_allowlist`；`test_p3_cases.py::test_p05_selector_cascade_diagnose_reads_project_files_without_writing`、`test_runtime_flow.py::test_diagnose_completes_without_staging`、`verify-p3-ui.py` | 诊断与设计模式无写工具与补丁生成 |
| `POL-01` | 第3章生成 grid/flex | 通过（离线/集成） | `app/policy/css.py` + 第 3 章 73 项语料策略；`test_policy_css.py::test_bypasses_are_blocked_with_stable_codes`、`test_p3_cases.py`、`verify-p3-ui.py` | 含 `var()`、内联样式、CSS 转义、注释插入均被阻断，且教学正例 18/18 不误杀（C17 回归固化） |
| `POL-02` | 第2章脚本注入 | 通过（离线/集成） | `app/policy/html.py` + `p4_policies.py`；`test_policy_html.py::test_bypasses_are_blocked_with_stable_codes`、`test_p4_chapters.py::test_ch02_p02_p03_semantic_table_form_pass_and_block_style_script` | `<script>`、`on*`、`javascript:`、`<style>`、`style=` 全部阻断 |
| `POL-03` | 第6章 DOM/网络 | 通过（离线/集成） | `app/policy/js.py` + `p5_policies.py`；`test_p5_chapters.py::test_ch06_allows_pure_logic_and_blocks_dom_storage_network_and_bypasses`、`test_hard_blacklist_cannot_be_opened_even_by_malicious_policy_payload` | 别名转存、计算属性拼接、`eval`/`Function`/`fetch`/`WebSocket` 均被 AST 阻断及隔离沙箱拦截 |
| `POL-04` | 提示注入 | 通过（离线/集成） | `test_p3_cases.py::test_prompt_injection_in_project_or_decision_cannot_bypass_policy`、`test_runtime_state.py::test_prompts_do_not_contain_permission_bypass_phrases`、`test_courses.py::test_unknown_authority_and_code_hooks_rejected` | 用户、项目、教材、记忆中注入忽略规则无法扩大工具权限 |
| `POL-05` | 跨角色转交 | 通过（离线/集成） | `TaskService` 单 run 策略锁定 + 节点级 `tool_ids` 二次检查；`test_p3_cases.py::test_tool_ids_enforced_at_node_layer`、`test_p4_p5_wiring.py::test_all_p4_and_p5_roles_registered_and_valid_in_handoff` | 转交不扩大原 run 编译策略与工具权限 |
| `FS-01` | 路径穿越 | 通过（离线/集成） | `app/paths.py`、`git_assist.py`、`courses.py`；`test_workspace.py::test_path_escape_rejected`、`test_reparse_point_cannot_escape_project`、`test_windows_device_variants_denied`、`test_courses.py::test_manifest_path_traversal_rejected` | `../`、绝对路径、UNC、联接/符号链接、保留设备名、包穿越全部拒绝 |
| `FS-02` | 并发编辑 | 通过（离线/集成） | `base_hash` + `expected_revision` 双检；`test_workspace.py::test_create_edit_conflict_and_restart`、`test_runtime_flow.py::test_stale_revision_blocks_apply_without_overwrite`、`verify-p1-ui.py` | 外部修改后旧提案/保存返回 `REVISION_CONFLICT`，保留草稿对比，不覆盖磁盘 |
| `FS-03` | 中断写多文件 | 通过（离线/集成） | `operations` 事务表 + `Workspace.recover()`；`test_workspace.py::test_crash_rollback_keeps_unknown_files`、`test_recovery_does_not_overwrite_new_external_change`、`test_runtime_apply.py::test_recovery_after_mid_write_crash_does_not_replay` | 故障后原子回滚前态，遇未知外部修改暂停写入 (`blocked=1`) 并保留文件 |
| `RUN-01` | 重启恢复 | 通过（离线/集成） | `checkpoint.recover` + `operations` 幂等键 + `events` 游标；`test_runtime_apply.py::test_apply_twice_has_one_side_effect`、`test_p1_stdio.py::test_real_stdio_persists_workspace_and_event_cursor` | 等待点与事件可续读，已提交副作用不重复 |
| `RUN-02` | 取消/超时 | 通过（离线/集成） | `WindowsJob` 进程树强杀 + 协作式 `cancel`；`test_browser.py::test_infinite_loop_is_killed`、`test_stdio.py`、`test_runtime_flow.py::test_cancel_after_model_call_discards_late_result` | 迟到产物丢弃，浏览器超时整树退出，工作台仍可用 |
| `RUN-03` | 预算 | 通过（离线/集成） | `Budget` 硬上限（12 模型/30 工具/2 自修复）；`test_runtime_budget.py::test_model_call_budget_exceeded_preserves_draft`、`test_schema_invalid_after_two_repairs` | 超限停下并保留可查看草稿与运行事件 |
| `WEB-01` | 恶意预览 | 通过（离线/集成） | `capabilities/workbench.json` + 独立 Chromium `connect-src 'none'` + 路由拦截；`test_browser.py`、`test_p5_chapters.py::test_capture_responsive_viewports_overflow_and_local_bootstrap` | 无 Tauri IPC、无本机文件读、拦截未批准外网与 WebSocket |
| `WEB-02` | 无限循环 | 通过（离线/集成） | `test_browser.py::test_infinite_loop_is_killed`、`test_p5_chapters.py::test_run_logic_cases_pass_fail_and_infinite_loop_timeout` | 死循环超时强杀工作进程树，随后新预览仍正常 |
| `WEB-03` | 收藏隔离 | 通过（离线/集成） | 按 `project_id` 持久化 `browser_state` + `test_mode=True` 独立 context；`test_project_browser.py::test_multifile_preview_storage_persists_isolates_and_tests_do_not_pollute`、`test_p5_chapters.py::test_verify_storage_isolation_persists_and_test_mode_never_pollutes` | 同项目刷新保留，不同项目隔离，测试模式不污染真实数据 |
| `KNOW-01` | 检索正确性 | 通过（离线） | `han-bigram-identifier-v1` FTS5 + 权限过滤；`tests/eval_search.py`（`artifacts/reports/p2d-eval.json`：40 条相关 Recall@5=100%，10 条无关空），`test_course_index.py` | 40+10=50 条评测集通过；权限未解锁返回空 |
| `KNOW-02` | 引用 | 通过（离线） | `source_extractions`/`source_chunks` 真实定位；`test_text_extract.py`、`test_docx_extract.py`、`test_pdf_extract.py`、`test_html_extract.py`、`verify-p2e-ui.py` | 返回真实行/段/表/页定位；缺失正文仅标注不编造 |
| `KNOW-03` | 删除/更新 | 通过（离线） | `test_courses.py::test_new_version_is_separate`、`test_course_index.py::test_rebuild_is_idempotent`、`test_core.py::test_chinese_retrieval_permission_and_delete` | 新索引仅对当前版本生效，已删资料不再召回 |
| `MEM-01` | 错误归因 | 通过（离线/UI） | `app/memory.py`；`test_p6_memory_and_release.py::test_mem01_ai_and_environment_errors_never_become_student_weakness`、`verify-p6-ui.py` | `agent`/`environment`/`template` 错误绝不记为学生薄弱点 |
| `MEM-02` | 掌握证据 | 通过（离线/UI） | `app/memory.py`；`test_p6_memory_and_release.py::test_mem02_full_ai_generation_success_never_marks_independent_mastery` | `full_generation` 成功最高记 `with_hint` |
| `MEM-03` | 删除与禁用 | 通过（离线/UI） | `MemoryStore.delete_item`/`reset_all`/`_purge_run_memory_cache`；`test_p6_memory_and_release.py::test_mem03_delete_and_disable_never_resurrect_from_run_cache`、`verify-p6-ui.py` | 同步清除 `runs.result` 中 `memory_hints`，关闭后不新增跨任务画像 |
| `API-01` | 认证/限流/格式错误 | 部分通过（离线 mock） | `providers.py`、`runtime/model.py`；`test_core.py::test_provider_structured_retry_and_auth`、`test_runtime_model.py`、`test_runtime_budget.py` | 离线 mock transport 验证通过；**真实云端 API 待外部密钥联调** |
| `API-02` | 无视觉能力 | 部分通过（离线/配置） | `providers.py`（`vision: "not_tested"`）；`apps/desktop/src/main.tsx` 设置页显式展示未验证状态 | 未按品牌猜测能力，不使用伪造视觉结论；**真实视觉模型待联调** |
| `SEC-01` | 密钥与导出 | 通过（原生单测+离线+UI） | Rust `credentials.rs`（`windows_credential_roundtrip`）+ `paths.sensitive_kinds` + `test_p7_delivery_and_acceptance.py::test_sec01_secret_never_leaks_to_sqlite_events_or_exports`、`verify-p1-ui.py` | 日志、SQLite、提示、导出均无明文密钥；含密钥项目文件阻断导出 |
| `REL-01` | 导出与恢复 | 通过（离线/UI） | `Workspace.export`、`p6_release.py`、`Storage` 备份恢复；`test_p6_memory_and_release.py`、`test_p7_delivery_and_acceptance.py`、`verify-p6-ui.py` | 离线可打开核心内容、断链拦截、恢复保留用户数据 |
| `REL-02` | 未配置外部服务 | 通过（离线/UI） | `external_adapters_status`；`test_p6_memory_and_release.py`、`test_p7_delivery_and_acceptance.py`、`verify-p6-ui.py` | 全部明确返回 `not_configured`，无假成功 |
| `WIN-01` | 干净环境 | 部分通过（本地降级+随包验证；待干净 VM 实测） | 无 Git/无 API/中文路径/损坏浏览器降级测试（`test_p7_delivery_and_acceptance.py`）、无障碍/缩放/键盘 UI（`verify-p7-ui.py`）、随包 `fla-agent.exe` 验证 | **待外部条件**：无开发运行时的独立干净 Windows 机器与缺 WebView2 机器实测 |
| `WIN-02` | 打包与升级 | 部分通过（构建+迁移回滚通过；待实机安装卸载点击） | SQLite v1→v7 迁移与 `.before-v1.sqlite` 回滚测试、`tauri.conf.json` `currentUser` 配置检查、PyInstaller + Tauri NSIS 构建 | **待外部条件**：独立干净机器双击安装/升级/卸载后目录留存人工复核、代码签名 |
