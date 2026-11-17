"""P2-B1 fragment layer: extraction is cached, transactional, hash-verified and never path-driven."""
import hashlib,importlib.util,json
from pathlib import Path
import pytest
from app.workspace import Workspace
from app.protocol import Fault
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fixture_builder",ROOT/"scripts/create-course-fixture.py");builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
MARKDOWN="# 第一章 颜色\n\n第一段讲 color 属性，属于人工测试资料。\n\n```html\n<h1>代码块原样保留</h1>\n<p>含真实行号</p>\n```\n\n第二段讲 background-color。\n\n## 小节 选择器\n\n第三段讲类选择器。\n"
@pytest.fixture
def installed(tmp_path):
 package=builder.build_fixture(tmp_path/"package")
 (package/"sources/chapter.md").write_text(MARKDOWN,encoding="utf-8")
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"))
 manifest["sources"].append({"id":"fixture.markdown","title":"人工markdown来源","format":"markdown","path":"sources/chapter.md","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 manifest["sources"].append({"id":"fixture.absent","title":"人工缺失材料","format":"markdown","path":None,"material_state":"missing","origin":"maintainer_fixture","license_note":"missing by design"})
 manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file}
 file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
 work=Workspace(tmp_path/"data","course-host")
 result=work.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
 yield work,package,result["installation_id"]
 work.close()
def params(source="fixture.markdown"):return {"course_id":"frontend.fixture","course_version":"0.0.1-test","source_id":source}
def extract(work,source="fixture.markdown",**extra):return work.dispatch("knowledge.extract",{**params(source),**extra})
def test_extract_persists_blocks_and_emits_event(installed):
 work,_,_=installed;events=[];work.on_event=events.append
 result=extract(work)
 assert result["status"]=="ready" and result["cached"] is False and result["block_count"]==6 and result["extractor_version"]=="structured-text-v2"
 rows=work.db.execute("SELECT ordinal,kind,locator FROM source_chunks WHERE source_id='fixture.markdown' ORDER BY ordinal").fetchall()
 assert len(rows)==result["block_count"] and [row["ordinal"] for row in rows]==list(range(1,len(rows)+1))
 kinds={row["kind"] for row in rows};assert kinds>={"heading","paragraph","code"}
 heading=json.loads(rows[0]["locator"]);assert heading["kind"]=="lines" and heading["start"]==1 and heading["heading_path"]==["第一章 颜色"]
 code=[row for row in rows if row["kind"]=="code"][0];locator=json.loads(code["locator"])
 assert locator["start"]==5 and locator["end"]==8 and locator["heading_path"]==["第一章 颜色"]
 assert any(event["kind"]=="source.extracted" and event["data"]["source_id"]=="fixture.markdown" for event in events)
 assert work.db.execute("SELECT 1 FROM source_extractions WHERE source_id='fixture.markdown'").fetchone()
def test_second_extract_is_cached_without_duplicates(installed):
 work,_,_=installed;first=extract(work);second=extract(work)
 assert second["cached"] is True and second["block_count"]==first["block_count"]
 assert work.db.execute("SELECT count(*) FROM source_chunks WHERE source_id='fixture.markdown'").fetchone()[0]==first["block_count"]
def test_failed_extract_rolls_back_and_retry_succeeds(installed):
 work,_,_=installed
 def crash(ordinal):
  if ordinal==2:raise RuntimeError("injected extract failure")
 work.courses.library.fault_hook=crash
 with pytest.raises(RuntimeError):extract(work)
 work.courses.library.fault_hook=None
 assert not work.db.execute("SELECT 1 FROM source_extractions WHERE source_id='fixture.markdown'").fetchone()
 assert not work.db.execute("SELECT 1 FROM source_chunks WHERE source_id='fixture.markdown'").fetchone()
 retry=extract(work);assert retry["cached"] is False
 ordinals=[row[0] for row in work.db.execute("SELECT ordinal FROM source_chunks WHERE source_id='fixture.markdown' ORDER BY ordinal")]
 assert ordinals==list(range(1,len(ordinals)+1))
def test_tampered_installed_source_is_refused_and_not_served(installed):
 work,_,installation_id=installed;extract(work)
 target=work.courses.store/installation_id/"sources/chapter.md";target.write_text(MARKDOWN+"\n篡改的一行\n",encoding="utf-8")
 with pytest.raises(Fault) as error:extract(work)
 assert error.value.code=="SOURCE_HASH_MISMATCH"
 with pytest.raises(Fault) as error:work.dispatch("knowledge.chunks",params())
 assert error.value.code=="SOURCE_HASH_MISMATCH"
def test_missing_installed_source_file_reports_unavailable(installed):
 work,_,installation_id=installed;(work.courses.store/installation_id/"sources/chapter.md").unlink()
 with pytest.raises(Fault) as error:work.dispatch("knowledge.source",params())
 assert error.value.code=="SOURCE_UNAVAILABLE"
def test_missing_material_is_honest_and_extract_is_noop(installed):
 work,_,_=installed
 info=work.dispatch("knowledge.source",params("fixture.absent"))
 assert info["status"]=="unsupported" and info["material_state"]=="missing" and "material_missing" in info["notes"] and info["block_count"]==0
 result=extract(work,"fixture.absent");assert result["status"]=="unsupported" and not work.db.execute("SELECT 1 FROM source_chunks WHERE source_id='fixture.absent'").fetchone()
def test_before_extraction_source_reports_not_extracted(installed):
 work,_,_=installed;info=work.dispatch("knowledge.source",params())
 assert info["status"]=="not_extracted" and info["knowledge_index_state"]=="not_built" and info["block_count"]==0
@pytest.mark.parametrize("extra",[{"offset":-1},{"limit":0},{"limit":51},{"offset":"0"},{"limit":20.5},{"evil":True},{"_authorized_path":"D:/"}])
def test_chunk_pagination_params_are_validated(installed,extra):
 work,_,_=installed;extract(work)
 with pytest.raises(Fault) as error:work.dispatch("knowledge.chunks",{**params(),**extra})
 assert error.value.code=="INVALID_PARAMS"
def test_chunks_paginate_with_stable_order(installed):
 work,_,installation_id=installed
 paragraphs="".join(f"第{n}段人工测试内容，用于分页验证。\n\n" for n in range(1,31))
 target=work.courses.store/installation_id/"sources/chapter.md";target.write_text(MARKDOWN+paragraphs,encoding="utf-8")
 # hash of installed copy must match manifest, so rebuild the package instead
 work.close()
 package=builder.build_fixture((work.data_dir.parent/"package2"))
 (package/"sources/chapter.md").write_text(MARKDOWN+paragraphs,encoding="utf-8")
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"))
 manifest["sources"].append({"id":"fixture.markdown","title":"人工markdown来源","format":"markdown","path":"sources/chapter.md","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file}
 file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
 work2=Workspace(work.data_dir.parent/"data2","course-host")
 try:
  work2.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
  work2.dispatch("knowledge.extract",params())
  first=work2.dispatch("knowledge.chunks",{**params(),"limit":10})
  assert len(first["chunks"])==10 and first["total"]>=31 and first["next_offset"]==10
  ordinals=[c["ordinal"] for c in first["chunks"]];assert ordinals==list(range(1,11))
  second=work2.dispatch("knowledge.chunks",{**params(),"limit":10,"offset":first["next_offset"]})
  assert [c["ordinal"] for c in second["chunks"]]==list(range(11,21)) and second["chunks"][0]["chunk_id"]!=first["chunks"][0]["chunk_id"]
  tail=work2.dispatch("knowledge.chunks",{**params(),"offset":first["total"]})
  assert tail["chunks"]==[] and tail["next_offset"] is None
 finally:work2.close()
def test_large_block_is_not_inlined(installed):
 work,_,_=installed;work.close()
 package=builder.build_fixture(work.data_dir.parent/"package3")
 big="x"*70000
 (package/"sources/big.md").write_text("# 大块\n\n"+big+"\n",encoding="utf-8")
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"))
 manifest["sources"].append({"id":"fixture.big","title":"人工大段落","format":"markdown","path":"sources/big.md","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file}
 file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
 work2=Workspace(work.data_dir.parent/"data3","course-host")
 try:
  work2.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
  work2.dispatch("knowledge.extract",params("fixture.big"))
  result=work2.dispatch("knowledge.chunks",params("fixture.big"))
  block=[c for c in result["chunks"] if c["kind"]=="paragraph"][0]
  assert block["text"] is None and block["delivery"]=="too_large_for_inline" and len(block["content_hash"])==64
 finally:work2.close()
def test_unknown_source_and_missing_course_are_refused(installed):
 work,_,_=installed
 with pytest.raises(Fault) as error:extract(work,"no.such.source")
 assert error.value.code=="SOURCE_NOT_FOUND"
 with pytest.raises(Fault) as error:work.dispatch("knowledge.extract",{"course_id":"missing","course_version":"0.0.1-test","source_id":"fixture.markdown"})
 assert error.value.code=="SOURCE_NOT_FOUND"
def test_extraction_never_accepts_paths_or_authority(installed):
 work,_,_=installed
 with pytest.raises(Fault) as error:work.dispatch("knowledge.extract",{"course_id":"frontend.fixture","course_version":"0.0.1-test","source_id":"fixture.markdown","path":"sources/chapter.md"})
 assert error.value.code=="INVALID_PARAMS"
 with pytest.raises(Fault) as error:work.dispatch("knowledge.extract",{"course_id":"frontend.fixture","course_version":"0.0.1-test","source_id":"fixture.markdown","_host_nonce":"course-host"})
 assert error.value.code=="INVALID_PARAMS"
def test_docx_source_extracts_with_paragraph_locators(installed,tmp_path):
 from test_docx_extract import make_docx,doc,para,STYLES
 work,_,_=installed;work.close()
 package=builder.build_fixture(work.data_dir.parent/"package-docx")
 (package/"sources/chapter.docx").write_bytes(make_docx(doc(para("章标题","Heading1"),para("第一段正文。")),STYLES))
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"))
 manifest["sources"].append({"id":"fixture.docx","title":"人工docx来源","format":"docx","path":"sources/chapter.docx","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file}
 file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
 work2=Workspace(work.data_dir.parent/"data-docx","course-host")
 try:
  work2.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
  result=work2.dispatch("knowledge.extract",params("fixture.docx"))
  assert result["block_count"]==2
  chunks=work2.dispatch("knowledge.chunks",params("fixture.docx"))["chunks"]
  assert chunks[0]["kind"]=="heading" and chunks[0]["locator"]=={"kind":"paragraph","paragraph":1,"heading_path":[]}
  assert chunks[1]["kind"]=="paragraph" and chunks[1]["locator"]=={"kind":"paragraph","paragraph":2,"heading_path":[]}
 finally:work2.close()
