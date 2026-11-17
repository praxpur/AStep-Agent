"""P2-B1 deterministic text extraction. No network, template execution or code evaluation."""
import hashlib,re
from typing import Literal
from pydantic import Field
from .course_schema import Contract,Locator,Sha256
EXTRACTOR_VERSION="structured-text-v2"
MAX_TEXT_BYTES=4*1024*1024
MAX_BLOCKS=2000
class TextBlock(Contract):
 ordinal:int=Field(ge=1)
 kind:Literal["heading","paragraph","code"]
 text:str
 locator:Locator
 content_hash:Sha256
class Extraction(Contract):
 extractor_version:Literal["structured-text-v2"]="structured-text-v2"
 source_hash:Sha256
 format:Literal["txt","markdown","docx","pdf","html"]
 status:Literal["ready","partial","unsupported"]
 encoding:str|None=None
 notes:list[str]=Field(default_factory=list)
 blocks:list[TextBlock]=Field(default_factory=list)

def extract_text(data,format):
 digest=hashlib.sha256(data).hexdigest()
 def result(status,notes,encoding=None,blocks=None):return Extraction(source_hash=digest,format=format,status=status,notes=notes,encoding=encoding,blocks=blocks or [])
 def blocks_of(parsed):return [TextBlock(ordinal=index+1,kind=kind,text=text,locator=Locator(**locator),content_hash=hashlib.sha256(text.encode()).hexdigest()) for index,(kind,text,locator) in enumerate(parsed)]
 if format=="docx":
  from .docx_extract import DocxError,parse_docx
  if len(data)>MAX_TEXT_BYTES*4:return result("unsupported",["docx_exceeds_16mib"])
  notes=[]
  try:parsed=parse_docx(data,notes,MAX_BLOCKS)
  except DocxError as error:return result("unsupported",[str(error)])
  blocks=blocks_of(parsed)
  if not blocks:notes.append("no_text_content")
  return result("partial" if notes else "ready",notes,None,blocks)
 if format=="pdf":
  from .pdf_extract import PdfError,parse_pdf
  if len(data)>25*1024*1024:return result("unsupported",["pdf_exceeds_25mib"])
  notes=[]
  try:parsed=parse_pdf(data,notes)
  except PdfError as error:return result("unsupported",[str(error)])
  blocks=blocks_of(parsed)
  if not blocks:notes.append("no_text_content")
  return result("partial" if notes else "ready",notes,None,blocks)
 if format=="html":
  from .html_extract import parse_html
  try:
   if data.startswith((b"\xff\xfe",b"\xfe\xff")):text=data.decode("utf-16");encoding="utf-16-bom"
   else:text=data.decode("utf-8-sig");encoding="utf-8-bom" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
  except UnicodeDecodeError:return result("unsupported",["encoding_not_utf8_or_bom_utf16"])
  if "\x00" in text:return result("unsupported",["binary_text_not_supported"],encoding)
  if "<" not in text:return result("unsupported",["html_markup_not_found"],encoding)
  notes=[];blocks=blocks_of(parse_html(text,notes,MAX_BLOCKS))
  if not blocks:notes.append("no_text_content")
  return result("partial" if notes else "ready",notes,encoding,blocks)
 if format not in {"txt","markdown"}:return result("unsupported",["format_not_implemented"])
 if len(data)>MAX_TEXT_BYTES:return result("unsupported",["text_exceeds_4mib"])
 try:
  if data.startswith((b"\xff\xfe",b"\xfe\xff")):text=data.decode("utf-16");encoding="utf-16-bom"
  else:text=data.decode("utf-8-sig");encoding="utf-8-bom" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
 except UnicodeDecodeError:return result("unsupported",["encoding_not_utf8_or_bom_utf16"])
 if "\x00" in text:return result("unsupported",["binary_text_not_supported"],encoding)
 lines=text.splitlines(keepends=True);blocks=[];notes=[];headings=[];paragraph=[];paragraph_start=0
 def path():return [title for level,title in headings]
 def add(kind,start,raw):
  if len(blocks)>=MAX_BLOCKS:
   if "block_limit_reached" not in notes:notes.append("block_limit_reached")
   return
  value="".join(raw);blocks.append(TextBlock(ordinal=len(blocks)+1,kind=kind,text=value,locator=Locator(kind="lines",start=start+1,end=start+len(raw),heading_path=path()),content_hash=hashlib.sha256(value.encode()).hexdigest()))
 def flush():
  if paragraph:add("paragraph",paragraph_start,list(paragraph));paragraph.clear()
 def heading(level,title):
  while headings and headings[-1][0]>=level:headings.pop()
  headings.append((level,title))
 index=0
 while index<len(lines):
  line=lines[index];plain=line.rstrip("\r\n")
  if not plain.strip():flush();index+=1;continue
  if format=="markdown":
   fence=re.match(r"^ {0,3}(`{3,}|~{3,})([^\r\n]*)$",plain)
   if fence and not (fence[1][0]=='`' and '`' in fence[2]):
    flush();start=index;marker=fence[1];index+=1
    close=re.compile(r"^ {0,3}"+re.escape(marker[0])+"{"+str(len(marker))+r",}[ \t]*$")
    while index<len(lines) and not close.match(lines[index].rstrip("\r\n")):index+=1
    if index<len(lines):index+=1
    elif "unclosed_code_fence" not in notes:notes.append("unclosed_code_fence")
    add("code",start,lines[start:index]);continue
   atx=re.match(r"^ {0,3}(#{1,6})(?:[ \t]+|$)(.*?)(?:[ \t]+#+[ \t]*)?$",plain)
   if atx:
    flush();heading(len(atx[1]),atx[2].strip());add("heading",index,[line]);index+=1;continue
   if not paragraph and index+1<len(lines):
    underline=re.match(r"^ {0,3}(=+|-+)[ \t]*$",lines[index+1].rstrip("\r\n"))
    if underline:
     heading(1 if underline[1][0]=='=' else 2,plain.strip());add("heading",index,lines[index:index+2]);index+=2;continue
   if not paragraph and (line.startswith("    ") or line.startswith("\t")):
    start=index;index+=1
    while index<len(lines) and (lines[index].startswith(("    ","\t")) or not lines[index].strip()):index+=1
    add("code",start,lines[start:index]);continue
   if re.search(r"!\[|<img(?:\s|>)",plain,re.IGNORECASE) and "images_not_extracted" not in notes:notes.append("images_not_extracted")
  if not paragraph:paragraph_start=index
  paragraph.append(line);index+=1
 flush()
 if not blocks:notes.append("no_text_content")
 return result("partial" if notes else "ready",notes,encoding,blocks)
