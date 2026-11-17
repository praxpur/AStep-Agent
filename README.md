# Frontend Learning Agent · 本地工作台

当前P1版本0.2.0：Tauri + React + TypeScript、Python + LangGraph、Monaco、SQLite、Playwright独立Chromium。可创建/打开本地项目，编辑保存、检测外部冲突、快照比较恢复、导入媒体、预览、静态导出，并安全配置兼容模型API。

没有API也能使用本地功能。课程十章十三项目与AI代码修改闭环尚未实现；当前不会伪造教材、模型、搜索、生图或部署结果。P0工件独立保留，P1使用新版本包，不覆盖用户教材。

- [P1使用说明](docs/P1_USER_GUIDE.md)
- [P1验收与已知限制](docs/P1_COMPATIBILITY.md)
- [实施状态](docs/IMPLEMENTATION_STATUS.md)
- [技术决策](docs/DECISIONS.md)
- [接口与恢复契约](docs/P1_CONTRACTS.md)
- [研发归属与分工记录](docs/ATTRIBUTION.md)
- [第三方许可](docs/THIRD_PARTY_LICENSES.md)

## 开发/构建

Windows x64，Python3.13.18、Node24.22.1、Rust1.99.1 MSVC、Visual Studio C++ Build Tools和WebView2。成品自带Python及Chromium，不要求学生安装Python/Node/Rust。WebView2为系统组件，缺失时当前安装器下载引导程序；干净离线系统留P7验证。

```powershell
uv sync --frozen
npm ci --ignore-scripts
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD/.tools/browsers"
.venv/Scripts/python.exe -m playwright install chromium
.venv/Scripts/python.exe -m pytest -q
./scripts/build-windows.ps1
```

若工具未在PATH：`build-windows.ps1 -NodeDir ... -RustBin ... -CargoHome ... -BuildTools ...` 传入已安装路径。脚本只复用工具，更新局部依赖/资源/许可证并构建。npm/uv/Cargo均有锁文件；不在聊天或仓库粘贴真实API密钥。

P1原生窗口/文件对话框/安装与真实API未实测。当前证据包括60项源码回归、Windows系统凭据单测、真实stdio重启与Chromium隔离测试，以及无窗口React/Monaco完整流程；见验收报告中各层范围。
