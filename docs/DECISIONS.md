# 技术决策记录

## ADR-001 — P0 Windows技术基线（2026-11-16）

状态：实现与实测中；P0不等于完整产品发布。

采用用户已确认的Tauri 2 + React + TypeScript、Python + LangGraph、SQLite文本检索、Monaco及Playwright独立Chromium。学生HTML永不装入Tauri WebView；可信工作台仅接收截图。Python是后续课程权限权威，Rust再检查协议形状、方法白名单和启动来源，不向UI提供shell、文件系统或任意进程接口。

### 已锁定基线

| 组件 | 版本 | 依据/说明 |
|---|---|---|
| Python | 3.13.18 | uv项目局部下载，避免改变系统3.15；`.python-version` |
| Rust | 1.99.1 MSVC | 复用Readest既有编译器，不修改Readest；`rust-toolchain.toml` |
| Node | 24.22.1 | 复用已有Node用于开发/构建，成品无需Node |
| Tauri / tauri-build | 2.12.6 / 2.7.5 | crates.io、Cargo.lock |
| React / TypeScript / Vite | 19.3.1 / 7.0.2 / 8.3.8 | npm package-lock.json |
| Monaco | 0.57.0 | ESM本地worker，使用当前公开exports路径 |
| DOMPurify | 3.4.18 | Monaco原依赖3.4.15存在审计告警，显式覆盖已修复版本 |
| LangGraph / Pydantic | 1.2.22 / 2.14.3 | uv.lock与有hash的requirements.lock |
| Playwright / Chromium | 1.65.2 / 159.0.8154.6 (v1255) | 下载相配浏览器，完整包随安装分发 |
| HTML / CSS / JS | html5lib 1.1 / tinycss2 1.5.1 / esprima 4.0.1 | AST解析；未知语法保守阻断 |
| Python打包 | PyInstaller 6.22.3 one-folder | 已真实生成并运行exe；`_internal`目录须完整同行 |

工具链只供构建。依赖版本来自官方注册表并通过本机安装、编译和实测，不假设“最新版必然兼容”。包体不为追求小体积改用日常浏览器，也不复用用户浏览器配置。

### 协议与生命周期

UTF-8 JSONL v1、2MiB单行限制、请求ID唯一、最多8个后台任务；方法和参数分别由Rust与Python检查。握手版本不符时Rust不开放其他方法。`probe.cancel`取消异步任务并让迟到结果失效；退出取消所有活动请求。Rust将sidecar加入KILL_ON_JOB_CLOSE的Windows Job；每个预览另有嵌套Job，超时或取消关闭Python预览worker、Playwright Node driver和Chromium整棵树。此机制是进程生命周期控制，并非声称Python处于OS安全沙箱。

### 浏览器隔离

独立Chromium、新context、临时loopback随机端口，仅服务内存中当前HTML，严格Host/路径校验；无控制API、任意文件读取或任意URL RPC。阻断非本地授权请求、WebSocket、service worker、下载、弹窗、权限请求；增加CSP、禁QUIC及非代理WebRTC UDP。P0检查localStorage在刷新和显式storage_state恢复时保持、全新context为空。P1/P5仍需实现按project_id持久化和测试存储分离，不能把本探针称为完整项目持久化。

### 解析器可行性和限制

HTML/CSS/JS均解析语法结构，不用正则代替语法解析。P0只验证审阅过的小子集，含允许正例及别名、动态属性、eval、CSS转义、url/import、内联脚本等阻断样本。esprima 4.0.1不覆盖可选链、模块及部分新JS；未知语法阻断，不退回关键词扫描。P2/P5须基于教材正文扩展显式AST规则与正例，相关自动写入在覆盖完成前保持关闭。

### 中文检索

SQLite FTS5默认unicode token无法召回连续中文字符串中的子词。选择NFKC规范化汉字bigram加英文/CSS标识符保留，索引版本`han-bigram-identifier-v1`。SQL先按knowledge_id过滤再排序；不存在资料返回空。P0样例为人工夹具，非教材。P2须用每章5条以上、总计50条的人工标注集验收Recall@5；目前不声明达到90%。未采用embedding。

### 模型及密钥

兼容Chat Completions HTTPS接口；可请求原生JSON Schema，也支持受控JSON文本并经严格Pydantic校验，格式错误限次修正；认证失败停止。P0使用httpx离线传输夹具，明确`real_api_verified=false`。无真实密钥，真实API联调未完成。UI无密钥配置入口；安全存储与Windows凭据接入在P1实现，不能将当前样机称为已具备密钥管理。

### 后续强制门槛

阶段/节点动态工具白名单且执行层二次检查；单次确认票据绑定产物hash、base revision与授权作用域；重复无进展工具调用熔断；上下文、日志及导出做敏感信息检查。P0只开放无项目写入的探针，尚无应用票据、教材写入或模型可调用副作用；完整机制在P1/P3实现并测试，不能只写进提示词。

### 官方依据

- [Tauri sidecar](https://v2.tauri.app/develop/sidecar/) 与 [prerequisites](https://v2.tauri.app/start/prerequisites/)
- [uv安装Python](https://docs.astral.sh/uv/guides/install-python/)
- [Playwright browsers](https://playwright.dev/python/docs/browsers) 与 [isolation](https://playwright.dev/python/docs/browser-contexts)
- [SQLite FTS5](https://www.sqlite.org/fts5.html)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [PyInstaller license](https://pyinstaller.org/en/stable/license.html)
- 实际版本：PyPI JSON、npm registry与crates.io API元数据；精确传递依赖以提交锁文件为准。

安装包采用NSIS zlib压缩：保留完整隔离运行时，缩短本机重构建时间；实际体积与校验记录在兼容性报告。

显式关闭继承自开发环境的LangSmith/LangChain tracing开关；课程上下文不因用户终端已有追踪变量而自动上传。


## ADR-002 — P1本地工作台（2026-11-17）

版本0.2.0沿用P0框架与局部工具链。新增rfd 0.18.0原生路径选择、uuid 1.29.2随机授权票据；精确传递版本以Cargo.lock为准。没有安装全局开发依赖，没有替换主技术栈。

项目权限先经Rust交互选择票据，再经Python本机路径/真实路径/目录联接/设备名检查。业务数据与项目分离，SQLite schema v2在迁移前备份。内容地址快照与Git独立；保存冲突不覆盖，prepared事务中断后回滚，出现未知外部修改时保留文件并标blocked。

API密钥由Rust使用Windows Credential Manager保存；没有从UI读回密钥的命令。Python只在用户点击探测时经拥有stdin的Rust临时收到密钥，数据库仅存非敏感引用。依据：[Microsoft CredWriteW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew)。凭据读写删除已做本机随机条目原生单测；真实服务未联调。

工作台Tauri capability仅允许接收自身事件，不提供shell/filesystem/http插件权限。自定义命令再做白名单与参数检查；参见[Tauri capabilities](https://v2.tauri.app/security/capabilities/)。静态服务只服务当前内存revision，无控制API，按项目导入导出localStorage状态，验证context不污染真实状态。

测试层明确分开：真实Python进程/文件/SQLite/Chromium、Rust系统凭据单测、头无React/Monaco闭环（原生选择器与凭据桥为替身）、构建打包。遵照用户停止Computer Use要求，P1不运行桌面输入或安装，不能把这些测试称为原生GUI端到端。
