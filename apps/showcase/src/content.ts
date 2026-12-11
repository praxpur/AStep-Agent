export const courseStages = [
  {
    id: 'structure', label: '网页结构', skill: 'HTML', heading: '从空白目录到第一张网页',
    description: '认识网站的组成，用语义标签组织文本、多媒体与表单。',
    chapters: [
      { number: '01', title: '网站初识', projects: ['P01 · 创建网页及发布：李白简介'] },
      { number: '02', title: 'HTML 标签', projects: ['P02 · 李白代表作品页', 'P03 · 古诗词调查问卷'] },
    ],
  },
  {
    id: 'style', label: '样式与布局', skill: 'CSS', heading: '给网页排版、上色，加一点动效',
    description: '从选择器、盒模型和定位出发，把独立内容组织成多栏页面。',
    chapters: [
      { number: '03', title: 'CSS 常用属性', projects: ['P04 · 杜甫个人成就页面（1）', 'P05 · 李白代表作品页面（2）'] },
      { number: '04', title: '盒模型与网页布局', projects: ['P06 · 李白个人生平（2）', 'P07 · 杜甫个人成就页面（2）'] },
      { number: '05', title: 'CSS 特效', projects: ['P08 · 唐代诗人首页'] },
    ],
  },
  {
    id: 'interaction', label: '逻辑与交互', skill: 'JavaScript', heading: '让网页响应读者的操作',
    description: '处理数据、更新 DOM，再用事件与本地存储实现筛选和收藏。',
    chapters: [
      { number: '06', title: 'JavaScript 基础与程序逻辑', projects: ['P09 · 诗人作品数据的读取与简单统计'] },
      { number: '07', title: 'DOM 操作', projects: ['P10 · 唐代诗人画像'] },
      { number: '08', title: '事件驱动与数据交互', projects: ['P11 · 古诗词学习小工具'] },
    ],
  },
  {
    id: 'release', label: '响应式与发布', skill: 'Web 发布', heading: '把练习整合成可以发布的网站',
    description: '检查不同屏幕下的排版，整理链接与素材，再导出静态站点。',
    chapters: [
      { number: '09', title: '响应式设计', projects: ['P12 · 多设备诗人专题页'] },
      { number: '10', title: '网站建设流程与发布', projects: ['P13 · 唐代诗人专题站'] },
    ],
  },
] as const;

export const roles = [
  { id: 'environment', name: '环境助手', chapter: '第 1 章', task: '搭建第一个项目目录', description: '带你辨认网页入口、配置编辑器与浏览器，并梳理项目的 Git 初始化步骤。' },
  { id: 'semantic', name: '语义结构', chapter: '第 2 章', task: '用 HTML 表达内容层级', description: '根据内容选择标签，检查标题层级、图片替代文本与表单标签。' },
  { id: 'visual', name: '视觉设计', chapter: '第 3 章', task: '建立可读的页面样式', description: '指导选择器、层叠优先级、字体与配色，帮助你定位样式未生效的原因。' },
  { id: 'layout', name: '布局专家', chapter: '第 4 章', task: '理清元素的位置与尺寸', description: '结合盒模型、定位和布局规则，分析间距、溢出、对齐与多栏排版问题。' },
  { id: 'motion', name: '动效特效', chapter: '第 5 章', task: '给界面加入适度的反馈', description: '用过渡、变换和动画表达状态变化，同时照顾减少动态效果的系统偏好。' },
  { id: 'logic', name: '程序逻辑', chapter: '第 6 章', task: '把需求拆成数据与计算', description: '带你理清变量、条件、循环与函数，依据样例检查统计和数据处理结果。' },
  { id: 'dom', name: 'DOM 操控', chapter: '第 7 章', task: '把数据变成页面内容', description: '指导选择、创建、插入和修改元素，让动态更新后的页面依然易于理解。' },
  { id: 'interaction', name: '交互开发', chapter: '第 8 章', task: '实现筛选、收藏等交互', description: '梳理事件、界面状态和本地存储之间的关系，检查刷新后的状态是否符合预期。' },
  { id: 'responsive', name: '响应式', chapter: '第 9 章', task: '适配桌面与移动端', description: '从断点和弹性布局入手，定位在不同视口下出现的换行、溢出与可读性问题。' },
  { id: 'release', name: '整合发布', chapter: '第 10 章', task: '准备可交付的静态站点', description: '协助整理页面、导航和素材，检查发布前的链接与依赖，并指导静态导出。' },
  { id: 'tutor', name: '答疑导师', chapter: '跨章协同', task: '讲清概念、报错与思路', description: '用通俗语言拆解核心概念、命令与报错原因，用分步提示引导你自己找到答案。' },
  { id: 'review', name: '独立审查', chapter: '跨章协同', task: '审查修改是否符合任务要求', description: '从另一视角核对修改范围、课程规则和可能的副作用，再由学生决定是否应用。' },
  { id: 'asset', name: '素材助手', chapter: '跨章协同', task: '整理图片、媒体与来源', description: '帮助解读目录素材、检查路径与无障碍属性，并按方案生成预览配图与登记来源。' },
] as const;
