"""Headless UI + real Python workspace/browser; native chooser/vault bridge is a test double.
Does not launch a desktop window or control the user's computer. Native vault has a separate Rust test.
"""
import asyncio,base64,json,os,re,sys,threading,uuid
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"services/agent"))
from app.workspace import Workspace,STARTER
from app.browser import capture
from app.protocol import Fault
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1];folder=root/"artifacts"/("P1验收样例-"+uuid.uuid4().hex[:8]);folder.mkdir(parents=True)
parents=folder/"projects";parents.mkdir();exports=folder/"exports";exports.mkdir();asset=folder/"sample.png";asset.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aWQAAAABJRU5ErkJggg=="))
box=[Workspace(folder/"data","test-host")];grants={};vault={};errors=[]
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(root/"apps/desktop/dist"),**kwargs)
 def log_message(self,*args):pass
server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
async def bridge(source,command,args=None):
 args=args or {};work=box[0]
 try:
  if command.startswith("plugin:event|"):return 1
  if command=="select_path":
   kind=args["kind"];path={"project_parent":parents,"project_open":parents/"界面验收项目","asset":asset,"export":exports}[kind];token=str(uuid.uuid4());grants[token]=str(path);return {"token":token,"display_path":str(path)}
  if command=="provider_save_config":
   if args.get("clearSecret"):vault.pop("secret",None)
   elif args.get("secret"):vault["secret"]=args["secret"]
   result=work.provider_save({**args["config"],"secret_reference":"windows-credential:primary" if vault else "not_configured","_host_nonce":"test-host"});result["secret_configured"]=bool(vault);return result
  if command=="agent_restart":work.close();box[0]=Workspace(folder/"data","test-host");return {"restarted":True}
  if command!="agent_request":raise AssertionError(command)
  request=args["request"];method=request["method"];params=dict(request["params"])
  if method=="system.health":return {"protocol_version":1,"backend_version":"0.2.0","phase":"P1"}
  if "location_token" in params:params.update(_authorized_path=grants.pop(params.pop("location_token")),_host_nonce="test-host")
  if method=="preview.capture":
   info=work.preview_data(params);image=await capture(files=info["files"],entry=info["entry"],storage_state=info["storage_state"]);return work.preview_finish(info,image)
  if method=="provider.get":result=work.provider_get();result["secret_configured"]=bool(vault);return result
  if method=="provider.probe":return {"status":"not_configured","real_api_verified":False}
  return work.dispatch(method,params)
 except Fault as error:raise Exception(json.dumps({"code":error.code,"message":error.message},ensure_ascii=False)) from None
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,channel="chromium");context=browser.new_context(viewport={"width":1440,"height":1050});page=context.new_page();page.set_default_timeout(8000);page.on("pageerror",lambda error:errors.append(str(error)));page.on("dialog",lambda dialog:dialog.accept());page.expose_binding("testIpc",bridge)
  page.add_init_script("window.__TAURI_INTERNALS__={invoke:(command,args)=>window.testIpc(command,args),transformCallback:()=>1,unregisterCallback:()=>{}};window.__TAURI_EVENT_PLUGIN_INTERNALS__={unregisterListener:()=>{}};")
  page.goto(f"http://127.0.0.1:{server.server_port}")
  expect(page.get_by_role("status")).to_contain_text("选择已有项目")
  page.get_by_role("button",name="新建项目",exact=True).click();page.get_by_label("项目名称").fill("界面验收项目");page.get_by_role("button",name="选择目录",exact=True).click();page.get_by_role("button",name="创建项目",exact=True).click();expect(page.get_by_role("status")).to_contain_text("已打开")
  project=box[0].list_projects()[0];project_id=project["project_id"];project_root=Path(project["root"])
  def edit(text,replace=False):
   expect(page.get_by_role("button",name="新建快照",exact=True)).to_be_enabled()
   page.locator('.view-lines').first.click(position={"x":140,"y":40});page.keyboard.press("Control+A" if replace else "Control+End");page.keyboard.insert_text(text);expect(page.locator("#save-file")).to_be_enabled()
  edit('\n<!-- P1无窗口中文编辑验证 -->');page.keyboard.press("Control+S");expect(page.get_by_role("status")).to_contain_text("已保存")
  assert "P1无窗口中文编辑验证" in (project_root/"index.html").read_text(encoding="utf-8")
  page.get_by_role("button",name="新建快照",exact=True).click();expect(page.get_by_role("status")).to_contain_text("快照已保存")
  page.locator('.file-list button[title="styles.css"]').click();edit('body { color: red; }',True);page.keyboard.press("Control+S");expect(page.get_by_role("status")).to_contain_text("已保存")
  page.locator('.snapshot-list button').filter(has_text="手动快照").first.click();expect(page.get_by_role("button",name="确认按此差异恢复")).to_be_enabled();page.get_by_role("button",name="确认按此差异恢复").click();expect(page.get_by_role("status")).to_contain_text("已恢复")
  assert (project_root/"styles.css").read_text(encoding="utf-8")==STARTER["styles.css"]
  page.get_by_role("button",name="更新截图",exact=True).click();expect(page.locator('img.preview')).to_be_visible(timeout=20000);assert page.locator('img.preview').get_attribute('src').startswith('data:image/png;base64,')
  (project_root/"styles.css").write_text('/* 外部修改 */ body { color: blue; }',encoding="utf-8");edit('\n/* 本地未保存草稿 */');page.keyboard.press("Control+S");expect(page.get_by_role("status")).to_contain_text("REVISION_CONFLICT");assert "外部修改" in (project_root/"styles.css").read_text(encoding="utf-8")
  page.get_by_role("button",name="比较磁盘与草稿").click();expect(page.get_by_role("heading",name="左：磁盘内容 · 右：当前草稿")).to_be_visible();page.get_by_role("button",name="保留草稿并关闭").click()
  page.reload();expect(page.locator('.conflict')).to_be_visible();expect(page.locator('.view-lines').first).to_contain_text("本地未保存草稿")
  page.get_by_role("button",name="重新载入",exact=True).click();expect(page.get_by_role("status")).to_contain_text("已重新载入")
  page.get_by_role("button",name="导入媒体素材").click();expect(page.get_by_role("status")).to_contain_text("已导入 assets/")
  page.get_by_role("button",name="模型与设置").click();page.get_by_label("API地址").fill("https://example.test/v1");page.get_by_label("模型ID").fill("offline-fixture");page.get_by_label("API密钥",exact=True).fill("offline-test-only-key");page.get_by_role("button",name="保存模型设置").click();expect(page.get_by_label("API密钥",exact=True)).to_have_value('');assert "offline-test-only-key" not in '\n'.join(box[0].db.iterdump());page.get_by_role("button",name="关闭",exact=True).click()
  page.get_by_role("button",name="导出静态站点",exact=True).click();expect(page.get_by_role("status")).to_contain_text("静态站点已导出");bundle=next(exports.iterdir());assert (bundle/"index.html").exists() and (bundle/"SOURCE_MANIFEST.json").exists()
  before_seq=box[0].storage.events()[-1]["seq"];page.get_by_role("button",name="重连后台",exact=True).click();expect(page.get_by_role("status")).to_contain_text("后台已重连");assert box[0].setting("workspace")["project_id"]==project_id and box[0].storage.events(before_seq)
  page.get_by_role("button",name="更新截图",exact=True).click();expect(page.locator("img.preview")).to_be_visible(timeout=20000)
  page.screenshot(path=str(root/"artifacts/p1-headless-workspace.png"),full_page=True)
  assert not errors,errors
  result={"status":"pass","scope":"headless React/Monaco UI + actual Python filesystem/SQLite/Chromium; Rust chooser/vault bridge mocked","project":str(project_root),"export":str(bundle),"checks":["create_project","edit_chinese_and_save","snapshot_diff_restore","real_chromium_screenshot","external_conflict_preserved","draft_retained_after_reload","asset_import","model_settings_key_not_echoed_or_in_sqlite","static_export","backend_restart_event_replay"],"native_gui_tested":False,"real_api_verified":False,"page_errors":errors}
  (root/"artifacts/p1-ui-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(result,ensure_ascii=False));browser.close()
finally:server.shutdown();server.server_close();box[0].close()
