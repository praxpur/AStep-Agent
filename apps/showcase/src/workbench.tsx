import { useEffect, useRef, useState } from 'react';
import { RoleIcon } from '../../desktop/src/role_icons';
import mountain from './assets/lushan.webp';
import { Tabs } from './tabs';

const demoTabs = [
  { id: 'preview', label: '代码与预览' },
  { id: 'assistant', label: 'AI 助教' },
  { id: 'diff', label: 'Diff 审核' },
] as const;

const original = ['<div class="poem">', '  <h2>望庐山瀑布</h2>', '  <p>飞流直下三千尺，</p>', '  <p>疑是银河落九天。</p>', '</div>'];
const proposal = ['<article class="poem">', '  <h1>望庐山瀑布</h1>', '  <p>飞流直下三千尺，</p>', '  <p>疑是银河落九天。</p>', '</article>'];
const reviewItems = [
  { id: 'article', title: '容器开闭标签一起替换', lines: [0, 4] },
  { id: 'heading', title: '诗题所在行可独立调整', lines: [1] },
] as const;
const question = '网页能正常打开，为什么还要调整标题和标签？';

function CodeLine({ line }: { line: string }) {
  return line.split(/("[^"]*"|<\/?[a-z][\w-]*|>)/).map((token, index) => {
    if (token.startsWith('"')) return <span className="code-string" key={index}>{token}</span>;
    if (token.startsWith('<') || token === '>') return <span className="code-tag" key={index}>{token}</span>;
    return token;
  });
}

function checkPoemStructure(lines: string[]) {
  const container = /^<(div|article) class="poem">$/.exec(lines[0])?.[1];
  return Boolean(container && lines.at(-1) === `</${container}>` && /^\s*<(h1|h2)>[^<>]+<\/\1>$/.test(lines[1]));
}

export function Workbench() {
  const [tab, setTab] = useState('preview');
  const [view, setView] = useState('desktop');
  const [asked, setAsked] = useState(false);
  const [generated, setGenerated] = useState(false);
  const [decisions, setDecisions] = useState<Record<string, 'accept' | 'reject'>>({});
  const [applied, setApplied] = useState(false);
  const [reviewError, setReviewError] = useState(false);
  const answer = useRef<HTMLParagraphElement>(null);
  const complete = reviewItems.every(({ id }) => decisions[id] !== undefined);
  const acceptedLines = reviewItems.flatMap<number>(({ id, lines }) => decisions[id] === 'accept' ? [...lines] : []);
  const selectedPoem = original.map((line, index) => acceptedLines.includes(index) ? proposal[index] : line);
  const poem = applied ? selectedPoem : original;
  const code = ['<!doctype html>', '<html lang="zh-CN">', '<body>', '  <main>', ...poem.map((line) => `    ${line}`), '  </main>', '</body>', '</html>'];

  useEffect(() => {
    if (asked) answer.current?.focus();
  }, [asked]);

  function openTab(id: string) {
    setTab(id);
    document.getElementById(`demo-tab-${id}`)?.focus();
  }

  function setDecision(id: string, decision: 'accept' | 'reject') {
    if (applied) return;
    setDecisions((previous) => ({ ...previous, [id]: decision }));
  }

  function setAllDecisions(decision: 'accept' | 'reject') {
    if (applied) return;
    setDecisions({ article: decision, heading: decision });
  }

  function applySelection() {
    if (!complete) return;
    if (applied) {
      openTab('preview');
    } else if (checkPoemStructure(selectedPoem)) {
      setReviewError(false);
      setApplied(true);
    } else {
      setReviewError(true);
    }
  }

  function resetDemo() {
    setApplied(false);
    setAsked(false);
    setGenerated(false);
    setDecisions({});
    setReviewError(false);
    openTab('assistant');
  }

  return (
    <>
      <div id="demo" className="workbench" aria-label="工作台交互演示">
        <div className="workbench-titlebar">
          <div className="window-dots" aria-hidden="true"><i /><i /><i /></div>
          <span>唐代诗人专题站</span>
          <a className="demo-launch" href="/workbench/">打开在线工作台 →</a>
        </div>
        <Tabs name="demo" label="工作台演示模式" tabs={demoTabs} active={tab} onChange={setTab} />

        <div role="tabpanel" id="demo-panel-preview" aria-labelledby="demo-tab-preview" tabIndex={0} hidden={tab !== 'preview'}>
          <div className="demo-stage editor-layout">
            <div className="editor-pane">
              <div className="pane-bar"><span className="file-mark" aria-hidden="true">&lt;/&gt;</span> index.html</div>
              <ol className="code-list">
                {code.map((line, index) => <li key={index}><code><CodeLine line={line} /></code></li>)}
              </ol>
            </div>
            <div className="preview-pane">
              <div className="pane-bar preview-bar">
                <span>页面预览</span>
                <div className="view-buttons" role="group" aria-label="预览视口">
                  <button type="button" aria-pressed={view === 'desktop'} onClick={() => setView('desktop')}>桌面</button>
                  <button type="button" aria-pressed={view === 'mobile'} onClick={() => setView('mobile')}>手机</button>
                </div>
              </div>
              <div className={`preview-canvas ${view === 'mobile' ? 'mobile-canvas' : ''}`}>
                <div className="poem-page">
                  <div className="poem-nav"><span>唐诗拾遗</span><span>山水篇</span></div>
                  <div className="poem-art">
                    <img src={mountain} alt="" fetchPriority="high" />
                    <div className="poem-copy">
                      <span>唐 · 李白</span>
                      <strong>望庐山瀑布</strong>
                      <p>飞流直下三千尺，<br />疑是银河落九天。</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div role="tabpanel" id="demo-panel-assistant" aria-labelledby="demo-tab-assistant" tabIndex={0} hidden={tab !== 'assistant'}>
          <div className="demo-stage assistant-stage">
            <div className="assistant-person"><span className="assistant-icon"><RoleIcon roleId="semantic" /></span><div><strong>语义结构</strong><small>第 2 章 · HTML 标签</small></div></div>
            {asked ? (
              <>
                <p className="student-message">{question}</p>
                <p className="assistant-message" ref={answer} tabIndex={-1}>诗文是可独立阅读的内容，可以用 <code>&lt;article&gt;</code> 标记。诗题也是全页的主标题，可以从 <code>&lt;h2&gt;</code> 调整为 <code>&lt;h1&gt;</code>。容器的开始和结束标签需要一起改。</p>
                <button type="button" className="stage-button" onClick={() => { setGenerated(true); openTab('diff'); }}>
                  {generated ? '查看已生成的 Diff' : '按此方案生成'}
                </button>
              </>
            ) : (
              <button type="button" className="stage-button sample-question" onClick={() => setAsked(true)}>{question}</button>
            )}
          </div>
        </div>

        <div role="tabpanel" id="demo-panel-diff" aria-labelledby="demo-tab-diff" tabIndex={0} hidden={tab !== 'diff'}>
          <div className="demo-stage diff-stage">
            {!generated ? <p className="assistant-message">先向助教提问，查看方案并选择生成后，才会出现可审阅的 Diff。</p> : <>
            <div className="diff-intro">
              <div>
                <strong>调整诗文区的 HTML 结构</strong>
                <span>index.html</span>
              </div>
              <div className="demo-vsc-toolbar">
                <span className="demo-review-progress" role="status">已审阅 {Object.keys(decisions).length} / {reviewItems.length} 项</span>
                {!applied && (
                  <>
                    <button type="button" className="demo-batch-btn accept" onClick={() => setAllDecisions('accept')}>✓ 全部接受</button>
                    <button type="button" className="demo-batch-btn reject" onClick={() => setAllDecisions('reject')}>✕ 全部拒绝</button>
                  </>
                )}
              </div>
            </div>

            <div className="demo-vsc-diff" aria-label="VS Code 风格红蓝交互 Diff">
              {[
                { kind: 'hunk' as const, id: 'article', label: '关联 #1 · 容器开闭标签联动', lineIdx: 0, lineNum: 5 },
                { kind: 'hunk' as const, id: 'heading', label: '独立 #2 · 诗题所在行', lineIdx: 1, lineNum: 6 },
                { kind: 'ctx' as const, lineIdx: 2, lineNum: 7 },
                { kind: 'ctx' as const, lineIdx: 3, lineNum: 8 },
                { kind: 'hunk' as const, id: 'article', label: '关联 #1 · 联动闭合标签', lineIdx: 4, lineNum: 9, linkedMirror: true },
              ].map((row) => {
                if (row.kind === 'ctx') {
                  return (
                    <div key={`ctx-${row.lineIdx}`} className="demo-vsc-row">
                      <span className="demo-vsc-num">{row.lineNum}</span>
                      <span className="demo-vsc-sign" aria-hidden="true"> </span>
                      <code>{original[row.lineIdx]}</code>
                    </div>
                  );
                }
                const decision = decisions[row.id];
                return (
                  <div key={`hunk-${row.lineIdx}`} className={`demo-vsc-hunk ${decision ? `decided-${decision}` : ''}`}>
                    <div className="demo-vsc-hunk-bar" role={row.linkedMirror ? undefined : 'group'} aria-label={row.linkedMirror ? undefined : row.label}>
                      <span className="demo-vsc-chip">
                        {row.label}
                        {decision === 'accept' && <em className="demo-vsc-state accept">已接受</em>}
                        {decision === 'reject' && <em className="demo-vsc-state reject">已拒绝</em>}
                      </span>
                      {!applied && (
                        <div className="demo-vsc-actions">
                          <button
                            type="button"
                            className={`demo-vsc-btn accept ${decision === 'accept' ? 'active' : ''}`}
                            aria-pressed={decision === 'accept'}
                            onClick={() => setDecision(row.id, 'accept')}
                          >✓ 接受</button>
                          <button
                            type="button"
                            className={`demo-vsc-btn reject ${decision === 'reject' ? 'active' : ''}`}
                            aria-pressed={decision === 'reject'}
                            onClick={() => setDecision(row.id, 'reject')}
                          >✕ 拒绝</button>
                        </div>
                      )}
                    </div>
                    <div className={`demo-vsc-row is-del ${decision === 'accept' ? 'is-superseded' : decision === 'reject' ? 'is-kept' : ''}`}>
                      <span className="demo-vsc-num">{row.lineNum}</span>
                      <span className="demo-vsc-sign" aria-hidden="true">{decision === 'reject' ? ' ' : '−'}</span>
                      <code>{original[row.lineIdx]}</code>
                    </div>
                    <div className={`demo-vsc-row is-add ${decision === 'accept' ? 'is-kept' : decision === 'reject' ? 'is-discarded' : ''}`}>
                      <span className="demo-vsc-num">{row.lineNum}</span>
                      <span className="demo-vsc-sign" aria-hidden="true">+</span>
                      <code>{proposal[row.lineIdx]}</code>
                    </div>
                  </div>
                );
              })}
            </div>

            {reviewError && <p role="alert">所选代码未通过标签配对检查，请调整审阅决定。</p>}
            <div className="diff-actions">
              <button type="button" className="stage-button" disabled={!complete} onClick={applySelection}>{applied ? '返回预览' : !complete || acceptedLines.length ? '校验并应用所选改动' : '完成审阅，保留原代码'}</button>
              {applied && <button type="button" className="reset-button" onClick={resetDemo}>重置示例</button>}
            </div>
            </>}
          </div>
        </div>

        <div className="workbench-status">
          <span><i aria-hidden="true" /> <span role="status">{applied ? (acceptedLines.length ? '已校验并应用所选改动' : '已拒绝全部改动，示例代码保留') : '示例项目已载入'}</span></span>
          <span>HTML <span aria-hidden="true">·</span> CSS <span aria-hidden="true">·</span> JS</span>
        </div>
      </div>
      <p className="demo-caption">工作台交互示例 · 内置演示数据 · <a href="/workbench/">进入完整工作台 →</a></p>
    </>
  );
}
