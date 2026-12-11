import type { KeyboardEvent } from 'react';

type TabsProps = {
  name: string;
  label: string;
  tabs: readonly { id: string; label: string; skill?: string }[];
  active: string;
  onChange: (id: string) => void;
};

export function Tabs({ name, label, tabs, active, onChange }: TabsProps) {
  function handleKey(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const targets: Record<string, number> = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    const target = targets[event.key];
    if (typeof target !== 'number') return;

    event.preventDefault();
    onChange(tabs[target].id);
    event.currentTarget.parentElement?.querySelectorAll('button')[target]?.focus();
  }

  return (
    <div role="tablist" aria-label={label} className={`${name}-tabs`}>
      {tabs.map((tab, index) => (
        <button key={tab.id} id={`${name}-tab-${tab.id}`} type="button" role="tab"
          aria-selected={active === tab.id} aria-controls={`${name}-panel-${tab.id}`}
          tabIndex={active === tab.id ? 0 : -1} onClick={() => onChange(tab.id)}
          onKeyDown={(event) => handleKey(event, index)}>
          {tab.skill && <span>{tab.skill}</span>}
          {tab.label}
        </button>
      ))}
    </div>
  );
}
