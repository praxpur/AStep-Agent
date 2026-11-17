import asyncio,json,uuid
from pathlib import Path
from app.workspace import Workspace
from app.browser import capture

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
