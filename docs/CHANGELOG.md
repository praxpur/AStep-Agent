# 版本变更说明（Changelog）

## [0.3.0] — 2026-11-17（P2–P7 完整教学与交付候选版）

### P7 Windows 交付与验收加固
- **版本对齐与安装配置**：统一根 `package.json`、`apps/desktop/package.json`、`Cargo.toml`、`tauri.conf.json`、`pyproject.toml` 与 `system.health` 版本号为 `0.3.0`；更新桌面窗口标题与 NSIS `currentUser` 配置确认（卸载默认保留用户项目与应用数据）。
- **无障碍、键盘操作与响应式加固**：
  - 完善主视图 `role="tablist"` / `tab` / `tabpanel` 语义关联及 `ArrowLeft` / `ArrowRight` / `Home` / `End` 键盘切换；
  - 新增「跳转到当前主内容」跳过链接、弹窗 `Escape` 关闭与焦点恢复、`aria-labelledby` 与状态实时播报区（`role="status"` / `aria-live`）；
  - 为按钮、输入框、下拉框和折叠面板增加高对比 `:focus-visible` 焦点环；
  - 修复窄窗口（`1024×700`、`900×650`）及 150%+ 缩放（`680px` 有效宽度）下的网格 `min-width: 0` 与长文本换行，避免横向溢出或裁剪操作按钮。
- **降级容错与组件故障处理**：
  - `browser.py` 与 `p5_browser_tools.py` 新增 `check_browser_installation` / `ensure_browser_ready` 预检及启动异常结构化拦截，缺失或损坏 Chromium 时返回明确中文提示（`BROWSER_UNAVAILABLE`）而不泄露原始 traceback，非浏览器功能保持完全可用；
  - `storage.py` 优化迁移异常时自动关闭数据库句柄（避免 Windows 文件锁）并新增 `Database.restore_backup` 回滚方法；
  - `main.rs` 改进 sidecar 启动失败容错（记录启动错误供界面提示与重连，避免直接 panic 闪退）；
  - 抽取公共错误格式化工具 `apps/desktop/src/errors.ts` 统一友好中文报错。
- **文档与验收矩阵**：补充用户手册、开发构建说明、课程维护说明、已知限制清单及 32 项验收矩阵报告。

### P6 个性化学习记忆与第 10 章发布（已合并基线）
- SQLite v7 迁移新增 `profiles`、`learning_evidence`、`memory_candidates`、`learning_state`；
- 落地 `MEM-01`（AI/环境错误不归因给学生）、`MEM-02`（AI 完整生成最高只记 `with_hint`）、`MEM-03`（删除/清空同步抹除 `runs.result` 提示缓存防复活）；
- 实现第 10 章全站链接/外链/敏感信息/素材许可检查、静态发布导出及未配置外部适配器诚实状态（`REL-01`/`REL-02`）；
- 新增前端「学习记忆与发布」主视图（`memory.tsx`）。

### P4–P5 第 1–9 章能力与隔离浏览器工具（已合并基线）
- 实现只读 Git 辅助与无 Git 优雅降级（`git_assist.py`）；
- 覆盖第 1–5 章（`ch01`–`ch05`）与第 6–9 章（`ch06`–`ch09`）AST 策略、选学开关及只读受保护模板机制；
- 实现 JS AST 分级裁决与反绕过（`POL-03`）、隔离逻辑沙箱（`run_logic_cases`）、三档视口响应式检查（`capture_responsive`）、`localStorage` 隔离验证（`verify_storage_isolation`）与项目派生副本（`project.derive`）。

### P3 第 3 章智能体闭环与课程导入 UI（已合并基线）
- 落地 17 节点 LangGraph 编排流程、预算与协作式取消、staging 事务提交、`CompatibleChatClient` 与 SQLite v6；
- 采集第 3 章真实教材语料 73 项 CSS 候选规则并固化教材矛盾 C17 回归测试；
- 新增「教学智能体」交互面板（`agent.tsx`）与「导入课程包」界面入口。

### P2 课程与中文检索（已合并基线）
- 课程目录包 schema v1、安全目录导入与 SQLite v3/v4/v5 迁移；
- 实现 Markdown/TXT、DOCX、PDF 文本层、HTML 静态提取与汉字二元组 FTS5 权限过滤检索（Recall@5 达 100%）；
- 交付第 1–10 章教材课程包草稿（`0.1.0-draft` → `0.1.1-draft`）与前端课程主视图（`course.tsx`）。

---

## [0.2.0] — 2026-11-17（P1 本地项目工作台）
- 项目创建/打开、Monaco 读写与本地草稿、外部修改冲突检测与对比、快照 diff 与单次恢复票据、媒体签名导入、最小静态导出、SQLite v2 迁移与事务中断恢复、事件游标续读、模型设置与 Windows Credential Manager 系统凭据保护。
- 构建并保留独立安装包 `artifacts/FrontendLearningAgent-P1-0.2.0-x64-setup.exe`。

---

## [0.1.0] — 2026-11-16（P0 技术可行性样机）
- 锁定 Tauri 2 + React + TS + Monaco + Python 3.13 + LangGraph + Playwright 独立 Chromium 技术基线（ADR-001）。
- 验证 stdio JSONL v1 协议、Windows Job 进程树清理、隔离浏览器截图与基础 AST 策略可行性。
- 构建并保留独立样机包 `artifacts/FrontendLearningAgent-P0-x64-setup.exe`。
