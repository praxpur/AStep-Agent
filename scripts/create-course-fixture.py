"""Maintainer-authored test fixture only; never textbook content."""
import hashlib,json,sys
from pathlib import Path

def build_fixture(root):
 root=Path(root)
 if root.exists() and any(root.iterdir()):raise ValueError("Refuse overwriting a non-empty fixture directory")
 root.mkdir(parents=True,exist_ok=True);files={}
 def add(name,value):files[name]=(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode() if isinstance(value,dict) else value.encode()
 mapping=[1,2,2,3,3,4,4,5,6,7,8,9,10];roles=['environment','semantic','visual','layout','motion','logic','dom','interaction','responsive','release']
 for number in range(1,11):
  chapter=f"ch{number:02}";unit=f"fixture.unit{number:02}";source_refs=[{"source_id":"fixture.source","locator":{"kind":"lines","start":1,"end":1}}] if number==1 else []
  state="available" if number==1 else "outline_only" if number==2 else "missing"
  add(f"chapters/{chapter}.json",{"schema_version":1,"id":chapter,"order":number,"title":f"人工测试章{number}","material_state":state,"knowledge_ids":[unit],"assignment_ids":[f"P{i+1:02}" for i,c in enumerate(mapping) if c==number],"source_refs":source_refs})
  add(f"knowledge/{unit}.json",{"schema_version":1,"id":unit,"chapter_id":chapter,"title":f"人工测试知识{number}","kind":"elective" if number==5 else "template" if number==7 else "required","prerequisites":[f"fixture.unit{number-1:02}"] if number>1 else [],"material_state":state,"source_refs":source_refs,"summary":"人工数据用于安全导入测试，不代表教材正文或已学知识。"})
  add(f"policies/{chapter}.json",{"schema_version":1,"id":f"fixture.policy{number:02}","chapter_id":chapter,"role_id":roles[number-1],"knowledge_ids":[unit],"output_types":["diagnostic_report"],"tool_ids":["read_project","retrieve_course"],"write_scopes":[],"review_state":"needs_review"})
 for i,chapter_number in enumerate(mapping,1):
  id=f"P{i:02}";starter=f"assignments/{id}/starter/index.html";add(starter,f"<!doctype html><html lang=\"zh-CN\"><title>人工测试</title><h1>人工项目{id}</h1><p>不是教材正文。</p></html>\n")
  add(f"assignments/{id}/assignment.json",{"schema_version":1,"id":id,"chapter_id":f"ch{chapter_number:02}","title":f"人工导入测试项目{id}","prerequisites":[f"fixture.unit{chapter_number:02}"],"policy_ids":[f"fixture.policy{chapter_number:02}"],"allowed_outputs":["diagnostic_report"],"starter_files":{"index.html":starter},"required_decisions":[{"id":"fixture.decision","prompt":"说明选择标题的理由","kind":"text"}],"checks":[{"check_id":"syntax.html_p0","path":"index.html"}],"test_cases":[{"kind":"success","input":"<h1>人工测试</h1>","expected":"基础子集通过"},{"kind":"scope_denied","input":"<script>eval('x')</script>","expected":"脚本不属于此夹具允许子集"},{"kind":"repair","input":"去除脚本并保留标题","expected":"重新检查"}],"source_refs":[]})
 add("sources/fixture.txt","人工测试资料：本行用于验证来源定位，不是教材正文。\n")
 manifest={"schema_version":1,"course_id":"frontend.fixture","course_version":"0.0.1-test","title":"人工课程导入夹具（非教材）","content_kind":"maintainer_fixture","disclaimer":"人工测试资料，不是教材正文；缺失内容不补写。","chapters":[f"chapters/ch{i:02}.json" for i in range(1,11)],"knowledge":[f"knowledge/fixture.unit{i:02}.json" for i in range(1,11)],"policies":[f"policies/ch{i:02}.json" for i in range(1,11)],"assignments":[f"assignments/P{i:02}/assignment.json" for i in range(1,14)],"sources":[{"id":"fixture.source","title":"人工来源定位文本","format":"txt","path":"sources/fixture.txt","material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"}],"file_hashes":{name:hashlib.sha256(value).hexdigest() for name,value in files.items()}}
 add("manifest.json",manifest)
 for name,value in files.items():path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(value)
 return root
if __name__=="__main__":print(build_fixture(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"tests/fixtures/courses/minimal-v1"))
