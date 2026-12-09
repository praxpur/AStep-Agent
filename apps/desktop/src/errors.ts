const FRIENDLY_CODES: Record<string, string> = {
  SIDECAR_UNAVAILABLE: '本地后台服务未启动或组件缺失，请点击“重连后台”或检查应用安装目录。',
  SIDECAR_EXITED: '本地后台进程意外退出，请点击“重连后台”以恢复连接与操作记录。',
  HANDSHAKE_REQUIRED: '本地后台尚未完成协议握手，请点击“重连后台”后重试。',
  REQUEST_TIMEOUT: '后台请求超时，当前未修改项目文件；可稍后重试或重连后台。',
  BROWSER_UNAVAILABLE: '内置浏览器组件缺失或已损坏，预览/响应式/逻辑沙箱暂不可用；本地编辑、快照与导出不受影响。',
  TOOL_TIMEOUT: '独立浏览器运行超时，工作进程树已安全终止；请检查页面脚本是否存在死循环。',
  PROVIDER_NOT_CONFIGURED: '尚未保存模型 API 密钥；请先打开“模型与设置”填写 HTTPS 或本机回环（127.0.0.1/localhost）地址、模型 ID 与密钥。',
  PROVIDER_KEY_REENTRY_REQUIRED: 'API 地址已更换。请重新输入新地址的密钥，或勾选删除已保存的密钥；旧密钥不会发送到新地址。',
  PROVIDER_CONFIG: '模型地址格式无效：远程接口必须使用无凭据 HTTPS，仅本机 127.0.0.1 / localhost / [::1] 允许使用 HTTP；同时请填写有效的模型 ID。',
  AUTH_FAILED: '模型 API 认证失败，请核对模型密钥与接口权限后重试。',
  RATE_LIMITED: '模型接口触发限流，请稍后再试。',
  PATH_AUTHORIZATION_REQUIRED: '需要通过系统目录/文件选择器重新授权本机路径。',
  PATH_AUTHORIZATION_EXPIRED: '目录授权已过期（超过 5 分钟），请重新选择目录或文件。',
  IMAGE_MODEL_UNAVAILABLE: '当前配置的网关没有可识别的生图模型，请更换支持生图的模型网关。',
  IMAGE_PROVIDER_ERROR: '图片生成服务请求失败或返回格式不被支持，请检查网关状态。',
  IMAGE_INVALID: '生成结果不是受支持的 PNG/JPEG/WebP 图片格式，已拦截。',
  IMAGE_TOO_LARGE: '生成图片大小超出安全限制，未能缓存预览。',
  IMAGE_DRAFT_LIMIT: '待确认的生图草稿过多（最多 3 张），请先确认导入或放弃已有预览。',
  IMAGE_DRAFT_EXPIRED: '临时生图草稿已过期或不属于当前项目，请重新生成。',
};

export function formatRpcError(error: unknown): string {
  const raw = String(error ?? '').trim();
  if (!raw) return '操作未完成，请稍后重试。';
  try {
    const parsed = JSON.parse(raw) as { code?: string; message?: string };
    if (parsed && typeof parsed === 'object') {
      const code = parsed.code || 'ERROR';
      const msg = parsed.message || FRIENDLY_CODES[code] || raw;
      return `${code}: ${msg}`;
    }
  } catch {
    // 非 JSON 错误文本继续按前缀匹配
  }
  for (const [code, hint] of Object.entries(FRIENDLY_CODES)) {
    if (raw === code || raw.startsWith(`${code}:`)) {
      return raw.includes(':') ? raw : `${code}: ${hint}`;
    }
  }
  if (raw.includes('PROVIDER_NOT_CONFIGURED')) {
    return `PROVIDER_NOT_CONFIGURED: ${FRIENDLY_CODES.PROVIDER_NOT_CONFIGURED}`;
  }
  return raw;
}
