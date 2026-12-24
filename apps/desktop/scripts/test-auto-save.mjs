// From the repository root: node --test apps/desktop/scripts/test-auto-save.mjs
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const root = fileURLToPath(new URL('../', import.meta.url));
const server = await createServer({ root, configFile: false, logLevel: 'error', server: { middlewareMode: true, hmr: false } });
after(() => server.close());
const { createAutoSaveController } = await server.ssrLoadModule('/src/auto_save.ts');

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test('debounces rapid edits into a single persist call and transitions pending -> saving -> saved', async () => {
  let text = 'v0';
  let savedText = 'v0';
  let persistCalls = 0;
  const statuses = [];

  const ctrl = createAutoSaveController({
    delayMs: 35,
    blurDelayMs: 10,
    canSave: () => text !== savedText,
    isBusy: () => false,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      savedText = text;
      return { saved: true, stillDirty: false };
    },
    onStatusChange: (s) => statuses.push(s),
  });

  text = 'v1';
  ctrl.schedule();
  await wait(15);
  text = 'v2';
  ctrl.schedule();
  await wait(15);
  text = 'v3';
  ctrl.schedule();

  assert.equal(persistCalls, 0);
  await wait(60);
  assert.equal(persistCalls, 1);
  assert.equal(savedText, 'v3');
  assert.deepEqual(statuses, ['pending', 'saving', 'saved']);
  ctrl.dispose();
});

test('serializes edits that occur while a save is in flight', async () => {
  let text = 'v0';
  let savedText = 'v0';
  let activeSaves = 0;
  let maxConcurrent = 0;
  let persistCalls = 0;
  let releaseFirst;
  const firstInFlight = new Promise((resolve) => {
    releaseFirst = resolve;
  });

  const ctrl = createAutoSaveController({
    delayMs: 25,
    blurDelayMs: 10,
    canSave: () => text !== savedText,
    isBusy: () => false,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      activeSaves += 1;
      maxConcurrent = Math.max(maxConcurrent, activeSaves);
      const snapshot = text;
      if (persistCalls === 1) {
        await firstInFlight;
      }
      savedText = snapshot;
      activeSaves -= 1;
      return { saved: true, stillDirty: text !== savedText };
    },
    onStatusChange: () => {},
  });

  text = 'v1';
  ctrl.schedule();
  await wait(45);
  assert.equal(persistCalls, 1);
  assert.equal(ctrl.isSaving(), true);

  // Edit while first save is still in flight
  text = 'v2';
  ctrl.schedule();
  assert.equal(persistCalls, 1);

  releaseFirst();
  await wait(60);

  assert.equal(maxConcurrent, 1);
  assert.equal(persistCalls, 2);
  assert.equal(savedText, 'v2');
  ctrl.dispose();
});

test('scheduleOnBlur triggers save after blurDelayMs and cancel prevents it', async () => {
  let text = 'v1';
  let savedText = 'v0';
  let persistCalls = 0;

  const ctrl = createAutoSaveController({
    delayMs: 200,
    blurDelayMs: 20,
    canSave: () => text !== savedText,
    isBusy: () => false,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      savedText = text;
      return { saved: true, stillDirty: false };
    },
    onStatusChange: () => {},
  });

  ctrl.scheduleOnBlur();
  ctrl.cancel();
  await wait(45);
  assert.equal(persistCalls, 0);

  ctrl.scheduleOnBlur();
  await wait(45);
  assert.equal(persistCalls, 1);
  assert.equal(savedText, 'v1');
  ctrl.dispose();
});

test('flush awaits in-flight save and persists remaining dirty edits', async () => {
  let text = 'v1';
  let savedText = 'v0';
  let persistCalls = 0;
  let releaseFirst;
  const firstInFlight = new Promise((resolve) => {
    releaseFirst = resolve;
  });

  const ctrl = createAutoSaveController({
    delayMs: 500,
    blurDelayMs: 100,
    canSave: () => text !== savedText,
    isBusy: () => false,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      const snapshot = text;
      if (persistCalls === 1) await firstInFlight;
      savedText = snapshot;
      return { saved: true, stillDirty: text !== savedText };
    },
    onStatusChange: () => {},
  });

  const p1 = ctrl.flush();
  await wait(15);
  text = 'v2';
  ctrl.schedule();
  releaseFirst();
  await p1;
  const ok = await ctrl.flush();
  assert.equal(ok, true);
  assert.equal(savedText, 'v2');
  assert.equal(persistCalls, 2);
  ctrl.dispose();
});

test('stops retrying on conflict or error', async () => {
  let text = 'v1';
  const savedText = 'v0';
  let persistCalls = 0;
  const statuses = [];

  const ctrl = createAutoSaveController({
    delayMs: 20,
    canSave: () => text !== savedText,
    isBusy: () => false,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      return { saved: false, conflict: true, error: 'REVISION_CONFLICT' };
    },
    onStatusChange: (s) => statuses.push(s),
  });

  ctrl.schedule();
  await wait(80);
  assert.equal(persistCalls, 1);
  assert.equal(statuses.at(-1), 'error');
  ctrl.dispose();
});

test('defers and retries when isBusy is true until busy clears', async () => {
  let text = 'v1';
  let savedText = 'v0';
  let busy = true;
  let persistCalls = 0;

  const ctrl = createAutoSaveController({
    delayMs: 20,
    canSave: () => !busy && text !== savedText,
    isBusy: () => busy,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      savedText = text;
      return { saved: true, stillDirty: false };
    },
    onStatusChange: () => {},
  });

  ctrl.schedule();
  await wait(45);
  assert.equal(persistCalls, 0);

  busy = false;
  await wait(60);
  assert.equal(persistCalls, 1);
  assert.equal(savedText, 'v1');
  ctrl.dispose();
});

test('setEnabled(false) cancels pending save and blocks new schedules; setEnabled(true) resumes if dirty', async () => {
  let text = 'v1';
  let savedText = 'v0';
  let persistCalls = 0;

  const ctrl = createAutoSaveController({
    delayMs: 25,
    canSave: () => text !== savedText,
    isBusy: () => false,
    isDirty: () => text !== savedText,
    persist: async () => {
      persistCalls += 1;
      savedText = text;
      return { saved: true, stillDirty: false };
    },
    onStatusChange: () => {},
  });

  ctrl.schedule();
  ctrl.setEnabled(false);
  await wait(50);
  assert.equal(persistCalls, 0);

  text = 'v2';
  ctrl.schedule();
  await wait(50);
  assert.equal(persistCalls, 0);

  ctrl.setEnabled(true);
  await wait(50);
  assert.equal(persistCalls, 1);
  assert.equal(savedText, 'v2');
  ctrl.dispose();
});
