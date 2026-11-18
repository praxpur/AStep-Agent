import json,os,subprocess,sys,tomllib,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
# 版本断言必须跟随 pyproject，否则每次发版都会误报；同时验证 app/backend 版本与清单一致。
VERSION=tomllib.loads((ROOT/"pyproject.toml").read_text("utf-8"))["project"]["version"]
class Client:
 def __init__(self,data_dir):
  env=os.environ.copy();env.update(FLA_DATA_DIR=str(data_dir),FLA_HOST_NONCE="test-host")
  command=[os.environ["FLA_TEST_SIDECAR"]] if os.environ.get("FLA_TEST_SIDECAR") else [sys.executable,str(ROOT/"services/agent/main.py")]
  self.proc=subprocess.Popen(command,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",creationflags=0x08000000 if os.name=="nt" else 0);self.events=[]
 def call(self,method,params={}):
  id=str(uuid.uuid4());self.proc.stdin.write(json.dumps(dict(v=1,id=id,method=method,params=params),ensure_ascii=False)+"\n");self.proc.stdin.flush()
  while True:
   line=self.proc.stdout.readline();assert line,"Sidecar ended unexpectedly";message=json.loads(line)
   if "event" in message:self.events.append(message);continue
   assert message["id"]==id
   if "error" in message:raise AssertionError(message["error"])
   return message["result"]
 def close(self):
  try:self.call("system.shutdown");assert self.proc.wait(timeout=5)==0
  finally:
   if self.proc.poll() is None:self.proc.kill();self.proc.wait()
  assert self.proc.stderr.read()==""
def test_real_stdio_persists_workspace_and_event_cursor(tmp_path):
 parent=tmp_path/"projects";parent.mkdir();client=Client(tmp_path/"data")
 try:
  health=client.call("system.health");assert health["backend_version"]==VERSION and health["app_version"]==VERSION
  project=client.call("project.create",{"name":"标准输入项目","_authorized_path":str(parent),"_host_nonce":"test-host"});id=project["project_id"]
  file=client.call("file.read",{"project_id":id,"path":"main.js"})
  client.call("file.save",dict(project_id=id,path="main.js",text='var result = "中文";',base_hash=file["hash"],expected_revision=file["revision"],operation_id=str(uuid.uuid4())))
  if os.environ.get("FLA_TEST_SIDECAR"):
   preview=client.call("preview.capture",{"project_id":id,"entry":"index.html","test_mode":False})
   assert preview["status"]=="pass" and preview["storage_isolated"]
   import base64
   preview_out=ROOT/"artifacts/screenshots/p1-packaged-project-preview.png"
   preview_out.parent.mkdir(parents=True,exist_ok=True)
   preview_out.write_bytes(base64.b64decode(preview["png_base64"]))
  events=client.call("workspace.events",{"after_seq":0})["events"];cursor=events[-1]["seq"];assert any(e["kind"]=="project.changed" for e in client.events)
 finally:client.close()
 restarted=Client(tmp_path/"data")
 try:
  restarted.call("system.health");state=restarted.call("workspace.get");assert state["workspace"]["project_id"]==id
  assert restarted.call("file.read",{"project_id":id,"path":"main.js"})["text"]=='var result = "中文";'
  later=restarted.call("workspace.events",{"after_seq":cursor})["events"];assert later and all(e["seq"]>cursor for e in later)
 finally:restarted.close()
