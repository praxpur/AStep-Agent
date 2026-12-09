import type { QuickPrompt, RoleInfo } from './types';

// These used to be separate buttons that silently switched the current intent.
const ROLE_SHORTCUTS: QuickPrompt[] = [
  { role_id: 'asset', intent: 'explain', label: '查看解读素材',
    prompt: '请查看并解读当前项目目录内的所有图片与文本素材，说明每张图片的画面内容、像素尺寸与适用用途，并给出规范引用写法。' },
  { role_id: 'asset', intent: 'diagnose', label: '素材路径体检',
    prompt: '请结合当前项目 project_assets 与 HTML/CSS 代码，逐项检查图片/音视频相对路径、大小写与文件引用是否全部匹配。' },
  { role_id: 'asset', intent: 'diagnose', label: '路径与alt体检',
    prompt: '请结合当前项目 project_assets 与 HTML/CSS 代码，检查图片/音视频相对路径、扩展名与真实格式一致性、alt 替代文本及外部导入许可。' },
  { role_id: 'asset', intent: 'design', label: '目录与引用规划',
    prompt: '请为当前项目规划合理的 images/assets 素材目录结构，并给出规范的 img/audio/video HTML 引用写法（暂不改写业务文件）。' },
  { role_id: 'environment', intent: 'design', label: 'Git环境配置',
    prompt: '请结合当前项目 git_status 检测结果，指导我配置 Git 环境（user.name / user.email）、验证 Git 是否可用以及配置 .gitignore 保密规则。' },
  { role_id: 'environment', intent: 'design', label: '仓库配置与档案',
    prompt: '请指导我在当前项目目录初始化 web-course 仓库（git init），规划 docs 学习档案目录，并说明工作区/暂存区/提交历史与编辑器普通保存的区别。' },
  { role_id: 'environment', intent: 'diagnose', label: 'Git命令查询',
    prompt: '帮我查询并检查当前项目第1章必学 Git 操作命令（init/status/add/diff/commit/log/restore/revert/switch/push/tag）的状态与安全回退方法。' },
];

function fallbackPromptsForRole(roleId: string, chapterTitle: string, assignmentTitle: string): QuickPrompt[] {
  if (roleId === 'review') {
    return [
      {
        label: '独立审查当前章节合规性',
        role_id: 'review',
        intent: 'diagnose',
        prompt: `请按${chapterTitle}的语法与工程边界，对「${assignmentTitle}」现有代码做一次只读独立审查，指出越界语法、结构隐患与行号。`,
      },
      {
        label: '审查链接与可访问性',
        role_id: 'review',
        intent: 'diagnose',
        prompt: `逐行检查「${assignmentTitle}」中的相对路径链接、图片 alt、表单 label 关联及语义层级是否存在缺陷。`,
      },
    ];
  }
  if (roleId === 'asset') {
    return [
      {
        label: '查看解读目录内素材',
        role_id: 'asset',
        intent: 'explain',
        prompt: `请查看并解读「${assignmentTitle}」目录内的图片与文本素材，说明每张图片的画面内容、像素尺寸与适用场景，并给出规范的 HTML 引用建议。`,
      },
      {
        label: '全局素材路径与许可体检',
        role_id: 'asset',
        intent: 'diagnose',
        prompt: `结合「${assignmentTitle}」项目文件与素材清单，逐项检查图片/音视频相对路径、大小写匹配、alt 替代文本及外部导入许可项。`,
      },
      {
        label: '规划项目素材目录与引用标签',
        role_id: 'asset',
        intent: 'design',
        prompt: `为「${assignmentTitle}」梳理图片、音视频与字体素材的目录组织规范，并给出符合当前章节要求的 HTML 媒体引用示例（暂不改写业务代码）。`,
      },
    ];
  }
  return [];
}

export function promptsForIntent(
  role: RoleInfo, intent: QuickPrompt['intent'], chapterTitle: string, assignmentTitle: string,
  projectItems: QuickPrompt[], sectionItems: QuickPrompt[],
): QuickPrompt[] {
  const matches = (item: QuickPrompt) => item.role_id === role.id && item.intent === intent;
  const seen = new Set<string>();
  const prompts = [...projectItems, ...sectionItems, ...ROLE_SHORTCUTS].filter((item) => {
    if (!matches(item) || seen.has(item.prompt)) return false;
    seen.add(item.prompt);
    return true;
  });
  if (prompts.length) return prompts;
  const fallback = fallbackPromptsForRole(role.id, chapterTitle, assignmentTitle).filter(matches);
  if (fallback.length) return fallback;
  // The caller only exposes an intent enabled for this role. Even chapters without a
  // matching preset get a role- and assignment-specific starting point.
  const scope = `请以「${role.short_title}」的视角，围绕${chapterTitle}的「${assignmentTitle}」`;
  const generic = {
    generate: ['生成项目代码', '给出一份符合本章范围的最小代码提案，说明每处改动对应的任务要求。'],
    design: ['先做项目设计', '给出一份符合本章要求的设计方案，列出关键选择与取舍，暂不修改代码。'],
    diagnose: ['检查当前实现', '只读检查当前实现，列出发现的问题、对应位置与修正建议。'],
    explain: ['讲解本项目的关键概念', '用一个小例子讲解完成任务所需的关键概念，并提出一道自检题。'],
  }[intent];
  return [{ role_id: role.id, intent, label: generic[0], prompt: scope + generic[1] }];
}
