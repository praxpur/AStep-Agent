# P1兼容性与验收报告

更新：2026-11-17，版本0.2.0。P1本地项目工作台已实现并生成新包；以下区分真实后端/原生凭据/无窗口UI/打包验证，不将它们合并称为原生桌面端到端。

## 交付

- 安装包：`artifacts/FrontendLearningAgent-P1-0.2.0-x64-setup.exe`，279.77 MiB，未签名测试包。
- SHA-256：`691308ec3380890c3bd9e7ad1daca5a76f4d3b7dea0dda4d4d6bcad1454965f6`。
- 清单：`artifacts/p1-release-manifest.json`、`artifacts/P1-SHA256SUMS.txt`。
- 用户说明：`docs/P1_USER_GUIDE.md`；接口：`docs/P1_CONTRACTS.md`。
- P0安装包、校验及原始验收报告独立保留，没有重装或覆盖P0工件。

## 实现范围与证据

| 场景 | 结果 | 验证方式 |
|---|---|---|
| 创建/打开中文项目、Monaco读写 | 通过 | 真实文件测试与无窗口React/Monaco调用真实Python工作区 |
| 外部编辑不覆盖 | 通过 | base_hash/revision双检；UI保留草稿、显示磁盘diff；实际外部文件内容不变 |
| 快照diff与恢复 | 通过 | 内容blob、恢复前安全快照、绑定项目/revision/快照hash的五分钟单次票据；重放拒绝 |
| 多文件静态预览 | 通过 | 独立Chromium读取固定HTML/CSS/JS/媒体revision，工作台只接收图片 |
| 项目存储隔离 | 通过 | 项目一刷新/重启保留、项目二为空、测试context不读取或覆盖实际收藏 |
| 素材导入/静态导出 | 通过 | 签名/体积检查、来源unknown、敏感扫描、HTML引用检查、独立新子目录及来源清单 |
| SQLite迁移/中断恢复 | 通过 | v1迁移保留数据并备份；prepared故障恢复为前态；未知外部编辑保留并暂停写入 |
| stdio事件恢复 | 通过 | 真实独立进程保存、事件推送、关闭重启后保留工作区并按旧游标续读 |
| 系统密钥保护 | 原生单测通过 | Rust直接调用Windows Credential Manager，在随机测试条目写/读/删；无回读密钥命令 |
| 模型设置UI | 无窗口闭环通过 | 原生桥为替身；密钥字段清空，测试值不进入SQLite/项目/导出；不代表真实API通过 |
| 最终随包exe | 3通过 | 真实0.2.0握手、中文、取消、退出、项目保存/重启/事件及项目多文件截图 |
| NSIS完整包 | 构建通过 | 唯一一次0.2.0 PyInstaller + Tauri release + NSIS，完整随包Python/Chromium/许可 |

源码最终回归：60 passed，1 skipped（仅需指定打包exe的分层用例）；打包层已单独运行且全部通过。Rust凭据1 passed；无窗口UI十项闭环通过，page_errors=[]；npm audit 0漏洞。

证据：`p1-tests.xml`、`p1-packaged-tests.xml`、`p1-rust-tests.log`、`p1-ui-report.json`、`p1-headless-workspace.png`、`p1-packaged-project-preview.png`、`p1-build-sidecar.log`、`p1-build-desktop.log`，均在artifacts目录。保留的真实测试项目/导出位置见p1-ui-report.json。

## 未测试与边界

- 遵照用户Esc停止Computer Use要求，P1没有启动/操作原生桌面窗口，没有安装或升级P1包；原生文件选择器及Rust到WebView事件交互只做编译/代码路径验证。无窗口UI的原生桥为替身，不能称为原生GUI实测。
- 真实模型API无密钥未联调；视觉/工具能力、物理中文IME组合、干净Windows、缺WebView2、签名/升级/卸载保留均未验收。它们不由stub或本机最小PATH替代。
- 当前管理文件类型/容量见用户说明；其他文件保留但不进入快照/导出。导出当前校验HTML引用，完整CSS深层资源与发布检查留后续阶段，外部资源不自动离线化。敏感扫描是确定性常见模式，不保证识别所有自定义秘密。
- 系统凭据保护不等于抵御同用户恶意进程，也不等于Python操作系统沙箱。未知外部修改导致事务无法安全回滚时会暂停项目写入，要求人工核对，不猜测覆盖。
- 课程正文/十章十三项目、角色编排、AI代码补丁、教学规则/学习记忆尚未实现；P2未开始。P1模型连接探测不能修改项目。

## 复现

`python -m pytest -q`；`cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml`；`npm run build`；`python scripts/verify-p1-ui.py`。完整构建使用scripts/build-windows.ps1；新依赖仅rfd/uuid等锁定的本地构建依赖，没有安装系统全局工具。第三方调查共324条，原文随包。
