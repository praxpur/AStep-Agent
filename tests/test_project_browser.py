import asyncio,json,uuid
from pathlib import Path
from app.workspace import Workspace
from app.browser import capture, inject_project_assets

def test_multifile_preview_storage_persists_isolates_and_tests_do_not_pollute(tmp_path):
 parent=tmp_path/"projects";parent.mkdir();work=Workspace(tmp_path/"data","test")
 def project(name):return work.create({"name":name,"_host_nonce":"test","_authorized_path":str(parent)})
 first=project("项目一");second=project("项目二")
 # HTML loads CSS and JS from separate immutable revision files, not set_content.
 root=Path(first["root"]);(root/"main.js").write_text('localStorage.setItem("favorite", "李白"); document.querySelector("h1").textContent="多文件预览";',encoding="utf-8")
 async def preview(p,test=False):
  info=work.preview_data({"project_id":p["project_id"],"test_mode":test});result=await capture(files=info["files"],entry=info["entry"],storage_state=info["storage_state"]);return work.preview_finish(info,result)
 result=asyncio.run(preview(first));assert result["status"]=="pass" and result["storage_origins"]==1 and "_storage_state" not in result
 state=json.loads(work.db.execute("SELECT browser_state FROM projects WHERE id=?",(first["project_id"],)).fetchone()[0]);assert state["origins"][0]["localStorage"]==[{"name":"favorite","value":"李白"}]
 (root/"main.js").write_text('// No more storage writes',encoding="utf-8")
 assert asyncio.run(preview(first))["storage_origins"]==1
 assert asyncio.run(preview(second))["storage_origins"]==0
 assert asyncio.run(preview(first,True))["storage_origins"]==0
 assert asyncio.run(preview(first))["storage_origins"]==1
 work.close();restarted=Workspace(tmp_path/"data","test");assert json.loads(restarted.db.execute("SELECT browser_state FROM projects WHERE id=?",(first["project_id"],)).fetchone()[0])["origins"];restarted.close()

def test_capture_auto_injects_app_js_and_persists_storage():
 html=b'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>auto</title></head><body><h1>hello</h1></body></html>'
 app_js=b'localStorage.setItem("auto_key", "mounted");'
 style_css=b"body { margin: 0; }"
 r=asyncio.run(capture(files={"index.html":html,"app.js":app_js,"style.css":style_css},entry="index.html"))
 assert r["status"]=="pass" and r["storage_origins"]==1 and r["storage_reload_persisted"] is True
 assert r["_storage_state"]["origins"][0]["localStorage"]==[{"name":"auto_key","value":"mounted"}]

def test_inject_project_assets_depth_and_no_duplicate():
 files={"sub/page.html":b"<HTML><HEAD><title>p</title></HEAD><BODY>ok</BODY></HTML>","style.css":b"body{}","bridge.js":b"/*b*/","app.js":b"/*a*/"}
 injected=inject_project_assets(files["sub/page.html"],"sub/page.html",files)
 assert b'<link rel="stylesheet" href="../style.css">\n</HEAD>' in injected
 assert b'<script src="../bridge.js"></script><script src="../app.js"></script></BODY>' in injected
 # Already referenced assets are not duplicated, and non-HTML paths are untouched.
 assert inject_project_assets(injected,"sub/page.html",files)==injected
 assert inject_project_assets(b"console.log(1)","app.js",files)==b"console.log(1)"
