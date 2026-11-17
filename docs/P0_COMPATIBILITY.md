# P0兼容性与交付报告

实施：2026-11-16至17；更新：2026-11-17。结论：核心技术链路已实证，可交付本地P0样机；不是十章十三项目v1。真实模型、物理输入法及干净系统状态分别记录，不能相互替代。

## 可运行产物

- 安装包：`artifacts/FrontendLearningAgent-P0-x64-setup.exe`（279.66 MiB，未签名测试包）。
- SHA-256：`5d986891f2f99cded7156ca216b264ede3a001a5d61dd2f97c4ae07efe0badc2`。
- 包含Tauri应用、PyInstaller one-folder Python3.13.18及依赖、完整匹配Chromium159.0.8154.6/v1255、许可证原文。成品不要求安装Python/Node/Rust。WebView2为系统运行组件，当前安装器在缺失时需联网下载引导程序；离线缺组件场景留P7。

## 实测分层

| 层次 | 结果 | 证据 |
|---|---|---|
| 源码回归 | 30 passed, 1 skipped | artifacts/p0-tests.xml；skip仅为需显式指定打包exe的用例 |
| 最终打包sidecar | 2 passed | artifacts/p0-final-packaged-stdio.xml |
| 中文目录已安装sidecar | 2 passed | artifacts/p0-installed-sidecar.xml；PATH只保留Windows目录，清除PYTHONHOME/PYTHONPATH |
| React/TS/Monaco生产构建 | 通过 | artifacts/build-frontend.log；本地HTML/editor workers在真实WebView2启动 |
| Rust/Tauri编译与NSIS | 通过 | artifacts/cargo-check.log、artifacts/build-desktop.log |
| 中文路径桌面链路 | 通过 | artifacts/desktop-smoke.json、desktop-chinese-path.png；真实握手、编辑中文及Windows路径文本、截图显示、取消 |
| 退出进程树 | 通过 | artifacts/process-cleanup.json；记录的12个应用/WebView2/Python/driver进程全部退出 |
| 最终安装包GUI复验 | 未重跑 | 用户按Esc停止Computer Use后不再操作桌面；已完成前一构建安装，最后重打包包含tracing禁用及开发态路径修正 |
| 真实模型API | 未联调 | 无密钥；stub结构化输出/认证失败/格式重试通过，真实标记false |
| 物理中文IME候选/组合 | 未验证 | 已验证中文文本输入；未将程序插入文本称为物理IME验收 |
| 干净Windows/无WebView2 | 未验证 | 本机最小PATH不等于干净机器；P7继续 |

浏览器正反例覆盖：独立截图、CSP/请求拦截、localStorage刷新及storage_state恢复、不同context为空、死循环超时后新预览可用。解析器覆盖正常HTML/CSS/JS及未知语法、脚本/事件、CSS转义/import/var、JS全局别名/动态属性/eval/Function和作用域混淆反例。P0规则是小型审阅子集，不是全教材白名单。

中文检索比较默认FTS5与汉字bigram，验证知识权限过滤、英文CSS标识符、删除及无答案空结果。当前只有人工夹具；P2的50题Recall@5目标尚未评测。

## 运行时体积

| 项 | 未压缩大小 |
|---|---|
| python_sidecar | 157.98 MiB |
| chromium_and_ffmpeg | 455.76 MiB |
| licenses | 2.65 MiB |
| frontend_assets | 13.82 MiB |
| desktop_executable | 11.05 MiB |

NSIS采用zlib；完整浏览器体积保留，不为缩小包改用用户日常浏览器。许可调查包含323条Python/npm/Cargo依赖记录；具体许可原文随包，源代码尚未指定公开许可证，未推送。

## 下一阶段

P1：项目选择/读写、冲突检测、快照/恢复、资源与静态导出、数据库迁移、Windows凭据。P2：正式教材导入、十章十三项目及人工审阅策略。P3：动态工具白名单、执行二检、绑定hash/revision的单次确认票据、无进展熔断、敏感信息检查、LangGraph恢复与副作用幂等及真实模型CSS闭环。未经这些实现，不把P0探针称为可自动修改项目的智能体。
