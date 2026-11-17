import hashlib,importlib.util,json,os,shutil,sqlite3,subprocess,uuid
from pathlib import Path
import pytest
from app.workspace import Workspace,digest
from app.protocol import Fault
from app.storage import MIGRATIONS,SCHEMA_VERSION
from app.course_schema import Manifest,Chapter,KnowledgeUnit,Policy,Assignment,ProgressSnapshot
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fixture_builder",ROOT/"scripts/create-course-fixture.py");builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
@pytest.fixture
def fixture(tmp_path):
 package=builder.build_fixture(tmp_path/"package");work=Workspace(tmp_path/"data","course-host")
 yield work,package,tmp_path
 work.close()
def call(work,package):return work.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
def update(package,path,edit):
 file=package/path;value=json.loads(file.read_text(encoding="utf-8"));edit(value);file.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8")
 if path!="manifest.json":refresh(package)
def refresh(package):
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"));manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file};file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
def assert_empty(work):
 assert not work.dispatch("course.list",{})["courses"]
 assert not list(work.courses.store.iterdir())
def test_valid_fixture_duplicate_and_immutable_installed_copy(fixture):
 work,package,_=fixture;result=call(work,package);assert result["status"]=="installed" and result["materials"]=={"available":1,"partial":0,"outline_only":1,"missing":8}
 duplicate=call(work,package);assert duplicate["status"]=="already_installed" and duplicate["installation_id"]==result["installation_id"]
 course=work.dispatch("course.get",{"course_id":"frontend.fixture","course_version":"0.0.1-test"});assert len(course["chapters"])==10 and len(course["assignments"])==13
 assert course["manifest"]["content_kind"]=="maintainer_fixture" and course["policy_approval"]=="not_approved" and course["knowledge_index_state"]=="not_built"
 assert {unit["kind"] for unit in course["knowledge"]}=={"required","elective","template"}
 assert work.db.execute("SELECT count(*) FROM course_progress").fetchone()[0]==0
 (package/"sources/fixture.txt").write_text("external later change",encoding="utf-8")
 installed=work.courses.store/result["installation_id"]/"sources/fixture.txt";assert "人工测试资料" in installed.read_text(encoding="utf-8")
def test_version_conflict_never_overwrites(fixture):
 work,package,_=fixture;first=call(work,package);update(package,"chapters/ch01.json",lambda d:d.update(title="changed"))
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_VERSION_CONFLICT" and len(work.dispatch("course.list",{})["courses"])==1
 assert work.dispatch("course.get",{"course_id":"frontend.fixture","course_version":"0.0.1-test"})["chapters"][0]["title"]=="人工测试章1"
def test_new_version_is_separate(fixture):
 work,package,_=fixture;call(work,package);update(package,"manifest.json",lambda d:d.update(course_version="0.0.2-test"));result=call(work,package);assert result["status"]=="installed" and len(work.dispatch("course.list",{})["courses"])==2
@pytest.mark.parametrize("mutation,code",[(lambda p:(p/"sources/fixture.txt").write_text("broken"),"COURSE_HASH_MISMATCH"),(lambda p:(p/"unlisted.py").write_text("raise Exception()"),"COURSE_FILE_LIST_MISMATCH")])
def test_damaged_and_unlisted_files_rejected(fixture,mutation,code):
 work,package,_=fixture;mutation(package)
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code==code;assert_empty(work)
@pytest.mark.parametrize("path,value",[("knowledge/fixture.unit01.json",{"learned":True}),("policies/ch01.json",{"external_network":True}),("policies/ch01.json",{"handler":"evil.run"}),("assignments/P01/assignment.json",{"checks":[{"check_id":"python.exec","path":"index.html"}]})])
def test_unknown_authority_and_code_hooks_rejected(fixture,path,value):
 work,package,_=fixture;update(package,path,lambda d:d.update(value))
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_SCHEMA_INVALID";assert_empty(work)
def test_listed_executable_rejected(fixture):
 work,package,_=fixture;(package/"assets").mkdir();(package/"assets/checker.py").write_text("raise Exception('must never execute')");refresh(package)
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_FILE_TYPE_DENIED";assert_empty(work)
def test_prerequisite_cycle_and_missing_reference(fixture):
 work,package,_=fixture;update(package,"knowledge/fixture.unit01.json",lambda d:d.update(prerequisites=["fixture.unit10"]))
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_PREREQUISITE_CYCLE";assert_empty(work)
 update(package,"knowledge/fixture.unit01.json",lambda d:d.update(prerequisites=["missing.unit"]))
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_REFERENCE_INVALID";assert_empty(work)
def test_missing_body_cannot_claim_available(fixture):
 work,package,_=fixture;update(package,"knowledge/fixture.unit02.json",lambda d:d.update(material_state="available",source_refs=[]))
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_SCHEMA_INVALID";assert_empty(work)
def test_reviewed_metadata_does_not_grant_policy(fixture):
 work,package,_=fixture;update(package,"policies/ch01.json",lambda d:d.update(review_state="reviewed"));assert call(work,package)["policy_approval"]=="not_approved"
@pytest.mark.parametrize("name",["../escape.json","C:/escape.json","folder\\escape.json",".hidden.json"])
def test_manifest_path_traversal_rejected(fixture,name):
 work,package,_=fixture
 update(package,"manifest.json",lambda d:d["file_hashes"].update({name:"0"*64}))
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_SCHEMA_INVALID";assert_empty(work)
def test_junction_and_hardlink_rejected(fixture):
 work,package,tmp=fixture;outside=tmp/"outside";outside.mkdir();(outside/"file.txt").write_text("outside");junction=package/"linked"
 result=subprocess.run(["cmd","/c","mklink","/J",str(junction),str(outside)],capture_output=True)
 if result.returncode:pytest.skip("No junction creation permission")
 try:
  with pytest.raises(Fault):call(work,package)
 finally:os.rmdir(junction)
 linked=package/"sources/hard.txt";os.link(outside/"file.txt",linked)
 with pytest.raises(Fault) as error:call(work,package)
 assert error.value.code=="COURSE_PATH_DENIED";assert_empty(work)
@pytest.mark.parametrize("point",["staged","before_commit"])
def test_import_failure_rolls_back_database_and_store(fixture,point):
 work,package,_=fixture
 def crash(current):
  if current==point:raise RuntimeError("injected import failure")
 work.courses.fault_hook=crash
 with pytest.raises(RuntimeError):call(work,package)
 assert_empty(work)
 work.courses.fault_hook=None;assert call(work,package)["status"]=="installed"
def test_authorization_and_zip_are_not_accepted(fixture):
 work,package,tmp=fixture
 with pytest.raises(Fault) as error:work.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"forged"})
 assert error.value.code=="AUTHORIZATION_REQUIRED"
 archive=tmp/"course.zip";archive.write_bytes(b"PK")
 with pytest.raises(Fault) as error:call(work,archive)
 assert error.value.code=="COURSE_DIRECTORY_REQUIRED";assert_empty(work)
def test_v2_migration_preserves_p1_data_and_backup(tmp_path):
 data=tmp_path/"data";data.mkdir();project=tmp_path/"project";project.mkdir();(project/"index.html").write_text("P1 retained")
 path=data/"app.sqlite";db=sqlite3.connect(path);db.executescript(MIGRATIONS[1]+MIGRATIONS[2]+"PRAGMA user_version=2;")
 db.execute("INSERT INTO projects(id,root,name,created_at,revision) VALUES('old-project',?,'P1',1,'old-revision')",(str(project),));db.execute("INSERT INTO snapshots VALUES('old-snapshot','old-project','keep','{}','old',1)");db.execute("INSERT INTO settings VALUES('workspace',?)",(json.dumps({"project_id":"old-project","path":"index.html"}),));db.execute("INSERT INTO events(project_id,kind,data,created_at) VALUES('old-project','p1.retained','{}',1)");db.commit();db.close()
 work=Workspace(data,"course-host")
 assert work.db.execute("PRAGMA user_version").fetchone()[0]==SCHEMA_VERSION
 assert work.setting("workspace")["project_id"]=="old-project" and work.read({"project_id":"old-project","path":"index.html"})["text"]=="P1 retained"
 assert work.db.execute("SELECT label FROM snapshots WHERE id='old-snapshot'").fetchone()[0]=="keep" and work.storage.events()[0]["kind"]=="p1.retained"
 assert path.with_suffix(".before-v2.sqlite").exists();work.close()
