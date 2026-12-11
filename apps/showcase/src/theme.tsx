import { useEffect, useState } from 'react';

const key = 'astep-agent:appearance';
const query = '(prefers-color-scheme: dark)';
type Preference = 'system' | 'light' | 'dark';

function asPreference(value: string | null | undefined): Preference {
  return value === 'light' || value === 'dark' ? value : 'system';
}

function applyAppearance(preference: Preference, systemDark: boolean) {
  const dark = preference === 'dark' || (preference === 'system' && systemDark);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.dataset.themePreference = preference;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#171222' : '#f8f7fc');
}

export function ThemePicker() {
  const [preference, setPreference] = useState<Preference>(() => asPreference(document.documentElement.dataset.themePreference));

  useEffect(() => {
    const media = window.matchMedia(query);
    const sync = () => applyAppearance(preference, media.matches);
    sync();
    if (preference === 'system') media.addEventListener('change', sync);
    return () => media.removeEventListener('change', sync);
  }, [preference]);

  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key === key || event.key === null) setPreference(asPreference(event.newValue));
    };
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, []);

  function choose(value: string) {
    const next = asPreference(value);
    applyAppearance(next, window.matchMedia(query).matches);
    setPreference(next);
    try { window.localStorage.setItem(key, next); } catch { /* still apply within this tab */ }
  }

  return (
    <select className="theme-picker" aria-label="外观主题" value={preference} onChange={(event) => choose(event.currentTarget.value)}>
      <option value="system">跟随系统</option>
      <option value="light">浅色</option>
      <option value="dark">深色</option>
    </select>
  );
}
