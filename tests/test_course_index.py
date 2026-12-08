"""P2-D: retrieval is FTS5-backed, Chinese-aware and gated by prerequisites plus saved progress."""
import hashlib,importlib.util,json
from pathlib import Path
import pytest
from app.workspace import Workspace
from app.protocol import Fault
from app.knowledge import INDEX_VERSION
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fixture_builder",ROOT/"scripts/create-course-fixture.py");builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
COURSE={"course_id":"frontend.fixture","course_version":"0.0.1-test"}
COLORS="# 颜色基础\n\n颜色可以用 color 属性设置文字颜色。\n\n背景颜色使用 background-color 属性。\n"
SELECTORS="# 选择器\n\n类选择器以点号开头，通过 class 属性选择元素。\n\n布局可以使用 grid 网格。\n"
def refresh(package):
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"));manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file};file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
def edit(package,path,value):
 file=package/path;data=json.loads(file.read_text(encoding="utf-8"));data.update(value);file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
@pytest.fixture
def installed(tmp_path):
 package=builder.build_fixture(tmp_path/"package")
 (package/"sources/colors.md").write_text(COLORS,encoding="utf-8");(package/"sources/selectors.md").write_text(SELECTORS,encoding="utf-8")
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"))
 manifest["sources"].append({"id":"fixture.colors","title":"人工颜色来源","format":"markdown","path":"sources/colors.md","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 manifest["sources"].append({"id":"fixture.selectors","title":"人工选择器来源","format":"markdown","path":"sources/selectors.md","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
 edit(package,"knowledge/fixture.unit01.json",{"material_state":"available","source_refs":[{"source_id":"fixture.colors","locator":{"kind":"lines","start":1,"end":5}}]})
 edit(package,"knowledge/fixture.unit02.json",{"material_state":"available","source_refs":[{"source_id":"fixture.selectors","locator":{"kind":"lines","start":1,"end":5}}]})
 refresh(package)
 work=Workspace(tmp_path/"data","course-host")
 work.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
 for source in ["fixture.colors","fixture.selectors"]:work.dispatch("knowledge.extract",{**COURSE,"source_id":source})
 yield work,package
 work.close()
def build(work,**extra):return work.dispatch("knowledge.index",{**COURSE,**extra})
def query(work,text,**extra):return work.dispatch("knowledge.query",{**COURSE,"query":text,**extra})
def state(work):return work.dispatch("course.get",COURSE)["knowledge_index_state"]
def test_index_state_flips_only_after_build(installed):
 work,_=installed;assert state(work)=="not_built"
 before=query(work,"颜色");assert before["results"]==[] and before["indexed"] is False and before["notice"]=="index_not_built"
 events=[];work.on_event=events.append;result=build(work)
 assert result["indexed_units"]==10 and result["extracted_sources"]==2 and result["index_version"]==INDEX_VERSION
 assert result["indexed_chunks"]==work.db.execute("SELECT count(*) FROM source_chunks WHERE installation_id=?",(result["installation_id"],)).fetchone()[0]
 assert result["pending_sources"]==1 and state(work)=="built"
 assert any(event["kind"]=="knowledge.indexed" for event in events)
def test_rebuild_is_idempotent(installed):
 work,_=installed;first=build(work);second=build(work)
 assert second["indexed_chunks"]==first["indexed_chunks"] and second["indexed_units"]==first["indexed_units"]
 assert work.db.execute("SELECT count(*) FROM index_chunks WHERE installation_id=?",(first["installation_id"],)).fetchone()[0]==first["indexed_chunks"]+first["indexed_units"]
 assert work.db.execute("SELECT count(*) FROM index_fts").fetchone()[0]==first["indexed_chunks"]+first["indexed_units"]
def test_chinese_query_hits_extracted_text(installed):
 work,_=installed;build(work);result=query(work,"颜色")
 assert result["indexed"] is True and result["notice"]=="" and result["query_terms"]==["颜色"]
 assert result["allowed_units"]==["fixture.unit01"]
 assert result["results"] and result["results"][0]["source_id"]=="fixture.colors" and "颜色" in result["results"][0]["snippet"]
 assert all(len(item["snippet"])<=200 for item in result["results"]) and all(item["locator"]["kind"] for item in result["results"])
def test_prerequisite_blocks_unlearned_unit(installed):
 work,_=installed;build(work);blocked=query(work,"选择器")
 assert blocked["results"]==[] and blocked["allowed_units"]==["fixture.unit01"]
 events=[];work.on_event=events.append
 saved=work.dispatch("knowledge.progress.save",{**COURSE,"knowledge_ids":["fixture.unit01"],"mode":"review"})
 assert saved["knowledge_ids"]==["fixture.unit01"] and saved["mode"]=="review" and saved["profile_id"]=="default"
 assert any(event["kind"]=="course.progress.updated" for event in events)
 allowed=query(work,"选择器")
 assert "fixture.unit02" in allowed["allowed_units"] and allowed["results"]
 assert allowed["results"][0]["source_id"]=="fixture.selectors"
 assert work.dispatch("knowledge.progress.get",COURSE)=={"profile_id":"default","knowledge_ids":["fixture.unit01"],"mode":"review"}
def test_progress_defaults_and_validation(installed):
 work,_=installed
 assert work.dispatch("knowledge.progress.get",COURSE)=={"profile_id":"default","knowledge_ids":[],"mode":"collaborate"}
 with pytest.raises(Fault) as error:work.dispatch("knowledge.progress.save",{**COURSE,"knowledge_ids":["no.such.unit"],"mode":"review"})
 assert error.value.code=="INVALID_PARAMS"
 with pytest.raises(Fault) as error:work.dispatch("knowledge.progress.save",{**COURSE,"knowledge_ids":["fixture.unit01"],"mode":"exam"})
 assert error.value.code=="INVALID_PARAMS"
 with pytest.raises(Fault) as error:work.dispatch("knowledge.progress.save",{**COURSE,"knowledge_ids":"fixture.unit01","mode":"review"})
 assert error.value.code=="INVALID_PARAMS"
 assert work.dispatch("knowledge.progress.get",COURSE)["knowledge_ids"]==[]
def test_unknown_course_and_params_are_refused(installed):
 work,_=installed
 with pytest.raises(Fault) as error:work.dispatch("knowledge.index",{"course_id":"missing","course_version":"0.0.1-test"})
 assert error.value.code=="COURSE_NOT_FOUND"
 build(work)
 for extra in [{"limit":0},{"limit":11},{"limit":"5"},{"limit":2.5},{"path":"sources/colors.md"}]:
  with pytest.raises(Fault) as error:query(work,"颜色",**extra)
  assert error.value.code=="INVALID_PARAMS"
 with pytest.raises(Fault) as error:work.dispatch("knowledge.index",{**COURSE,"source_id":"fixture.colors"})
 assert error.value.code=="INVALID_PARAMS"
def test_empty_and_unrelated_queries_never_fabricate(installed):
 work,_=installed;build(work)
 assert query(work," ")["results"]==[]
 assert query(work,"量子纠缠")["results"]==[]
 assert query(work,"颜色",limit=1)["results"] and len(query(work,"颜色",limit=1)["results"])==1
def test_two_course_versions_can_be_indexed_without_chunk_id_conflict(tmp_path):
    package_v1=builder.build_fixture(tmp_path/"package-v1")
    package_v2=builder.build_fixture(tmp_path/"package-v2")
    manifest_file=package_v2/"manifest.json"
    manifest=json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest["course_version"]="0.0.2-test"
    manifest_file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
    work=Workspace(tmp_path/"data","course-host")
    try:
     for package,version in ((package_v1,"0.0.1-test"),(package_v2,"0.0.2-test")):
      work.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
      work.dispatch("knowledge.extract",{**COURSE,"course_version":version,"source_id":"fixture.source"})
      built=work.dispatch("knowledge.index",{**COURSE,"course_version":version})
      assert built["indexed_units"]==10 and built["indexed_chunks"]>=1
     chunk_ids=[row[0] for row in work.db.execute("SELECT chunk_id FROM index_chunks WHERE chunk_id LIKE 'unit_meta:%'").fetchall()]
     assert len(chunk_ids)==20 and len(set(chunk_ids))==20, chunk_ids[:5]
    finally:work.close()

def test_query_event_records_length_not_text(installed):
 work,_=installed;build(work);events=[];work.on_event=events.append;query(work,"颜色")
 event=[item for item in events if item["kind"]=="knowledge.queried"][0]
 assert event["data"]["query_length"]==2 and event["data"]["result_count"]>=1 and "颜色" not in json.dumps(event["data"],ensure_ascii=False)
