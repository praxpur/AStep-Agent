// @ts-expect-error Node built-in types are not in desktop tsconfig.
import fs from 'node:fs';
// @ts-expect-error Node built-in types are not in desktop tsconfig.
import path from 'node:path';
import { defineConfig, normalizePath, searchForWorkspaceRoot, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

function resolveOptionalClassroom(): Plugin {
  const virtualId = '\0virtual:classroom-bridge';
  let frontendDir = '';
  let enabled = false;
  return {
    name: 'fla-optional-classroom',
    enforce: 'pre',
    configResolved(config) {
      const env = ((globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env) || {};
      const disabled = ['1', 'true', 'yes'].includes((env.FLA_DISABLE_CLASSROOM || '').trim().toLowerCase());
      const base = (env.FLA_CLASSROOM_DIR || '').trim()
        || path.resolve(searchForWorkspaceRoot(config.root), 'classroom');
      frontendDir = path.join(base, 'frontend');
      enabled = !disabled && ['quick_class.tsx', 'classroom_experiment.tsx', 'classroom_process.tsx'].every(
        (name) => fs.existsSync(path.join(frontendDir, name)),
      );
    },
    resolveId(source, importer) {
      if (!enabled || source !== './classroom_bridge' || !importer) return null;
      const norm = normalizePath(importer);
      if (norm.endsWith('/apps/desktop/src/main.tsx') || norm.endsWith('/apps/desktop/src/web_entry.tsx')) {
        return virtualId;
      }
      return null;
    },
    load(id) {
      if (id !== virtualId) return null;
      const p = (name: string) => JSON.stringify(normalizePath(path.join(frontendDir, name)));
      return [
        `export { ClassroomExperiment } from ${p('classroom_experiment.tsx')};`,
        `export { ClassroomProcess, trackMonaco } from ${p('classroom_process.tsx')};`,
        `export { QuickClass } from ${p('quick_class.tsx')};`,
      ].join('\n');
    },
  };
}

// 保留编辑器与答疑示例所用语言（JSON 单独注册），其余 Monaco 基础语言按需裁剪。
const KEEP_LANGUAGES = ['html', 'css', 'javascript', 'typescript', 'markdown', 'shell', 'powershell'];
function trimMonacoLanguages(): Plugin {
  const re = /monaco-editor[\\/]esm[\\/]vs[\\/]languages[\\/]definitions[\\/]([^\\/]+)[\\/]register\.js$/;
  return {
    name: 'fla-trim-monaco-languages',
    enforce: 'pre',
    load(id) {
      const m = re.exec(id.split('?')[0]);
      if (m && !KEEP_LANGUAGES.includes(m[1])) return 'export {};';
      return null;
    },
  };
}

function watchPythonBackend(): Plugin {
  return {
    name: 'fla-watch-python-backend',
    apply: 'serve',
    configureServer(server) {
      const source = normalizePath(searchForWorkspaceRoot(server.config.root)) + '/services/agent';
      let timer: ReturnType<typeof setTimeout>;
      server.watcher.add(source);
      server.watcher.on('all', (event, path) => {
        if (!['add', 'change', 'unlink'].includes(event)) return;
        const file = normalizePath(path);
        if (!file.startsWith(source + '/') || !file.endsWith('.py')) return;
        clearTimeout(timer);
        timer = setTimeout(() => server.ws.send({ type: 'custom', event: 'fla:backend-change' }), 250);
      });
      server.httpServer?.once('close', () => clearTimeout(timer));
    },
  };
}

export default defineConfig({
  plugins: [resolveOptionalClassroom(), trimMonacoLanguages(), react(), watchPythonBackend()],
  base: './',
  server: {
    port: 1420,
    strictPort: true,
    watch: { ignored: ['**/src-tauri', '**/src-tauri/**'] },
  },
  build: {
    target: 'es2022',
    chunkSizeWarningLimit: 4200, // monaco 核心编辑器单块约 4 MB，本地加载，已与业务代码分离
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'monaco', test: /node_modules[\\/]monaco-editor/, priority: 20 },
            { name: 'react-vendor', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
  worker: { format: 'es' },
});

