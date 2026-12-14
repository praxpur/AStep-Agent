import { editor, type Token } from 'monaco-editor';
import { createContext, memo, useContext, useEffect, useId, useMemo, useRef, useState } from 'react';

export const StreamingAnswer = createContext(false);

const names = {
  html: 'HTML', css: 'CSS', javascript: 'JavaScript', typescript: 'TypeScript',
  json: 'JSON', shell: 'Shell', powershell: 'PowerShell', markdown: 'Markdown',
};
type Language = keyof typeof names;
const aliases = new Map<string, Language>([
  ['htm', 'html'], ['js', 'javascript'], ['mjs', 'javascript'], ['ts', 'typescript'],
  ['sh', 'shell'], ['bash', 'shell'], ['zsh', 'shell'], ['git', 'shell'],
  ['ps1', 'powershell'], ['pwsh', 'powershell'], ['md', 'markdown'],
]);

function languageOf(hint: string, source: string): Language | undefined {
  const id = hint.trim().toLowerCase();
  if (id) return Object.hasOwn(names, id) ? id as Language : aliases.get(id);
  // Older answers don't carry a language. Only guess for recognizable snippets.
  const s = source.trimStart();
  if (/^<(?:!doctype\s|!--|\/?[a-z][\w-]*[\s/>])/i.test(s)) return 'html';
  if (/^(?:git|npm|npx|pnpm|yarn|cd|node|echo)\s|^#!.*\bsh\b/i.test(s)) return 'shell';
  if (/^(?:const|let|var|function|import|export|class)\s|^(?:document|console|window)\./.test(s)) return 'javascript';
  if (/^(?:\[|\{)/.test(s)) {
    try { JSON.parse(s); return 'json'; } catch { return; }
  }
  if (/^[^{};\n]+\s*\{\s*[\w-]+\s*:|^[\w-]+\s*:[^{};\n]+;/.test(s)) return 'css';
}

function tokenKind(type: string) {
  if (/^(attribute\.name|string\.key|variable|type\.identifier)/.test(type)) return 'property';
  if (/^(attribute\.value\.(?:number|unit)|number|constant)/.test(type)) return 'number';
  if (/^(attribute\.value|string|regexp)/.test(type)) return 'value';
  if (/^(keyword|tag|type|metatag)/.test(type)) return 'keyword';
  if (type.startsWith('comment')) return 'comment';
}

const ready = new Map<Language, Promise<void>>();

function loadLexer(lexer: Language) {
  // Monaco registers tokenizers lazily. Wait on an empty sample, then use offsets
  // on the original text. Never inject HTML or create a second editor/model.
  if (!ready.has(lexer)) {
    ready.set(lexer, editor.colorize('', lexer, {}).then(() => {}).catch(error => {
      ready.delete(lexer);
      throw error;
    }));
  }
  return ready.get(lexer)!;
}

function tokenize(source: string, lexer: Language) {
  // An isolated CSS declaration in a finding needs declaration context.
  const declaration = lexer === 'css' && /^\s*[\w-]+\s*:/.test(source) && !source.includes('{');
  return declaration ? editor.tokenize('a {\n' + source, lexer).slice(1) : editor.tokenize(source, lexer);
}

function renderLine(line: string, tokens?: Token[]) {
  if (!tokens?.length) return line;
  return tokens.map(({ offset, type }, i) => {
    const value = line.slice(offset, tokens[i + 1]?.offset);
    const kind = type.startsWith('string') && /^\s*:/.test(line.slice(offset + value.length))
      ? 'property' : tokenKind(type);
    return kind ? <span key={offset} className={'syntax-' + kind}>{value}</span> : value;
  });
}

const PREVIEW_LINES = 8;
const FOLD_AFTER = 12;

export const AnswerCode = memo(function AnswerCode({ source, language = '' }: { source: string; language?: string }) {
  const streaming = useContext(StreamingAnswer);
  const id = useId();
  const lang = useMemo(() => languageOf(language, source), [language, source]);
  const lines = useMemo(() => source.split(/\r\n?|\n/), [source]);
  const foldable = !streaming && lines.length > FOLD_AFTER;
  const [expanded, setExpanded] = useState(false);
  const [wrap, setWrap] = useState(true);
  const [numbers, setNumbers] = useState(false);
  const [copy, setCopy] = useState<'idle' | 'done' | 'manual'>('idle');
  const timer = useRef<number | undefined>(undefined);
  // JSON's own tokenizer requires an editor model. JS also recognizes its literals.
  const lexer = lang === 'json' ? 'javascript' : lang;
  const [loaded, setLoaded] = useState<Language>();
  useEffect(() => {
    let cancelled = false;
    if (lexer) {
      loadLexer(lexer).then(() => {
        if (!cancelled) setLoaded(lexer);
      }).catch(() => { /* Preserve readable plain text on failure. */ });
    }
    return () => { cancelled = true; };
  }, [lexer]);
  // Tokenize in the same render as each new chunk, avoiding a flash of plain text.
  const tokens = useMemo(() => {
    if (!lexer || lexer !== loaded) return;
    try { return tokenize(source, lexer); } catch { return; }
  }, [source, lexer, loaded]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copySource() {
    window.clearTimeout(timer.current);
    try {
      await navigator.clipboard.writeText(source);
      setCopy('done');
      timer.current = window.setTimeout(() => setCopy('idle'), 1800);
    } catch {
      setCopy('manual');
    }
  }

  const shown = foldable && !expanded ? lines.slice(0, PREVIEW_LINES) : lines;
  return <figure className="answer-code">
    <figcaption>
      <span className="code-language">{lang ? names[lang] : '文本'}</span>
      <button type="button" aria-label="显示行号" title="显示行号" aria-pressed={numbers} onClick={() => setNumbers(!numbers)}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M8 5h9M8 10h9M8 15h9M2 3l1.5-1v5M2 12a1.6 1.6 0 0 1 3 1l-3 4h3"/></svg>
      </button>
      <button type="button" aria-label="自动换行" title="自动换行" aria-pressed={wrap} onClick={() => setWrap(!wrap)}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M2 4h16M2 9h13a3 3 0 0 1 0 6h-5m2-2.5L9.5 15l2.5 2.5M2 15h4"/></svg>
      </button>
      <button type="button" className="code-copy" disabled={streaming} onClick={copySource}
        title={streaming ? '回答完成后可复制完整代码' : '复制完整代码'}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="7" y="7" width="10" height="11" rx="2"/><path d="M4 13H3a1 1 0 0 1-1-1V4a2 2 0 0 1 2-2h8a1 1 0 0 1 1 1v1"/></svg>
        <span aria-live="polite">{copy === 'done' ? '已复制' : '复制'}</span>
      </button>
    </figcaption>
    {copy === 'manual' && <label className="code-manual">请按 Ctrl+C 手动复制完整代码
      <textarea autoFocus readOnly value={source} onFocus={e => e.currentTarget.select()} onBlur={() => setCopy('idle')} />
    </label>}
    <pre id={id} tabIndex={0} data-wrap={wrap} data-numbers={numbers}><code>{shown.map((line, i) =>
      <span className="code-line" data-line={i + 1} key={i}>{renderLine(line, tokens?.[i])}{i < shown.length - 1 && '\n'}</span>
    )}</code></pre>
    {foldable && <button className="code-fold" type="button" aria-expanded={expanded} aria-controls={id}
      onClick={() => setExpanded(!expanded)}>{expanded ? '收起代码' : '展开剩余 ' + (lines.length - PREVIEW_LINES) + ' 行'}</button>}
  </figure>;
});
