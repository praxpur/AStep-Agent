"""P2-D course index: extracted chunks + unit metadata, FTS5 retrieval gated by progress."""
import json
from .knowledge import INDEX_VERSION,terms
from .protocol import Fault
from .text_extract import EXTRACTOR_VERSION
PROFILE="default";MODES={"demonstrate","collaborate","review"}
def encode(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"))
class CourseIndex:
 def __init__(self,work,courses):self.work=work;self.courses=courses;self.db=work.db
 def installation(self,p,extra=()):
  from .workspace import only,string
  only(p,{"course_id","course_version",*extra});course=string(p,"course_id",limit=96);version=string(p,"course_version",limit=64)
  row=self.db.execute("SELECT installation_id FROM courses WHERE course_id=? AND course_version=?",(course,version)).fetchone()
  if not row:raise Fault("COURSE_NOT_FOUND","此课程版本未安装")
  return row["installation_id"]
 def learned(self,installation):
  row=self.db.execute("SELECT knowledge_ids FROM course_progress WHERE profile_id=? AND installation_id=?",(PROFILE,installation)).fetchone()
  return set(json.loads(row["knowledge_ids"])) if row else set()
 def sources(self,installation):
  return {row["id"]:json.loads(row["data"]) for row in self.db.execute("SELECT id,data FROM course_sources WHERE installation_id=?",(installation,))}
 def extracted(self,installation):
  return {row[0] for row in self.db.execute("SELECT DISTINCT source_id FROM source_chunks WHERE installation_id=? AND extractor_version=?",(installation,EXTRACTOR_VERSION))}
 def build(self,p):
  installation=self.installation(p)
  meta=self.sources(installation);extracted=self.extracted(installation)
  owners={}
  for unit in self.db.execute("SELECT id,data FROM course_units WHERE installation_id=? ORDER BY id",(installation,)):
   for ref in json.loads(unit["data"]).get("source_refs",[]):owners.setdefault(ref["source_id"],unit["id"])
  chunks=self.db.execute("SELECT chunk_id,source_id,text,locator FROM source_chunks WHERE installation_id=? AND extractor_version=? ORDER BY source_id,ordinal",(installation,EXTRACTOR_VERSION)).fetchall()
  units=self.db.execute("SELECT id,data FROM course_units WHERE installation_id=? ORDER BY id",(installation,)).fetchall()
  pending=sum(1 for source_id,source in meta.items() if source.get("path") and source_id not in extracted)
  try:
   self.db.execute("BEGIN IMMEDIATE")
   for row in self.db.execute("SELECT chunk_id FROM index_chunks WHERE installation_id=?",(installation,)):self.db.execute("DELETE FROM index_fts WHERE chunk_id=?",(row[0],))
   self.db.execute("DELETE FROM index_chunks WHERE installation_id=?",(installation,))
   for chunk in chunks:
    title=meta.get(chunk["source_id"],{}).get("title","来源")
    self.db.execute("INSERT INTO index_chunks VALUES(?,?,?,?,?,?,?)",(chunk["chunk_id"],installation,chunk["source_id"],owners.get(chunk["source_id"]),title,chunk["locator"],chunk["text"]))
    self.db.execute("INSERT INTO index_fts VALUES(?,?)",(chunk["chunk_id"]," ".join(terms(title+" "+chunk["text"]))))
   for unit in units:
    data=json.loads(unit["data"]);text=data["title"]+"\n"+data.get("summary","");chunk_id="unit_meta:"+unit["id"]
    self.db.execute("INSERT INTO index_chunks VALUES(?,?,?,?,?,?,?)",(chunk_id,installation,None,unit["id"],data["title"],encode({"kind":"unit","unit_id":unit["id"]}),text))
    self.db.execute("INSERT INTO index_fts VALUES(?,?)",(chunk_id," ".join(terms(text))))
   self.db.commit()
  except BaseException:self.db.rollback();raise
  result={"installation_id":installation,"indexed_chunks":len(chunks),"indexed_units":len(units),"extracted_sources":len(extracted),"pending_sources":pending,"index_version":INDEX_VERSION}
  self.work.emit(None,"knowledge.indexed",result);return result
 def query(self,p):
  from .workspace import string
  installation=self.installation(p,{"query","limit"});text=string(p,"query",limit=200);limit=p.get("limit",5)
  if type(limit) is not int or not 1<=limit<=10:raise Fault("INVALID_PARAMS","limit 必须是1到10的整数")
  indexed=bool(self.db.execute("SELECT 1 FROM index_chunks WHERE installation_id=? LIMIT 1",(installation,)).fetchone())
  learned=self.learned(installation);extracted=self.extracted(installation);allowed=[];allowed_sources=set()
  for unit in self.db.execute("SELECT id,data FROM course_units WHERE installation_id=? ORDER BY id",(installation,)):
   data=json.loads(unit["data"])
   if data["material_state"] not in {"available","partial"}:continue
   if unit["id"] not in learned and not all(prerequisite in learned for prerequisite in data.get("prerequisites",[])):continue
   refs=[ref["source_id"] for ref in data.get("source_refs",[])]
   if not any(ref in extracted for ref in refs):continue
   allowed.append(unit["id"]);allowed_sources.update(ref for ref in refs if ref in extracted)
  tokens=terms(text);results=[]
  if indexed and tokens and allowed:
   recall=[];values=[installation]
   if allowed:recall.append("i.knowledge_id IN ("+",".join("?" for _ in allowed)+")");values+=allowed
   if allowed_sources:recall.append("i.source_id IN ("+",".join("?" for _ in allowed_sources)+")");values+=sorted(allowed_sources)
   match=" OR ".join('"'+token+'"' for token in tokens)
   sql="SELECT i.chunk_id,i.source_id,i.knowledge_id,i.title,i.locator,i.text,bm25(index_fts) FROM index_fts JOIN index_chunks i ON i.chunk_id=index_fts.chunk_id WHERE index_fts MATCH ? AND i.installation_id=? AND ("+" OR ".join(recall)+") ORDER BY bm25(index_fts) LIMIT ?"
   for row in self.db.execute(sql,(match,*values,limit)):
    results.append({"chunk_id":row["chunk_id"],"source_id":row["source_id"],"knowledge_id":row["knowledge_id"],"title":row["title"],"locator":json.loads(row["locator"]),"snippet":row["text"][:200],"score":row["bm25(index_fts)"]})
  notice="" if indexed else "index_not_built"
  self.work.emit(None,"knowledge.queried",{"installation_id":installation,"query_length":len(text),"result_count":len(results)})
  return {"results":results,"query_terms":tokens,"allowed_units":allowed,"indexed":indexed,"notice":notice}
 def progress_get(self,p):
  installation=self.installation(p);row=self.db.execute("SELECT knowledge_ids,mode FROM course_progress WHERE profile_id=? AND installation_id=?",(PROFILE,installation)).fetchone()
  if not row:return {"profile_id":PROFILE,"knowledge_ids":[],"mode":"collaborate"}
  return {"profile_id":PROFILE,"knowledge_ids":json.loads(row["knowledge_ids"]),"mode":row["mode"]}
 def progress_save(self,p):
  """Progress only gates later queries; it never rewrites already returned results."""
  installation=self.installation(p,{"knowledge_ids","mode"});ids=p.get("knowledge_ids");mode=p.get("mode","collaborate")
  if not isinstance(ids,list) or len(ids)>2000 or any(not isinstance(item,str) or not item or len(item)>96 for item in ids):raise Fault("INVALID_PARAMS","knowledge_ids 必须是最多2000个限长文本")
  if mode not in MODES:raise Fault("INVALID_PARAMS","mode 必须是 demonstrate、collaborate 或 review")
  known={row[0] for row in self.db.execute("SELECT id FROM course_units WHERE installation_id=?",(installation,))}
  unknown=[item for item in ids if item not in known]
  if unknown:raise Fault("INVALID_PARAMS","进度包含不存在的知识ID",{"unknown":unknown[:10]})
  unique=list(dict.fromkeys(ids))
  self.db.execute("INSERT OR REPLACE INTO course_progress VALUES(?,?,?,?)",(PROFILE,installation,encode(unique),mode));self.db.commit()
  self.work.emit(None,"course.progress.updated",{"installation_id":installation,"knowledge_count":len(unique),"mode":mode})
  return {"profile_id":PROFILE,"installation_id":installation,"knowledge_ids":unique,"mode":mode}
