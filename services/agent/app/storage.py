import json,sqlite3,time
from pathlib import Path
from .protocol import Fault
SCHEMA_VERSION=11
MIGRATIONS={1:"""
CREATE TABLE projects(id TEXT PRIMARY KEY,root TEXT NOT NULL UNIQUE,name TEXT NOT NULL,created_at REAL NOT NULL,revision TEXT NOT NULL DEFAULT '',browser_state TEXT NOT NULL DEFAULT '{}',blocked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE snapshots(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),label TEXT NOT NULL,manifest TEXT NOT NULL,revision TEXT NOT NULL,created_at REAL NOT NULL);
CREATE INDEX snapshot_project ON snapshots(project_id,created_at);
CREATE TABLE operations(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),kind TEXT NOT NULL,payload_hash TEXT NOT NULL,state TEXT NOT NULL,before_manifest TEXT NOT NULL,after_manifest TEXT NOT NULL,result TEXT,created_at REAL NOT NULL);
CREATE TABLE assets(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),path TEXT NOT NULL,hash TEXT NOT NULL,origin_name TEXT NOT NULL,author TEXT NOT NULL,license TEXT NOT NULL,created_at REAL NOT NULL);
""",2:"""
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,project_id TEXT,kind TEXT NOT NULL,data TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE providers(id TEXT PRIMARY KEY,base_url TEXT NOT NULL,model TEXT NOT NULL,native_schema INTEGER NOT NULL,secret_reference TEXT NOT NULL,verified TEXT NOT NULL DEFAULT '{}');
""",3:"""
CREATE TABLE courses(installation_id TEXT PRIMARY KEY,course_id TEXT NOT NULL,course_version TEXT NOT NULL,schema_version INTEGER NOT NULL,title TEXT NOT NULL,manifest_hash TEXT NOT NULL,content_kind TEXT NOT NULL,store_name TEXT NOT NULL UNIQUE,installed_at REAL NOT NULL,policy_approval TEXT NOT NULL DEFAULT 'not_approved',payload TEXT NOT NULL,UNIQUE(course_id,course_version));
CREATE TABLE course_chapters(installation_id TEXT NOT NULL REFERENCES courses(installation_id) ON DELETE CASCADE,id TEXT NOT NULL,position INTEGER NOT NULL,data TEXT NOT NULL,PRIMARY KEY(installation_id,id));
CREATE TABLE course_units(installation_id TEXT NOT NULL REFERENCES courses(installation_id) ON DELETE CASCADE,id TEXT NOT NULL,chapter_id TEXT NOT NULL,kind TEXT NOT NULL,material_state TEXT NOT NULL,data TEXT NOT NULL,PRIMARY KEY(installation_id,id),FOREIGN KEY(installation_id,chapter_id) REFERENCES course_chapters(installation_id,id));
CREATE TABLE course_policies(installation_id TEXT NOT NULL REFERENCES courses(installation_id) ON DELETE CASCADE,id TEXT NOT NULL,data TEXT NOT NULL,PRIMARY KEY(installation_id,id));
CREATE TABLE course_assignments(installation_id TEXT NOT NULL REFERENCES courses(installation_id) ON DELETE CASCADE,id TEXT NOT NULL,chapter_id TEXT NOT NULL,data TEXT NOT NULL,PRIMARY KEY(installation_id,id),FOREIGN KEY(installation_id,chapter_id) REFERENCES course_chapters(installation_id,id));
CREATE TABLE course_sources(installation_id TEXT NOT NULL REFERENCES courses(installation_id) ON DELETE CASCADE,id TEXT NOT NULL,data TEXT NOT NULL,PRIMARY KEY(installation_id,id));
CREATE TABLE course_progress(profile_id TEXT NOT NULL,installation_id TEXT NOT NULL REFERENCES courses(installation_id) ON DELETE CASCADE,knowledge_ids TEXT NOT NULL DEFAULT '[]',mode TEXT NOT NULL DEFAULT 'collaborate',PRIMARY KEY(profile_id,installation_id));
""",4:"""
CREATE TABLE source_extractions(installation_id TEXT NOT NULL,source_id TEXT NOT NULL,extractor_version TEXT NOT NULL,source_hash TEXT NOT NULL,summary TEXT NOT NULL,created_at REAL NOT NULL,PRIMARY KEY(installation_id,source_id,extractor_version),FOREIGN KEY(installation_id,source_id) REFERENCES course_sources(installation_id,id) ON DELETE CASCADE);
CREATE TABLE source_chunks(chunk_id TEXT PRIMARY KEY,installation_id TEXT NOT NULL,source_id TEXT NOT NULL,extractor_version TEXT NOT NULL,ordinal INTEGER NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL,locator TEXT NOT NULL,content_hash TEXT NOT NULL,UNIQUE(installation_id,source_id,extractor_version,ordinal),FOREIGN KEY(installation_id,source_id,extractor_version) REFERENCES source_extractions(installation_id,source_id,extractor_version) ON DELETE CASCADE);
CREATE INDEX source_chunk_order ON source_chunks(installation_id,source_id,extractor_version,ordinal);
""",5:"""
CREATE TABLE index_chunks(chunk_id TEXT PRIMARY KEY,installation_id TEXT NOT NULL,source_id TEXT,knowledge_id TEXT,title TEXT NOT NULL,locator TEXT NOT NULL,text TEXT NOT NULL);
CREATE VIRTUAL TABLE index_fts USING fts5(chunk_id UNINDEXED,terms);
""",6:"""
CREATE TABLE runs(run_id TEXT PRIMARY KEY,project_id TEXT NOT NULL,installation_id TEXT NOT NULL,assignment_id TEXT NOT NULL,mode TEXT NOT NULL,status TEXT NOT NULL,step TEXT NOT NULL,reason TEXT,policy_snapshot TEXT NOT NULL,policy_hash TEXT NOT NULL,course_version TEXT NOT NULL,base_revision TEXT NOT NULL,budget TEXT NOT NULL,result TEXT,created_at REAL NOT NULL,updated_at REAL NOT NULL,intent TEXT NOT NULL DEFAULT '',error_code TEXT,finished_at REAL);
CREATE INDEX run_project ON runs(project_id,created_at);
CREATE INDEX run_status ON runs(status);
CREATE TABLE run_events(seq INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL,node TEXT NOT NULL,kind TEXT NOT NULL,data TEXT NOT NULL,created_at REAL NOT NULL);
CREATE INDEX run_event_order ON run_events(run_id,seq);
CREATE TABLE proposals(proposal_id TEXT PRIMARY KEY,run_id TEXT NOT NULL,base_revision TEXT NOT NULL,changes TEXT NOT NULL,verdict TEXT NOT NULL,policy_hash TEXT NOT NULL,created_at REAL NOT NULL,applied_at REAL,operation_id TEXT,applied_revision TEXT,result TEXT,discarded_at REAL);
CREATE INDEX proposal_run ON proposals(run_id);
""",7:"""
CREATE TABLE profiles(profile_id TEXT PRIMARY KEY,display_name TEXT NOT NULL DEFAULT '本地学习者',preferences TEXT NOT NULL DEFAULT '{}',memory_enabled INTEGER NOT NULL DEFAULT 1,updated_at REAL NOT NULL);
INSERT OR IGNORE INTO profiles(profile_id,display_name,preferences,memory_enabled,updated_at) VALUES('default','本地学习者','{}',1,0);
CREATE TABLE learning_evidence(id TEXT PRIMARY KEY,profile_id TEXT NOT NULL DEFAULT 'default',project_id TEXT NOT NULL,run_id TEXT,knowledge_id TEXT NOT NULL,actor TEXT NOT NULL,assistance_level TEXT NOT NULL,observation TEXT NOT NULL,source_ref TEXT NOT NULL DEFAULT '',created_at REAL NOT NULL);
CREATE INDEX evidence_profile_knowledge ON learning_evidence(profile_id,knowledge_id,created_at);
CREATE INDEX evidence_run ON learning_evidence(run_id);
CREATE TABLE memory_candidates(id TEXT PRIMARY KEY,profile_id TEXT NOT NULL DEFAULT 'default',evidence_ids TEXT NOT NULL,claim TEXT NOT NULL,knowledge_id TEXT NOT NULL DEFAULT '',confidence TEXT NOT NULL DEFAULT 'candidate',status TEXT NOT NULL DEFAULT 'pending',updated_at REAL NOT NULL);
CREATE INDEX candidate_profile ON memory_candidates(profile_id,status);
CREATE TABLE learning_state(profile_id TEXT NOT NULL DEFAULT 'default',knowledge_id TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'unobserved',evidence_ids TEXT NOT NULL DEFAULT '[]',updated_at REAL NOT NULL,PRIMARY KEY(profile_id,knowledge_id));
""",8:"""
CREATE TABLE generated_asset_sources(project_id TEXT NOT NULL REFERENCES projects(id), path TEXT NOT NULL, hash TEXT NOT NULL, model TEXT NOT NULL, prompt TEXT NOT NULL, created_at REAL NOT NULL, PRIMARY KEY(project_id,path,hash));
""",9:"""
ALTER TABLE learning_evidence ADD COLUMN outcome TEXT NOT NULL DEFAULT 'observed';
ALTER TABLE learning_evidence ADD COLUMN dimension TEXT NOT NULL DEFAULT '';
ALTER TABLE learning_evidence ADD COLUMN assignment_id TEXT NOT NULL DEFAULT '';
ALTER TABLE learning_evidence ADD COLUMN item_id TEXT NOT NULL DEFAULT '';
ALTER TABLE memory_candidates ADD COLUMN dimension TEXT NOT NULL DEFAULT '';
ALTER TABLE learning_state ADD COLUMN origin TEXT NOT NULL DEFAULT 'legacy';
CREATE INDEX evidence_item ON learning_evidence(profile_id, item_id, created_at) WHERE item_id != '';
CREATE INDEX evidence_errors ON learning_evidence(profile_id,knowledge_id,dimension,outcome,created_at);
UPDATE memory_candidates SET confidence='attenuated' WHERE status='pending';
""",10:"""
ALTER TABLE learning_evidence ADD COLUMN activity_type TEXT NOT NULL DEFAULT '';
ALTER TABLE learning_evidence ADD COLUMN score INTEGER NOT NULL DEFAULT 0;
CREATE INDEX evidence_activity ON learning_evidence(profile_id,assignment_id,activity_type,created_at);
""",11:"""
ALTER TABLE learning_evidence ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}';
CREATE INDEX evidence_source ON learning_evidence(profile_id,activity_type,source_ref);
"""}
class Database:
 def __init__(self,path):
  self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.db=sqlite3.connect(self.path);self.db.row_factory=sqlite3.Row
  self.db.execute("PRAGMA foreign_keys=ON");self.db.execute("PRAGMA synchronous=FULL")
  version=self.db.execute("PRAGMA user_version").fetchone()[0]
  if version>SCHEMA_VERSION:
   self.db.close()
   raise Fault("SCHEMA_TOO_NEW","数据库来自更新版本，已停止写入",{"current_version":version,"supported_version":SCHEMA_VERSION})
  backup_path=None
  if version<SCHEMA_VERSION and self.path.exists() and self.path.stat().st_size:
   backup_path=self.path.with_suffix(f".before-v{version}.sqlite")
   backup=sqlite3.connect(backup_path);self.db.backup(backup);backup.close()
  for number in range(version+1,SCHEMA_VERSION+1):
   try:self.db.executescript("BEGIN IMMEDIATE;\n"+MIGRATIONS[number]+f"\nPRAGMA user_version={number};\nCOMMIT;")
   except BaseException as exc:
    try:self.db.rollback()
    except Exception:pass
    self.db.close()
    if isinstance(exc,Fault):raise
    raise Fault("MIGRATION_FAILED",f"数据库从 v{version} 升级至 v{number} 失败，已保留原备份",{"from_version":version,"failed_version":number,"backup_path":str(backup_path) if backup_path else None}) from None
  self.db.execute("PRAGMA journal_mode=WAL")
 @staticmethod
 def restore_backup(db_path,backup_path):
  target=Path(db_path);source=Path(backup_path)
  if not source.is_file():raise Fault("BACKUP_NOT_FOUND","数据库回退备份不存在")
  src=sqlite3.connect(source);dst=sqlite3.connect(target)
  try:src.backup(dst)
  finally:dst.close();src.close()
  return {"restored":True,"db_path":str(target),"backup_path":str(source),"schema_version":sqlite3.connect(target).execute("PRAGMA user_version").fetchone()[0]}
 def close(self):self.db.close()
 def event(self,project_id,kind,data):
  now=time.time();cursor=self.db.execute("INSERT INTO events(project_id,kind,data,created_at) VALUES(?,?,?,?)",(project_id,kind,json.dumps(data,ensure_ascii=False),now));self.db.commit()
  return {"v":1,"event":"workspace.event","seq":cursor.lastrowid,"project_id":project_id,"kind":kind,"data":data,"created_at":now}
 def events(self,after=0,limit=100):
  rows=self.db.execute("SELECT * FROM events WHERE seq>? ORDER BY seq LIMIT ?",(after,min(max(limit,1),200))).fetchall()
  return [dict(v=1,event="workspace.event",seq=row["seq"],project_id=row["project_id"],kind=row["kind"],data=json.loads(row["data"]),created_at=row["created_at"]) for row in rows]
