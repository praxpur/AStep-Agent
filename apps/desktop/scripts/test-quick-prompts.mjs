// From the repository root: node --test apps/desktop/scripts/test-quick-prompts.mjs
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const root = fileURLToPath(new URL('../', import.meta.url));
const server = await createServer({ root, configFile: false, logLevel: 'error', server: { middlewareMode: true, hmr: false } });
after(() => server.close());
const { promptsForIntent } = await server.ssrLoadModule('/src/quick_prompts.ts');
const role = id => ({ id, short_title: id });
const item = (role_id, intent, label, prompt = label) => ({ role_id, intent, label, prompt });
const select = (id, intent, project = [], section = []) =>
  promptsForIntent(role(id), intent, '第二章', '作品页', project, section);

test('use the selected role and intent before deduplication; keep project presets first', () => {
  const project = [item('visual', 'design', '规划'), item('visual', 'generate', '生成'), item('review', 'diagnose', '审查')];
  const section = [item('visual', 'design', '重复', '规划'), item('visual', 'design', '排版')];
  assert.deepEqual(select('visual', 'design', project, section).map(p => p.label), ['规划', '排版']);
  assert.deepEqual(select('visual', 'generate', project, section).map(p => p.label), ['生成']);
});

test('specialist Git and media shortcuts never leak into another intent', () => {
  assert.ok(select('environment', 'design').some(p => p.label === 'Git环境配置'));
  assert.ok(select('environment', 'diagnose').some(p => p.label === 'Git命令查询'));
  assert.ok(select('asset', 'design').some(p => p.label === '目录与引用规划'));
  for (const id of ['environment', 'asset']) {
    for (const mode of ['design', 'diagnose']) {
      assert.ok(select(id, mode).every(p => p.intent === mode && p.role_id === id));
    }
  }
  assert.ok(!select('environment', 'generate').some(p => /Git|仓库/.test(p.label)));
});

test('a missing per-mode preset uses the same mode, assignment and role, never another prompt', () => {
  const design = select('semantic', 'design', [item('semantic', 'generate', '构建页面')]);
  assert.deepEqual(design.map(p => [p.role_id, p.intent]), [['semantic', 'design']]);
  assert.match(design[0].prompt, /作品页/);
  assert.match(design[0].prompt, /不修改代码/);
  const tutor = select('tutor', 'explain', [item('tutor', 'diagnose', '旧版诊断指令')]);
  assert.deepEqual(tutor.map(p => p.intent), ['explain']);
  assert.ok(select('review', 'diagnose').every(p => p.role_id === 'review' && p.intent === 'diagnose'));
});
