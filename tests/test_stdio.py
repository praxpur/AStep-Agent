import json, os, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
import pytest
@pytest.fixture(autouse=True)
def isolated_data(monkeypatch,tmp_path):
 monkeypatch.setenv("FLA_DATA_DIR",str(tmp_path/"data"))
def command():
 exe=os.environ.get("FLA_TEST_SIDECAR")
 return [exe] if exe else [sys.executable,str(ROOT/"services/agent/main.py")]
def test_stdio_handshake_cancel_shutdown():
 proc=subprocess.Popen(command(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",creationflags=0x08000000 if os.name=="nt" else 0)
 def send(id,method,params={}):proc.stdin.write(json.dumps(dict(v=1,id=id,method=method,params=params),ensure_ascii=False)+"\n");proc.stdin.flush()
 def read():return json.loads(proc.stdout.readline())
 try:
  send("health","system.health");health=read();assert health["result"]["protocol_version"]==1 and health["result"]["fts5"]
  send("echo","probe.echo",{"message":"D:\\中文项目\\李白.html"});assert "中文项目" in read()["result"]["result"]
  send("sleep","probe.delay",{"seconds":20});send("cancel","probe.cancel",{"request_id":"sleep"})
  messages=[read(),read()];assert any(m.get("error",{}).get("code")=="CANCELLED" for m in messages)
  send("denied","shell.exec",{"command":"whoami"});assert read()["error"]["code"]=="METHOD_DENIED"
  send("health","system.health");assert read()["error"]["code"]=="DUPLICATE_ID"
  send("exit","system.shutdown");assert read()["result"]["shutdown"];assert proc.wait(timeout=5)==0
  assert proc.stderr.read()==""
 finally:
  if proc.poll() is None:proc.kill();proc.wait()


def test_packaged_preview_roundtrip():
 if not os.environ.get("FLA_TEST_SIDECAR"):
  import pytest;pytest.skip("Run with packaged executable")
 proc=subprocess.Popen(command(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",creationflags=0x08000000 if os.name=="nt" else 0)
 try:
  proc.stdin.write(json.dumps({"v":1,"id":"browser","method":"probe.preview","params":{}},ensure_ascii=False)+"\n");proc.stdin.flush()
  result=json.loads(proc.stdout.readline())
  assert result["result"]["storage_isolated"] and result["result"]["png_base64"]
  out=ROOT/"artifacts"/"screenshots"/(os.environ.get("FLA_TEST_OUTPUT_PREFIX","packaged")+"-preview.png")
  out.parent.mkdir(parents=True,exist_ok=True)
  import base64;out.write_bytes(base64.b64decode(result["result"]["png_base64"]))
  proc.stdin.close();assert proc.wait(timeout=5)==0
 finally:
  if proc.poll() is None:proc.kill();proc.wait()


def test_stdio_module_entrypoint_health():
 proc=subprocess.Popen([sys.executable,"-m","app.main"],cwd=str(ROOT/"services/agent"),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",creationflags=0x08000000 if os.name=="nt" else 0)
 try:
  proc.stdin.write(json.dumps({"v":1,"id":"health","method":"system.health","params":{}},ensure_ascii=False)+"\n");proc.stdin.flush()
  health=json.loads(proc.stdout.readline())
  assert health["result"]["protocol_version"]==1
  assert health["result"]["fts5"] is True
  proc.stdin.write(json.dumps({"v":1,"id":"exit","method":"system.shutdown","params":{}},ensure_ascii=False)+"\n");proc.stdin.flush()
  shutdown=json.loads(proc.stdout.readline())
  assert shutdown["result"]["shutdown"] is True
  assert proc.wait(timeout=5)==0
  assert proc.stderr.read()==""
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
