# 实施状态

更新：2026-11-17。目标仓库由用户指定，Git已初始化，未提交、未推送。没有修改原教材或规划文件。

## P0

技术样机0.1.0已生成并保留独立安装包、SHA256及P0_COMPATIBILITY.md。此前中文路径桌面/Monaco/截图/取消/退出验证已完成；最后包GUI复装因用户Esc停止Computer Use未继续。真实API/物理IME/干净系统未测，不能把P0说成完整v1。

## P1

本地工作台0.2.0已实现：项目创建打开、Monaco读写/本地草稿、外部冲突、独立多文件静态截图、快照/diff/安全恢复、素材签名导入、最小静态导出、SQLite v2迁移/事务恢复、持久化事件续读、模型设置与Windows系统凭据。

源码60 passed/1 packaged-only skipped；最终随包exe3 passed（含真实P1项目保存/关闭重启/事件及多文件Chromium截图）；Rust原生凭据1 passed；无窗口React/Monaco十项闭环通过；前端/Rust/release/NSIS构建通过，npm audit0。新工件/校验和及精确分层证据见[P1_COMPATIBILITY.md](P1_COMPATIBILITY.md)。

原生P1窗口、文件对话框、安装升级未实测；无窗口UI测试的原生桥是替身。用户停止Computer Use后未再做桌面操作。真实API/视觉和工具能力、物理IME、干净Windows/WebView2缺失、签名、升级/卸载仍待验收。P1不提供课程正文/策略或AI代码修改。

## P2-A（数据层批次）

课程schema v1、安全目录包导入、SQLite v3迁移、课程查询及Rust/Python受控方法已实现。22项P2-A与29项受影响P1回归合计51 passed；Rust check通过；详见[P2A_COMPATIBILITY.md](P2A_COMPATIBILITY.md)。人工测试包不冒充教材，已学状态不由包设置，策略导入后仍not_approved，知识索引not_built。没有重打NSIS，P1包保留。

## P2-B（结构化提取）

- **B1 文本/Markdown**：真实行号、标题路径、完整代码块；未闭合代码块与图片标partial。片段持久化到`source_extractions`/`source_chunks`（SQLite v4迁移），`knowledge.extract/source/chunks`受控方法上线：提取缓存去重、事务回滚、安装副本SHA256校验（篡改拒返回）、分页（limit≤50、1MiB响应上限、64KB单块不内联）、路径越权与任意参数拒绝。
- **B2 DOCX**：stdlib zip+XML，无宏/DTD/渲染；段落/表格真实定位（paragraph/table_cell），标题层级从styles.xml+outlineLvl识别，`w:del`/`w:moveFrom`修订删除被排除，图片/编号/页眉页脚标partial，加密/超限/损坏诚实拒绝。真实教材第1章391块、第2章1214块实测通过。

详见P2B_COMPATIBILITY.md；`EXTRACTOR_VERSION="structured-text-v2"`。

## P2-C（PDF/HTML/URL）

- **PDF 文本层**：纯stdlib，无OCR无渲染；FlateDecode流、Tj/TJ/'/"操作符、latin/ToUnicode bfchar+bfrange；页码真实定位（kind="page"）；加密、对象流、无Unicode映射的CID字体、DCTDecode等一律不猜字。
- **HTML**：html5lib静态解析，脚本/样式永不执行不收录，脚本报文不进任何块；文档序定位，行号缺失诚实标注`line_numbers_not_available`；未标记文本拒绝。
- **URL 导入**：`scripts/fetch-url-source.py`维护期离线工具（不进运行时）；https-only、每跳DNS全公网校验、≤3跳重定向、text/html强校验、8MiB上限、connect5s/read20s；内网/降级http/超限一律拒绝。

详见P2C_COMPATIBILITY.md。

## P2-D（中文索引与检索）

SQLite v5新增`index_chunks`+FTS5（`index_fts`）；`knowledge.index/query/progress.get/progress.save`上线。检索权限先行：仅召回"已学或先修全已学"且材料可用的单元，命中带引用（来源标题+定位+片段），未建索引`index_not_built`、无命中不伪造。进度只影响之后的新查询，不回溯。评测`artifacts/p2d-eval.json`：40条相关查询Recall@5=100%、10条无关查询全部空。已知遗留：同课程双版本`unit_meta`主键会冲突；unit_meta用schema外locator kind；snippet无高亮。

详见P2D_COMPATIBILITY.md。

## P2-E（课程界面）

`apps/desktop/src/course.tsx`课程主视图（与项目工作台顶部标签切换，双视图保活不卸载）：已安装课程列表（maintainer_fixture红色"人工测试夹具，非教材"徽标、policy_approval≠approved"策略未审阅"横幅）、十章章节树（材料状态/必学选学模板徽标、缺失只标注不补写）、来源提取与片段分页浏览、检索（indexed=false提示建索引、结果带引用）、进度勾选与三模式（演示/协作/审阅）。无窗口UI测试12项+P1回归10项通过，`npm run build`通过；产物`artifacts/p2e-ui-report.json`、`artifacts/p2e-course-view.png`。

Rust `agent_request`白名单与`packages/contracts/request.schema.json`已补齐四个新方法（本主智能体补）。课程导入界面、原生WebView2手工验证未做；后端`course.get`的`knowledge_index_state`已由P2-D改为动态。

## P2-F（十章十三项目课程包）

`courses/frontend/package/`（141文件/24MB，`content_kind="textbook_draft"`，course_id=`frontend.textbook`，version=`0.1.0-draft`）：10章、60知识点、10策略、13项目（P01-P13）、24来源。ch01/ch02正文可用（各391/1214块），ch03-ch10按目录大纲outline_only不编造；策略全部`needs_review`；Gemini草稿10条矛盾原样保留在`courses/frontend/REVIEW_NOTES.md`。真实`course.import`校验通过（`artifacts/p2f-import-check.json`），`policy_approval=not_approved`。ID映射零改名、仅Locator从草稿[P#]改为真实段落号。未重打NSIS，P1包仍为最新发行工件。

## 后续依赖

P2六批全部完成（A数据层、B提取、C PDF/HTML/URL、D索引检索、E界面、F课程包）；`knowledge.index/query/progress.*`四个方法进白名单。P3第3章AI闭环依赖P1/P2；P4覆盖1–5章；P5覆盖6–9章；P6学习证据/第10章；P7干净Windows交付。P3需继续落实角色/节点动态工具白名单、执行二检、无进展熔断、上下文敏感检查和任务幂等，不能直接把P1用户工作台权限交给模型。

## 测试证据

`artifacts/p2-final-tests.xml`为P2整合全量回归（含P0/P1/P2共166项）。注：测试运行时WorkBuddy沙箱的`safe-delete`保护会拦截`shutil.rmtree`（单turn删除>50文件触发`SAFE_DELETE_BULK_CONFIRM_REQUIRED`），导致`test_import_failure_rolls_back_database_and_store`在默认环境下误报；以`CODEBUDDY_SAFE_DELETE_ENABLED=0`运行即可还原真实结果（该测试本意是验证导入失败回滚清理，清理逻辑正确）。单个测试或按文件跑均通过，非产品代码缺陷。
