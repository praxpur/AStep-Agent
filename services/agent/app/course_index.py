"""P2-D course index: extracted chunks + unit metadata, FTS5 retrieval gated by progress."""
import json,re
from .knowledge import INDEX_VERSION,terms
from .protocol import Fault
from .text_extract import EXTRACTOR_VERSION
PROFILE="default";MODES={"demonstrate","collaborate","review"}
def encode(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"))
def resolve_owner(locator,candidates):
 """按定位器把来源切片归属到最贴切的单元。

 同一来源（如整本 ch01-body.docx 或 toc.docx）常被多个单元引用，早期实现用
 `owners.setdefault` 把全部切片塞给第一个引用单元；这里改为按段落号精确匹配、
 行范围重叠匹配、再退回最近段落；只有单一引用单元时才回退到该单元，
 多个候选时宁可留空，避免把整本正文误记到某个单元名下。
 """
 candidates=list(candidates or ())
 if not candidates:return None
 try:loc=json.loads(locator) if isinstance(locator,str) else (locator or {})
 except (TypeError,ValueError):loc={}
 if not isinstance(loc,dict):loc={}
 paragraph=loc.get("paragraph")
 if isinstance(paragraph,int):
  exact=[uid for uid,ref in candidates if ref.get("kind")=="paragraph" and ref.get("paragraph")==paragraph]
  if exact:return exact[0]
 start=loc.get("start");end=loc.get("end")
 if isinstance(start,int) and isinstance(end,int):
  overlap=[uid for uid,ref in candidates if isinstance(ref.get("start"),int) and ref.get("start")<=end and (ref.get("end") if isinstance(ref.get("end"),int) else ref.get("start"))>=start]
  if overlap:return overlap[0]
 return None
def nearest_anchor(locator,candidates):
 """兜底归属：定位器无法精确判定时，取段落号最接近的锚点。

 仅在标题匹配也失败后使用；跨来源不比较，避免把别章正文记到本章单元名下。
 """
 try:loc=json.loads(locator) if isinstance(locator,str) else (locator or {})
 except (TypeError,ValueError):loc={}
 if not isinstance(loc,dict):loc={}
 paragraph=loc.get("paragraph")
 if isinstance(paragraph,int):
  near=[(abs(ref.get("paragraph",0)-paragraph),uid) for uid,ref in candidates if ref.get("kind")=="paragraph" and isinstance(ref.get("paragraph"),int)]
  if near:return min(near)[1]
 return None
def _normalize_title(value):
 """标题归一化：去掉空白与标点，只保留文字与标识符字符。"""
 return re.sub(r"[^\w\u4e00-\u9fff]+","",str(value or "").lower())
def match_by_title(text,titles):
 """按标题文字把没有定位器的切片找回所属单元（目录条目最典型）。

 `titles` 为 [(标题, unit_id)]，取最长的命中标题，避免短标题抢占长标题。
 """
 blob=_normalize_title(text)
 if not blob:return None
 best=None
 for title,unit_id in titles:
  key=_normalize_title(title)
  if len(key)>=3 and key in blob and (best is None or len(key)>best[0]):best=(len(key),unit_id)
 return best[1] if best else None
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
 def source_refs(self,installation):
  """返回 {source_id: [(unit_id, locator)]}：同一来源被多个单元引用时保留全部候选。"""
  refs={}
  for unit in self.db.execute("SELECT id,data FROM course_units WHERE installation_id=? ORDER BY id",(installation,)):
   for ref in json.loads(unit["data"]).get("source_refs",[]):
    source_id=ref.get("source_id")
    if isinstance(source_id,str) and source_id:refs.setdefault(source_id,[]).append((unit["id"],ref.get("locator") or {}))
  return refs
 def title_index(self,installation):
  """返回 [(标题, unit_id)]：单元标题 + 章标题（章标题落到该章首个单元）。"""
  titles=[]
  first_by_chapter={}
  for row in self.db.execute("SELECT id,chapter_id,data FROM course_units WHERE installation_id=? ORDER BY id",(installation,)):
   data=json.loads(row["data"])
   titles.append((data.get("title",""),row["id"]))
   first_by_chapter.setdefault(row["chapter_id"],row["id"])
  for row in self.db.execute("SELECT id,data FROM course_chapters WHERE installation_id=? ORDER BY id",(installation,)):
   unit_id=first_by_chapter.get(row["id"])
   if unit_id:titles.append((json.loads(row["data"]).get("title",""),unit_id))
  return titles
 def build(self,p):
  installation=self.installation(p)
  meta=self.sources(installation);extracted=self.extracted(installation)
  candidates=self.source_refs(installation)
  titles=self.title_index(installation)
  chunks=self.db.execute("SELECT chunk_id,source_id,text,locator FROM source_chunks WHERE installation_id=? AND extractor_version=? ORDER BY source_id,ordinal",(installation,EXTRACTOR_VERSION)).fetchall()
  units=self.db.execute("SELECT id,data FROM course_units WHERE installation_id=? ORDER BY id",(installation,)).fetchall()
  pending=sum(1 for source_id,source in meta.items() if source.get("path") and source_id not in extracted)
  try:
   self.db.execute("BEGIN IMMEDIATE")
   for row in self.db.execute("SELECT chunk_id FROM index_chunks WHERE installation_id=?",(installation,)):self.db.execute("DELETE FROM index_fts WHERE chunk_id=?",(row[0],))
   self.db.execute("DELETE FROM index_chunks WHERE installation_id=?",(installation,))
   for chunk in chunks:
    title=meta.get(chunk["source_id"],{}).get("title","来源")
    owner=resolve_owner(chunk["locator"],candidates.get(chunk["source_id"],()))
    if owner is None:owner=match_by_title(chunk["text"],titles)
    if owner is None:owner=nearest_anchor(chunk["locator"],candidates.get(chunk["source_id"],()))
    if owner is None:
     single=candidates.get(chunk["source_id"],())
     if len(single)==1:owner=single[0][0]
    self.db.execute("INSERT INTO index_chunks VALUES(?,?,?,?,?,?,?)",(chunk["chunk_id"],installation,chunk["source_id"],owner,title,chunk["locator"],chunk["text"]))
    self.db.execute("INSERT INTO index_fts VALUES(?,?)",(chunk["chunk_id"]," ".join(terms(title+" "+chunk["text"]))))
   for unit in units:
    data=json.loads(unit["data"]);text=data["title"]+"\n"+data.get("summary","");chunk_id=f"unit_meta:{installation}:{unit['id']}"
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
   if allowed_sources:recall.append("(i.knowledge_id IS NULL AND i.source_id IN ("+",".join("?" for _ in allowed_sources)+"))");values+=sorted(allowed_sources)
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
