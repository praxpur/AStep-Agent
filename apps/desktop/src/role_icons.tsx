import React from 'react';

export type RoleTheme = {
  color: string;
  bg: string;
  border: string;
};

const ROLE_THEMES: Record<string, RoleTheme> = {
  environment: { color: 'var(--role-env-fg, #0f766e)', bg: 'var(--role-env-bg, #e6f6f3)', border: 'var(--role-env-bd, #99d5cc)' },
  semantic: { color: 'var(--role-sem-fg, #b45309)', bg: 'var(--role-sem-bg, #fef3e2)', border: 'var(--role-sem-bd, #f2ca8f)' },
  visual: { color: 'var(--role-vis-fg, #be185d)', bg: 'var(--role-vis-bg, #fdebf3)', border: 'var(--role-vis-bd, #f3b4d0)' },
  layout: { color: 'var(--role-lay-fg, #1d4ed8)', bg: 'var(--role-lay-bg, #ebf2fe)', border: 'var(--role-lay-bd, #abc4f8)' },
  motion: { color: 'var(--role-mot-fg, #6d28d9)', bg: 'var(--role-mot-bg, #f2ecfe)', border: 'var(--role-mot-bd, #c7b1f7)' },
  logic: { color: 'var(--role-log-fg, #15803d)', bg: 'var(--role-log-bg, #e9f7ee)', border: 'var(--role-log-bd, #a3dcb7)' },
  dom: { color: 'var(--role-dom-fg, #0369a1)', bg: 'var(--role-dom-bg, #e7f4fc)', border: 'var(--role-dom-bd, #9cd0ee)' },
  interaction: { color: 'var(--role-int-fg, #c2410c)', bg: 'var(--role-int-bg, #fff0e8)', border: 'var(--role-int-bd, #f6bf9f)' },
  responsive: { color: 'var(--role-res-fg, #4338ca)', bg: 'var(--role-res-bg, #eef0fe)', border: 'var(--role-res-bd, #b8bff5)' },
  release: { color: 'var(--role-rel-fg, #0e7490)', bg: 'var(--role-rel-bg, #e6f6f9)', border: 'var(--role-rel-bd, #9bd6e2)' },
  tutor: { color: 'var(--role-tut-fg, #a16207)', bg: 'var(--role-tut-bg, #fef7e2)', border: 'var(--role-tut-bd, #eed58c)' },
  review: { color: 'var(--role-rev-fg, #9f1239)', bg: 'var(--role-rev-bg, #fdeaef)', border: 'var(--role-rev-bd, #f0adbf)' },
  asset: { color: 'var(--role-ast-fg, #047857)', bg: 'var(--role-ast-bg, #e7f7f0)', border: 'var(--role-ast-bd, #9ddbc0)' },
};

const DEFAULT_THEME: RoleTheme = {
  color: 'var(--accent, #335cff)',
  bg: 'var(--accent-soft, #ebf0ff)',
  border: 'var(--accent-border, #b4c5ff)',
};

export function getRoleTheme(roleId?: string | null): RoleTheme {
  if (!roleId) return DEFAULT_THEME;
  return ROLE_THEMES[roleId] || DEFAULT_THEME;
}

export function RoleIcon({ roleId }: { roleId?: string | null }) {
  const common = {
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.9,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true,
    className: 'role-svg-icon',
  };

  switch (roleId) {
    case 'environment':
      // 终端窗口 + Git 分支节点
      return (
        <svg {...common}>
          <rect x="2.5" y="3.5" width="19" height="17" rx="3" />
          <path d="M6.5 9.5l2.5 2.5-2.5 2.5" />
          <circle cx="15" cy="9" r="1.5" />
          <circle cx="15" cy="15.5" r="1.5" />
          <path d="M15 10.5V14" />
          <path d="M15 12h-2.5" />
        </svg>
      );
    case 'semantic':
      // HTML 尖括号与语义标签层级
      return (
        <svg {...common}>
          <path d="M8 7L3.5 12 8 17" />
          <path d="M16 7l4.5 5L16 17" />
          <path d="M13.5 5.5l-3 13" />
        </svg>
      );
    case 'visual':
      // 调色板与画笔点缀
      return (
        <svg {...common}>
          <path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.4 0 2.3-.9 2.3-2.1 0-.6-.2-1.1-.6-1.5-.4-.4-.2-1.2.4-1.2h2.2a4 4 0 0 0 4.2-4c0-4.6-3.8-8.2-8.5-8.2Z" />
          <circle cx="7.8" cy="10.2" r="1" fill="currentColor" stroke="none" />
          <circle cx="11.2" cy="7.6" r="1" fill="currentColor" stroke="none" />
          <circle cx="15.4" cy="9.4" r="1" fill="currentColor" stroke="none" />
          <circle cx="8.8" cy="14.6" r="1" fill="currentColor" stroke="none" />
        </svg>
      );
    case 'layout':
      // 盒模型与多栏网格
      return (
        <svg {...common}>
          <rect x="3" y="3.5" width="18" height="17" rx="2.5" />
          <path d="M3 9h18" />
          <path d="M9.5 9v11.5" />
        </svg>
      );
    case 'motion':
      // 关键帧轨迹与动效星芒
      return (
        <svg {...common}>
          <path d="M4 17c3.5-8.5 7.5-9.5 11.5-2.5" />
          <path d="M15.5 4.5l1.1 2.9 2.9 1.1-2.9 1.1-1.1 2.9-1.1-2.9-2.9-1.1 2.9-1.1 1.1-2.9Z" />
          <circle cx="5.5" cy="17.5" r="1.5" />
        </svg>
      );
    case 'logic':
      // 条件分支流程节点
      return (
        <svg {...common}>
          <circle cx="6.5" cy="6.5" r="2.2" />
          <circle cx="6.5" cy="17.5" r="2.2" />
          <circle cx="17.5" cy="12" r="2.2" />
          <path d="M6.5 8.7v6.6" />
          <path d="M8.7 7.2c3.2 0 3.2 4.8 6.6 4.8" />
        </svg>
      );
    case 'dom':
      // DOM 节点树结构
      return (
        <svg {...common}>
          <rect x="8.5" y="3.5" width="7" height="4.5" rx="1.2" />
          <rect x="3" y="15.5" width="6.5" height="4.5" rx="1.2" />
          <rect x="14.5" y="15.5" width="6.5" height="4.5" rx="1.2" />
          <path d="M12 8v3.5" />
          <path d="M6.25 15.5V12h11.5v3.5" />
        </svg>
      );
    case 'interaction':
      // 交互点击指针与事件波纹
      return (
        <svg {...common}>
          <path d="M5 10a7 7 0 0 1 11.9-4.9" />
          <path d="M8.5 10.5L19 14l-4.2 1.8L13 20l-4.5-9.5Z" />
        </svg>
      );
    case 'responsive':
      // 桌面 + 手机多视口适配
      return (
        <svg {...common}>
          <rect x="2.5" y="4.5" width="13.5" height="10.5" rx="1.8" />
          <path d="M6 18.5h5" />
          <path d="M8.5 15v3.5" />
          <rect x="14" y="9" width="7.5" height="11.5" rx="1.6" fill="#ffffff" />
          <path d="M17.2 18h1.1" />
        </svg>
      );
    case 'release':
      // 站点打包发布火箭
      return (
        <svg {...common}>
          <path d="M14.5 4.5c3-.4 5 1.6 4.6 4.6-.5 3.6-3.1 6.7-6.8 8.3l-3.7-3.7c1.6-3.7 4.7-6.3 8.3-6.8Z" />
          <path d="M9.5 13.5l-3.5.5-1.5 2.5 3.5-.5" />
          <path d="M13 17l-.5 3.5 2.5-1.5.5-3.5" />
          <circle cx="14.5" cy="9.5" r="1.2" />
        </svg>
      );
    case 'tutor':
      // 导师启发灯泡
      return (
        <svg {...common}>
          <path d="M9 17.5h6" />
          <path d="M10 20.5h4" />
          <path d="M8.5 14.5c-1.8-1.2-3-3.2-3-5.4a6.5 6.5 0 1 1 13 0c0 2.2-1.2 4.2-3 5.4-.5.4-.8 1-.8 1.6H9.3c0-.6-.3-1.2-.8-1.6Z" />
        </svg>
      );
    case 'review':
      // 独立审查盾牌 + 对勾
      return (
        <svg {...common}>
          <path d="M12 3.2l7 2.8v5.5c0 4.5-3 7.9-7 9.3-4-1.4-7-4.8-7-9.3V6l7-2.8Z" />
          <path d="M9 12.2l2.1 2.1 4-4.2" />
        </svg>
      );
    case 'asset':
      // 图像画框
      return (
        <svg {...common}>
          <rect x="3" y="4.5" width="18" height="15" rx="2.5" />
          <circle cx="8.5" cy="9.5" r="1.5" />
          <path d="M21 15.5l-4.5-4.5-6.5 6.5-2.5-2.5L3 19" />
        </svg>
      );
    default:
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="8" />
          <path d="M12 8v4l2.5 2.5" />
        </svg>
      );
  }
}

export function RoleAvatar({
  roleId,
  size = 'sm',
  inverted = false,
}: {
  roleId?: string | null;
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  inverted?: boolean;
}) {
  const theme = getRoleTheme(roleId);
  const style = inverted
    ? ({
        color: 'var(--accent-contrast, #ffffff)',
        background: 'var(--role-inv-bg, rgba(255, 255, 255, 0.2))',
        borderColor: 'var(--role-inv-bd, rgba(255, 255, 255, 0.38))',
      } as React.CSSProperties)
    : ({
        color: theme.color,
        background: theme.bg,
        borderColor: theme.border,
      } as React.CSSProperties);

  return (
    <span className={`role-avatar sz-${size}`} style={style} aria-hidden="true">
      <RoleIcon roleId={roleId} />
    </span>
  );
}
