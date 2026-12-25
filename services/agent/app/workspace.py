import difflib,hashlib,json,os,posixpath,re,secrets,time,uuid
from pathlib import Path
from urllib.parse import urlparse,unquote
from .protocol import Fault
from .paths import ALLOWED_EXT,TEXT_EXT,MEDIA_EXT,PRIVATE,selected_local,inside,no_links,overlaps,project_name,sensitive_kinds
from .storage import Database,SCHEMA_VERSION
from .courses import CourseStore
from .memory import MemoryStore
from .providers import is_allowed_provider_url
MAX_FILE=25*1024*1024;MAX_TEXT=256*1024;MAX_PROJECT=100*1024*1024;MAX_FILES=1000
STARTER={"index.html":'<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>我的前端项目</title><link rel="stylesheet" href="styles.css"></head>\n<body><main><h1>你好，前端学习者</h1><p>编辑文件，保存后查看独立浏览器截图。</p></main><script src="main.js"></script></body></html>\n',"styles.css":'body { font-family: "Microsoft YaHei", sans-serif; color: #173d4c; background: #edf5f5; margin: 40px; }\nmain { background: white; padding: 32px; border-radius: 16px; }\n',"main.js":'// 在这里编写自己的 JavaScript。\n'}
def compact(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def digest(data):return hashlib.sha256(data).hexdigest()
def revision(manifest):return digest(compact(manifest).encode())
def only(params,allowed):
 if not isinstance(params,dict) or set(params)-set(allowed):raise Fault("INVALID_PARAMS","参数未在P1方法契约中")
def string(params,key,default=None,limit=1024):
 value=params.get(key,default)
 if not isinstance(value,str) or not value or len(value)>limit:raise Fault("INVALID_PARAMS",f"{key} 必须是限长文本")
 return value
class Workspace:
 def __init__(self,data_dir,host_nonce=""):
  self.data_dir=selected_local(str(Path(data_dir).absolute()));self.data_dir.mkdir(parents=True,exist_ok=True);no_links(self.data_dir/"app.sqlite")
  self.storage=Database(self.data_dir/"app.sqlite");self.db=self.storage.db;self.blobs=self.data_dir/"blobs";self.blobs.mkdir(exist_ok=True);no_links(self.blobs)
  self.host_nonce=host_nonce;self.tickets={};self.on_event=None;self.fault_hook=None;self.live_preview_server=None
  self.database_id=self.setting("database_id") or self.setting("database_id",str(uuid.uuid4()))
  self.recover();self.courses=CourseStore(self);self.memory=MemoryStore(self);self.emit(None,"backend.started",{"schema_version":SCHEMA_VERSION})
 def close(self):
  if self.live_preview_server is not None:
   try:self.live_preview_server.close()
   except Exception:pass
  self.storage.close()
 def emit(self,project_id,kind,data):
  event=self.storage.event(project_id,kind,data)
  if self.on_event:self.on_event(event)
  return event
 def grant(self,p):
  value=p.get("_host_nonce","")
  if not self.host_nonce or not isinstance(value,str) or not secrets.compare_digest(value,self.host_nonce):raise Fault("AUTHORIZATION_REQUIRED","需要主进程签发的用户路径授权")
  return selected_local(string(p,"_authorized_path",limit=32767))
 def setting(self,key,value=None):
  if value is not None:self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(key,compact(value)));self.db.commit()
  row=self.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone();return json.loads(row[0]) if row else None
 def project(self,id,allow_blocked=False):
  row=self.db.execute("SELECT * FROM projects WHERE id=?",(id,)).fetchone()
  if not row:raise Fault("PROJECT_NOT_FOUND","项目记录不存在")
  if row["blocked"] and not allow_blocked:raise Fault("RECOVERY_REQUIRED","检测到未知外部修改，已暂停写入，原文件和快照均保留")
  root=selected_local(row["root"])
  if not root.is_dir() or root.parent==root or overlaps(root,self.data_dir):raise Fault("PROJECT_UNAVAILABLE","项目目录缺失或与应用数据重叠")
  return row,root
 def scan(self,root):
  no_links(root);manifest={};total=0
  for directory,dirs,files in os.walk(root,followlinks=False):
   dirs[:]=[d for d in dirs if not d.startswith(".") and d.lower() not in PRIVATE]
   for sub in dirs:no_links(Path(directory)/sub)
   for file in files:
    path=Path(directory)/file;name=path.relative_to(root).as_posix()
    if file.startswith(".") or path.suffix.lower() not in ALLOWED_EXT or file.lower() in PRIVATE:continue
    inside(root,name)
    if not path.is_file():continue
    length=path.stat().st_size
    if length>MAX_FILE:raise Fault("SIZE_LIMIT","项目包含超过25MiB的文件")
    total+=length
    if total>MAX_PROJECT or len(manifest)>=MAX_FILES:raise Fault("SIZE_LIMIT","项目超过100MiB或1000个文件")
    manifest[name]=digest(path.read_bytes())
  return dict(sorted(manifest.items()))
 def current(self,id,allow_blocked=False):
  row,root=self.project(id,allow_blocked);manifest=self.scan(root);rev=revision(manifest)
  self.db.execute("UPDATE projects SET revision=? WHERE id=?",(rev,id));self.db.commit();return row,root,manifest,rev
 def put_blob(self,data):
  hash=digest(data);path=self.blobs/hash;no_links(path)
  if not path.exists():
   temp=self.blobs/(hash+"-"+uuid.uuid4().hex+".tmp")
   with temp.open("xb") as out:out.write(data);out.flush();os.fsync(out.fileno())
   os.replace(temp,path)
  return hash
 def blob(self,hash):
  if not isinstance(hash,str) or not re.fullmatch("[a-f0-9]{64}",hash):raise Fault("CORRUPT_SNAPSHOT","快照hash无效")
  no_links(self.blobs/hash);data=(self.blobs/hash).read_bytes()
  if digest(data)!=hash:raise Fault("CORRUPT_SNAPSHOT","快照内容校验失败")
  return data
 def snapshot(self,id,label="手动快照",manifest=None,root=None):
  if manifest is None:_,root,manifest,_=self.current(id)
  for name,hash in manifest.items():
   if self.put_blob(inside(root,name).read_bytes())!=hash:raise Fault("REVISION_CONFLICT","创建快照时文件被外部修改")
  sid=str(uuid.uuid4());rev=revision(manifest)
  self.db.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?)",(sid,id,label,compact(manifest),rev,time.time()));self.db.commit();return {"snapshot_id":sid,"revision":rev,"label":label}
 def _replace(self,root,name,data):
  path=inside(root,name)
  if data is None:
   if path.exists():path.unlink()
   return
  path.parent.mkdir(parents=True,exist_ok=True);inside(root,name);temp=path.parent/(".fla-write-"+uuid.uuid4().hex)
  try:
   with temp.open("xb") as out:out.write(data);out.flush();os.fsync(out.fileno())
   inside(root,name);os.replace(temp,path)
  finally:
   if temp.exists():temp.unlink()
 def recover(self):
  for op in self.db.execute("SELECT * FROM operations WHERE state='prepared'").fetchall():
   try:
    _,root=self.project(op["project_id"],True);before=json.loads(op["before_manifest"]);after=json.loads(op["after_manifest"])
    changed=[n for n in before.keys()|after.keys() if before.get(n)!=after.get(n)];actual=self.scan(root)
    if any(actual.get(n) not in {before.get(n),after.get(n)} for n in changed):
     self.db.execute("UPDATE projects SET blocked=1 WHERE id=?",(op["project_id"],));self.db.execute("UPDATE operations SET state='recovery_required' WHERE id=?",(op["id"],));self.db.commit();continue
    for name in changed:self._replace(root,name,self.blob(before[name]) if name in before else None)
    self.db.execute("UPDATE operations SET state='rolled_back' WHERE id=?",(op["id"],));self.db.execute("UPDATE projects SET revision=? WHERE id=?",(revision(self.scan(root)),op["project_id"]));self.db.commit();self.emit(op["project_id"],"operation.recovered",{"operation_id":op["id"],"state":"rolled_back"})
   except Exception:self.db.execute("UPDATE projects SET blocked=1 WHERE id=?",(op["project_id"],));self.db.commit()
 def mutate(self,id,expected,changes,operation_id,kind,payload):
  if not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}",operation_id):raise Fault("INVALID_PARAMS","operation_id无效")
  fingerprint=digest(compact({"project":id,"kind":kind,"payload":payload}).encode());existing=self.db.execute("SELECT * FROM operations WHERE id=?",(operation_id,)).fetchone()
  if existing:
   if existing["payload_hash"]!=fingerprint:raise Fault("IDEMPOTENCY_CONFLICT","操作ID不能用于不同内容")
   if existing["state"]=="committed":return json.loads(existing["result"])
   raise Fault("RECOVERY_REQUIRED","未提交操作不能盲目重放")
  _,root,before,current=self.current(id)
  if expected!=current:raise Fault("REVISION_CONFLICT","外部文件或项目版本已变化，请重新读取比较；未覆盖任何文件")
  after=dict(before)
  for name,data in changes.items():
   inside(root,name)
   if data is None:after.pop(name,None)
   else:
    if len(data)>MAX_FILE:raise Fault("SIZE_LIMIT","文件过大")
    after[name]=self.put_blob(data)
  total=sum(len(changes[n]) if n in changes and changes[n] is not None else inside(root,n).stat().st_size for n in after)
  if len(after)>MAX_FILES or total>MAX_PROJECT:raise Fault("SIZE_LIMIT","项目超过容量限制")
  safety=self.snapshot(id,{"file.save":"自动：保存文件前","asset.import":"自动：导入素材前","snapshot.restore":"自动：恢复快照前","curriculum.init_starter":"自动：载入章节项目模板前","curriculum.open_sandbox":"自动：重置章节项目沙盒前"}.get(kind,"自动安全快照"),before,root)
  self.db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?,?,?,?)",(operation_id,id,kind,fingerprint,"prepared",compact(before),compact(after),None,time.time()));self.db.commit()
  try:
   for index,(name,data) in enumerate(changes.items()):
    path=inside(root,name);actual=digest(path.read_bytes()) if path.exists() else None
    if actual!=before.get(name):raise Fault("REVISION_CONFLICT","写入前再次检测到外部修改")
    self._replace(root,name,data)
    if self.fault_hook:self.fault_hook(index,name)
   if self.scan(root)!=dict(sorted(after.items())):raise Fault("REVISION_CONFLICT","写入期间发生外部修改，已进入恢复检查")
   result={"project_id":id,"revision":revision(after),"safety_snapshot_id":safety["snapshot_id"],"operation_id":operation_id}
   self.db.execute("UPDATE operations SET state='committed',result=? WHERE id=?",(compact(result),operation_id));self.db.execute("UPDATE projects SET revision=? WHERE id=?",(result["revision"],id));self.db.commit();self.emit(id,"project.changed",{"revision":result["revision"],"operation_id":operation_id,"kind":kind});return result
  except Exception:self.recover();raise
 def list_projects(self):return [dict(project_id=x["id"],name=x["name"],root=x["root"],revision=x["revision"],blocked=bool(x["blocked"]),available=Path(x["root"]).is_dir()) for x in self.db.execute("SELECT * FROM projects ORDER BY created_at DESC")]
 def list_assets(self,id,manifest=None):
  if manifest is None:_, _, manifest, _ = self.current(id,True)
  assets=[]
  for row in self.db.execute("SELECT path,hash,origin_name,author,license,created_at FROM assets WHERE project_id=? ORDER BY created_at DESC",(id,)).fetchall():
   if row["path"] not in manifest:continue
   item={"path":row["path"],"hash":row["hash"],"origin_name":row["origin_name"],"author":row["author"],"license":row["license"]}
   gen=self.db.execute("SELECT model,prompt,created_at FROM generated_asset_sources WHERE project_id=? AND path=? AND hash=?",(id,row["path"],row["hash"])).fetchone()
   if gen:item["generated"]={"model":gen["model"],"prompt":gen["prompt"],"created_at":gen["created_at"]}
   assets.append(item)
  return assets
 def files(self,id):
  row,root,manifest,rev=self.current(id,True)
  return {"project_id":id,"name":row["name"],"root":str(root),"revision":rev,"blocked":bool(row["blocked"]),"files":[{"path":n,"hash":h,"editable":Path(n).suffix.lower() in TEXT_EXT,"size":inside(root,n).stat().st_size} for n,h in manifest.items()],"assets":self.list_assets(id,manifest)}
 def create(self,p):
  only(p,{"name","_authorized_path","_host_nonce"});parent=self.grant(p);name=project_name(string(p,"name",limit=70))
  if not parent.is_dir() or overlaps(parent,self.data_dir):raise Fault("PATH_DENIED","父目录无效或与应用数据重叠")
  root=parent/name;no_links(root)
  if root.exists():raise Fault("ALREADY_EXISTS","同名目录已存在，未覆盖")
  root.mkdir();id=str(uuid.uuid4())
  for file,text in STARTER.items():self._replace(root,file,text.encode())
  manifest=self.scan(root);self.db.execute("INSERT INTO projects(id,root,name,created_at,revision) VALUES(?,?,?,?,?)",(id,str(root),name,time.time(),revision(manifest)));self.db.commit()
  self.snapshot(id,"初始项目",manifest,root);self.setting("workspace",{"project_id":id,"path":"index.html"});self.emit(id,"project.created",{"project_id":id});return self.files(id)
 def open(self,p):
  only(p,{"_authorized_path","_host_nonce"});root=self.grant(p)
  if not root.is_dir() or root.parent==root or overlaps(root,self.data_dir):raise Fault("PATH_DENIED","不能将此目录作为项目")
  row=self.db.execute("SELECT id FROM projects WHERE root=? COLLATE NOCASE",(str(root),)).fetchone()
  if row:id=row[0]
  else:
   manifest=self.scan(root);id=str(uuid.uuid4());self.db.execute("INSERT INTO projects(id,root,name,created_at,revision) VALUES(?,?,?,?,?)",(id,str(root),root.name,time.time(),revision(manifest)));self.db.commit();self.snapshot(id,"打开时的安全快照",manifest,root)
  self.setting("workspace",{"project_id":id,"path":"index.html"});self.emit(id,"project.opened",{"project_id":id});return self.files(id)
 def close_project(self,p):
  only(p,set());prev=self.setting("workspace");closed_id=prev.get("project_id") if isinstance(prev,dict) else None
  self.db.execute("DELETE FROM settings WHERE key='workspace'");self.db.commit()
  if closed_id:self.emit(closed_id,"project.closed",{"project_id":closed_id})
  return {"closed":True,"project_id":closed_id}
 def read(self,p):
  only(p,{"project_id","path"});id=string(p,"project_id");name=string(p,"path",limit=240);_,root,manifest,rev=self.current(id,True)
  if name not in manifest:raise Fault("FILE_NOT_FOUND","项目文件不存在")
  if Path(name).suffix.lower() not in TEXT_EXT:raise Fault("UNSUPPORTED_FILE","媒体不能作为文本编辑")
  data=inside(root,name).read_bytes()
  if len(data)>MAX_TEXT:raise Fault("SIZE_LIMIT","编辑文件超过256KiB")
  try:text=data.decode("utf-8-sig")
  except UnicodeDecodeError:raise Fault("ENCODING_UNSUPPORTED","文件不是UTF-8，未自动改写编码") from None
  self.setting("workspace",{"project_id":id,"path":name});return {"project_id":id,"path":name,"text":text,"hash":digest(data),"revision":rev,"encoding":"utf-8-bom" if data.startswith(b"\xef\xbb\xbf") else "utf-8","warnings":sensitive_kinds(text)}
 def save(self,p):
  only(p,{"project_id","path","text","base_hash","expected_revision","operation_id","encoding","assignment_id"});id=string(p,"project_id");name=string(p,"path",limit=240);text=p.get("text")
  if not isinstance(text,str) or len(text.encode())>MAX_TEXT or Path(name).suffix.lower() not in TEXT_EXT:raise Fault("INVALID_PARAMS","仅能保存限长UTF-8文本")
  encoding=p.get("encoding","utf-8")
  if encoding not in {"utf-8","utf-8-bom"}:raise Fault("INVALID_PARAMS","编码不受支持")
  data=(b"\xef\xbb\xbf" if encoding=="utf-8-bom" else b"")+text.encode();operation_id=string(p,"operation_id")
  # Retry a committed operation before stale base-hash checks; payload remains bound.
  existing=self.db.execute("SELECT 1 FROM operations WHERE id=?",(operation_id,)).fetchone()
  if not existing:
   _,root,manifest,_=self.current(id)
   if manifest.get(name)!=p.get("base_hash"):raise Fault("REVISION_CONFLICT","文件已被外部修改，未覆盖")
  result=self.mutate(id,string(p,"expected_revision"),{name:data},operation_id,"file.save",{"path":name,"content_hash":digest(data),"base_hash":p.get("base_hash"),"expected_revision":p.get("expected_revision")})
  assignment=p.get("assignment_id", "")
  if not existing and isinstance(assignment,str) and Path(name).suffix.lower() in {".html", ".htm", ".css", ".js"} and p.get("base_hash")!=digest(data):
   old=self.blob(manifest[name]) if name in manifest else b""
   before=old.decode("utf-8-sig",errors="replace").splitlines();after=text.splitlines()
   edits=difflib.SequenceMatcher(None,before,after).get_opcodes()
   self.memory.record_activity(id,assignment,"code_edit",source_ref=operation_id,metadata={
    "path":name,"revision":result["revision"],"file_type":Path(name).suffix.lower(),"added_lines":sum(d-c for tag,a,b,c,d in edits if tag!="equal"),
    "removed_lines":sum(b-a for tag,a,b,c,d in edits if tag!="equal")})
  result.update(path=name,hash=digest(data),warnings=sensitive_kinds(text));return result

 def diff(self,p):
  only(p,{"project_id","snapshot_id"});id=string(p,"project_id");sid=string(p,"snapshot_id");row=self.db.execute("SELECT * FROM snapshots WHERE id=? AND project_id=?",(sid,id)).fetchone()
  if not row:raise Fault("SNAPSHOT_NOT_FOUND","快照不属于当前项目")
  _,root,current,rev=self.current(id);target=json.loads(row["manifest"]);files=[]
  for name in sorted(current.keys()|target.keys()):
   if current.get(name)==target.get(name):continue
   item={"path":name,"kind":"create" if name not in current else "delete" if name not in target else "update"}
   if Path(name).suffix.lower() in TEXT_EXT:
    old=inside(root,name).read_bytes().decode("utf-8",errors="replace") if name in current else "";new=self.blob(target[name]).decode("utf-8",errors="replace") if name in target else ""
    item["before"]=old[:128000];item["after"]=new[:128000];item["binary"]=False
    item["diff"]="".join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile="当前/"+name,tofile="快照/"+name))[:128000]
   else:item["binary"]=True;item["diff"]="二进制媒体资源"
   files.append(item)
  token=secrets.token_urlsafe(32);self.tickets[token]={"project_id":id,"snapshot_id":sid,"revision":rev,"target_hash":revision(target),"expires":time.monotonic()+300}
  if len(self.tickets)>100:self.tickets={token:self.tickets[token]}
  return {"snapshot_id":sid,"revision":rev,"files":files,"confirm_token":token,"expires_seconds":300,"label":row["label"]}
 def restore(self,p):
  only(p,{"project_id","snapshot_id","confirm_token","operation_id"});id=string(p,"project_id");sid=string(p,"snapshot_id");ticket=self.tickets.pop(string(p,"confirm_token"),None)
  if not ticket or ticket["project_id"]!=id or ticket["snapshot_id"]!=sid or ticket["expires"]<time.monotonic():raise Fault("CONFIRMATION_REQUIRED","恢复票据已失效，需重新比较确认")
  row=self.db.execute("SELECT manifest FROM snapshots WHERE id=? AND project_id=?",(sid,id)).fetchone()
  if not row:raise Fault("SNAPSHOT_NOT_FOUND","快照不存在")
  target=json.loads(row[0])
  if revision(target)!=ticket["target_hash"]:raise Fault("CONFIRMATION_REQUIRED","快照发生变化")
  _,root,current,rev=self.current(id)
  if rev!=ticket["revision"]:raise Fault("REVISION_CONFLICT","比较后发生外部修改，请重新查看差异")
  changes={n:self.blob(target[n]) if n in target else None for n in current.keys()|target.keys() if current.get(n)!=target.get(n)}
  return self.mutate(id,rev,changes,string(p,"operation_id"),"snapshot.restore",{"snapshot_id":sid,"revision":rev})
 def import_asset(self,p):
  only(p,{"project_id","expected_revision","operation_id","author","license","_authorized_path","_host_nonce"});source=self.grant(p);id=string(p,"project_id")
  if not source.is_file() or overlaps(source,self.data_dir) or source.stat().st_size>MAX_FILE:raise Fault("ASSET_DENIED","素材无效或超过25MiB")
  data=source.read_bytes();extension=source.suffix.lower()
  checks={".png":lambda d:d.startswith(b"\x89PNG\r\n\x1a\n"),".jpg":lambda d:d.startswith(b"\xff\xd8\xff"),".jpeg":lambda d:d.startswith(b"\xff\xd8\xff"),".gif":lambda d:d[:6] in {b"GIF87a",b"GIF89a"},".webp":lambda d:d[:4]==b"RIFF" and d[8:12]==b"WEBP",".ico":lambda d:d[:4]==b"\0\0\1\0",".mp3":lambda d:d.startswith(b"ID3") or d[:2] in {b"\xff\xfb",b"\xff\xf3",b"\xff\xf2"},".wav":lambda d:d[:4]==b"RIFF" and d[8:12]==b"WAVE",".mp4":lambda d:d[4:8]==b"ftyp",".woff2":lambda d:d.startswith(b"wOF2")}
  if extension not in checks or not checks[extension](data):raise Fault("ASSET_DENIED","素材签名不匹配；SVG/HTML与可执行内容不支持素材导入")
  hash=digest(data);name="assets/"+hash[:16]+extension
  result=self.mutate(id,string(p,"expected_revision"),{name:data},string(p,"operation_id"),"asset.import",{"path":name,"hash":hash,"expected_revision":p.get("expected_revision")})
  exists=self.db.execute("SELECT 1 FROM assets WHERE project_id=? AND path=? AND hash=?",(id,name,hash)).fetchone()
  if not exists:self.db.execute("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?)",(str(uuid.uuid4()),id,name,hash,source.name,str(p.get("author","unknown"))[:200],str(p.get("license","unknown"))[:500],time.time()));self.db.commit()
  result.update(path=name,source_review="unknown");return result
 def export(self,p):
  only(p,{"project_id","expected_revision","_authorized_path","_host_nonce"});parent=self.grant(p);id=string(p,"project_id");row,root,manifest,rev=self.current(id)
  if p.get("expected_revision")!=rev:raise Fault("REVISION_CONFLICT","导出前项目已改变")
  if not parent.is_dir() or overlaps(parent,self.data_dir) or any(overlaps(parent,Path(x["root"])) for x in self.db.execute("SELECT root FROM projects")):raise Fault("PATH_DENIED","导出目录不能与项目或应用数据重叠")
  files={};problems=[]
  for name,hash in manifest.items():
   data=inside(root,name).read_bytes()
   if digest(data)!=hash:raise Fault("REVISION_CONFLICT","导出读取时文件改变")
   if Path(name).suffix.lower() in TEXT_EXT:
    try:text=data.decode("utf-8-sig")
    except UnicodeDecodeError:raise Fault("ENCODING_UNSUPPORTED","导出文本不是UTF-8") from None
    kinds=sensitive_kinds(text)
    if kinds:problems.append({"path":name,"kinds":kinds})
   files[name]=data
  if problems:raise Fault("SENSITIVE_EXPORT_BLOCKED","检测到疑似凭据，导出已停止",{"files":problems})
  if "SOURCE_MANIFEST.json" in files:raise Fault("EXPORT_INVALID","SOURCE_MANIFEST.json为导出报告保留文件名，请先重命名项目中的同名文件")
  if "index.html" not in files:raise Fault("EXPORT_INVALID","最小静态站点需要index.html")
  import html5lib
  missing=[]
  for name,data in files.items():
   if Path(name).suffix.lower() not in {".html",".htm"}:continue
   doc=html5lib.parse(data.decode("utf-8-sig"),namespaceHTMLElements=False)
   for node in doc.iter():
    for attr in ["href","src"]:
     value=node.attrib.get(attr,"");url=urlparse(value)
     if not value or url.scheme or url.netloc or value.startswith("#"):continue
     target=unquote(url.path)
     if not target:continue
     candidate=posixpath.normpath(posixpath.join(posixpath.dirname(name),target))
     if target.startswith(("/","\\")) or "\\" in target or candidate==".." or candidate.startswith("../") or candidate not in files:missing.append({"from":name,"reference":value[:240]})
  if missing:raise Fault("BROKEN_LINKS","本地资源或链接缺失，未导出",{"references":missing[:30]})
  target=parent/(project_name(row["name"])+"-export-"+uuid.uuid4().hex[:8]);no_links(parent);target.mkdir()
  for name,data in files.items():self._replace(target,name,data)
  sources=[dict(path=a["path"],hash=a["hash"],origin_name=a["origin_name"],author=a["author"],license=a["license"],review_state="unknown") for a in self.db.execute("SELECT * FROM assets WHERE project_id=?",(id,)) if a["path"] in manifest]
  for source in sources:
   generated=self.db.execute("SELECT model,prompt,created_at FROM generated_asset_sources WHERE project_id=? AND path=? AND hash=?",(id,source["path"],source["hash"])).fetchone()
   if generated:source["generated"]={"model":generated["model"],"prompt":generated["prompt"],"created_at":generated["created_at"]}
  report={"revision":rev,"files":manifest,"asset_sources":sources,"deployment":"not_configured","link_check":"html_references_pass","sensitive_scan":"pass"}
  (target/"SOURCE_MANIFEST.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
  if revision(self.scan(root))!=rev:raise Fault("REVISION_CONFLICT","导出期间项目发生变化，保留的独立副本未标记成功")
  self.emit(id,"project.exported",{"revision":rev,"file_count":len(files)});return {"status":"exported","destination":str(target),"revision":rev,"file_count":len(files),"deployment":"not_configured"}
 def provider_get(self,profile_id=None):
  id=profile_id if profile_id is not None else self.setting("active_provider") or "primary"
  if not isinstance(id,str) or not re.fullmatch(r"primary|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",id):raise Fault("INVALID_PARAMS","模型配置编号无效")
  row=self.db.execute("SELECT * FROM providers WHERE id=?",(id,)).fetchone()
  if not row:return {"status":"not_configured","id":id,"base_url":"","model":"","native_schema":True,"secret_configured":False,"capabilities":{}}
  return {"status":"configured","id":id,"base_url":row["base_url"],"model":row["model"],"native_schema":bool(row["native_schema"]),"secret_reference":row["secret_reference"],"secret_configured":row["secret_reference"]!="not_configured","capabilities":json.loads(row["verified"])}
 def provider_list(self):
  return {"active":self.provider_get(),"profiles":[dict(row) for row in self.db.execute("SELECT id,model,base_url FROM providers ORDER BY rowid")]}
 def provider_select(self,p):
  only(p,{"id"});id=string(p,"id",limit=36)
  if self.provider_get(id)["status"]!="configured":raise Fault("PROVIDER_NOT_CONFIGURED","未找到此模型配置")
  self.setting("active_provider",id);return self.provider_list()
 def provider_save(self,p):
  only(p,{"id","base_url","model","native_schema","secret_reference","_host_nonce"})
  if not self.host_nonce or not secrets.compare_digest(str(p.get("_host_nonce","")),self.host_nonce):raise Fault("AUTHORIZATION_REQUIRED","配置仅由主进程设置")
  id=self.provider_get(p.get("id","primary"))["id"]
  base=string(p,"base_url",limit=2000);model=string(p,"model",limit=256)
  allowed,_=is_allowed_provider_url(base)
  if not allowed:raise Fault("PROVIDER_CONFIG","必须是无凭据HTTPS地址或本机回环HTTP地址")
  native=p.get("native_schema",True)
  if type(native) is not bool:raise Fault("INVALID_PARAMS","native_schema必须为布尔值")
  ref=string(p,"secret_reference",default=f"windows-credential:{id}",limit=200)
  if ref!="not_configured" and not re.fullmatch(r"windows-credential:"+re.escape(id)+r"(?:/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})?",ref):raise Fault("INVALID_PARAMS","凭据不属于此模型配置")
  self.db.execute("INSERT INTO providers(id,base_url,model,native_schema,secret_reference) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET base_url=excluded.base_url,model=excluded.model,native_schema=excluded.native_schema,secret_reference=excluded.secret_reference,verified='{}'",(id,base.rstrip("/"),model,int(native),ref))
  self.setting("active_provider",id);self.emit(None,"provider.configured",{"provider_id":id});return self.provider_get(id)
 def dispatch(self,method,p):
  if method=="knowledge.extract":return self.courses.library.extract(p)
  if method=="knowledge.source":return self.courses.library.info(p)
  if method=="knowledge.chunks":return self.courses.library.chunks(p)
  if method=="knowledge.index":return self.courses.index.build(p)
  if method=="knowledge.query":return self.courses.index.query(p)
  if method=="knowledge.progress.get":return self.courses.index.progress_get(p)
  if method=="knowledge.progress.save":return self.courses.index.progress_save(p)
  if method=="course.import":return self.courses.import_directory(p)
  if method=="course.list":return self.courses.list(p)
  if method=="course.get":return self.courses.get(p)
  if method=="project.create":return self.create(p)
  if method=="project.open":return self.open(p)
  if method=="project.close":return self.close_project(p)
  if method=="project.list":only(p,[]);return {"projects":self.list_projects()}
  if method=="project.files":only(p,{"project_id"});return self.files(string(p,"project_id"))
  if method=="file.read":return self.read(p)
  if method=="file.save":return self.save(p)
  if method=="snapshot.list":
   only(p,{"project_id"});id=string(p,"project_id");self.project(id,True)
   return {"snapshots":[dict(snapshot_id=x["id"],label=x["label"],revision=x["revision"],created_at=x["created_at"]) for x in self.db.execute("SELECT id,label,revision,created_at FROM snapshots WHERE project_id=? ORDER BY created_at DESC LIMIT 100",(id,))]}
  if method=="snapshot.create":
   only(p,{"project_id","label"});id=string(p,"project_id");result=self.snapshot(id,string(p,"label",default="手动快照",limit=120));self.emit(id,"snapshot.created",result);return result
  if method=="snapshot.diff":return self.diff(p)
  if method=="snapshot.restore":return self.restore(p)
  if method=="asset.import":return self.import_asset(p)
  if method=="export.site":return self.export(p)
  if method=="provider.get":only(p,{"id"});return self.provider_get(p.get("id"))
  if method=="provider.list":only(p,[]);return self.provider_list()
  if method=="provider.select":return self.provider_select(p)
  if method=="provider.config.save":return self.provider_save(p)
  if method=="workspace.get":only(p,[]);return {"workspace":self.setting("workspace"),"schema_version":SCHEMA_VERSION,"database_id":self.database_id,"projects":self.list_projects()}
  if method=="workspace.events":
   only(p,{"after_seq","limit"});after=p.get("after_seq",0);limit=p.get("limit",100)
   if type(after) is not int or after<0 or type(limit) is not int:raise Fault("INVALID_PARAMS","事件游标必须为非负整数")
   events=self.storage.events(after,limit);return {"events":events,"next_seq":events[-1]["seq"] if events else after}
  raise Fault("METHOD_DENIED","方法未在P1白名单内")

 def preview_data(self,p):
  only(p,{"project_id","entry","test_mode","expected_revision"});id=string(p,"project_id");entry=string(p,"entry",default="index.html",limit=240);test=p.get("test_mode",False)
  if type(test) is not bool:raise Fault("INVALID_PARAMS","test_mode必须为布尔值")
  row,root,manifest,rev=self.current(id)
  if p.get("expected_revision",rev)!=rev:raise Fault("REVISION_CONFLICT","预览前项目已改变")
  if entry not in manifest or Path(entry).suffix.lower() not in {".html",".htm"}:raise Fault("FILE_NOT_FOUND","请选择项目中的HTML入口")
  files={}
  for name,hash in manifest.items():
   data=inside(root,name).read_bytes()
   if digest(data)!=hash:raise Fault("REVISION_CONFLICT","创建预览revision时文件改变")
   files[name]=data
  return {"files":files,"entry":entry,"storage_state":{} if test else json.loads(row["browser_state"]),"project_id":id,"revision":rev,"test_mode":test}
 def preview_finish(self,info,result):
  state=result.pop("_storage_state",{});_,_,_,current=self.current(info["project_id"])
  stale=current!=info["revision"]
  if not info["test_mode"] and not stale:self.db.execute("UPDATE projects SET browser_state=? WHERE id=?",(compact(state),info["project_id"]));self.db.commit()
  result.update(project_id=info["project_id"],revision=info["revision"],test_mode=info["test_mode"],stale=stale)
  self.emit(info["project_id"],"preview.captured",{"revision":info["revision"],"test_mode":info["test_mode"],"stale":stale});return result
