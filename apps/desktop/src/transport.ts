import { invoke as tauriInvoke } from '@tauri-apps/api/core';
import { listen as tauriListen, type EventCallback } from '@tauri-apps/api/event';

export const isWeb = import.meta.env.MODE === 'web';

let extraRpcHeaders: Record<string, string> = {};
export function setWebRpcHeaders(headers: Record<string, string>): void {
  extraRpcHeaders = { ...headers };
}

// randomUUID is limited to secure contexts. The browser edition also supports local HTTP development.
export function requestId(): string {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

const LONG_RUNNING_METHODS = new Set([
  'curriculum.bootstrap',
  'task.start',
  'task.decide',
  'image.generate',
  'provider.probe',
  'export.site',
  'release.export',
  'browser.check',
]);

export async function webRequest<T>(path: string, body?: unknown, timeoutMs?: number): Promise<T> {
  const effectiveTimeout = timeoutMs ?? (body instanceof FormData ? 185_000 : 25_000);
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), effectiveTimeout);
  try {
    const response = await fetch(path, body === undefined
      ? { signal: controller.signal }
      : {
          method: 'POST',
          signal: controller.signal,
          ...(body instanceof FormData ? { body } : {
             headers: {
               'Content-Type': 'application/json',
               ...(path === 'api/rpc' ? extraRpcHeaders : {}),
             },
             body: JSON.stringify(body),
          }),
        });
    const data = await response.json();
    if (!response.ok || data.error) throw JSON.stringify(data.error || { code: 'HTTP_ERROR', message: `HTTP ${response.status}` });
    return data as T;
  } catch (err) {
    if (typeof err === 'object' && err !== null && (err as { name?: string }).name === 'AbortError') {
      throw 'REQUEST_TIMEOUT: 请求超时，请检查网络后重试。';
    }
    throw err;
  } finally {
    window.clearTimeout(timer);
  }
}

const extensions = /\.(html?|css|js|json|txt|md|png|jpe?g|gif|webp|ico|mp3|wav|mp4|woff2)$/i;

async function chooseFiles(directory: boolean): Promise<File[]> {
  return new Promise(resolve => {
    const picker = document.createElement('input');
    picker.type = 'file';
    if (directory) {
      picker.setAttribute('webkitdirectory', '');
      picker.multiple = true;
    } else {
      picker.accept = '.png,.jpg,.jpeg,.gif,.webp,.ico,.mp3,.wav,.mp4,.woff2';
    }
    picker.style.display = 'none';
    document.body.append(picker);
    const finish = (files: File[]) => { picker.remove(); resolve(files); };
    picker.addEventListener('change', () => finish(Array.from(picker.files || [])), { once: true });
    picker.addEventListener('cancel', () => finish([]), { once: true });
    picker.click();
  });
}

async function selectPath(kind: string) {
  let body: FormData | Record<string, never> = {};
  if (kind === 'asset' || kind === 'project_open') {
    const directory = kind === 'project_open';
    const files = await chooseFiles(directory);
    if (!files.length) return null;
    body = new FormData();
    let count = 0;
    for (const file of files) {
      const name = directory ? file.webkitRelativePath : file.name;
      if (!extensions.test(name) || name.split('/').some(part => part.startsWith('.') || /^(node_modules|dist|build|target)$/i.test(part))) continue;
      body.append('files', file, name);
      count++;
    }
    if (!count) throw 'INVALID_PARAMS: 所选目录中没有支持的前端项目文件。';
  }
  const data = await webRequest<{ result: { token: string; display_path: string } }>(`api/grant/${kind}`, body);
  return data.result;
}

async function webRpc(method: string, params: object, id = requestId()) {
  const timeoutMs = LONG_RUNNING_METHODS.has(method) ? 185_000 : 25_000;
  const { result } = await webRequest<{ result: any }>('api/rpc', { v: 1, id, method, params }, timeoutMs);
  if (result?.download_url) {
    const link = document.createElement('a');
    link.href = result.download_url;
    link.download = result.destination;
    document.body.append(link);
    link.click();
    link.remove();
  }
  return result;
}

export async function invoke<T>(command: string, args: Record<string, unknown> = {}): Promise<T> {
  if (!isWeb) return tauriInvoke<T>(command, args);
  switch (command) {
    case 'agent_request': {
      const { method, params, id } = args.request as { method: string; params: object; id: string };
      return webRpc(method, params, id);
    }
    case 'provider_save_config':
      return webRpc('provider.config.save', {
        ...(args.config as object),
        secret: args.secret ?? null,
        clear_secret: !!args.clearSecret,
      });
    case 'task_start': return webRpc('task.start', args.config as object);
    case 'image_generate': return webRpc('image.generate', { project_id: args.projectId, source_run_id: args.sourceRunId });
    case 'select_path': return selectPath(String(args.kind)) as Promise<T>;
    case 'agent_restart': await webRpc('system.health', {}); return { restarted: false } as T;
    case 'window_control': return false as T;
    default: throw 'METHOD_DENIED: 此操作仅适用于桌面端。';
  }
}

export async function listen<T>(event: string, handler: EventCallback<T>): Promise<() => void> {
  if (!isWeb) return tauriListen(event, handler);
  if (event !== 'agent-event') return () => {};
  const timer = window.setInterval(() => {
    if (document.hidden) return;
    handler({ event, id: 0, payload: undefined as T });
  }, 4000);
  return () => window.clearInterval(timer);
}
