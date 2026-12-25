"""Directory-only, data-only course installation. No imported code is executed."""
import hashlib,json,os,shutil,time,uuid
from collections import deque
from pathlib import Path
from pydantic import ValidationError
from .course_schema import Manifest,Chapter,KnowledgeUnit,Policy,Assignment,package_path
from .course_checks import REGISTRY
from .source_library import SourceLibrary
from .course_index import CourseIndex
from .paths import no_links,overlaps,ALLOWED_EXT,MEDIA_EXT
from .protocol import Fault
MAX_FILES=2000;MAX_FILE=64*1024*1024;MAX_TOTAL=256*1024*1024;MAX_JSON=4*1024*1024
MODELS={"chapters":Chapter,"knowledge":KnowledgeUnit,"policies":Policy,"assignments":Assignment}
def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def sha(data):return hashlib.sha256(data).hexdigest()
def fail(code,message):raise Fault(code,message)
def schema(model,data,path):
 try:return model.model_validate_json(data)
 except ValidationError as error:
  fields=[{"field":".".join(map(str,item["loc"]))[:200],"kind":item["type"]} for item in error.errors(include_input=False)[:10]]
  raise Fault("COURSE_SCHEMA_INVALID","课程数据未通过严格schema",{"file":path,"fields":fields}) from None

def capture_directory(root):
 if not root.is_dir():fail("COURSE_DIRECTORY_REQUIRED","首版只接受目录课程包，不解压归档")
 no_links(root);files={};total=0;json_total=0
 for directory,dirs,names in os.walk(root,followlinks=False):
  for name in dirs:
   path=Path(directory)/name;relative=path.relative_to(root).as_posix()
   try:package_path(relative)
   except ValueError:fail("COURSE_PATH_DENIED","课程目录包含不安全或隐藏路径")
   no_links(path)
  for name in names:
   path=Path(directory)/name;relative=path.relative_to(root).as_posix()
   try:package_path(relative)
   except ValueError:fail("COURSE_PATH_DENIED","课程目录包含不安全或隐藏路径")
   no_links(path);info=path.stat()
   if not path.is_file() or info.st_nlink>1:fail("COURSE_PATH_DENIED","课程包不接受链接或非普通文件")
   if info.st_size>MAX_FILE:fail("COURSE_SIZE_LIMIT","课程单文件超过25MiB")
   with path.open("rb") as handle:data=handle.read(MAX_FILE+1)
   if len(data)>MAX_FILE:fail("COURSE_SIZE_LIMIT","读取时课程文件超过限制")
   total+=len(data)
   if path.suffix.lower()==".json":json_total+=len(data)
   if len(files)>=MAX_FILES or total>MAX_TOTAL or json_total>MAX_JSON:fail("COURSE_SIZE_LIMIT","课程包超过数量、256MiB或4MiB元数据限制")
   if relative.casefold() in {key.casefold() for key in files}:fail("COURSE_PATH_DENIED","课程路径存在大小写冲突")
   files[relative]=data
 if "manifest.json" not in files:fail("COURSE_MANIFEST_MISSING","目录缺少manifest.json")
 return files

def validate_package(files):
 manifest=schema(Manifest,files["manifest.json"],"manifest.json")
 if set(files)!={"manifest.json",*manifest.file_hashes}:fail("COURSE_FILE_LIST_MISMATCH","实际文件必须与manifest hash清单完全一致")
 for name,expected in manifest.file_hashes.items():
  if sha(files[name])!=expected:fail("COURSE_HASH_MISMATCH","课程文件hash与清单不一致")
 metadata={}
 for section,model in MODELS.items():metadata[section]=[schema(model,files[name],name) for name in getattr(manifest,section)]
 chapters=metadata["chapters"];units=metadata["knowledge"];policies=metadata["policies"];assignments=metadata["assignments"]
 def by_id(values):
  result={value.id:value for value in values}
  if len(result)!=len(values):fail("COURSE_DUPLICATE_ID","课程记录ID重复")
  return result
 chapter_map=by_id(chapters);unit_map=by_id(units);policy_map=by_id(policies);assignment_map=by_id(assignments);sources={source.id:source for source in manifest.sources}
 if set(chapter_map)!={f"ch{i:02}" for i in range(1,11)} or any(chapter.order!=int(chapter.id[2:]) for chapter in chapters):fail("COURSE_CHAPTERS_INVALID","课程必须有顺序一致的十章记录")
 if set(assignment_map)!={f"P{i:02}" for i in range(1,14)}:fail("COURSE_ASSIGNMENTS_INVALID","课程必须有P01至P13记录")
 for chapter in chapters:
  expected_units={u.id for u in units if u.chapter_id==chapter.id};expected_assignments={a.id for a in assignments if a.chapter_id==chapter.id}
  if set(chapter.knowledge_ids)!=expected_units or len(chapter.knowledge_ids)!=len(expected_units) or set(chapter.assignment_ids)!=expected_assignments or len(chapter.assignment_ids)!=len(expected_assignments):fail("COURSE_REFERENCE_INVALID","章节成员与知识/项目记录不一致")
 for item in [*chapters,*units,*assignments]:
  for ref in item.source_refs:
   if ref.source_id not in sources:fail("COURSE_REFERENCE_INVALID","来源引用不存在")
  if getattr(item,"material_state",None)=="available" and hasattr(item,"prerequisites") and any(sources[ref.source_id].material_state not in {"available","partial"} for ref in item.source_refs):fail("COURSE_MATERIAL_INVALID","无正文来源不能标为正文可用")
 for source in manifest.sources:
  suffix={"markdown":{'.md'},"txt":{'.txt'},"docx":{'.docx'},"pdf":{'.pdf'},"html":{'.html','.htm'}}[source.format]
  if source.path is not None and (source.path not in files or Path(source.path).suffix.lower() not in suffix):fail("COURSE_REFERENCE_INVALID","来源文件缺失或格式不符")
 indegree={u.id:len(set(u.prerequisites)) for u in units};followers={id:[] for id in unit_map}
 for unit in units:
  if unit.chapter_id not in chapter_map or len(unit.prerequisites)!=len(set(unit.prerequisites)):fail("COURSE_REFERENCE_INVALID","知识章节或先修记录无效")
  for prerequisite in unit.prerequisites:
   if prerequisite not in unit_map:fail("COURSE_REFERENCE_INVALID","先修知识不存在")
   followers[prerequisite].append(unit.id)
 ready=deque(id for id,degree in indegree.items() if not degree);visited=0
 while ready:
  current=ready.popleft();visited+=1
  for following in followers[current]:
   indegree[following]-=1
   if not indegree[following]:ready.append(following)
 if visited!=len(units):fail("COURSE_PREREQUISITE_CYCLE","知识先修关系存在环")
 for policy in policies:
  if policy.chapter_id not in chapter_map or not set(policy.knowledge_ids)<=unit_map.keys():fail("COURSE_REFERENCE_INVALID","策略知识或章节引用无效")
 for assignment in assignments:
  if assignment.chapter_id not in chapter_map or not set(assignment.prerequisites)<=unit_map.keys() or not set(assignment.policy_ids)<=policy_map.keys():fail("COURSE_REFERENCE_INVALID","项目先修或策略引用无效")
  for path in assignment.starter_files.values():
   if path not in files or Path(path).suffix.lower() not in ALLOWED_EXT:fail("COURSE_STARTER_INVALID","初始文件缺失或类型不受支持")
  if any(check.check_id not in REGISTRY for check in assignment.checks):fail("COURSE_CHECKER_DENIED","只接受应用注册检查器")
 referenced=set(manifest.chapters+manifest.knowledge+manifest.policies+manifest.assignments);source_paths={source.path for source in manifest.sources};starters={path for assignment in assignments for path in assignment.starter_files.values()}
 for name in manifest.file_hashes:
  suffix=Path(name).suffix.lower()
  if name in referenced:
   if suffix!=".json":fail("COURSE_FILE_TYPE_DENIED","元数据只能使用JSON")
  elif name in source_paths:pass
  elif name in starters:pass
  elif name.startswith("assets/") and suffix in MEDIA_EXT|{".css",".js"}:pass
  elif name.startswith("assignments/") and "/expected/" in name and suffix==".json":
   try:json.loads(files[name])
   except (ValueError,UnicodeDecodeError):fail("COURSE_SCHEMA_INVALID","预期结果必须是JSON数据")
  else:fail("COURSE_FILE_TYPE_DENIED","包中存在未声明用途或可执行检查器/插件文件")
 payload={"manifest":manifest.model_dump(mode="json"),**{section:[value.model_dump(mode="json") for value in values] for section,values in metadata.items()}}
 if len(encoded(payload).encode())>1500000:fail("COURSE_SIZE_LIMIT","课程编译元数据超过协议安全上限")
 return manifest,payload

class CourseStore:
 def __init__(self,work):self.work=work;self.db=work.db;self.store=work.data_dir/"course_store";self.store.mkdir(exist_ok=True);no_links(self.store);self.fault_hook=None;self.library=SourceLibrary(work,self);self.index=CourseIndex(work,self)
 def import_directory(self,params):
  from .workspace import only
  only(params,{"_authorized_path","_host_nonce"});root=self.work.grant(params)
  return self.install_package_dir(root)
 def install_package_dir(self,root):
  if overlaps(root,self.work.data_dir):fail("COURSE_PATH_DENIED","课程目录不能与应用数据重叠")
  files=capture_directory(root);manifest,payload=validate_package(files);hash=sha(files["manifest.json"])
  return self.install_validated_package(files,manifest,payload,hash,fsync_files=True)
 def install_validated_package(self,files,manifest,payload,hash,*,fsync_files=True,installation_id=None):
  existing=self.db.execute("SELECT installation_id,manifest_hash FROM courses WHERE course_id=? AND course_version=?",(manifest.course_id,manifest.course_version)).fetchone()
  if existing:
   if existing["manifest_hash"]!=hash:fail("COURSE_VERSION_CONFLICT","同一课程版本内容已改变；请发布新版本，不静默覆盖")
   return {"status":"already_installed","installation_id":existing["installation_id"],"course_id":manifest.course_id,"course_version":manifest.course_version,"policy_approval":"not_approved"}
  id=installation_id or str(uuid.uuid4());stage=self.store/(".staging-"+id);destination=self.store/id;stage.mkdir()
  try:
   for name,data in files.items():
    path=stage.joinpath(*name.split("/"));path.parent.mkdir(parents=True,exist_ok=True);no_links(path)
    with path.open("xb") as handle:
     handle.write(data)
     if fsync_files:handle.flush();os.fsync(handle.fileno())
   if self.fault_hook:self.fault_hook("staged")
   self.db.execute("BEGIN IMMEDIATE")
   self.db.execute("INSERT INTO courses VALUES(?,?,?,?,?,?,?,?,?,?,?)",(id,manifest.course_id,manifest.course_version,manifest.schema_version,manifest.title,hash,manifest.content_kind,id,time.time(),"not_approved",encoded(payload)))
   for chapter in payload["chapters"]:self.db.execute("INSERT INTO course_chapters VALUES(?,?,?,?)",(id,chapter["id"],chapter["order"],encoded(chapter)))
   for unit in payload["knowledge"]:self.db.execute("INSERT INTO course_units VALUES(?,?,?,?,?,?)",(id,unit["id"],unit["chapter_id"],unit["kind"],unit["material_state"],encoded(unit)))
   for policy in payload["policies"]:self.db.execute("INSERT INTO course_policies VALUES(?,?,?)",(id,policy["id"],encoded(policy)))
   for assignment in payload["assignments"]:self.db.execute("INSERT INTO course_assignments VALUES(?,?,?,?)",(id,assignment["id"],assignment["chapter_id"],encoded(assignment)))
   for source in manifest.sources:self.db.execute("INSERT INTO course_sources VALUES(?,?,?)",(id,source.id,encoded(source.model_dump(mode="json"))))
   os.replace(stage,destination)
   if self.fault_hook:self.fault_hook("before_commit")
   self.db.commit()
  except BaseException:
   self.db.rollback()
   for directory in [stage,destination]:
    if directory.exists():
     no_links(directory)
     if directory.resolve().parent!=self.store.resolve():raise RuntimeError("Refuse cleanup outside course store")
     shutil.rmtree(directory)
   raise
  self.work.emit(None,"course.installed",{"installation_id":id,"course_id":manifest.course_id,"course_version":manifest.course_version})
  return {"status":"installed","installation_id":id,"course_id":manifest.course_id,"course_version":manifest.course_version,"manifest_hash":hash,"policy_approval":"not_approved","materials":{state:sum(u["material_state"]==state for u in payload["knowledge"]) for state in ["available","partial","outline_only","missing"]}}
 def list(self,params):
  from .workspace import only
  only(params,[])
  return {"courses":[dict(row) for row in self.db.execute("SELECT installation_id,course_id,course_version,title,schema_version,content_kind,installed_at,policy_approval FROM courses ORDER BY installed_at DESC")]}
 def get(self,params):
  from .workspace import only,string
  only(params,{"course_id","course_version"});id=string(params,"course_id",limit=96);version=string(params,"course_version",limit=64)
  row=self.db.execute("SELECT payload,installation_id,manifest_hash,policy_approval FROM courses WHERE course_id=? AND course_version=?",(id,version)).fetchone()
  if not row:fail("COURSE_NOT_FOUND","此课程版本未安装")
  payload=json.loads(row["payload"]);built=self.db.execute("SELECT 1 FROM index_chunks WHERE installation_id=? LIMIT 1",(row["installation_id"],)).fetchone()
  payload.update(installation_id=row["installation_id"],manifest_hash=row["manifest_hash"],policy_approval=row["policy_approval"],knowledge_index_state="built" if built else "not_built")
  return payload
