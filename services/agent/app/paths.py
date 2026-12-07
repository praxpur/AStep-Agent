import os,re,stat,unicodedata
from pathlib import Path
from .protocol import Fault
TEXT_EXT={".html",".htm",".css",".js",".json",".txt",".md"}
MEDIA_EXT={".png",".jpg",".jpeg",".gif",".webp",".ico",".mp3",".wav",".mp4",".woff2"}
ALLOWED_EXT=TEXT_EXT|MEDIA_EXT
PRIVATE={"node_modules","target","dist","build","app.sqlite","credentials.json","secrets.json","id_rsa","id_ed25519"}
DEVICES={"con","prn","aux","nul","clock$","conin$","conout$",*(f"com{i}" for i in range(1,10)),*(f"lpt{i}" for i in range(1,10))}
def deny(message="路径不在授权项目范围内"):raise Fault("PATH_DENIED",message)
def no_links(path):
    path=Path(path)
    for part in [path,*path.parents]:
        try:info=part.lstat()
        except FileNotFoundError:continue
        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:deny("路径包含符号链接或目录联接")
    return path

def selected_local(path):
    if not isinstance(path,str) or not path or "\x00" in path:deny()
    if path.startswith(("\\\\","//","\\?\\","\\.\\")):deny("首版只支持本机普通目录")
    value=Path(path)
    if not value.is_absolute():deny()
    no_links(value);return value.resolve()

def relative_name(name,allowed=True):
    if not isinstance(name,str) or not name or len(name)>240 or "\\" in name or ":" in name or "\x00" in name or name.startswith("/"):deny()
    for part in name.split("/"):
        if not part or part in {".",".."} or part.startswith(".") or part.rstrip(" .")!=part or any(ord(c)<32 for c in part) or any(c in '<>"|?*' for c in part) or unicodedata.normalize("NFKC",part.split(".")[0].rstrip(" .")).lower() in DEVICES or part.lower() in PRIVATE:deny()
        if part.lower().endswith((".key",".pem",".pfx",".sqlite",".sqlite3",".db")):deny("内部数据与凭据不属于项目文件")
    if allowed and Path(name).suffix.lower() not in ALLOWED_EXT:deny("不支持此类项目文件")
    return name

def inside(root,name):
    relative_name(name);root=Path(root);no_links(root)
    candidate=root.joinpath(*name.split("/"));no_links(candidate)
    if not candidate.resolve().is_relative_to(root.resolve()):deny()
    return candidate

def project_name(name):
    relative_name(name+".html")
    if "/" in name or len(name)>70 or name!=name.strip():deny("项目名必须是不含路径分隔符的短名称")
    return name

def overlaps(a,b):
    a,b=Path(a).resolve(),Path(b).resolve();return a==b or a.is_relative_to(b) or b.is_relative_to(a)
SENSITIVE=[("private_key",re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),("api_token",re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),("aws_key",re.compile(r"\bAKIA[0-9A-Z]{16}\b")),("credential_assignment",re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)[\"']?\s*[:=]\s*[\"'][^\"'\r\n]{8,}[\"']")),("credential_line",re.compile(r"(?im)^\s*(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*=\s*[a-zA-Z0-9_/-]{12,}\s*$"))]
def sensitive_kinds(text):return [name for name,pattern in SENSITIVE if pattern.search(text)]


def is_reference_answer(path: str) -> bool:
    folders = {"答案", "参考答案", "解答", "solutions", "answers"}
    return any(part.casefold() in folders for part in path.split("/")[:-1])
