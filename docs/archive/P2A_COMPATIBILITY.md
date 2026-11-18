# P2-A数据协议与安全导入验收

更新：2026-11-17。P2-A已完成可验证批次，未声称整个P2完成；没有重打NSIS或修改P1发行包。

## 已实现

- schema_version=1课程manifest、十章/knowledge unit/policy/十三项目/来源定位/独立进度schema。JSON Schema由实际Pydantic模型导出到packages/contracts/courses-v1。
- 目录包有界读取、文件清单完全匹配、SHA256、类型/真实路径/目录联接/硬链接检查、ID/成员/来源引用校验、Kahn先修环检测。
- 应用固定检查器注册表；拒绝可执行检查器/插件或未知字段。HTML/CSS/JS仅作为不可信学生初始文件，不能成为应用插件。
- SQLite增量v3，迁移前备份，保留P1项目/快照/事件。安装以事务提交，同版本相同hash幂等，不同内容冲突；故障注入回滚数据库并清理本次目录。
- course.import/list/get同步Rust与Python白名单；选择器kind=course_package沿用单次绑定票据和后端nonce二检，不接受UI直接传绝对路径。
- 人工夹具包含10章13项目，明确非教材：1项有人工正文、1项仅目录、8项缺失。选学/模板与已学状态分开，导入不设置学习进度。包内reviewed字段不授予权限，数据库始终not_approved；索引仍not_built。

## 验证

`python -m pytest tests/test_courses.py tests/test_workspace.py tests/test_p1_stdio.py -q --junitxml=artifacts/p2a-tests.xml`：**51 passed（30.56秒）**，其中22项课程导入、29项受影响P1回归。涵盖合法/重复/内容冲突/新版本、坏hash/额外文件/插件、来源缺失、先修环、跨目录/链接、伪造授权、zip不支持、两阶段故障回滚、v2项目/快照/事件迁移。

Rust `cargo check`通过（5.60秒），日志artifacts/p2a-cargo-check.log。未反复运行全P0或打安装包。首轮四个路径攻击用例曾因测试辅助函数重算清单而消除攻击项，已修正夹具后获得上述完整通过结果。

## 边界与续接

只支持目录课程包，zip课程归档未实现。源文件尚未结构化提取或建立真实检索，DOCX页码不猜测、扫描图不做OCR、缺正文不伪造。P2-B下一步先做TXT/Markdown提取与真实行号/标题/代码块定位，再独立补DOCX段落/表格。PDF/URL留P2-C。

P1包0.2.0独立保留，不含P2新增课程功能。测试用独立临时数据库；不要用旧P1发行包打开已升级到v3的开发数据库。未操作原生桌面或真实教材。
