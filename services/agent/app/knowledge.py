"""P0: FTS5 comparison, Chinese bigram+English terms, permission filtering in SQL."""
import re, sqlite3, unicodedata
INDEX_VERSION = "han-bigram-identifier-v1"
def terms(text):
    text=unicodedata.normalize("NFKC",text).lower()
    result=[]
    for group in re.findall(r"[\u4e00-\u9fff]+|[a-z_][a-z0-9_-]*",text):
        if re.fullmatch(r"[\u4e00-\u9fff]+",group):
            result.extend(group[i:i+2] for i in range(len(group)-1))
            if len(group)==1:result.append(group)
        else:result.append(group)
    return list(dict.fromkeys(result))
class KnowledgeIndex:
    def __init__(self, path=":memory:"):
        self.db=sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, knowledge_id TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL, locator TEXT NOT NULL); CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED, terms);")
    def add(self,id,knowledge_id,title,text,locator):
        with self.db:
            self.db.execute("DELETE FROM search WHERE id=?",(id,))
            self.db.execute("INSERT OR REPLACE INTO chunks VALUES(?,?,?,?,?)",(id,knowledge_id,title,text,locator))
            self.db.execute("INSERT INTO search VALUES(?,?)",(id," ".join(terms(title+" "+text))))
    def query(self,text,allowed,k=5):
        tokens=terms(text)
        if not tokens or not allowed:return []
        match=" OR ".join('"'+token+'"' for token in tokens)
        sql="SELECT c.id,c.knowledge_id,c.title,c.text,c.locator,bm25(search) FROM search JOIN chunks c ON c.id=search.id WHERE search MATCH ? AND c.knowledge_id IN ("+",".join("?" for _ in allowed)+") ORDER BY bm25(search) LIMIT ?"
        return [dict(zip(("chunk_id","knowledge_id","title","snippet","locator","score"),row)) for row in self.db.execute(sql,(match,*allowed,min(max(k,1),10)))]
    def delete(self,id):
        with self.db:
            self.db.execute("DELETE FROM search WHERE id=?",(id,)); self.db.execute("DELETE FROM chunks WHERE id=?",(id,))
    def close(self): self.db.close()
DEMO = [("demo-color","css.color","示例：文字颜色","color 属性设置文字颜色；背景颜色使用 background-color。","P0人工夹具/段落1"),("demo-selector","css.selector","示例：类选择器","类选择器以点号开头，通过 class 属性选择元素。","P0人工夹具/段落2"),("demo-grid","css.grid","示例：网格布局","Grid 网格布局通过 display: grid 声明。","P0人工夹具/段落3")]
def demo_query(query):
    index=KnowledgeIndex()
    try:
        for row in DEMO:index.add(*row)
        return index.query(query,["css.color","css.selector"])
    finally:index.close()
