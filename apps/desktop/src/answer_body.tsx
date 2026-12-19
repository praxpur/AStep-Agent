import { memo, useContext, useId, type ReactNode } from 'react';
import Markdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { AnswerCode, StreamingAnswer } from './answer_code';

export type SourceLocation = { path: string; line: number; evidence: string };
type SourceHandler = (source: SourceLocation) => void;

type Data = Record<string, unknown>;
const text = (v: unknown) => typeof v === 'string' ? v : '';
const strings = (v: unknown) => Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string' && !!x.trim()) : [];
const record = (v: unknown): v is Data => typeof v === 'object' && v !== null && !Array.isArray(v);
type MarkdownNode = { type: string; value?: string; children?: MarkdownNode[] };

// Normalize space entities that survived Markdown decoding. Code nodes retain the original text.
function normalizeProseSpaces() {
  return function visit(node: MarkdownNode) {
    if (node.type === 'text' && node.value) {
      node.value = node.value.replace(/&(?:amp;)*#(?:x0*20|0*32);/gi, ' ');
    }
    node.children?.forEach(visit);
  };
}

const plugins = [remarkGfm, normalizeProseSpaces];

// Model output is read-only. Raw tags remain text, including HTML examples.
// No model-supplied navigation, remote image loads or interactive controls.
const components: Components = {
  a: ({ children }) => <span>{children}</span>,
  img: ({ alt }) => <span>{alt || '图片'}</span>,
  input: ({ checked }) => <input type="checkbox" disabled checked={!!checked} />,
  table: ({ children }) => <div className="answer-table" tabIndex={0}><table>{children}</table></div>,
  pre: ({ node, children }) => {
    const code = node?.children[0];
    if (code?.type !== 'element' || code.tagName !== 'code') return <pre>{children}</pre>;
    const language = /(?:^|\s)language-(\S+)/.exec(String(code.properties.className ?? ''))?.[1];
    const source = code.children.map(child => child.type === 'text' ? child.value : '').join('');
    // Markdown adds one trailing newline to a block, even if the author didn't.
    return <AnswerCode source={source.replace(/\n$/, '')} language={language} />;
  },
};

// Compact summaries and file rationales can be inside buttons. Never nest block controls.
const inlineElements = ['code', 'strong', 'em', 'del', 'br'];
export const Inline = memo(function Inline({ value }: { value: string }) {
  return <Markdown remarkPlugins={plugins} allowedElements={inlineElements} unwrapDisallowed>{value}</Markdown>;
});

export const Prose = memo(function Prose({ value }: { value: string }) {
  return <div className="answer-prose"><Markdown remarkPlugins={plugins} components={components}>{value}</Markdown></div>;
});

function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return <section className="answer-section" aria-labelledby={id}><h4 id={id}>{title}</h4>{children}</section>;
}

function Items({ title, values, ordered = false }: { title: string; values: unknown; ordered?: boolean }) {
  const items = strings(values);
  if (!items.length) return null;
  const List = ordered ? 'ol' : 'ul';
  return <Section title={title}><List>{items.map((s, i) => <li key={i}><Prose value={s} /></li>)}</List></Section>;
}

function Findings({ values, onLocate }: { values: unknown; onLocate?: SourceHandler }) {
  const streaming = useContext(StreamingAnswer);
  const findings = Array.isArray(values) ? values.filter(record) : [];
  if (!findings.length) return null;
  return <ol className="answer-findings" aria-label="诊断发现">{findings.map((f, i) => {
    const path = text(f.path), evidence = text(f.evidence);
    const verified = f.location_verified === true && !!path && typeof f.line === 'number' && Number.isInteger(f.line) && f.line > 0;
    return <li key={i}>
      <Prose value={text(f.message)} />
      {streaming ? null : verified && evidence.trim() ? (
        <div className="answer-source">
          <button type="button" className="source-link" disabled={!onLocate}
            title="在编辑器中定位并高亮这段源码" aria-label={`定位源码 ${path}:${f.line}`}
            onClick={() => onLocate?.({ path, line: Number(f.line), evidence })}>
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M11 3h6v6M17 3l-9 9M8 4H4a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1v-4"/></svg>
            <code>{path}:{String(f.line)}</code>
          </button>
          <details className="answer-evidence" open>
            <summary>源码证据 <span>已核对位置</span></summary>
            <AnswerCode language={path.split('.').pop()} source={evidence} />
          </details>
        </div>
      ) : <small>{path && <><code>{path}</code> · </>}位置待核对</small>}
      {text(f.hint).trim() && <Section title="排查方法"><Prose value={text(f.hint)} /></Section>}
    </li>;
  })}</ol>;
}

export function AnswerBody({ data, kind, exampleActions, onLocate }: {
  data: Data; kind: 'explain' | 'design' | 'diagnose'; exampleActions?: ReactNode; onLocate?: SourceHandler;
}) {
  const example = text(data.example_code);
  const explanation = text(data.explanation).trim();
  const summary = text(data.summary).trim();
  const points = strings(data.key_points);
  const steps = strings(data.next_steps);
  return <div className="answer-reading">
    {summary && <div className="answer-lead"><Prose value={summary} /></div>}
    {kind === 'explain' ? <>
      {example.trim() && <div className="answer-example">
        <AnswerCode source={example} language={text(data.example_language)} />
        {exampleActions}
      </div>}
      {explanation && explanation !== summary && <Prose value={explanation} />}
      {points.length === 1 ? <aside className="answer-tip" aria-label="提示">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18h6m-5 3h4m-5-6c0-2-3-2-3-7a6 6 0 1 1 12 0c0 5-3 5-3 7Z" /></svg>
        <Prose value={points[0]} />
      </aside> : <Items title="关键点" values={points} />}
      {steps.length === 1 ? <Section title="动手试试"><Prose value={steps[0]} /></Section>
        : <Items title="动手试试" values={steps} ordered />}
    </> : kind === 'design' ? <>
      <Items title="结构与布局" values={data.layout_notes} />
      <Items title="视觉与交互" values={data.visual_notes} />
      <Items title="本章约束" values={data.constraints} />
      {!!strings(data.knowledge_ids).length && <details><summary>关联知识点</summary><ul>
        {strings(data.knowledge_ids).map((id, i) => <li key={i}><code>{id}</code></li>)}</ul></details>}
    </> : <>
      <Findings values={data.findings} onLocate={onLocate} />
      <Items title="后续建议" values={data.suggestions} ordered />
    </>}
  </div>;
}
