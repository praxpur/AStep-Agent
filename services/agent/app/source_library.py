"""P2-B1 extraction is bound to installed source IDs, never arbitrary file/URL input."""
import hashlib,json,time,uuid
from pathlib import Path
from .course_schema import Source,package_path
from .paths import no_links
from .protocol import Fault
from .text_extract import extract_text,EXTRACTOR_VERSION

def encode(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"))
class SourceLibrary:
 def __init__(self,work,courses):self.work=work;self.courses=courses;self.db=work.db;self.fault_hook=None
 def metadata(self,p,extra=()):
  from .workspace import only,string
  only(p,{"course_id","course_version","source_id",*extra});course=string(p,"course_id",limit=96);version=string(p,"course_version",limit=64);source_id=string(p,"source_id",limit=96)
  row=self.db.execute("SELECT c.installation_id,c.store_name,c.payload,s.data FROM courses c JOIN course_sources s ON s.installation_id=c.installation_id WHERE c.course_id=? AND c.course_version=? AND s.id=?",(course,version,source_id)).fetchone()
  if not row:raise Fault("SOURCE_NOT_FOUND","此课程版本的来源不存在")
  return row,Source.model_validate_json(row["data"])
 def load(self,row,source):
  if source.path is None:return None
  try:
   name=row["store_name"]
   if str(uuid.UUID(name))!=name:raise ValueError("invalid store")
   root=self.courses.store/name;no_links(root);package_path(source.path);path=root.joinpath(*source.path.split("/"));no_links(path)
   if root.resolve().parent!=self.courses.store.resolve() or not path.resolve().is_relative_to(root.resolve()):raise ValueError("invalid path")
   with path.open("rb") as handle:data=handle.read(25*1024*1024+1)
  except (OSError,ValueError):raise Fault("SOURCE_UNAVAILABLE","已安装来源缺失或不可安全读取") from None
  expected=json.loads(row["payload"])["manifest"]["file_hashes"].get(source.path)
  if len(data)>25*1024*1024 or hashlib.sha256(data).hexdigest()!=expected:raise Fault("SOURCE_HASH_MISMATCH","来源内容与安装版本不符，不返回旧正文")
  return data
 def summary(self,row,source):
  found=self.db.execute("SELECT summary FROM source_extractions WHERE installation_id=? AND source_id=? AND extractor_version=?",(row["installation_id"],source.id,EXTRACTOR_VERSION)).fetchone()
  result=json.loads(found[0]) if found else {"status":"unsupported" if source.path is None else "not_extracted","notes":["material_missing"] if source.path is None else [],"block_count":0,"extractor_version":EXTRACTOR_VERSION}
  return {**result,"installation_id":row["installation_id"],"source_id":source.id,"title":source.title,"material_state":source.material_state,"knowledge_index_state":"not_built"}
 def extract(self,p):
  row,source=self.metadata(p);data=self.load(row,source)
  if data is None:return self.summary(row,source)
  cached=self.db.execute("SELECT 1 FROM source_extractions WHERE installation_id=? AND source_id=? AND extractor_version=?",(row["installation_id"],source.id,EXTRACTOR_VERSION)).fetchone()
  if cached:return {**self.summary(row,source),"cached":True}
  parsed=extract_text(data,source.format);summary=parsed.model_dump(mode="json",exclude={"blocks"});summary["block_count"]=len(parsed.blocks)
  try:
   self.db.execute("BEGIN IMMEDIATE");self.db.execute("INSERT INTO source_extractions VALUES(?,?,?,?,?,?)",(row["installation_id"],source.id,EXTRACTOR_VERSION,parsed.source_hash,encode(summary),time.time()))
   for block in parsed.blocks:
    chunk_id=hashlib.sha256(encode([row["installation_id"],source.id,EXTRACTOR_VERSION,parsed.source_hash,block.ordinal,block.content_hash]).encode()).hexdigest()
    self.db.execute("INSERT INTO source_chunks VALUES(?,?,?,?,?,?,?,?,?)",(chunk_id,row["installation_id"],source.id,EXTRACTOR_VERSION,block.ordinal,block.kind,block.text,encode(block.locator.model_dump(mode="json",exclude_none=True)),block.content_hash))
    if self.fault_hook:self.fault_hook(block.ordinal)
   self.db.commit()
  except BaseException:self.db.rollback();raise
  self.work.emit(None,"source.extracted",{"installation_id":row["installation_id"],"source_id":source.id,"status":parsed.status,"block_count":len(parsed.blocks)})
  return {**self.summary(row,source),"cached":False}
 def info(self,p):
  row,source=self.metadata(p);self.load(row,source);return self.summary(row,source)
 def chunks(self,p):
  row,source=self.metadata(p,{"offset","limit"});self.load(row,source);offset=p.get("offset",0);limit=p.get("limit",20)
  if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=50:raise Fault("INVALID_PARAMS","段落分页参数无效")
  total=self.db.execute("SELECT count(*) FROM source_chunks WHERE installation_id=? AND source_id=? AND extractor_version=?",(row["installation_id"],source.id,EXTRACTOR_VERSION)).fetchone()[0]
  rows=self.db.execute("SELECT * FROM source_chunks WHERE installation_id=? AND source_id=? AND extractor_version=? ORDER BY ordinal LIMIT ? OFFSET ?",(row["installation_id"],source.id,EXTRACTOR_VERSION,limit,offset)).fetchall();chunks=[];size=0
  for block in rows:
   item={"chunk_id":block["chunk_id"],"ordinal":block["ordinal"],"kind":block["kind"],"locator":json.loads(block["locator"]),"content_hash":block["content_hash"],"text":block["text"],"delivery":"inline"}
   if len(block["text"].encode())>65536:item.update(text=None,delivery="too_large_for_inline")
   length=len(encode(item).encode())
   if size+length>1000000:break
   chunks.append(item);size+=length
  return {"source_id":source.id,"source":source.title,"course_version":p["course_version"],"extractor_version":EXTRACTOR_VERSION,"total":total,"chunks":chunks,"next_offset":offset+len(chunks) if offset+len(chunks)<total else None,"summary":self.summary(row,source)}
