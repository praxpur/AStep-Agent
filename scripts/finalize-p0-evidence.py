from pathlib import Path
import hashlib,json,shutil,datetime
root=Path(__file__).resolve().parents[1];art=root/"artifacts";art.mkdir(exist_ok=True)
log=(root/"build-desktop.log").read_text(encoding="utf-8-sig")
assert "Finished 1 bundle" in log,"Wait for completed installer build"
source=root/"apps/desktop/src-tauri/target/release/bundle/nsis/Frontend Learning Agent_0.1.0_x64-setup.exe"
installer=art/"FrontendLearningAgent-P0-x64-setup.exe";shutil.copyfile(source,installer)
def sha(path):
 h=hashlib.sha256()
 with path.open("rb") as f:
  for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
 return h.hexdigest()
def size(path):return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size
resources=root/"apps/desktop/src-tauri/resources"
data={"created_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"installer":str(installer),"sha256":sha(installer),"size_bytes":installer.stat().st_size,"sizes_bytes":{"python_sidecar":size(resources/"agent"),"chromium_and_ffmpeg":size(resources/"browsers"),"licenses":size(resources/"licenses"),"frontend_assets":size(root/"apps/desktop/dist"),"desktop_executable":size(root/"apps/desktop/src-tauri/target/release/frontend-learning-agent.exe")},"source_tests":{"passed":30,"skipped":1},"final_packaged_sidecar_tests":{"passed":2},"installed_sidecar_minimal_path_tests":{"passed":2},"real_api_verified":False,"clean_windows_verified":False,"physical_ime_composition_verified":False,"final_installer_gui_retest":"not_run_after_user_stopped_computer_use","git":"initialized; no commit or push"}
(art/"release-manifest.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
(art/"SHA256SUMS.txt").write_text(data["sha256"]+"  "+installer.name+"\n",encoding="utf-8")
for name in ["build-sidecar.log","build-desktop.log","build-frontend.log","cargo-check.log"]:
 if (root/name).exists():shutil.copyfile(root/name,art/name)
rows="\n".join(f"| {name} | {value/1024/1024:.2f} MiB |" for name,value in data["sizes_bytes"].items())
report=f"""# P0兼容性与交付报告

实施：2026-11-16至17；更新：2026-11-17。结论：核心技术链路已实证，可交付本地P0样机；不是十章十三项目v1。真实模型、物理输入法及干净系统状态分别记录，不能相互替代。

## 可运行产物

- 安装包：`artifacts/{installer.name}`（{data['size_bytes']/1024/1024:.2f} MiB，未签名测试包）。
- SHA-256：`{data['sha256']}`。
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
{rows}

NSIS采用zlib；完整浏览器体积保留，不为缩小包改用用户日常浏览器。许可调查包含323条Python/npm/Cargo依赖记录；具体许可原文随包，源代码尚未指定公开许可证，未推送。

## 下一阶段

P1：项目选择/读写、冲突检测、快照/恢复、资源与静态导出、数据库迁移、Windows凭据。P2：正式教材导入、十章十三项目及人工审阅策略。P3：动态工具白名单、执行二检、绑定hash/revision的单次确认票据、无进展熔断、敏感信息检查、LangGraph恢复与副作用幂等及真实模型CSS闭环。未经这些实现，不把P0探针称为可自动修改项目的智能体。
"""
(root/"docs/P0_COMPATIBILITY.md").write_text(report,encoding="utf-8")
status="""# 实施状态

更新：2026-11-17。用户指定仓库 `D:/Codes/Projects/FrontendLearningAgent`，原目录不存在、未发现祖先AGENTS。未改动规划目录或教材；Git已初始化，未提交、未推送。

## P0已实现与实证

- Tauri/React/TypeScript及离线Monaco，Rust启动固定随包Python，协议形状及方法白名单二次校验，握手不匹配拒绝其他调用。
- UTF-8 JSONL v1，2MiB上限、请求ID唯一、限额、取消、终态迟到结果拒绝；Windows Job清理进程树。
- 独立Playwright Chromium、内存静态revision、严格Host/路径、CSP和请求隔离、截图、存储context隔离/恢复与超时终止。
- html5lib/tinycss2/esprima AST小子集正反例、未知语法阻断；SQLite FTS5中文bigram及权限过滤；LangGraph最小图。
- 兼容Chat Completions结构化输出、严格schema、格式限次重试、认证失败；真实API无密钥未联调。默认继承的LangSmith/LangChain tracing已关闭。
- 精确npm/uv/Cargo锁文件、ADR-001、完整NSIS安装包、许可原文/323条调查清单、构建与验收脚本。

最新验证：源码30 passed/1 skipped；最终打包sidecar2 passed；中文目录已安装sidecar最小PATH2 passed；真实桌面中文编辑/本地worker/截图/取消及12进程退出通过；npm audit 0漏洞。详情及工件校验见[P0兼容性报告](P0_COMPATIBILITY.md)。

## 限制与未完成验证

用户按Esc停止Computer Use后已停止桌面输入，最终安装包未再进行GUI重装复验。已安装的前一构建完成无窗口sidecar验收；最终随包sidecar单独验收通过。真实API、物理中文IME候选/组合、干净Windows/缺WebView2、签名和升级迁移尚未验证。不能把本机最小PATH测试称为干净系统实测。

P0只交付技术样机：课程知识均为显式标注的人工测试夹具；项目保存/应用、完整课程、凭据存储、确认票据、任务恢复/幂等和完整策略均未实现，未开始P1。

## 阶段依赖

P1依赖P0；P2依赖P1；P3第3章闭环依赖P1/P2；P4覆盖1–5章；P5覆盖6–9章；P6个性化/第10章；P7干净Windows交付。后续落实动态工具白名单/执行二检、hash/revision单次票据、无进展熔断及上下文/日志/导出敏感信息检查。
"""
(root/"docs/IMPLEMENTATION_STATUS.md").write_text(status,encoding="utf-8")
print(json.dumps({"installer":str(installer),"size_MiB":round(data['size_bytes']/1024/1024,2),"sha256":data['sha256'],"sizes_bytes":data['sizes_bytes']},ensure_ascii=False))
