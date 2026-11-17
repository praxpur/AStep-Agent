import asyncio, importlib.metadata, json, os, sqlite3, sys
from pathlib import Path
# Never inherit ambient LangSmith tracing/telemetry settings from the developer shell.
os.environ["LANGSMITH_TRACING"]="false"
os.environ["LANGCHAIN_TRACING_V2"]="false"
from pydantic import ValidationError
from .protocol import Request, Fault, MAX_LINE
from .browser import capture, worker
from .graph import build_probe_graph
from .knowledge import demo_query, INDEX_VERSION
from .validators import validate
from .providers import probe
from .workspace import Workspace,only as workspace_only
import secrets
from .storage import SCHEMA_VERSION
WORKSPACE_METHODS={"knowledge.extract","knowledge.source","knowledge.chunks","knowledge.index","knowledge.query","knowledge.progress.get","knowledge.progress.save","course.import","course.list","course.get","project.create","project.open","project.list","project.files","file.read","file.save","snapshot.list","snapshot.create","snapshot.diff","snapshot.restore","asset.import","export.site","workspace.get","workspace.events","provider.get","provider.config.save","provider.probe","preview.capture"}
METHODS=WORKSPACE_METHODS|{"system.health","probe.echo","probe.delay","probe.cancel","probe.preview","probe.validate","probe.search","probe.provider","system.shutdown"}
def params_only(params,allowed):
    if set(params)-set(allowed):raise Fault("INVALID_PARAMS","参数未在当前阶段白名单中")
def text_param(params,key,default="",limit=128000):
    value=params.get(key,default)
    if not isinstance(value,str) or len(value)>limit:raise Fault("INVALID_PARAMS",f"{key} 必须是限长文本")
    return value
async def dispatch(req,tasks,work):
    p=req.params;m=req.method
    if m=="preview.capture":
        info=work.preview_data(p)
        result=await capture(files=info["files"],entry=info["entry"],storage_state=info["storage_state"])
        return work.preview_finish(info,result)
    if m=="provider.probe":
        workspace_only(p,{"_api_key","_host_nonce"})
        if not work.host_nonce or not secrets.compare_digest(str(p.get("_host_nonce","")),work.host_nonce):raise Fault("AUTHORIZATION_REQUIRED","模型密钥仅由系统凭据临时注入")
        config=work.provider_get()
        result=await probe(config.get("base_url",""),config.get("model",""),p.get("_api_key",""),config.get("native_schema",True))
        if result.get("status")=="ok":work.db.execute("UPDATE providers SET verified=? WHERE id='primary'",(json.dumps(result["capabilities"]),));work.db.commit()
        return result
    if m in WORKSPACE_METHODS:return work.dispatch(m,p)
    if m=="system.health":
        params_only(p,[])
        db=sqlite3.connect(":memory:")
        try:db.execute("CREATE VIRTUAL TABLE f USING fts5(text)");fts=True
        finally:db.close()
        return {"protocol_version":1,"app_version":"0.2.0","backend_version":"0.2.0","python":sys.version.split()[0],"pid":os.getpid(),"sqlite":sqlite3.sqlite_version,"fts5":fts,"versions":{n:importlib.metadata.version(n) for n in ["langgraph","pydantic","playwright","html5lib","tinycss2","esprima"]},"index_version":INDEX_VERSION,"capabilities":sorted(METHODS-{"system.shutdown"}),"provider":work.provider_get()["status"],"phase":"P2-D","schema_version":SCHEMA_VERSION}
    if m=="probe.echo":
        params_only(p,["message"])
        return build_probe_graph().invoke({"message":text_param(p,"message",limit=4000),"result":""})
    if m=="probe.delay":
        params_only(p,["seconds"]);seconds=p.get("seconds",5)
        if type(seconds) not in {float,int} or not 0<=seconds<=30:raise Fault("INVALID_PARAMS","seconds 必须在0–30之间")
        await asyncio.sleep(seconds);return {"completed":True}
    if m=="probe.cancel":
        params_only(p,["request_id"]);target=text_param(p,"request_id",limit=128)
        task=tasks.get(target)
        if task and target!=req.id:task.cancel();return {"cancelled":True,"request_id":target}
        return {"cancelled":False,"request_id":target}
    if m=="probe.preview":
        params_only(p,["html"])
        result=await capture(text_param(p,"html")) if "html" in p else await capture()
        result.pop("_storage_state",None);return result
    if m=="probe.validate":
        params_only(p,["language","source"]);return validate(text_param(p,"language",limit=32),text_param(p,"source"))
    if m=="probe.search":
        params_only(p,["query"]);return {"results":demo_query(text_param(p,"query",limit=1000)),"source":"P0人工夹具，非教材正文"}
    if m=="probe.provider":
        # P0 deliberately accepts no credentials via the workbench; use test harness for real API.
        params_only(p,[]);return await probe()
    raise Fault("METHOD_DENIED","方法未在当前阶段工具白名单中")
async def serve():
    tasks={};seen=set();graph=build_probe_graph()
    data_dir=os.environ.get("FLA_DATA_DIR") or str(Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".local/share")))/"FrontendLearningAgent"/"agent")
    work=Workspace(data_dir,os.environ.get("FLA_HOST_NONCE",""))
    def send(value):
        encoded=json.dumps(value,ensure_ascii=False,separators=(",",":"))
        if len(encoded.encode())>MAX_LINE:encoded=json.dumps({"v":1,"id":value.get("id"),"error":{"code":"SIZE_LIMIT","message":"结果超过协议上限","details":{},"retryable":False}})
        sys.stdout.write(encoded+"\n");sys.stdout.flush()
    work.on_event=send
    async def run(req):
        try:send({"v":1,"id":req.id,"result":await dispatch(req,tasks,work)})
        except asyncio.CancelledError:send({"v":1,"id":req.id,"error":{"code":"CANCELLED","message":"任务已取消；迟到结果不会发布","details":{},"retryable":False}})
        except Fault as exc:send({"v":1,"id":req.id,"error":{"code":exc.code,"message":exc.message,"details":exc.details,"retryable":False}})
        except BaseException:send({"v":1,"id":req.id,"error":{"code":"INTERNAL_ERROR","message":"P0组件异常；未记录请求内容","details":{},"retryable":False}})
        finally:tasks.pop(req.id,None)
    try:
        while True:
            raw=await asyncio.to_thread(sys.stdin.buffer.readline,MAX_LINE+1)
            if not raw:break
            if len(raw)>MAX_LINE:send({"v":1,"id":None,"error":{"code":"SIZE_LIMIT","message":"协议行超限；连接关闭","details":{},"retryable":False}});break
            try:req=Request.model_validate_json(raw)
            except ValidationError:send({"v":1,"id":None,"error":{"code":"INVALID_REQUEST","message":"协议必须是严格v1 JSON请求","details":{},"retryable":False}});continue
            if req.id in seen:send({"v":1,"id":req.id,"error":{"code":"DUPLICATE_ID","message":"请求ID不可重用","details":{},"retryable":False}});continue
            seen.add(req.id)
            if len(seen)>10000:break
            if req.method=="system.shutdown":
                if req.params:send({"v":1,"id":req.id,"error":{"code":"INVALID_PARAMS","message":"shutdown不接受参数","details":{},"retryable":False}});continue
                send({"v":1,"id":req.id,"result":{"shutdown":True}});break
            if len(tasks)>=8 and req.method!="probe.cancel":send({"v":1,"id":req.id,"error":{"code":"BUSY","message":"P0并发请求限额","details":{},"retryable":True}});continue
            tasks[req.id]=asyncio.create_task(run(req))
            await asyncio.sleep(0)
    finally:
        remaining=list(tasks.values())
        for task in remaining:task.cancel()
        await asyncio.gather(*remaining,return_exceptions=True)
        work.close()
def main():
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8",errors="strict")
    if "--browser-worker" in sys.argv:
        try:worker()
        except BaseException as exc:
            from playwright.sync_api import TimeoutError as BrowserTimeout
            timed_out=isinstance(exc,BrowserTimeout)
            sys.stdout.write(json.dumps({"error_code":"TOOL_TIMEOUT" if timed_out else "BROWSER_UNAVAILABLE","error":"浏览器页面超时，已关闭工作进程树" if timed_out else "Chromium组件启动或预览失败"}))
    else:asyncio.run(serve())
