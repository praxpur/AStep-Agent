# 已知限制与待外部环境验证清单

版本：`0.3.0` · 更新：2026-11-25

本文件严格区分**已通过本地自动化/离线/打包验证的能力**与**因当前环境条件限制尚未完成的外部实测项**，绝不将离线替身或开发机路径等价为真实外部环境验收。

---

## 1. 尚待外部环境完成的验收项

1. **干净独立 Windows 机器 / 账户安装与卸载实测**：
   - 本机已安装开发者环境与历史测试数据，尚未在**完全无 Python / Node / Rust / Git 的独立干净 Windows 测试机或新建隔离账户**上执行安装包双击安装、首次运行、升级与卸载后项目目录保留的人工端到端点击验收。
2. **缺失 WebView2 的纯净系统实测**：
   - 当前开发机已安装 Microsoft Edge WebView2。虽然 `tauri.conf.json` 已配置 `"webviewInstallMode": { "type": "downloadBootstrapper" }`，但尚未在无 WebView2 的离线或受限网络 Windows 系统上实测引导安装与报错体验。
3. **真实云端大模型 API 端到端教学旅程**：
   - 仓库内不包含真实云端 LLM API 密钥。`CompatibleChatClient` 的 401/429/超时/schema 修复与 17 节点任务流均已通过离线 `httpx` mock transport 与 `FakeModel` 验证；**真实云端服务上的全 10 章模型调用、多轮纠错与视觉能力（`vision`）尚未联调**，真实服务标识保持 `real_api_verified = false`。
4. **原生桌面 GUI 窗口与物理中文输入法（IME）组合实测**：
   - 统一无窗口 UI 端到端脚本 `scripts/verify-workbench-ui.py`（以及已归档在 `scripts/archive/` 的历史阶段脚本）运行在真实构建的 React/Monaco 产物与真实 Python 后端之上，但文件选择器（`rfd`）与系统凭据（`Windows Credential Manager`）在该脚本中为 IPC 测试替身；且未执行真实物理键鼠与中文输入法候选框（IME composition）的人工 GUI 点击测试（Windows Credential Manager 另有独立 Rust 原生单测通过）。
5. **安装包代码签名**：
   - 本阶段生成的 NSIS 安装包为未签名的本地/教学测试发布包，未配置 EV/组织代码签名证书；在开启严格 SmartScreen 策略的电脑上首次运行可能弹出未知发布者提示。

---

## 2. 教材与课程内容边界

1. **教材正文覆盖范围**：
   - 原始教材包 `courses/frontend/package/`（`frontend.textbook@0.1.1-draft`）已完成第 1、2 章正文与第 3 章语料实验提取，**第 3–10 章在正式教材定稿包中仍标记为 `outline_only`（仅目录大纲）**，所有策略处于 `needs_review` / `not_approved` 状态。三栏工作台运行时通过 `services/agent/app/curriculum.py`（`ensure_builtin_curriculum`）自动装配 `frontend.builtin@0.3.0-workbench` 以补齐第 1–10 章策略、13 位角色与 `P01–P13` 独立沙盒（不改写原始课程包目录）。
2. **保留未裁决的教材矛盾**：
   - 第 1–2 章草稿中的 10 条教材矛盾（[../courses/frontend/REVIEW_NOTES.md](../courses/frontend/REVIEW_NOTES.md)）及第 3 章的 20 条矛盾（[archive/P3_CH03_CORPUS.md](archive/P3_CH03_CORPUS.md)，含示例脚手架 `display: flow-root` 矛盾 C17 等）均如实保留，待教研审阅拍板，未擅自放宽或篡改规则。
3. **教学效果评估边界**：
   - 本软件仅实现技术功能验收与本地公平归因证据记录；**不包含**自动化的学习成绩评定或统计显著性教学结论。

---

## 3. 技术与产品功能限制

1. **模型接口传输协议边界（`providers.py` / `main.rs`）**：
   - 为兼顾本地代理/Ollama/LiteLLM 等本机模型网关调试，`provider_save_config` 与 `is_allowed_provider_url` 允许本机回环地址（`127.0.0.1`、`localhost`、`[::1]`）使用 `http://`（并显式关闭环境代理 `trust_env=False`）；**所有远程主机仍强制使用无内嵌凭据的 `https://`，明文远程 `http://` 一律拒绝。**
2. **终端执行边界**：
   - **交互式终端（`terminal.rs`，2026-11-19 起）**：基于 Windows ConPTY 的多标签 PowerShell / CMD，默认在项目根目录启动，但**有意不做目录沙盒、命令白名单或超时限制**（学生手动操作，需正常使用本机前端工具链，见 ADR-005），等同于以当前 Windows 用户权限运行的普通终端；仅 Windows 实现，其他平台返回不支持。尚未做真实物理键鼠/IME 人工验证，Rust 侧缺少该模块的自动化测试。
   - **受控执行（`terminal.exec` / `git_assist.py`，用于 Git 一键部署等）**：工作目录严格锁定在项目根（无活动项目时为 `<data_dir>/sandboxes`），拒绝 `..`、绝对/盘符 `cwd_rel` 与符号链接/目录联接；非交互（`powershell.exe -NoProfile -NonInteractive`，`GIT_TERMINAL_PROMPT=0`），单条命令最长 `2,000` 字符、超时 `30` 秒、输出分别截断至 `32,000` 字符。
3. **JS AST 解析覆盖范围（`esprima 4.0.1`）**：
   - 策略校验层（`services/agent/app/policy/js.py` + `services/agent/app/p5_policies.py`）已在保持源码行号的纯 Python 词法规范化器与 `_SAFE_JS_NODES` 基础上，支持常用 ES2020+ 教学与日常语法（可选链 `?.`/`?.[`/`?.(`、空值合并与逻辑赋值 `??`/`??=`/`||=`/`&&=`、数字分隔符 `1_000` 及 `async/await`），同时完整保留 POL-03 污点传播与反绕过拦截（如 `window?.fetch`、`document?.["cookie"]`、逻辑表达式拼装危险属性名等仍会被阻断）。
   - 受 `esprima 4.0.1` 解析器本身限制，ES Module（`import`/`export`）与类私有字段（`#x`）等语法仍会被判定为未知语法而阻断；同时 `services/agent/app/validators.py` 保留既有 ES2019 校验行为以兼容历史单元测试。
4. **外部扩展服务（`REL-02`）**：
   - `ImageGenerate.generate` 已通过 `services/agent/app/image_generation.py` 接入用户配置的 OpenAI 兼容网关模型列表发现（`GET /models`）与 `/images/generations` 接口：仅将生成结果保存至会话内存草稿（最多 3 份、`ImageDrafts` 不直接写盘），经 `image.chunk` 分块预览与人工确认后才通过 `image.import` 原子写入项目 `assets/` 目录并记入 `generated_asset_sources`；未配置网关或无可用生图模型时仍明确报错提示（`external_adapters_status` 依网关配置状态返回 `available_on_request` 或 `not_configured`）。
   - `AssetSearch.search`（在线素材检索）与 `Deployment.publish`（远程一键部署）仍未接通外部服务，继续如实返回 `not_configured` 并提供本地素材导入与手工发布指引。
5. **敏感信息扫描与并发/容量限制**：
   - 导出前敏感扫描采用确定性正则规则（私钥头、`sk-`、AWS Key、常见键名赋值），不保证识别所有自然语言或自定义格式秘密。
   - 项目文件限制：单文本编辑上限 256 KiB、单资源上限 25 MiB、单项目 100 MiB / 1000 文件；协议单行上限 2 MiB；任务取消为协作式（进行中的网络请求返回后丢弃结果，不会落地写入）。
   - 系统凭据保护依赖当前 Windows 用户账户隔离，不能抵御同用户权限下的恶意进程读取内存。
6. **PDF / HTML 提取边界**：
   - PDF 仅提取纯文本层（不支持扫描件 OCR、加密 PDF 或无 Unicode 映射的 CID 字体）；HTML 提取无精确源码行号。
7. **多版本课程 `unit_meta` 与测试清理说明**：
   - 检索索引表在同课程多版本并存时仍保留既有架构限制（见 [archive/P2_COMPATIBILITY.md](archive/P2_COMPATIBILITY.md)）；检索命中暂返回纯文本片段摘要而无字符级高亮标签。
   - 在部分带 `safe-delete` 保护的沙箱终端中运行全量 pytest 删除大量临时文件时，需设置 `CODEBUDDY_SAFE_DELETE_ENABLED=0` 并指定工作区外 `--basetemp` 与 `cache_dir` 以避免沙箱误拦截或残留 `.pytest-*` 临时目录。
8. **前端包体积**：Monaco 核心编辑器仍为单个约 `4 MB` 的 chunk（`monaco-*.js`，已与业务代码拆分且仅保留 html/css/js/ts/markdown 语言定义），`ts.worker` 约 `6.9 MB`，均随安装包本地加载；尚未对编辑器做按需动态加载。
