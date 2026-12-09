import React, { Fragment, useId } from 'react';

type Data = Record<string, unknown>;
const text = (v: unknown) => typeof v === 'string' ? v : '';
const strings = (v: unknown) => Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && !!x.trim()) : [];
const record = (v: unknown): v is Data => typeof v === 'object' && v !== null && !Array.isArray(v);

// Only two inline conventions. Model strings (including HTML and links) remain React text.
export function Inline({ value }: { value: string }) {
  return <>{value.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/g).map((token, i) =>
    token.startsWith('`') && token.endsWith('`') && token.length > 2
      ? <code key={i}>{token.slice(1, -1)}</code>
      : token.startsWith('**') && token.endsWith('**') && token.length > 4
        ? <strong key={i}>{token.slice(2, -2)}</strong>
        : <Fragment key={i}>{token}</Fragment>)}</>;
}

function Prose({ value }: { value: string }) {
  // Render ordinary paragraphs and fenced examples without evaluating markup.
  const blocks: React.ReactNode[] = [];
  let lines: string[] = [];
  let fence: number | null = null;
  const flush = () => {
    const content = lines.join('\n');
    if (fence !== null) blocks.push(<pre key={blocks.length}><code>{content}</code></pre>);
    else if (content.trim()) blocks.push(<p key={blocks.length}><Inline value={content} /></p>);
    lines = [];
  };
  for (const line of value.replace(/\r\n?/g, '\n').split('\n')) {
    const marker = /^\s*(`{3,})([^\s`]*)\s*$/.exec(line);
    if (fence === null && marker) { flush(); fence = marker[1].length; }
    else if (fence !== null && marker && !marker[2] && marker[1].length >= fence) { flush(); fence = null; }
    else if (fence === null && !line.trim()) flush();
    else lines.push(line);
  }
  if (lines.length) flush();
  return <>{blocks}</>;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  const id = useId();
  return <section className="answer-section" aria-labelledby={id}><h4 id={id}>{title}</h4>{children}</section>;
}

function Items({ title, values, ordered = false }: { title: string; values: unknown; ordered?: boolean }) {
  const items = strings(values);
  if (!items.length) return null;
  const List = ordered ? 'ol' : 'ul';
  return <Section title={title}><List>{items.map((s, i) => <li key={i}><Inline value={s} /></li>)}</List></Section>;
}

function Findings({ values }: { values: unknown }) {
  const findings = Array.isArray(values) ? values.filter(record) : [];
  if (!findings.length) return null;
  return <Section title="诊断发现"><ol className="answer-findings">{findings.map((f, i) => {
    const path = text(f.path), evidence = text(f.evidence);
    const verified = f.location_verified === true && !!path && typeof f.line === 'number' && Number.isInteger(f.line) && f.line > 0;
    return <li key={i}>
      <p><Inline value={text(f.message)} /></p>
      <small>{verified ? <><code>{path}:{String(f.line)}</code> · 已核对位置</>
        : <>{path && <><code>{path}</code> · </>}位置待核对</>}</small>
      {verified && evidence && <details><summary>查看源码证据</summary><pre><code>{evidence}</code></pre></details>}
      {text(f.hint) && <p><span className="answer-label">排查方法：</span><Inline value={text(f.hint)} /></p>}
    </li>;
  })}</ol></Section>;
}

export function AnswerBody({ data, kind, exampleActions }: {
  data: Data; kind: 'explain' | 'design' | 'diagnose'; exampleActions?: React.ReactNode;
}) {
  const example = text(data.example_code);
  return <div className="answer-reading">
    {text(data.summary).trim() && <p className="answer-lead"><Inline value={text(data.summary)} /></p>}
    {kind === 'explain' ? <>
      {text(data.explanation).trim() && <Section title="原理与解释"><Prose value={text(data.explanation)} /></Section>}
      <Items title="关键点" values={data.key_points} />
      {example.trim() && <Section title="示例代码 / 命令"><pre><code>{example}</code></pre>{exampleActions}</Section>}
      <Items title="下一步练习" values={data.next_steps} ordered />
    </> : kind === 'design' ? <>
      <Items title="结构与布局" values={data.layout_notes} />
      <Items title="视觉与交互" values={data.visual_notes} />
      <Items title="本章约束" values={data.constraints} />
      {!!strings(data.knowledge_ids).length && <details><summary>关联知识点</summary><ul>
        {strings(data.knowledge_ids).map((id, i) => <li key={i}><code>{id}</code></li>)}</ul></details>}
    </> : <>
      <Findings values={data.findings} />
      <Items title="后续建议" values={data.suggestions} ordered />
    </>}
  </div>;
}
