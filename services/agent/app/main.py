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
from .git_assist import detect_git, exec_project_terminal, git_status_summary, setup_git_environment
from .p5_browser_tools import capture_responsive, run_logic_cases, verify_storage_isolation, worker_main as p5_worker_main
from .p5_policies import derive_project_copy
from .p6_release import export_release_bundle, external_adapters_status, release_preflight_check
from .curriculum import ensure_builtin_curriculum, get_external_tools, init_assignment_starter, live_preview_info, open_assignment_sandbox, open_external_tool, save_external_tools
from .providers import probe
from .image_generation import generate_image, ImageDrafts
from .runtime.model import CompatibleChatClient
from .runtime.service import TaskService
from .workspace import Workspace,only as workspace_only
import secrets
from .storage import SCHEMA_VERSION
WORKSPACE_METHODS={"knowledge.extract","knowledge.source","knowledge.chunks","knowledge.index","knowledge.query","knowledge.progress.get","knowledge.progress.save","course.import","course.list","course.get","project.create","project.open","project.close","project.list","project.files","file.read","file.save","snapshot.list","snapshot.create","snapshot.diff","snapshot.restore","asset.import","export.site","workspace.get","workspace.events","provider.get","provider.list","provider.select","provider.config.save","provider.probe","preview.capture"}
# P3–P6 任务编排与章节工具：模型密钥仍只由主进程临时注入，UI 不能自带凭据。
TASK_PARAMS={"task.start":{"project_id","installation_id","assignment_id","mode","intent","decisions","source_run_id","_api_key","_host_nonce","_provider"},"task.status":{"run_id"},"task.cancel":{"run_id"},"task.decide":{"run_id","decision_id","value","_api_key","_host_nonce","_provider"},"task.proposal":{"run_id"},"task.apply":{"run_id","proposal_id","confirm_token","review_decisions"},"task.runs":{"project_id"},"task.run":{"run_id"}}
P4_P5_METHODS={"git.detect","git.status","project.derive","preview.responsive","preview.storage_verify","logic.run_cases"}
P6_METHODS={"memory.list","memory.toggle","memory.record","memory.confirm","memory.reject","memory.edit","memory.state.set","memory.delete","memory.reset","release.check","release.adapters","release.export"}
WORKBENCH_METHODS={"curriculum.bootstrap","curriculum.init_starter","curriculum.open_sandbox","preview.live","workspace.tools.get","workspace.tools.save","workspace.open_external","git.setup","terminal.exec"}
TASK_METHODS=set(TASK_PARAMS)
IMAGE_METHODS={"image.generate","image.chunk","image.discard","image.import"}
METHODS=IMAGE_METHODS|WORKSPACE_METHODS|TASK_METHODS|P4_P5_METHODS|P6_METHODS|WORKBENCH_METHODS|{"system.health","probe.echo","probe.delay","probe.cancel","probe.preview","probe.validate","probe.search","probe.provider","system.shutdown"}
def _request_provider(p,work):
    # Bind the key to the host's snapshot, never a newly selected or edited endpoint.
    binding=p.get("_provider")
    if binding is None:return work.provider_get()  # direct sidecar tests / legacy host
    if not isinstance(binding,dict) or not isinstance(binding.get("id"),str):raise Fault("INVALID_PARAMS","模型配置快照无效")
    config=work.provider_get(binding["id"])
    if binding!={field:config[field] for field in ("id","base_url","model","native_schema")}:
        raise Fault("PROVIDER_CHANGED","配置已更改，请重试")
    return config
def _attach_task_model(p,work,service):
    key=p.get("_api_key","")
    if key or "_host_nonce" in p or "_api_key" in p:
        if not work.host_nonce or not secrets.compare_digest(str(p.get("_host_nonce","")),work.host_nonce):
            raise Fault("AUTHORIZATION_REQUIRED","模型密钥仅由系统凭据临时注入")
    if "_provider" in p and not key:
        raise Fault("PROVIDER_NOT_CONFIGURED","当前模型没有保存密钥")
    if key:
        if not isinstance(key,str) or len(key)>8192:
            raise Fault("INVALID_PARAMS","模型密钥格式不合法")
        config=_request_provider(p,work)
        if config.get("status")!="configured":
            raise Fault("PROVIDER_CONFIG","未配置模型地址与模型名")
        previous=getattr(service,"model",None)
        if previous is not None and hasattr(previous,"close"):
            previous.close()
        service.model=CompatibleChatClient(config["base_url"],config["model"],key,native_schema=bool(config.get("native_schema",True)))
def task_dispatch(method,p,work,*,background=False):
    params_only(p,TASK_PARAMS[method])
    service=work.task_service
    if method=="task.start":
        intent=p.get("intent","diagnose")
        source=p.get("source_run_id")
        if intent=="generate" and (not isinstance(source,str) or not source):
            raise Fault("PLAN_REQUIRED","请先提问并查看修改方案，再选择生成")
        if background:service.require_background_slot()
        _attach_task_model(p,work,service)
        return service.start(p.get("project_id",""),p.get("installation_id",""),p.get("assignment_id",""),p.get("mode","collaborate"),intent,p.get("decisions") or {},background=background,source_run_id=source)
    if method=="task.status":return service.status(p.get("run_id",""))
    if method=="task.cancel":return service.cancel(p.get("run_id",""))
    if method=="task.decide":
        if background:service.require_background_slot()
        _attach_task_model(p,work,service)
        return service.decide(p.get("run_id",""),p.get("decision_id",""),p.get("value",""),background=background)
    if method=="task.proposal":return service.proposal(p.get("run_id",""))
    if method=="task.apply":
        decisions=p.get("review_decisions")
        if not isinstance(decisions,dict):raise Fault("REVIEW_REQUIRED","请逐项审阅 Diff 后再提交")
        return service.apply(p.get("run_id",""),p.get("proposal_id",""),p.get("confirm_token",""),decisions)
    if method=="task.runs":return service.runs(p.get("project_id"))
    return service.run(p.get("run_id",""))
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
    if m=="git.detect":
        params_only(p,["project_id"])
        pid=p.get("project_id")
        if pid is not None:
            pid=text_param(p,"project_id",limit=128)
            if not pid:raise Fault("INVALID_PARAMS","project_id 不能为空")
            _,root=work.project(pid,True)
            return detect_git(root)
        return detect_git(None)
    if m=="git.status":
        params_only(p,["project_id"])
        pid=text_param(p,"project_id",limit=128)
        if not pid:raise Fault("INVALID_PARAMS","project_id 不能为空")
        _,root=work.project(pid,True)
        return git_status_summary(root)
    if m=="git.setup":
        params_only(p,["project_id","user_name","user_email","init_archive","initial_commit"])
        pid=text_param(p,"project_id",limit=128)
        if not pid:raise Fault("INVALID_PARAMS","project_id 不能为空")
        uname=text_param(p,"user_name",default="",limit=120)
        uemail=text_param(p,"user_email",default="",limit=120)
        init_arch=p.get("init_archive",True)
        init_commit=p.get("initial_commit",True)
        if type(init_arch) is not bool or type(init_commit) is not bool:
            raise Fault("INVALID_PARAMS","init_archive 和 initial_commit 必须是布尔值")
        return setup_git_environment(work,pid,user_name=uname,user_email=uemail,init_archive=init_arch,initial_commit=init_commit)
    if m=="terminal.exec":
        params_only(p,["project_id","command","cwd_rel"])
        pid=text_param(p,"project_id",default="",limit=128)
        cmd=text_param(p,"command",limit=2000)
        cwd_rel=text_param(p,"cwd_rel",default="",limit=240)
        return exec_project_terminal(work,pid,cmd,cwd_rel)
    if m=="project.derive":
        params_only(p,["source_project_id","target_assignment_id","name","snapshot_id","_authorized_path","_host_nonce"])
        source_id=text_param(p,"source_project_id",limit=128)
        target_id=text_param(p,"target_assignment_id",limit=64)
        if not source_id or not target_id:raise Fault("INVALID_PARAMS","source_project_id 和 target_assignment_id 不能为空")
        name=text_param(p,"name",default="",limit=70)
        snapshot_id=text_param(p,"snapshot_id",default="",limit=128)
        return derive_project_copy(work,source_id,target_assignment_id=target_id,destination_parent=p.get("_authorized_path",""),host_nonce=str(p.get("_host_nonce","")),name=name or None,snapshot_id=snapshot_id or None)
    if m=="preview.responsive":
        params_only(p,["project_id","entry","viewports"])
        info=work.preview_data({"project_id":p.get("project_id",""),"entry":p.get("entry","index.html"),"test_mode":True})
        raw_vp=p.get("viewports")
        if raw_vp is None:
            viewports=((375,812),(768,1024),(1280,800))
        else:
            if not isinstance(raw_vp,list) or not 1<=len(raw_vp)<=6:raise Fault("INVALID_PARAMS","viewports 必须是 1-6 个视口尺寸")
            parsed=[]
            for item in raw_vp:
                if not isinstance(item,(list,tuple)) or len(item)!=2 or any(type(v) is not int or not 200<=v<=2560 for v in item):
                    raise Fault("INVALID_PARAMS","视口宽高必须是 200-2560 的整数")
                parsed.append((item[0],item[1]))
            viewports=tuple(parsed)
        return await asyncio.to_thread(capture_responsive,info["files"],entry=info["entry"],viewports=viewports)
    if m=="preview.storage_verify":
        params_only(p,["project_id","entry","test_mode","actions"])
        test_mode=p.get("test_mode",False)
        if type(test_mode) is not bool:raise Fault("INVALID_PARAMS","test_mode 必须是布尔值")
        actions=p.get("actions")
        if actions is not None and (not isinstance(actions,list) or len(actions)>20):raise Fault("INVALID_PARAMS","actions 必须是限长列表")
        info=work.preview_data({"project_id":p.get("project_id",""),"entry":p.get("entry","index.html"),"test_mode":test_mode})
        result=await asyncio.to_thread(verify_storage_isolation,info["files"],entry=info["entry"],storage_state=info["storage_state"],test_mode=test_mode,actions=actions)
        if not test_mode:
            return work.preview_finish(info,result)
        result.pop("_storage_state",None)
        return result
    if m=="logic.run_cases":
        params_only(p,["project_id","path","cases"])
        pid=text_param(p,"project_id",limit=128)
        rel=text_param(p,"path",limit=240)
        cases=p.get("cases")
        if not pid or not rel or not isinstance(cases,list) or not 1<=len(cases)<=50:
            raise Fault("INVALID_PARAMS","logic.run_cases 需要 project_id、path 与 1-50 条 cases")
        if not rel.lower().endswith(".js"):raise Fault("INVALID_PARAMS","logic.run_cases 仅支持 .js 文件")
        file_data=work.read({"project_id":pid,"path":rel})
        return await asyncio.to_thread(run_logic_cases,file_data["text"],cases)
    if m=="memory.list":
        params_only(p,["profile_id","assignment_id","coach_only"])
        if p.get("coach_only") is True:
            from .assessment import portrait
            profile=text_param(p,"profile_id",default="default",limit=64) or "default"
            if not work.memory.is_enabled(profile):
                return {"portrait":None}
            data=portrait(work.db,profile,text_param(p,"assignment_id",limit=32))
            return {"portrait":data, "hints":work.memory.hints_for_context([data["knowledge_id"]],profile)}
        return work.memory.list_all(text_param(p,"profile_id",default="default",limit=64) or "default",
                                    text_param(p,"assignment_id",limit=32))
    if m=="memory.toggle":
        params_only(p,["enabled","profile_id"])
        if "enabled" not in p or type(p["enabled"]) is not bool:raise Fault("INVALID_PARAMS","enabled 必须是布尔值")
        return work.memory.set_enabled(p["enabled"],text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="memory.record" and p.get("activity_type") == "coding_session":
        params_only(p,["project_id","assignment_id","activity_type","source_ref","metadata"])
        pid=text_param(p,"project_id",limit=128)
        assignment=text_param(p,"assignment_id",limit=32)
        source=text_param(p,"source_ref",limit=128)
        details=p.get("metadata")
        required={"active_ms","editor_chars","pasted_chars"}
        extra={"path","first_edit_ms","last_edit_ms"}
        if not source or not isinstance(details,dict) or not required <= set(details) <= required | extra or any(
            type(details[key]) is not int or not 0 <= details[key] <= (300000 if key=="active_ms" else 1000000)
            for key in required
        ):raise Fault("INVALID_PARAMS","编码活动记录格式无效")
        if "path" in details and (not isinstance(details["path"],str) or len(details["path"])>240):
            raise Fault("INVALID_PARAMS","编码活动文件路径无效")
        if "first_edit_ms" in details or "last_edit_ms" in details:
            first, last=details.get("first_edit_ms"),details.get("last_edit_ms")
            if type(first) is not int or type(last) is not int or not 0 <= first <= last:
                raise Fault("INVALID_PARAMS","编码活动时间无效")
        work.project(pid)
        if not work.memory.is_enabled():return {"recorded":False,"disabled":True}
        if not work.memory.record_activity(pid,assignment,"coding_session",source_ref=source,metadata=details):
            raise Fault("EVIDENCE_WRITE_FAILED","编码活动尚未保存，请稍后重试")
        return {"recorded":True}
    if m=="memory.record":
        params_only(p,["project_id","knowledge_id","actor","assistance_level","observation","outcome","run_id","source_ref","profile_id","activity_type","score","dimension","assignment_id"])
        return work.memory.record_evidence(
            project_id=text_param(p,"project_id",limit=128),
            knowledge_id=text_param(p,"knowledge_id",limit=128),
            actor=text_param(p,"actor",limit=32),
            assistance_level=text_param(p,"assistance_level",limit=32),
            observation=text_param(p,"observation",limit=1000),
            outcome=text_param(p,"outcome",default="observed",limit=32) or "observed",
            run_id=p.get("run_id") if p.get("run_id") is None else text_param(p,"run_id",limit=128),
            source_ref=text_param(p,"source_ref",default="",limit=500),
            profile_id=text_param(p,"profile_id",default="default",limit=64) or "default",
            activity_type=text_param(p,"activity_type",default="",limit=40),
            score=p.get("score", 0),
            dimension=text_param(p,"dimension",default="",limit=32),
            assignment_id=text_param(p,"assignment_id",default="",limit=32),
        )
    if m=="memory.confirm":
        params_only(p,["candidate_id","profile_id"])
        return work.memory.confirm_candidate(text_param(p,"candidate_id",limit=128),text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="memory.reject":
        params_only(p,["candidate_id","profile_id"])
        return work.memory.reject_candidate(text_param(p,"candidate_id",limit=128),text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="memory.edit":
        params_only(p,["candidate_id","claim","profile_id"])
        return work.memory.edit_candidate(text_param(p,"candidate_id",limit=128),text_param(p,"claim",limit=500),text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="memory.state.set":
        params_only(p,["knowledge_id","status","profile_id"])
        return work.memory.set_learning_state(text_param(p,"knowledge_id",limit=128),text_param(p,"status",limit=32),text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="memory.delete":
        params_only(p,["kind","id","profile_id"])
        return work.memory.delete_item(text_param(p,"kind",limit=32),text_param(p,"id",limit=128),text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="memory.reset":
        params_only(p,["profile_id"])
        return work.memory.reset_all(text_param(p,"profile_id",default="default",limit=64) or "default")
    if m=="release.check":
        params_only(p,["project_id","assignment_id"])
        pid=text_param(p,"project_id",limit=128)
        if not pid:raise Fault("INVALID_PARAMS","project_id 不能为空")
        result=release_preflight_check(work,pid)
        work.memory.record_activity(pid,text_param(p,"assignment_id",limit=32),"release_check",
                                   metadata={"status":result["status"],"broken_links":len(result["broken_links"])})
        return result
    if m=="release.adapters":
        params_only(p,[])
        return external_adapters_status(work)
    if m=="release.export":
        params_only(p,["project_id","expected_revision","_authorized_path","_host_nonce"])
        pid=text_param(p,"project_id",limit=128)
        rev=text_param(p,"expected_revision",limit=128)
        if not pid or not rev:raise Fault("INVALID_PARAMS","project_id 和 expected_revision 不能为空")
        return export_release_bundle(work,pid,expected_revision=rev,authorized_path=p.get("_authorized_path",""),host_nonce=str(p.get("_host_nonce","")))
    if m=="curriculum.bootstrap":
        params_only(p,[])
        return ensure_builtin_curriculum(work)
    if m=="curriculum.init_starter":
        params_only(p,["project_id","assignment_id","expected_revision","replace"])
        pid=text_param(p,"project_id",limit=128)
        aid=text_param(p,"assignment_id",limit=32)
        rev=text_param(p,"expected_revision",default="",limit=128)
        replace=p.get("replace",False)
        if type(replace) is not bool:raise Fault("INVALID_PARAMS","replace 必须是布尔值")
        if not pid or not aid:raise Fault("INVALID_PARAMS","project_id 和 assignment_id 不能为空")
        return init_assignment_starter(work,pid,aid,expected_revision=rev,replace=replace)
    if m=="curriculum.open_sandbox":
        params_only(p,["assignment_id","reset"])
        aid=text_param(p,"assignment_id",limit=32)
        reset=p.get("reset",False)
        if type(reset) is not bool:raise Fault("INVALID_PARAMS","reset 必须是布尔值")
        if not aid:raise Fault("INVALID_PARAMS","assignment_id 不能为空")
        return open_assignment_sandbox(work,aid,reset=reset)
    if m=="preview.live":
        params_only(p,["project_id","entry","assignment_id","student_refresh"])
        pid=text_param(p,"project_id",limit=128)
        entry=text_param(p,"entry",default="index.html",limit=240)
        if not pid:raise Fault("INVALID_PARAMS","project_id 不能为空")
        result=live_preview_info(work,pid,entry or "index.html")
        if p.get("student_refresh") is True:
            work.memory.record_activity(pid,text_param(p,"assignment_id",limit=32),"preview_refresh")
        return result
    if m=="workspace.tools.get":
        params_only(p,[])
        return get_external_tools(work)
    if m=="workspace.tools.save":
        params_only(p,["editor_preset","editor_path","preview_mode","browser_path","sandbox_root"])
        return save_external_tools(work,p)
    if m=="workspace.open_external":
        params_only(p,["target","project_id","path","entry"])
        return open_external_tool(work,p)
    if m=="image.generate":
        params_only(p,["project_id","source_run_id","_api_key","_host_nonce","_provider"])
        if not work.host_nonce or not secrets.compare_digest(str(p.get("_host_nonce","")), work.host_nonce):
            raise Fault("AUTHORIZATION_REQUIRED","需要主进程注入凭据")
        project_id=text_param(p,"project_id",limit=128)
        _,_,_,rev=work.current(project_id)
        _,prompt=work.task_service.approved_plan(project_id,text_param(p,"source_run_id",limit=128),'image',rev)
        config=_request_provider(p,work)
        result=await generate_image(config.get("base_url",""),p.get("_api_key",""),prompt)
        return work.image_drafts.add(project_id,rev,prompt,result)
    if m in {"image.chunk","image.discard","image.import"}:
        params_only(p,["project_id","draft_id","offset","operation_id","author","license"])
        project_id=text_param(p,"project_id",limit=128)
        draft_id=text_param(p,"draft_id",limit=128)
        if m=="image.chunk":return work.image_drafts.chunk(draft_id,project_id,p.get("offset",0))
        if m=="image.discard":
            work.image_drafts.discard(draft_id,project_id)
            return {"discarded":True}
        import base64
        import uuid
        from .workspace import digest
        item=work.image_drafts.get(draft_id,project_id)
        data=base64.b64decode(item["result"]["base64"],validate=True)
        ext={"image/png":".png","image/jpeg":".jpg","image/webp":".webp"}[item["result"]["mime"]]
        hash=digest(data)
        name="assets/"+hash[:16]+ext
        operation_id=text_param(p,"operation_id",limit=128)
        author=text_param(p,"author",default="AI生成",limit=200).strip() or "AI生成"
        license_val=text_param(p,"license",default="unknown",limit=500).strip() or "unknown"
        result=work.mutate(project_id,item["revision"],{name:data},operation_id,"asset.import",{"path":name,"hash":hash,"origin":"ai_generated","model":item["result"]["model"],"prompt":item["prompt"]})
        work.db.execute("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?)",(str(uuid.uuid4()),project_id,name,hash,"AI生成："+item["result"]["model"],author,license_val,__import__("time").time()))
        work.db.execute("INSERT OR IGNORE INTO generated_asset_sources VALUES(?,?,?,?,?,?)",(project_id,name,hash,item["result"]["model"],item["prompt"],__import__("time").time()))
        work.db.commit()
        work.image_drafts.discard(draft_id,project_id)
        result.update(path=name,source_review="unknown" if license_val=="unknown" else "recorded",model=item["result"]["model"])
        return result
    if m=="provider.probe":
        workspace_only(p,{"_api_key","_host_nonce","_provider"})
        if not work.host_nonce or not secrets.compare_digest(str(p.get("_host_nonce","")),work.host_nonce):raise Fault("AUTHORIZATION_REQUIRED","模型密钥仅由系统凭据临时注入")
        config=_request_provider(p,work)
        result=await probe(config.get("base_url",""),config.get("model",""),p.get("_api_key",""),config.get("native_schema",True))
        if result.get("status")=="ok":
            work.db.execute("UPDATE providers SET verified=? WHERE id=? AND base_url=? AND model=? AND native_schema=?",(json.dumps(result["capabilities"]),config["id"],config["base_url"],config["model"],int(config["native_schema"])))
            work.db.commit()
        return result
    if m in TASK_METHODS:return task_dispatch(m,p,work,background=getattr(work,"background_task_dispatch",False))
    if m in WORKSPACE_METHODS:return work.dispatch(m,p)
    if m=="system.health":
        params_only(p,[])
        db=sqlite3.connect(":memory:")
        try:db.execute("CREATE VIRTUAL TABLE f USING fts5(text)");fts=True
        finally:db.close()
        return {"protocol_version":1,"app_version":"0.3.0","backend_version":"0.3.0","python":sys.version.split()[0],"pid":os.getpid(),"sqlite":sqlite3.sqlite_version,"fts5":fts,"versions":{n:importlib.metadata.version(n) for n in ["langgraph","pydantic","playwright","html5lib","tinycss2","esprima"]},"index_version":INDEX_VERSION,"capabilities":sorted(METHODS-{"system.shutdown"}),"provider":work.provider_get()["status"],"phase":"P3","schema_version":SCHEMA_VERSION}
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
    # 单例编排服务：构造时会把残留的 running/validating 收敛为 interrupted，不重放副作用。
    work.image_drafts=ImageDrafts()
    work.task_service=TaskService(work)
    work.background_task_dispatch=True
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
        # 模型客户端持有连接，先关闭再关数据库；密钥不在日志或数据库中。
        await work.task_service.drain()
        model=work.task_service.model
        if model is not None and hasattr(model,"close"):model.close()
        work.close()
def main():
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8",errors="strict")
    if "--p5-worker" in sys.argv:
        p5_worker_main()
    elif "--browser-worker" in sys.argv:
        try:worker()
        except BaseException as exc:
            from playwright.sync_api import TimeoutError as BrowserTimeout
            timed_out=isinstance(exc,BrowserTimeout)
            sys.stdout.write(json.dumps({"error_code":"TOOL_TIMEOUT" if timed_out else "BROWSER_UNAVAILABLE","error":"浏览器页面超时，已关闭工作进程树" if timed_out else "内置浏览器组件启动失败或已损坏，独立预览暂不可用；本地编辑、快照、课程阅读与静态导出仍可使用。","details":{"non_browser_features_available":True}},ensure_ascii=False))
    else:asyncio.run(serve())


if __name__ == "__main__":
    main()
