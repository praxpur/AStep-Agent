import asyncio,base64,json,mimetypes,os,sys,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,unquote,quote
from .winjob import WindowsJob
from .protocol import Fault
DEMO_HTML='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>独立预览</title><style>body{font-family:Microsoft YaHei,sans-serif;color:#17354b;background:#edf4f5;padding:40px}article{background:white;border-radius:16px;padding:32px}</style><article><h1>你好，前端学习者</h1><p>这份页面在独立Chromium中运行。</p></article></html>'
def browser_path():
 if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):return Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"])
 if getattr(sys,"frozen",False):return Path(sys.executable).parent.parent/"browsers"
 return Path(__file__).resolve().parents[3]/".tools"/"browsers"
def check_browser_installation(browsers_dir=None):
 root=Path(browsers_dir) if browsers_dir is not None else browser_path()
 if not root.is_dir():
  return {"ready":False,"reason":"missing_directory","browsers_path":str(root),"message":"内置浏览器组件目录缺失，独立预览、多视口检查与逻辑沙箱暂不可用；本地文件编辑、快照恢复、课程阅读与静态导出不受影响。请重新运行安装包修复或检查内置浏览器目录。"}
 candidates=[
  *(sorted(root.glob("chromium-*/chrome-win64/chrome.exe"))),
  *(sorted(root.glob("chromium-*/chrome-linux*/chrome"))),
  *(sorted(root.glob("chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"))),
  *(sorted(root.glob("chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe"))),
  *(sorted(root.glob("chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell"))),
 ]
 valid=[p for p in candidates if p.is_file() and p.stat().st_size>0]
 if not valid:
  return {"ready":False,"reason":"missing_or_corrupt_executable","browsers_path":str(root),"message":"内置浏览器可执行组件缺失或已损坏，独立预览、多视口检查与逻辑沙箱暂不可用；本地文件编辑、快照恢复、课程阅读与静态导出不受影响。请重新运行安装包修复或检查内置浏览器目录。"}
 return {"ready":True,"browsers_path":str(root),"executable":str(valid[0])}
def ensure_browser_ready(browsers_dir=None):
 info=check_browser_installation(browsers_dir)
 if not info["ready"]:
  raise Fault("BROWSER_UNAVAILABLE",info["message"],{"browsers_path":info["browsers_path"],"reason":info["reason"],"non_browser_features_available":True})
 return Path(info["browsers_path"])
async def capture(html=DEMO_HTML,timeout=10,*,files=None,entry="index.html",storage_state=None):
 if files is None:
  if len(html)>128000:raise Fault("SIZE_LIMIT","预览代码超过限制")
  files={"index.html":html.encode()}
 if sum(len(data) for data in files.values())>32*1024*1024:raise Fault("SIZE_LIMIT","预览revision超过32MiB限制")
 browsers_dir=ensure_browser_ready()
 command=[sys.executable,"--browser-worker"] if getattr(sys,"frozen",False) else [sys.executable,str(Path(__file__).resolve().parents[1]/"main.py"),"--browser-worker"]
 proc=await asyncio.create_subprocess_exec(*command,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,creationflags=0x08000000 if os.name=="nt" else 0);job=None
 try:
  job=WindowsJob(proc.pid)
  payload={"files":{n:base64.b64encode(d).decode() for n,d in files.items()},"entry":entry,"browsers":str(browsers_dir),"storage_state":storage_state or {}}
  out,_=await asyncio.wait_for(proc.communicate(json.dumps(payload,ensure_ascii=False).encode()),timeout)
  if proc.returncode:raise Fault("BROWSER_UNAVAILABLE","内置浏览器工作进程异常退出；本地文件编辑、快照恢复、课程阅读与静态导出仍可正常使用。",{"browsers_path":str(browsers_dir),"non_browser_features_available":True})
  if len(out)>1800000:raise Fault("SIZE_LIMIT","浏览器结果超过限制")
  try:result=json.loads(out)
  except ValueError:raise Fault("BROWSER_UNAVAILABLE","内置浏览器组件返回异常输出，可能已损坏；非浏览器功能仍可正常使用。",{"browsers_path":str(browsers_dir),"non_browser_features_available":True}) from None
  if "error" in result:raise Fault(result.get("error_code","BROWSER_UNAVAILABLE"),result["error"],result.get("details") or {"browsers_path":str(browsers_dir),"non_browser_features_available":True})
  return result
 except asyncio.TimeoutError:raise Fault("TOOL_TIMEOUT","浏览器超时，已关闭整个工作进程树") from None
 finally:
  if job:job.close()
  if proc.returncode is None:proc.kill()
  await proc.wait()
def inject_project_assets(html_bytes: bytes, rel_html_path: str, files: dict[str, bytes]) -> bytes:
 """为未显式引入 style.css / bridge.js / app.js 的 HTML 自动补全同源引用（与 preview.live 一致）。"""
 if Path(rel_html_path).suffix.lower() not in {".html", ".htm"}:
  return html_bytes
 depth = rel_html_path.lstrip("/").count("/")
 prefix = "../" * depth
 text = html_bytes
 lower = text.lower()
 if "style.css" in files and b"style.css" not in lower:
  link_bytes = f'<link rel="stylesheet" href="{prefix}style.css">\n'.encode("utf-8")
  head_idx = lower.rfind(b"</head>")
  if head_idx >= 0:
   text = text[:head_idx] + link_bytes + text[head_idx:]
  else:
   text = link_bytes + text
 extra_scripts: list[bytes] = []
 lower = text.lower()
 for js_name in ("bridge.js", "app.js"):
  if js_name in files and js_name.encode("ascii") not in lower:
   extra_scripts.append(f'<script src="{prefix}{js_name}"></script>'.encode("utf-8"))
 if extra_scripts:
  joined = b"".join(extra_scripts)
  body_idx = lower.rfind(b"</body>")
  if body_idx >= 0:
   text = text[:body_idx] + joined + text[body_idx:]
  else:
   text = text + joined
 return text
def worker():
 request=json.loads(sys.stdin.buffer.read(48*1024*1024));os.environ["PLAYWRIGHT_BROWSERS_PATH"]=request["browsers"]
 files={name:base64.b64decode(value,validate=True) for name,value in request["files"].items()}
 def resource(path):
  name=unquote(urlsplit(path).path).lstrip("/")
  if not name:name=request["entry"]
  if "\\" in name or ":" in name or any(p in {".","..",""} for p in name.split("/")):return None
  return name if name in files else None
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_GET(self):
   name=resource(self.path)
   if self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}" or name is None:self.send_error(404);return
   suffix=Path(name).suffix.lower()
   data=inject_project_assets(files[name],name,files) if suffix in {".html",".htm"} else files[name]
   self.send_response(200);self.send_header("Content-Type",(mimetypes.guess_type(name)[0] or "application/octet-stream")+("; charset=utf-8" if suffix in {".html",".htm",".css",".js",".json",".txt"} else ""));self.send_header("X-Content-Type-Options","nosniff");self.send_header("Cache-Control","no-store")
   self.send_header("Content-Security-Policy","default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; frame-src 'none'; object-src 'none'; worker-src 'none'; form-action 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data)
 server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();origin=f"http://127.0.0.1:{server.server_port}"
 from playwright.sync_api import sync_playwright
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(headless=True,channel="chromium",args=["--disable-extensions","--disable-background-networking","--disable-quic","--force-webrtc-ip-handling-policy=disable_non_proxied_udp","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
   state=request["storage_state"]
   if state:
    for item in state.get("origins",[]):item["origin"]=origin
   context=browser.new_context(viewport={"width":960,"height":640},device_scale_factor=1,service_workers="block",accept_downloads=False,permissions=[],storage_state=state or None);blocked=[];csp=[]
   def route(item):
    url=urlsplit(item.request.url)
    if url.scheme=="http" and url.netloc==f"127.0.0.1:{server.server_port}" and item.request.method=="GET" and resource(item.request.url) is not None:item.continue_()
    else:blocked.append("blocked");item.abort()
   context.route("**/*",route);context.route_web_socket("**/*",lambda socket:socket.close())
   page=context.new_page();page.on("console",lambda message:csp.append("blocked") if "content security policy" in message.text.lower() else None);page.on("dialog",lambda dialog:dialog.dismiss());page.on("popup",lambda popup:popup.close())
   page.goto(origin+"/"+quote(request["entry"],safe="/"),wait_until="load",timeout=6000);page.wait_for_timeout(100)
   image=page.screenshot(type="png",timeout=3000);state=context.storage_state();page.reload(wait_until="load",timeout=3000);reloaded=context.storage_state()
   restored=browser.new_context(storage_state=state,service_workers="block");storage_restored=restored.storage_state()["origins"]==state["origins"];restored.close();isolated=browser.new_context(service_workers="block");storage_isolated=not isolated.storage_state()["origins"];isolated.close()
   for item in state["origins"]:item["origin"]="http://project.invalid"
   if len(json.dumps(state))>256000:raise ValueError("storage_limit")
   result={"status":"pass","png_base64":base64.b64encode(image).decode(),"browser_version":browser.version,"viewport":{"width":960,"height":640,"dpr":1},"storage_isolated":storage_isolated,"storage_restored":storage_restored,"storage_reload_persisted":len(reloaded["origins"])==len(state["origins"]) and all(a.get("localStorage")==b.get("localStorage") for a,b in zip(reloaded["origins"],state["origins"])),"storage_origins":len(state["origins"]),"blocked_requests":len(blocked),"csp_violations":len(csp),"trusted_webview":False,"origin":"ephemeral-loopback","_storage_state":state}
   context.close();browser.close();sys.stdout.write(json.dumps(result,ensure_ascii=False))
 finally:server.shutdown();server.server_close()
