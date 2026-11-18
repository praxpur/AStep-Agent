"""P2-E headless UI check: course list, chapter tree, source extraction/paging, retrieval, progress.
Real Python course store, course.get and knowledge.extract/chunks run against the installed fixture.
knowledge.index / knowledge.query / knowledge.progress.* are contract-shaped mocks because those
backend methods are still being implemented in parallel; the UI is exercised against the agreed shape.
Does not launch a desktop window or touch the user's machine outside artifacts/.
"""
import importlib.util,json,re,sys,threading,uuid
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"services/agent"))
from app.workspace import Workspace
from app.protocol import Fault
from playwright.sync_api import sync_playwright,expect

root=Path(__file__).resolve().parents[1]
workdir=root/"artifacts"/("P2E验收样例-"+uuid.uuid4().hex[:8]);workdir.mkdir(parents=True)
fixture=workdir/"fixture-course"
spec=importlib.util.spec_from_file_location("course_fixture",root/"scripts/create-course-fixture.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.build_fixture(fixture)
box=[Workspace(workdir/"data","test-host")]
installed=box[0].dispatch("course.import",{"_authorized_path":str(fixture),"_host_nonce":"test-host"})
assert installed["status"]=="installed",installed
state={"indexed":False,"calls":[]};errors=[]

class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(root/"apps/desktop/dist"),**kwargs)
 def log_message(self,*args):pass
server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()

async def bridge(source,command,args=None):
 args=args or {}
 try:
  if command.startswith("plugin:event|"):return 1
  if command!="agent_request":raise AssertionError(command)
  request=args["request"];method=request["method"];params=dict(request["params"]);state["calls"].append({"method":method,"params":params})
  if method=="system.health":return {"protocol_version":1,"backend_version":"0.2.0","phase":"P1"}
  if method=="knowledge.index":
   state["indexed"]=True
   return {"indexed_chunks":12,"indexed_units":10,"pending_sources":0,"index_version":"han-bigram-identifier-v1"}
  if method=="knowledge.query":
   if not state["indexed"]:return {"results":[],"indexed":False,"notice":"请先建立知识索引"}
   if "颜色" in params.get("query",""):
    return {"results":[{"chunk_id":"mock-chunk-1","source_id":"fixture.source","knowledge_id":"fixture.unit01","title":"人工来源定位文本","locator":{"kind":"lines","start":1,"end":1},"snippet":"人工测试资料：本行用于验证来源定位，不是教材正文。","score":-1.2}],"indexed":True,"notice":""}
   return {"results":[],"indexed":True,"notice":""}
  if method=="knowledge.progress.get":return {"profile_id":"default","knowledge_ids":[],"mode":"collaborate"}
  if method=="knowledge.progress.save":return {"profile_id":"default","knowledge_ids":params["knowledge_ids"],"mode":params["mode"]}
  return box[0].dispatch(method,params)
 except Fault as error:raise Exception(json.dumps({"code":error.code,"message":error.message},ensure_ascii=False)) from None

try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,channel="chromium");context=browser.new_context(viewport={"width":1600,"height":1100});page=context.new_page();page.set_default_timeout(8000);page.on("pageerror",lambda error:errors.append(str(error)));page.on("dialog",lambda dialog:dialog.accept());page.expose_binding("testIpc",bridge)
  page.add_init_script("window.__TAURI_INTERNALS__={invoke:(command,args)=>window.testIpc(command,args),transformCallback:()=>1,unregisterCallback:()=>{}};window.__TAURI_EVENT_PLUGIN_INTERNALS__={unregisterListener:()=>{}};")
  page.goto(f"http://127.0.0.1:{server.server_port}")
  expect(page.get_by_role("status")).to_contain_text("选择已有项目")
  page.get_by_role("tab",name="课程").click()
  expect(page.get_by_text("人工课程导入夹具（非教材）").first).to_be_visible()
  expect(page.get_by_text("人工测试夹具，非教材").first).to_be_visible()
  expect(page.get_by_text("策略未审阅").first).to_be_visible()
  expect(page.get_by_text("知识索引未建立").first).to_be_visible()
  expect(page.get_by_text(re.compile(r"第 1 章 · 人工测试章1"))).to_be_visible()
  page.get_by_role("button",name=re.compile(r"第 2 章")).click()
  expect(page.locator(".unit",has_text="人工测试知识2")).to_be_visible()
  expect(page.locator(".chapter-body").get_by_text("仅目录").first).to_be_visible()
  page.get_by_role("button",name=re.compile(r"第 3 章")).click()
  expect(page.locator(".unit",has_text="人工测试知识3")).to_be_visible()
  expect(page.get_by_text("此单元没有正文来源；应用只标注缺失，不补写内容。").first).to_be_visible()
  page.get_by_role("button",name="提取来源 人工来源定位文本").click()
  expect(page.locator(".source-status")).to_contain_text("状态 ready")
  expect(page.locator(".source-status")).to_contain_text("1 段")
  page.get_by_role("button",name="浏览段落 人工来源定位文本").click()
  expect(page.locator(".chunk-text")).to_contain_text("本行用于验证来源定位")
  expect(page.locator(".chunk-list .chunk-head").first).to_contain_text("第 1–1 行")
  page.get_by_label("检索课程内容").fill("颜色")
  page.get_by_role("button",name="检索",exact=True).click()
  expect(page.get_by_text("知识索引尚未建立，检索范围为空。")).to_be_visible()
  page.get_by_role("button",name="建立索引",exact=True).click()
  expect(page.get_by_text(re.compile(r"索引已建立：12 个段落、10 个知识单元"))).to_be_visible()
  page.get_by_role("button",name="检索",exact=True).click()
  expect(page.locator(".hit")).to_contain_text("人工来源定位文本")
  expect(page.locator(".hit")).to_contain_text("第 1–1 行")
  expect(page.locator(".hit")).to_contain_text("本行用于验证来源定位")
  page.get_by_label("检索课程内容").fill("完全不存在")
  page.get_by_role("button",name="检索",exact=True).click()
  expect(page.get_by_text("没有匹配的课程内容。")).to_be_visible()
  page.get_by_label("已学 人工测试知识1",exact=True).check()
  page.get_by_label("协作",exact=True).check()
  page.get_by_role("button",name="保存进度",exact=True).click()
  expect(page.get_by_text(re.compile(r"已保存：1 个已学知识点"))).to_be_visible()
  saved=[call for call in state["calls"] if call["method"]=="knowledge.progress.save"][-1]
  assert saved["params"]=={"course_id":"frontend.fixture","course_version":"0.0.1-test","knowledge_ids":["fixture.unit01"],"mode":"collaborate"},saved
  page.screenshot(path=str(root/"artifacts/p2e-course-view.png"),full_page=True)
  page.get_by_role("tab",name="项目工作台").click()
  expect(page.get_by_role("status")).to_contain_text("选择已有项目")
  assert not errors,errors
  result={"status":"pass","scope":"headless React 课程视图 + 真实 Python 课程库/来源提取；knowledge.index/query/progress.* 为契约mock","course":{"course_id":"frontend.fixture","course_version":"0.0.1-test","installation_id":installed["installation_id"]},"checks":["course_list_rendered","fixture_badge_and_unapproved_banner","chapter_tree_expand","unit_material_state_badges","missing_content_labelled_not_written","source_extract_status_and_blocks","chunk_paging_and_locator","index_required_notice_then_build","query_results_with_citation","empty_query_message","progress_save_params","tab_switch_preserves_workspace"],"mocked_methods":["knowledge.index","knowledge.query","knowledge.progress.get","knowledge.progress.save"],"native_gui_tested":False,"page_errors":errors}
  (root/"artifacts/p2e-ui-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(result,ensure_ascii=False));browser.close()
finally:server.shutdown();server.server_close();box[0].close()
