import { defineConfig, normalizePath, searchForWorkspaceRoot, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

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
  plugins: [trimMonacoLanguages(), react(), watchPythonBackend()],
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

