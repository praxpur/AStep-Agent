import json,os,sqlite3,uuid
from pathlib import Path
import pytest
from app.workspace import Workspace,digest
from app.protocol import Fault
from app.storage import MIGRATIONS,Database,SCHEMA_VERSION
from app.paths import inside
@pytest.fixture
def desk(tmp_path):
 (tmp_path/"projects").mkdir();(tmp_path/"exports").mkdir();w=Workspace(tmp_path/"data","host-test")
 yield w,tmp_path
 w.close()
def create(w,p,name="中文项目"):return w.create({"name":name,"_authorized_path":str(p/"projects"),"_host_nonce":"host-test"})
def save(w,project,path,text,**extra):
 f=w.read({"project_id":project["project_id"],"path":path});params=dict(project_id=project["project_id"],path=path,text=text,base_hash=f["hash"],expected_revision=f["revision"],operation_id=str(uuid.uuid4()),encoding=f["encoding"]);params.update(extra);return w.save(params)
def test_create_edit_conflict_and_restart(desk):
 w,p=desk;x=create(w,p);f=w.read({"project_id":x["project_id"],"path":"index.html"})
 params=dict(project_id=x["project_id"],path="index.html",text="我的中文修改",base_hash=f["hash"],expected_revision=f["revision"],operation_id=str(uuid.uuid4()))
 out=w.save(params);assert w.save(params)["revision"]==out["revision"]
 params["text"]="different"
 with pytest.raises(Fault) as error:w.save(params)
 assert error.value.code=="IDEMPOTENCY_CONFLICT"
 f=w.read({"project_id":x["project_id"],"path":"index.html"});file=Path(x["root"])/"index.html";file.write_text("外部修改",encoding="utf-8")
 with pytest.raises(Fault) as error:w.save(dict(project_id=x["project_id"],path="index.html",text="stale",base_hash=f["hash"],expected_revision=f["revision"],operation_id=str(uuid.uuid4())))
 assert error.value.code=="REVISION_CONFLICT" and file.read_text(encoding="utf-8")=="外部修改"
 other=Workspace(p/"data","host-test")
 assert other.setting("workspace")["project_id"]==x["project_id"] and other.read({"project_id":x["project_id"],"path":"index.html"})["text"]=="外部修改";other.close()
def test_restore_has_diff_safety_snapshot_and_one_use_ticket(desk):
 w,p=desk;x=create(w,p);sid=w.snapshot(x["project_id"])["snapshot_id"];save(w,x,"index.html","更改后的页面")
 original=w.read({"project_id":x["project_id"],"path":"index.html"})["text"]
 proposal=w.diff({"project_id":x["project_id"],"snapshot_id":sid});assert "更改后的页面" in proposal["files"][0]["diff"]
 params=dict(project_id=x["project_id"],snapshot_id=sid,confirm_token=proposal["confirm_token"],operation_id=str(uuid.uuid4()));result=w.restore(params)
 assert "DOCTYPE" in w.read({"project_id":x["project_id"],"path":"index.html"})["text"].upper()
 saved=w.db.execute("SELECT manifest FROM snapshots WHERE id=?",(result["safety_snapshot_id"],)).fetchone();hash=json.loads(saved[0])["index.html"];assert w.blob(hash).decode()==original
 with pytest.raises(Fault) as error:w.restore(params)
 assert error.value.code=="CONFIRMATION_REQUIRED"
def test_ticket_revision_and_project_binding(desk):
 w,p=desk;x=create(w,p);y=create(w,p,"另一项目");sid=w.snapshot(x["project_id"])["snapshot_id"];proposal=w.diff({"project_id":x["project_id"],"snapshot_id":sid})
 with pytest.raises(Fault):w.restore(dict(project_id=y["project_id"],snapshot_id=sid,confirm_token=proposal["confirm_token"],operation_id=str(uuid.uuid4())))
 proposal=w.diff({"project_id":x["project_id"],"snapshot_id":sid});(Path(x["root"])/"styles.css").write_text("外部变化",encoding="utf-8")
 with pytest.raises(Fault) as error:w.restore(dict(project_id=x["project_id"],snapshot_id=sid,confirm_token=proposal["confirm_token"],operation_id=str(uuid.uuid4())))
 assert error.value.code=="REVISION_CONFLICT"
def test_crash_rollback_keeps_unknown_files(desk):
 w,p=desk;x=create(w,p);before=w.read({"project_id":x["project_id"],"path":"index.html"})["text"];rev=w.files(x["project_id"])["revision"]
 class Crash(BaseException):pass
 def crash(*args):raise Crash()
 w.fault_hook=crash
 with pytest.raises(Crash):w.mutate(x["project_id"],rev,{"index.html":b"changed","styles.css":b"changed css"},str(uuid.uuid4()),"test",{})
 (Path(x["root"])/"student-note.bin").write_bytes(b"keep unknown user file")
 recovered=Workspace(p/"data","host-test");assert recovered.read({"project_id":x["project_id"],"path":"index.html"})["text"]==before
 assert (Path(x["root"])/"student-note.bin").read_bytes()==b"keep unknown user file"
 assert recovered.db.execute("SELECT state FROM operations").fetchone()[0]=="rolled_back";recovered.close()
def test_recovery_does_not_overwrite_new_external_change(desk):
 w,p=desk;x=create(w,p);rev=w.files(x["project_id"])["revision"]
 class Crash(BaseException):pass
 def crash(*args):raise Crash()
 w.fault_hook=crash
 with pytest.raises(Crash):w.mutate(x["project_id"],rev,{"index.html":b"after"},str(uuid.uuid4()),"test",{})
 file=Path(x["root"])/"index.html";file.write_text("unknown external",encoding="utf-8")
 recovered=Workspace(p/"data","host-test");assert recovered.files(x["project_id"])["blocked"] and file.read_text()=="unknown external";recovered.close()
@pytest.mark.parametrize("name",["../out.html","/out.html","C:/out.html","a:stream.html",".git/config","CON.html","a/../../x.html","x.html ","a\\b.html","secrets.json"])
def test_path_escape_rejected(desk,name):
 w,p=desk;x=create(w,p)
 with pytest.raises(Fault):inside(Path(x["root"]),name)
def test_authorization_and_existing_folder_preserved(desk):
 w,p=desk
 with pytest.raises(Fault):w.create({"name":"x","_authorized_path":str(p/"projects"),"_host_nonce":"forged"})
 create(w,p)
 with pytest.raises(Fault) as error:create(w,p)
 assert error.value.code=="ALREADY_EXISTS"
def test_import_export_and_secret_block(desk):
 import base64
 w,p=desk;x=create(w,p);source=p/"sample.png";source.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aWQAAAABJRU5ErkJggg=="))
 imported=w.import_asset(dict(project_id=x["project_id"],expected_revision=x["revision"],operation_id=str(uuid.uuid4()),_authorized_path=str(source),_host_nonce="host-test"));assert imported["source_review"]=="unknown"
 (Path(x["root"])/".env").write_text("PRIVATE_TEST_SHOULD_NOT_EXPORT")
 params=dict(project_id=x["project_id"],expected_revision=imported["revision"],_authorized_path=str(p/"exports"),_host_nonce="host-test")
 result=w.export(params);target=Path(result["destination"]);assert (target/"index.html").exists() and not (target/".env").exists()
 report=json.loads((target/"SOURCE_MANIFEST.json").read_text(encoding="utf-8"));assert report["deployment"]=="not_configured" and report["asset_sources"]
 save(w,x,"main.js",'const api_key = "privatekey123456789";');params["expected_revision"]=w.files(x["project_id"])["revision"]
 with pytest.raises(Fault) as error:w.export(params)
 assert error.value.code=="SENSITIVE_EXPORT_BLOCKED" and "privatekey123" not in str(error.value)
def test_bad_asset_and_broken_link_rejected(desk):
 w,p=desk;x=create(w,p);fake=p/"fake.png";fake.write_text("<script>bad</script>")
 with pytest.raises(Fault):w.import_asset(dict(project_id=x["project_id"],expected_revision=x["revision"],operation_id=str(uuid.uuid4()),_authorized_path=str(fake),_host_nonce="host-test"))
 save(w,x,"index.html",'<img src="missing.png">')
 with pytest.raises(Fault) as error:w.export(dict(project_id=x["project_id"],expected_revision=w.files(x["project_id"])["revision"],_authorized_path=str(p/"exports"),_host_nonce="host-test"))
 assert error.value.code=="BROKEN_LINKS"
def test_database_migration_preserves_settings(tmp_path):
 path=tmp_path/"app.sqlite";db=sqlite3.connect(path);db.executescript(MIGRATIONS[1]+"PRAGMA user_version=1;");db.execute("INSERT INTO settings VALUES('workspace','{}')");db.commit();db.close()
 migrated=Database(path);assert migrated.db.execute("PRAGMA user_version").fetchone()[0]==SCHEMA_VERSION and migrated.db.execute("SELECT value FROM settings").fetchone()[0]=="{}";assert path.with_suffix(".before-v1.sqlite").exists();migrated.close()
def test_events_cursor_survives_restart(desk):
 w,p=desk;x=create(w,p);events=w.storage.events();cursor=events[-1]["seq"];save(w,x,"main.js","var count=1;")
 other=Workspace(p/"data","host-test");later=other.storage.events(cursor);assert later[0]["kind"]=="project.changed" and all(e["seq"]>cursor for e in later);assert not any("var count" in json.dumps(e) for e in later);other.close()


def test_export_normalizes_parent_links_and_rejects_escape(desk):
 w,p=desk;x=create(w,p);root=Path(x["root"]);(root/"pages").mkdir();(root/"pages/about.html").write_text('<link rel="stylesheet" href="../styles.css"><a href="../index.html">首页</a>',encoding="utf-8")
 def params():return dict(project_id=x["project_id"],expected_revision=w.files(x["project_id"])["revision"],_authorized_path=str(p/"exports"),_host_nonce="host-test")
 assert w.export(params())["status"]=="exported"
 (root/"pages/about.html").write_text('<img src="../../outside.png">',encoding="utf-8")
 with pytest.raises(Fault) as error:w.export(params())
 assert error.value.code=="BROKEN_LINKS"
def test_export_reserved_manifest_not_overwritten(desk):
 w,p=desk;x=create(w,p);(Path(x["root"])/"SOURCE_MANIFEST.json").write_text('{"student":"keep"}')
 with pytest.raises(Fault) as error:w.export(dict(project_id=x["project_id"],expected_revision=w.files(x["project_id"])["revision"],_authorized_path=str(p/"exports"),_host_nonce="host-test"))
 assert error.value.code=="EXPORT_INVALID" and not list((p/"exports").iterdir())


def test_reparse_point_cannot_escape_project(desk):
 import subprocess
 w,p=desk;x=create(w,p);outside=p/"outside";outside.mkdir();(outside/"secret.html").write_text("must not read")
 junction=Path(x["root"])/"linked";result=subprocess.run(["cmd","/c","mklink","/J",str(junction),str(outside)],capture_output=True)
 if result.returncode:pytest.skip("No junction creation permission")
 try:
  with pytest.raises(Fault):w.read({"project_id":x["project_id"],"path":"linked/secret.html"})
 finally:os.rmdir(junction)
@pytest.mark.parametrize("name",["CON .html","COM¹.html","LPT².txt","CONOUT$.html"])
def test_windows_device_variants_denied(desk,name):
 w,p=desk;x=create(w,p)
 with pytest.raises(Fault):inside(Path(x["root"]),name)


def test_json_secret_export_and_nonliteral_password_expression(desk):
 w,p=desk;x=create(w,p);root=Path(x["root"])
 (root/"settings.json").write_text('{"api_key":"must-not-export-this-value"}',encoding="utf-8")
 def params():return dict(project_id=x["project_id"],expected_revision=w.files(x["project_id"])["revision"],_authorized_path=str(p/"exports"),_host_nonce="host-test")
 with pytest.raises(Fault) as error:w.export(params())
 assert error.value.code=="SENSITIVE_EXPORT_BLOCKED"
 (root/"settings.json").write_text('{"theme":"light"}',encoding="utf-8");save(w,x,"main.js",'const password = input.value;')
 assert w.export(params())["status"]=="exported"


def test_code_save_records_change_once_and_respects_profile_toggle(desk):
 w,p=desk;x=create(w,p);f=w.read({"project_id":x["project_id"],"path":"index.html"})
 params=dict(project_id=x["project_id"],path="index.html",text=f["text"]+"<p>新内容</p>\n",base_hash=f["hash"],expected_revision=f["revision"],operation_id=str(uuid.uuid4()),assignment_id="P02")
 w.save(params);w.save(params)
 records=w.memory.list_all()["evidence"]
 assert len(records)==1 and records[0]["activity_type"]=="code_edit"
 assert records[0]["metadata"]["path"]=="index.html"
 assert records[0]["metadata"]["added_lines"]==1 and records[0]["metadata"]["removed_lines"]==0
 assert records[0]["assistance_level"]=="unclassified"
 w.memory.set_enabled(False)
 save(w,x,"index.html","<p>again</p>",assignment_id="P02")
 assert len(w.memory.list_all()["evidence"])==1
