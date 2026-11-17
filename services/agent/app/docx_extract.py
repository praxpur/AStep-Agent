"""P2-B2 deterministic DOCX extraction via stdlib zip+XML. No macros, no external entities, no rendering."""
import hashlib,io,re,zipfile
import xml.etree.ElementTree as ET
W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_XML_BYTES=64*1024*1024
MAX_STYLES_BYTES=8*1024*1024
MAX_ENTRIES=2000
class DocxError(ValueError):pass
def _read_part(archive,name,cap):
 try:info=archive.getinfo(name)
 except KeyError:return None
 if info.file_size>cap:raise DocxError("part_too_large")
 with archive.open(info) as handle:data=handle.read(cap+1)
 if len(data)>cap:raise DocxError("part_too_large")
 if b"<!DOCTYPE" in data or b"<!ENTITY" in data:raise DocxError("dtd_not_allowed")
 return data
def _strip_deleted(root):
 for parent in root.iter():
  for child in list(parent):
   if child.tag in {W+"del",W+"moveFrom"}:parent.remove(child)
def _text_of(paragraph):
 parts=[]
 for node in paragraph.iter():
  if node.tag==W+"t" and node.text:parts.append(node.text)
  elif node.tag==W+"tab":parts.append("\t")
  elif node.tag in {W+"br",W+"cr"}:parts.append("\n")
 return "".join(parts)
def _style_levels(archive):
 data=_read_part(archive,"word/styles.xml",MAX_STYLES_BYTES)
 levels={}
 if data is None:return levels
 root=ET.fromstring(data)
 for style in root.iter(W+"style"):
  style_id=style.get(W+"styleId","");name=style.find(W+"name");outline=style.find(W+"pPr/"+W+"outlineLvl")
  level=None
  if outline is not None and outline.get(W+"val","").isdigit():level=min(int(outline.get(W+"val"))+1,6)
  if level is None and name is not None:
   match=re.search(r"(?:heading|标题)\s*([1-6])",name.get(W+"val",""),re.IGNORECASE)
   if match:level=int(match[1])
  if level is not None:levels[style_id]=level
 return levels
def parse_docx(data,notes,max_blocks):
 """Returns list of (kind,text,locator_dict) tuples or raises DocxError."""
 try:archive=zipfile.ZipFile(io.BytesIO(data))
 except zipfile.BadZipFile:raise DocxError("not_a_docx_zip") from None
 with archive:
  names=archive.namelist()
  if len(names)>MAX_ENTRIES:raise DocxError("too_many_entries")
  if any(name.startswith(("/","\\")) or ".." in name.split("/") for name in names):raise DocxError("unsafe_entry_name")
  document=_read_part(archive,"word/document.xml",MAX_XML_BYTES)
  if document is None:raise DocxError("missing_document_xml")
  levels=_style_levels(archive)
 root=ET.fromstring(document)
 _strip_deleted(root)
 body=root.find(W+"body")
 if body is None:raise DocxError("missing_body")
 blocks=[];paragraph_no=0;table_no=0
 def add(kind,text,locator):
  if len(blocks)>=max_blocks:
   if "block_limit_reached" not in notes:notes.append("block_limit_reached")
   return
  blocks.append((kind,text,locator))
 def heading_level(paragraph):
  outline=paragraph.find(W+"pPr/"+W+"outlineLvl")
  if outline is not None and outline.get(W+"val","").isdigit():return min(int(outline.get(W+"val"))+1,6)
  style=paragraph.find(W+"pPr/"+W+"pStyle")
  if style is not None:return levels.get(style.get(W+"val",""))
  return None
 def emit_paragraph(paragraph,locator):
  text=_text_of(paragraph)
  if not text.strip():return
  level=heading_level(paragraph)
  if paragraph.find(W+"pPr/"+W+"numPr") is not None and "list_numbering_not_resolved" not in notes:notes.append("list_numbering_not_resolved")
  if level is not None:add("heading",text,{**locator,"kind":"paragraph"})
  else:add("paragraph",text,locator)
 for child in body:
  if child.tag==W+"p":
   paragraph_no+=1
   if child.find(".//"+W+"drawing") is not None or child.find(".//"+W+"pict") is not None:
    if "images_not_extracted" not in notes:notes.append("images_not_extracted")
   emit_paragraph(child,{"kind":"paragraph","paragraph":paragraph_no})
  elif child.tag==W+"tbl":
   table_no+=1
   for row_no,row in enumerate(child.findall(W+"tr"),1):
    for column_no,cell in enumerate(row.findall(W+"tc"),1):
     text=" ".join(part for part in (_text_of(p) for p in cell.findall(W+"p")) if part.strip())
     if not text.strip():continue
     paragraph_no+=len(cell.findall(W+"p"))
     add("paragraph",text,{"kind":"table_cell","table":table_no,"row":row_no,"column":column_no})
     if cell.find(".//"+W+"drawing") is not None and "images_not_extracted" not in notes:notes.append("images_not_extracted")
 if any(name.startswith("word/header") or name.startswith("word/footer") for name in names):notes.append("headers_footers_not_extracted")
 return blocks
