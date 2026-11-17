from pathlib import Path
import datetime,hashlib,json,shutil,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[1];art=root/"artifacts"
log=(art/"p1-build-desktop.log").read_text(encoding="utf-8-sig");assert "Finished 1 bundle" in log
source=root/"apps/desktop/src-tauri/target/release/bundle/nsis/Frontend Learning Agent_0.2.0_x64-setup.exe";target=art/"FrontendLearningAgent-P1-0.2.0-x64-setup.exe";shutil.copyfile(source,target)
def sha(path):
 h=hashlib.sha256()
 with path.open("rb") as handle:
  for block in iter(lambda:handle.read(1024*1024),b""):h.update(block)
 return h.hexdigest()
def tests(path):
 suites=list(ET.parse(path).getroot().iter("testsuite"));return {name:sum(int(s.get(name,0)) for s in suites) for name in ["tests","failures","errors","skipped"]}
unit=tests(art/"p1-tests.xml");packaged=tests(art/"p1-packaged-tests.xml");assert not unit["failures"] and not unit["errors"] and not packaged["failures"] and not packaged["errors"]
ui=json.loads((art/"p1-ui-report.json").read_text(encoding="utf-8"));assert ui["status"]=="pass"
audit=json.loads((art/"p1-npm-audit.json").read_text(encoding="utf-8-sig"));assert audit["metadata"]["vulnerabilities"]["total"]==0
inventory=json.loads((root/"docs/THIRD_PARTY_INVENTORY.json").read_text(encoding="utf-8"))
manifest={"version":"0.2.0","stage":"P1","created_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"installer":str(target),"size_bytes":target.stat().st_size,"sha256":sha(target),"source_tests":unit,"packaged_tests":packaged,"rust_credential_tests":{"passed":1},"headless_ui":"pass; actual Python files/SQLite/Chromium, native chooser/vault bridge mocked","native_gui_tested":False,"installed_p1_tested":False,"real_api_verified":False,"clean_windows_verified":False,"p0_installer_preserved":(art/"FrontendLearningAgent-P0-x64-setup.exe").exists(),"third_party_records":len(inventory),"sample_export":ui["export"]}
(art/"p1-release-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8");(art/"P1-SHA256SUMS.txt").write_text(manifest["sha256"]+"  "+target.name+"\n",encoding="utf-8")
report=f'''# P1兼容性与验收报告

更新：2026-11-17，版本0.2.0。P1本地项目工作台已实现并生成新包；以下区分真实后端/原生凭据/无窗口UI/打包验证，不将它们合并称为原生桌面端到端。

## 交付

- 安装包：`artifacts/{target.name}`，{manifest['size_bytes']/1024/1024:.2f} MiB，未签名测试包。
- SHA-256：`{manifest['sha256']}`。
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
| 最终随包exe | {packaged['tests']}通过 | 真实0.2.0握手、中文、取消、退出、项目保存/重启/事件及项目多文件截图 |
| NSIS完整包 | 构建通过 | 唯一一次0.2.0 PyInstaller + Tauri release + NSIS，完整随包Python/Chromium/许可 |

源码最终回归：{unit['tests']-unit['skipped']} passed，{unit['skipped']} skipped（仅需指定打包exe的分层用例）；打包层已单独运行且全部通过。Rust凭据1 passed；无窗口UI十项闭环通过，page_errors=[]；npm audit 0漏洞。

证据：`p1-tests.xml`、`p1-packaged-tests.xml`、`p1-rust-tests.log`、`p1-ui-report.json`、`p1-headless-workspace.png`、`p1-packaged-project-preview.png`、`p1-build-sidecar.log`、`p1-build-desktop.log`，均在artifacts目录。保留的真实测试项目/导出位置见p1-ui-report.json。

## 未测试与边界

- 遵照用户Esc停止Computer Use要求，P1没有启动/操作原生桌面窗口，没有安装或升级P1包；原生文件选择器及Rust到WebView事件交互只做编译/代码路径验证。无窗口UI的原生桥为替身，不能称为原生GUI实测。
- 真实模型API无密钥未联调；视觉/工具能力、物理中文IME组合、干净Windows、缺WebView2、签名/升级/卸载保留均未验收。它们不由stub或本机最小PATH替代。
- 当前管理文件类型/容量见用户说明；其他文件保留但不进入快照/导出。导出当前校验HTML引用，完整CSS深层资源与发布检查留后续阶段，外部资源不自动离线化。敏感扫描是确定性常见模式，不保证识别所有自定义秘密。
- 系统凭据保护不等于抵御同用户恶意进程，也不等于Python操作系统沙箱。未知外部修改导致事务无法安全回滚时会暂停项目写入，要求人工核对，不猜测覆盖。
- 课程正文/十章十三项目、角色编排、AI代码补丁、教学规则/学习记忆尚未实现；P2未开始。P1模型连接探测不能修改项目。

## 复现

`python -m pytest -q`；`cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml`；`npm run build`；`python scripts/verify-p1-ui.py`。完整构建使用scripts/build-windows.ps1；新依赖仅rfd/uuid等锁定的本地构建依赖，没有安装系统全局工具。第三方调查共{len(inventory)}条，原文随包。
'''
(root/"docs/P1_COMPATIBILITY.md").write_text(report,encoding="utf-8")
status='''# 实施状态

更新：2026-11-17。目标仓库由用户指定，Git已初始化，未提交、未推送。没有修改原教材或规划文件。

## P0

技术样机0.1.0已生成并保留独立安装包、SHA256及P0_COMPATIBILITY.md。此前中文路径桌面/Monaco/截图/取消/退出验证已完成；最后包GUI复装因用户Esc停止Computer Use未继续。真实API/物理IME/干净系统未测，不能把P0说成完整v1。

## P1

本地工作台0.2.0已实现：项目创建打开、Monaco读写/本地草稿、外部冲突、独立多文件静态截图、快照/diff/安全恢复、素材签名导入、最小静态导出、SQLite v2迁移/事务恢复、持久化事件续读、模型设置与Windows系统凭据。

源码60 passed/1 packaged-only skipped；最终随包exe3 passed（含真实P1项目保存/关闭重启/事件及多文件Chromium截图）；Rust原生凭据1 passed；无窗口React/Monaco十项闭环通过；前端/Rust/release/NSIS构建通过，npm audit0。新工件/校验和及精确分层证据见[P1_COMPATIBILITY.md](P1_COMPATIBILITY.md)。

原生P1窗口、文件对话框、安装升级未实测；无窗口UI测试的原生桥是替身。用户停止Computer Use后未再做桌面操作。真实API/视觉和工具能力、物理IME、干净Windows/WebView2缺失、签名、升级/卸载仍待验收。P1不提供课程正文/策略或AI代码修改。

## 后续依赖

P2课程/知识依赖P1，尚未开始；P3第3章AI闭环依赖P1/P2；P4覆盖1–5章；P5覆盖6–9章；P6学习证据/第10章；P7干净Windows交付。P3需继续落实角色/节点动态工具白名单、执行二检、无进展熔断、上下文敏感检查和任务幂等，不能直接把P1用户工作台权限交给模型。
'''
(root/"docs/IMPLEMENTATION_STATUS.md").write_text(status,encoding="utf-8")
print(json.dumps(manifest,ensure_ascii=False))
