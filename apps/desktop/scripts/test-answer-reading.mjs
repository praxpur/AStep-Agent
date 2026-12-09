// Run from the repository root: node --test apps/desktop/scripts/test-answer-reading.mjs
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

const root = fileURLToPath(new URL('../', import.meta.url));
const server = await createServer({ root, configFile: false, logLevel: 'error', server: { middlewareMode: true, hmr: false } });
after(() => server.close());
const { AnswerBody } = await server.ssrLoadModule('/src/answer_body.tsx');
const html = (kind, data) => renderToStaticMarkup(createElement(AnswerBody, { kind, data }));

test('teach in reading order and render markup as text, not HTML', () => {
  const out = html('explain', {summary: '结论', explanation: '第一段\n\n第二段：`<main>`\n```html\n<main>示例</main>\n```',
    key_points: ['要点 A'], example_code: '  <script>example</script>', next_steps: ['练习 A']});
  assert.match(out, /<p>第一段<\/p><p>第二段：<code>&lt;main&gt;<\/code><\/p>/);
  assert.match(out, /<pre><code>&lt;main&gt;示例/);
  assert.match(out, /<code>  &lt;script&gt;example&lt;\/script&gt;<\/code>/);
  assert.ok(!out.includes('<script>'));
  assert.ok(out.indexOf('结论') < out.indexOf('原理与解释') && out.indexOf('关键点') < out.indexOf('示例代码') && out.indexOf('示例代码') < out.indexOf('下一步练习'));
});
test('show evidence only for a verified file and positive integer line', () => {
  const finding = {message:'导航不可见', path:'styles.css', line:12, evidence:'display: none;', hint:'检查选择器'};
  const out = html('diagnose', {findings:[{...finding,location_verified:true}]});
  assert.match(out, /styles.css:12/); assert.match(out, /查看源码证据/); assert.match(out, /display: none;/);
  for (const overrides of [{}, {location_verified:false}, {location_verified:true,line:0}, {location_verified:true,path:''}]) {
    const other = html('diagnose', {findings:[null, {...finding, ...overrides}]});
    assert.match(other, /位置待核对/); assert.ok(!other.includes('styles.css:12') && !other.includes('display: none;'));
  }
});
test('group design fields without showing empty sections, including older payloads', () => {
  const out = html('design', {summary:'布局', layout_notes:['主栏在前'], visual_notes:[], constraints:['仅用本章属性'], knowledge_ids:['CSS_BOX']});
  assert.match(out, /结构与布局/); assert.match(out, /本章约束/); assert.match(out, /CSS_BOX/); assert.ok(!out.includes('视觉与交互'));
  const old = html('explain', {summary:'旧记录'}); assert.match(old,/旧记录/); assert.ok(!old.includes('<section'));
});
