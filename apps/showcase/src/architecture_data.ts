export type ArchitectureLayer = {
  id: string;
  tier: string;
  title: string;
  stack: string;
  badge: string;
  summary: string;
  modules: string[];
  boundaries: string[];
  guarantee: string;
};

export type BridgeChannel = {
  id: string;
  name: string;
  spec: string;
  guard: string;
};

export const architectureStats = [
  {
    value: '11 / 76 / 79',
    label: '受控通信面',
    detail: '11 项 Tauri IPC · 76 项转发白名单 · 79 项 JSONL 方法',
  },
  {
    value: '17 / 10',
    label: 'LangGraph 状态机',
    detail: '17 个固定节点 · 10 种显式状态 · 12 次模型硬预算',
  },
  {
    value: 'SQLite v8',
    label: '事务与检索库',
    detail: 'WAL + FULL 同步 · FTS5 双语索引 · 内容寻址快照',
  },
  {
    value: '87 / 166 / 45',
    label: '三语言 AST 规则',
    detail: 'ch01–ch10 单调累积 · 零正则 Fail-Closed 裁决',
  },
] as const;

export const architectureLayers: readonly ArchitectureLayer[] = [
  {
    id: 'ui',
    tier: '表现层 · Trusted WebView2',
    title: 'React 19 + Monaco 0.57 三栏 IDE 工作台',
    stack: 'React 19 · TypeScript · Monaco Editor · DOMPurify 3.4.18',
    badge: '零密钥明文 · 零直接写盘',
    summary:
      '负责三栏可调工作台、Monaco 编辑、红蓝双栏同步滚动 Diff 审阅、13 角色对话卡片与本地预览 iframe 展示；不持有任何文件系统或 Shell 权限。',
    modules: [
      'apps/desktop/src/main.tsx · explorer.tsx（资源管理器与双栏布局）',
      'apps/desktop/src/agent.tsx · proposal_review.tsx（四意图提问与逐项 Diff）',
      'apps/desktop/src/terminal.tsx · memory.tsx（ConPTY 多标签与学习画像）',
    ],
    boundaries: [
      'Capability 仅开放 core:event:allow-listen / unlisten，禁用 Tauri fs / shell / http 插件',
      '严格 CSP 策略限制 connect-src 仅通向 ipc 与本机 127.0.0.1 回环端口',
      '预览 iframe 运行在独立 127.0.0.1:<port> 源，禁止访问父级工作台上下文',
    ],
    guarantee: '前端配置页永不回显 API 密钥明文，所有代码改动必须经由后端策略复核与人工确认票据。',
  },
  {
    id: 'rust',
    tier: '宿主机控制层 · Tauri 2 Rust Host',
    title: '安全网关、Windows 凭据与 ConPTY 宿主',
    stack: 'Tauri v2 · Rust · Windows Credential Manager · ConPTY · Job Object',
    badge: '11 项 IPC · 76 项转发白名单',
    summary:
      '作为唯一可信系统边界，校验 JSONL 请求结构并过滤保留参数，保管系统级 API 凭据，管理原生文件授权令牌与子进程生命周期。',
    modules: [
      'apps/desktop/src-tauri/src/main.rs（7 项核心 IPC · agent_request 白名单）',
      'apps/desktop/src-tauri/src/credentials.rs（CredReadW / CredWriteW / CredDeleteW）',
      'apps/desktop/src-tauri/src/terminal.rs（4 项 ConPTY 多标签交互终端命令）',
    ],
    boundaries: [
      'agent_request 拒绝一切 "_" 前缀前端参数（RESERVED_PARAMS），仅放行 76 项白名单方法',
      'rfd 原生路径选择器签发 5 分钟单次 location_token（并发上限 32），绑定指定方法',
      'API Key 仅在调用 task_start / provider.probe 时从 Windows 凭据管理器读取并注入内存',
    ],
    guarantee: '通过 KILL_ON_JOB_CLOSE Windows Job 托管 Python Sidecar，主进程退出或重启自动清理完整进程树。',
  },
  {
    id: 'python',
    tier: '智能体运行时 · Python 3.13 Sidecar',
    title: 'LangGraph 编排内核与三语言 AST 裁决引擎',
    stack: 'Python 3.13 · LangGraph · Pydantic StrictModel · html5lib · tinycss2 · esprima',
    badge: '79 项 JSONL v1 · SQLite v8 WAL',
    summary:
      '承载 17 节点确定性任务引擎、不可变策略编译器、三语言 AST 静态裁决、内容寻址事务写盘、FTS5 课程检索与公平归因学习画像。',
    modules: [
      'services/agent/app/runtime/（17 节点状态机、Budget、Staging、Apply、ModelClient）',
      'services/agent/app/policy/（compiler.py 与 html/css/js/patch AST 裁决器）',
      'services/agent/app/storage.py · workspace.py · curriculum.py · memory.py',
    ],
    boundaries: [
      '启动强制关闭 LANGSMITH_TRACING / LANGCHAIN_TRACING_V2，零隐式外发遥测',
      'Stdio 首包要求 system.health 握手通过 protocol_version=1 后方置 ready=true',
      '所有受控写盘统一经过 Workspace.mutate 两阶段事务与 SHA-256 blobs/ 写前快照',
    ],
    guarantee: '模型在 specialist 节点仅产出结构化 JSON 提案，无任何直接读写磁盘或执行命令的自由工具权限。',
  },
  {
    id: 'chromium',
    tier: '隔离执行面 1 · 独立 Chromium Worker',
    title: '断网无头渲染、逻辑评测与溢出检测',
    stack: 'Playwright Chromium · 内存 HTTP · WindowsJob (0x2000)',
    badge: '--browser-worker · --p5-worker',
    summary:
      '在独立进程树中验证第 6 章 JS 纯逻辑用例、第 8 章本地存储隔离与第 9 章 375/768/1280 三视口横向溢出，绝不在 Node 运行学生 JS。',
    modules: [
      'services/agent/app/browser.py（内存快照服务器 + 独立页面截图）',
      'services/agent/app/p5_browser_tools.py（run_logic_cases / capture_responsive / storage_verify）',
      'services/agent/app/winjob.py（WindowsJob 句柄关闭即强杀整棵进程树）',
    ],
    boundaries: [
      '启动参数配置 --host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1 物理阻断外网',
      '禁用扩展、Service Worker、文件下载与 WebSocket，注入严格 CSP 阻断外部请求',
      '死循环或超时由嵌套 WindowsJob 强杀 Worker、Node driver 与 Chromium 渲染进程',
    ],
    guarantee: '既能真实验证学生页面的 DOM、存储与响应式排版，又确保不可信代码无法访问宿主网络与本地资源。',
  },
  {
    id: 'preview',
    tier: '隔离执行面 2 · 同源预览与受控工具',
    title: '每项目独立回环端口与沙盒化 Git/终端',
    stack: 'LivePreviewServer · _ProjectPreviewHost · git_assist.py',
    badge: '127.0.0.1:<port> 同源隔离',
    summary:
      '为每个教学项目分配独立本地回环端口，天然隔离各项目 localStorage；同时提供第 1 章一键 Git 部署（无 Git 自动降级本地快照）与受控项目终端。',
    modules: [
      'services/agent/app/curriculum.py（LivePreviewServer 与热刷新注入 /__fla_revision）',
      'services/agent/app/git_assist.py（只读探测、git.setup 一键部署、30s 受控执行）',
      'services/agent/app/p6_release.py（第 10 章全站断链/凭据/许可检查与纯净静态导出）',
    ],
    boundaries: [
      '所有预览路径经 paths.inside 校验，自动阻断 ..、盘符、UNC 路径与符号链接逃逸',
      '受控 terminal.exec 锁定项目根目录、shell=False、非交互执行与 30 秒超时截断',
      '静态导出产物（含 SOURCE_MANIFEST.json）自动剥离 API 密钥、SQLite 与个人画像',
    ],
    guarantee: '即使完全断网、未配置模型 API、未安装 Git，学生仍可完成编码、预览、快照恢复与站点导出。',
  },
];

export const bridgeChannels: readonly BridgeChannel[] = [
  {
    id: 'ipc',
    name: 'Tauri IPC 边界',
    spec: '11 个 Rust #[tauri::command] · 76 项转发白名单',
    guard: '校验 v=1、id 正则、拒绝 "_" 保留键；5 分钟单次 location_token 与系统凭据内存注入。',
  },
  {
    id: 'jsonl',
    name: 'Stdio JSONL v1 协议',
    spec: '79 项 Python 方法 · 单行 ≤ 2 MiB · 并发上限 8',
    guard: 'system.health 握手门控 + req.id 去重（10,000 上限）+ stdout 单调 seq 事件流断线续读。',
  },
];

export const engineeringTabs = [
  { id: 'orchestration', label: '17 节点状态机', skill: 'LangGraph' },
  { id: 'ast-policy', label: '分阶 AST 策略', skill: 'Fail-Closed' },
  { id: 'transactional', label: '事务落盘与恢复', skill: 'Atomic Diff' },
  { id: 'knowledge-memory', label: '检索与公平记忆', skill: 'FTS5 · MEM' },
  { id: 'gateway-sandbox', label: '模型网关与离线', skill: 'OpenAI · Job' },
] as const;

export const orchestrationPhases = [
  {
    phase: '01 · 上下文与准入',
    nodes: [
      { id: '1. load_context', detail: '读取项目修订号、受限源码摘录（≤8 文件 / 28K 字符，过滤答案目录）、truncated_files 与最多 6 轮上下文' },
      { id: '2. classify_intent', detail: '分流 explain / diagnose / design / generate，校验当前角色输出白名单' },
      { id: '3. enforce_scope', detail: '校验 write_scopes、受保护文件与节点级 tool_ids 准入，阻断无权写入' },
      { id: '4. retrieve', detail: '结合学生自然语言提问与先修进度，检索 SQLite FTS5 课程知识库' },
      { id: '5. plan', detail: '确定目标 Pydantic Schema、自修复预算与候选修改文件清单' },
    ],
  },
  {
    phase: '02 · 决策、推理与双检',
    nodes: [
      { id: '6. optional_student_choice', detail: '缺必要决策时挂起 waiting_student，调用 budget.pause() 冻结耗时计时' },
      { id: '7. specialist', detail: '组装带行号的提示并流式调用模型，支持最多 2 次不扩权角色 Handoff' },
      { id: '8. validate_schema', detail: 'Pydantic StrictModel(extra="forbid") 校验；失败触发 ≤2 轮模型自修复' },
      { id: '9. validate_policy', detail: '执行三语言 AST 裁决或诊断证据回锚；越界或补丁未命中可回流自修复' },
    ],
  },
  {
    phase: '03 · 暂存与人类确认',
    nodes: [
      { id: '10. stage', detail: '核对工作区 revision == base_revision，将提案 Base64 暂存 SQLite proposals（零写盘）' },
      { id: '11. preview_test', detail: '写入前二次策略复核，标注 policy.rechecked 状态' },
      { id: '12. present_proposal', detail: '生成红蓝逐项/成组审阅单元与 HMAC-SHA256 confirm_token' },
      { id: '13. await_apply', detail: '挂起 waiting_apply，等待学生在双栏 Diff 中逐项勾选接受或拒绝' },
    ],
  },
  {
    phase: '04 · 事务写入与归因',
    nodes: [
      { id: '14. transactional_apply', detail: '复核票据/基线/策略哈希，按勾选重组代码并再次 AST 校验，写前快照后原子落盘' },
      { id: '15. verify', detail: '全盘复核写入后文件字节 SHA-256，确保与 after_manifest 逐字节一致' },
      { id: '16. record_evidence', detail: '按 MEM-01..03 规则登记学生/助教行为归因与状态流事件' },
      { id: '17. finish', detail: '收敛至 completed（支持从 checkpoint 恢复或协作式立即取消）' },
    ],
  },
] as const;

export const intentSpecs = [
  {
    intent: 'explain',
    schema: 'ExplainAnswer',
    access: '只读答疑',
    mechanism: '由答疑导师（tutor）专职承担；纯概念提问自动跳过无关源码挑错与等待决策，直接输出解释、要点与示例。',
  },
  {
    intent: 'diagnose',
    schema: 'DiagnosticReport',
    access: '只读体检',
    mechanism: '结合源码摘录与 Git 状态诊断问题；经 _anchor_findings() 逐行回锚 evidence，仅唯一命中真实源码才保留行号。',
  },
  {
    intent: 'design',
    schema: 'DesignSpec',
    access: '只读规划',
    mechanism: '输出 layout_notes、visual_notes 与约束清单；仅当确有修改必要时附带可选 change_plan 供学生选择。',
  },
  {
    intent: 'generate',
    schema: 'PatchProposal',
    access: '暂存 → 确认写盘',
    mechanism: '须由已完成只读方案的 source_run_id 触发；支持 content 全量与 edits 局部替换互斥，截断文件强制走 edits。',
  },
] as const;

export const chapterPolicies = [
  {
    chapter: 'ch01',
    name: '网站初识',
    scopes: 'index.html · *.html · docs/*.md · *.txt',
    htmlTags: 18,
    cssProps: 0,
    cssAt: 0,
    jsNodes: 0,
    jsGlobals: 0,
    jsMembers: 0,
    highlight: '仅开放文档骨架标签与最小项目文档；CSS 与 JS AST 规则全关，配合一键部署 Git 或本地快照起步。',
  },
  {
    chapter: 'ch02',
    name: 'HTML 标签',
    scopes: 'index.html · *.html · docs/*.md · *.txt',
    htmlTags: 85,
    cssProps: 0,
    cssAt: 0,
    jsNodes: 0,
    jsGlobals: 0,
    jsMembers: 0,
    highlight: '解锁语义地标、列表、表格、多媒体与无障碍表单共 85 个标签；严格禁用 <style>、style="" 与任何脚本。',
  },
  {
    chapter: 'ch03',
    name: 'CSS 常用属性',
    scopes: '新增 *.css',
    htmlTags: 87,
    cssProps: 73,
    cssAt: 1,
    jsNodes: 0,
    jsGlobals: 0,
    jsMembers: 0,
    highlight: '依据第 3 章真实语料提取 73 项 CSS 属性；保持 display 四值约束（固化教材矛盾 C17 回归基线）。',
  },
  {
    chapter: 'ch04',
    name: '盒模型与网页布局',
    scopes: 'HTML + *.css',
    htmlTags: 87,
    cssProps: 141,
    cssAt: 1,
    jsNodes: 0,
    jsGlobals: 0,
    jsMembers: 0,
    highlight: '解锁盒模型、float/position、Flexbox 与 Grid 布局属性（141 项）；仍阻断 @media 与脚本。',
  },
  {
    chapter: 'ch05',
    name: 'CSS 特效',
    scopes: 'HTML + *.css',
    htmlTags: 87,
    cssProps: 166,
    cssAt: 2,
    jsNodes: 0,
    jsGlobals: 0,
    jsMembers: 0,
    highlight: '解锁滤镜、混合模式、transition/transform 与 @keyframes；自动保护只读无障碍模板 reduced-motion.css。',
  },
  {
    chapter: 'ch06',
    name: 'JS 基础与逻辑',
    scopes: '新增 *.js',
    htmlTags: 87,
    cssProps: 166,
    cssAt: 2,
    jsNodes: 45,
    jsGlobals: 15,
    jsMembers: 103,
    highlight: '首次开放 *.js 与 45 类 JS AST 节点（纯函数、数组对象统计）；禁 document、localStorage 与网络 API。',
  },
  {
    chapter: 'ch07',
    name: 'DOM 操作',
    scopes: 'HTML + CSS + *.js',
    htmlTags: 87,
    cssProps: 166,
    cssAt: 2,
    jsNodes: 45,
    jsGlobals: 16,
    jsMembers: 146,
    highlight: '新增受控全局 document（146 项安全成员，禁 innerHTML）；自动加锁保护 P10 教学桥接文件 bridge.js。',
  },
  {
    chapter: 'ch08',
    name: '事件与数据交互',
    scopes: 'HTML + CSS + *.js',
    htmlTags: 87,
    cssProps: 166,
    cssAt: 2,
    jsNodes: 45,
    jsGlobals: 17,
    jsMembers: 176,
    highlight: '新增 localStorage（176 项白名单成员），配合 POL-03 污点跟踪阻断别名转存与计算属性绕过，仍禁 fetch/XHR。',
  },
  {
    chapter: 'ch09',
    name: '响应式设计',
    scopes: 'HTML + CSS + *.js',
    htmlTags: 87,
    cssProps: 166,
    cssAt: 3,
    jsNodes: 45,
    jsGlobals: 17,
    jsMembers: 176,
    highlight: '开放 @media 媒体查询规则与多视口溢出检测；锁定本地 bootstrap.min.css 只读，阻断外部 CDN 链接。',
  },
  {
    chapter: 'ch10',
    name: '整合与发布',
    scopes: '全站静态资源',
    htmlTags: 87,
    cssProps: 166,
    cssAt: 3,
    jsNodes: 45,
    jsGlobals: 17,
    jsMembers: 176,
    highlight: '继承全量安全编写边界，串联全站断链、外链、敏感凭据、素材许可核查与纯净静态站点导出。',
  },
] as const;

export const astEngines = [
  {
    lang: '路径与保护门控 · patch.py',
    parser: 'POSIX 路径规范化 + Glob 白名单',
    rules: [
      '先判 protected_files（媒体、*.min.* 及教材只读模板）返回 PATCH_PROTECTED',
      '再判 write_scopes 越界返回 PATCH_SCOPE_DENIED',
      '阻断盘符、UNC 路径 //、.. 上级穿越、隐藏文件与控制字符',
    ],
  },
  {
    lang: 'HTML AST · html.py',
    parser: 'html5lib 1.1 文档树解析',
    rules: [
      '永久拦截 8 类 HARD_DENY_TAGS（script / iframe / object / embed / applet / base / frame / frameset）',
      '拒绝 SVG / MathML 命名空间绕过与一切 on* 内联事件属性',
      'URL 经 _squeeze 去控制字符与多层 unquote 解码；<style> 与 style="" 转交 CSS 引擎',
    ],
  },
  {
    lang: 'CSS AST · css.py',
    parser: 'tinycss2 1.5.1 词法与规则树',
    rules: [
      '空规则集立即返回 POLICY_EMPTY_RULE，未知属性或无法解析按 UNKNOWN 阻断',
      '拦截 var() / env() / attr() / if() / random() / toggle() 与外部 url()',
      '校验 @import 字符串字面量与 prelude；root_anchored 模式下阻断 / 根绝对路径',
    ],
  },
  {
    lang: 'JS AST + POL-03 · js.py',
    parser: 'esprima 4.0.1 + ES2020+ 保行词法规范化',
    rules: [
      '解析前保行转换 ?. / ?? / ??= / 1_000 / async，跳过注释字符串且精确保持原行号',
      '永久封禁 27 个危险标识（eval / Function / fetch / XHR / WebSocket / window / __proto__ 等）',
      '污点传播追踪字符串拼接、LogicalExpression 与 ConditionalExpression，拦截 document["cookie"] 等动态绕过',
    ],
  },
] as const;

export const transactionSteps = [
  {
    step: '01',
    title: 'Diff 最小审阅单元派生',
    detail: 'review.py 将可独立生效的单行改动拆为独立项，将配对开闭标签、CSS 声明或关联新建文件归入最小关联块。',
  },
  {
    step: '02',
    title: 'HMAC-SHA256 防篡改票据',
    detail: '基于数据库实例密钥对 run_id:proposal_id:base_revision 生成确认票据，应用时用 hmac.compare_digest 校验。',
  },
  {
    step: '03',
    title: '重组代码 + 二次 AST 复核',
    detail: '按学生勾选的 accept / reject 重组代码，再次执行 CompiledPolicy.judge_change_set()；不合规则退回调整，全拒零写盘。',
  },
  {
    step: '04',
    title: '写前内容寻址快照 (blobs/)',
    detail: '以 ai-{sha256[:40]} 为幂等键，在 Workspace.mutate 写入前将变更前文件以 SHA-256 存入 blobs/ 并创建安全快照。',
  },
  {
    step: '05',
    title: '两阶段磁盘提交与核验',
    detail: '先写 operations(state="prepared") 与 before/after_manifest，逐文件 fsync + 原子替换前复检 digest，完成后核对全盘哈希。',
  },
  {
    step: '06',
    title: '崩溃自动回滚与不重放恢复',
    detail: '启动执行 Workspace.recover() 与 checkpoint.recover()：未提交事务无第三方改动则自动回滚，绝不重放模型调用。',
  },
] as const;

export const knowledgeAndMemoryCards = [
  {
    tag: 'FTS5 双语检索',
    title: 'han-bigram-identifier-v1 分词与四级切片归属',
    points: [
      '汉字二元组（bigram）结合英文与 CSS/JS 标识符混合建表，支持口语化提问检索（81 组正向评测 + 16 组无关零召回）',
      'CourseIndex.build() 依序按段落号精确匹配 → 行区间重叠 → 标题最长匹配 → 最近锚点回退分派单元，杜绝误归首单元',
      '检索严格受先修进度过滤（仅召回已学或先修全已学的可用单元），命中必带来源标题、真实定位与原文片段',
    ],
  },
  {
    tag: '双源热装配',
    title: '静默知识库指纹与 P01–P13 沙盒热加载',
    points: [
      '保留课程原稿目录只读不改；工作台启动自动装配内置教学提要，消除第 3–10 章大纲单元的检索黑洞',
      '基于版本号、策略 JSON、manifest 与起始目录计算 12 位内容指纹，课程资源变动时自动升级并重建索引',
      'courses/starters/P01..P13/ 支持实时递归扫描热加载，自动生成独立沙盒并加锁保护只读教材模板',
    ],
  },
  {
    tag: 'MEM-01 · MEM-02',
    title: '公平归因与防虚高掌握度',
    points: [
      '错误归因隔离：区分 actor（student / agent / template / environment），AI、模板或环境故障绝不记为学生薄弱点',
      '防代写虚高：学生采纳 AI 完整生成代码（full_generation）最高只记录为 with_hint，绝不直接晋升 independent',
      '多任务确认：仅当同一知识点在至少 2 次不同任务运行中均出现学生自身失误时，才生成待审阅弱项候选',
    ],
  },
  {
    tag: 'MEM-03 · 隐私可控',
    title: '防复活遗忘与学习记忆开关',
    points: [
      '支持单条证据删除、候选编辑/驳回与全量清空；清空时同步清除历史 runs.result 中的 context.memory_hints 缓存',
      '彻底杜绝重启恢复检查点后旧记忆“复活”；关闭 memory_enabled 立即停止新增跨任务画像，且保留文件与快照',
    ],
  },
] as const;

export const gatewayAndReleaseCards = [
  {
    tag: '模型无关协议',
    title: 'CompatibleChatClient · 流式与受限解码适配',
    points: [
      '统一对接标准 OpenAI Chat Completions 接口，支持远程 HTTPS 与本机回环 HTTP（Ollama / vLLM / LM Studio）',
      'SSE 流式解析配合 0.2s 节流进度预览，遇不支持 stream 的网关自动一次性非流式回退',
      'simplify_json_schema() 裁剪易引发上游受限解码状态爆炸的正则/长度约束，完整严检由本地 StrictModel 承担',
      'extract_upstream_error() 统一清洗 api_key、sk-* 与 Bearer 凭据后再透传前端',
    ],
  },
  {
    tag: '第 10 章发布门禁',
    title: 'REL-01 / REL-02 全站检查与纯净导出',
    points: [
      'release.check 全站核查入口页、相对断链、外链引用、敏感凭据扫描（paths.sensitive_kinds）、UTF-8 与素材许可',
      'release.export 生成纯净静态交付包与 SOURCE_MANIFEST.json，严格剔除 API 密钥、SQLite 数据库与个人学习画像',
      '外部在线检索、远端一键部署在未接入真实服务前诚实返回 not_configured，绝不伪造部署成功',
    ],
  },
  {
    tag: '离线优先与降级',
    title: '零外部依赖即可完成核心教学闭环',
    points: [
      '无模型 API、无 Git、完全断网时：本地项目管理、Monaco 编辑、独立端口热预览、多标签 ConPTY 终端与导出均完整可用',
      '第 1 章 git.detect 在本机未安装 Git 时自动降级为 local_snapshots（blobs/ 内容寻址快照），学习记录与恢复不受影响',
      '高分屏工作区窗口钳位（fit_main_window）在 150%–200% 缩放下自动避让任务栏，保障桌面操作完整可见',
    ],
  },
] as const;
