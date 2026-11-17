"""P2-C deterministic PDF text-layer extraction. No OCR, no rendering, honest about gaps.

Supports: plain xref objects, FlateDecode streams, Tj/TJ/'/" text operators,
simple latin encodings and ToUnicode CMaps (bfchar + sequential bfrange).
Refuses encrypted files, compressed object streams, and fabricating text from
glyph IDs without a Unicode map.
"""
import re,zlib
MAX_STREAM_BYTES=32*1024*1024
MAX_PAGES=2000
MAX_TEXT_BYTES=4*1024*1024
class PdfError(ValueError):pass
OBJ_RE=re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj",re.DOTALL)
def _objects(data):
 return {int(m[1]):m[3] for m in OBJ_RE.finditer(data)}
def _stream(obj):
 m=re.search(rb"<<(.*?)>>\s*stream\r?\n",obj,re.DOTALL)
 if not m:return None
 dict_bytes=m[1];start=m.end();end=obj.find(b"endstream",start)
 if end<0:raise PdfError("broken_stream")
 raw=obj[start:end]
 if raw.endswith(b"\r\n"):raw=raw[:-2]
 elif raw.endswith(b"\n"):raw=raw[:-1]
 filters=re.findall(rb"/(FlateDecode|Fl|ASCII85Decode|DCTDecode|LZWDecode|RunLengthDecode|CCITTFaxDecode|JBIG2Decode|JPXDecode)\b",dict_bytes)
 if filters and not all(f in {b"FlateDecode",b"Fl"} for f in filters):raise PdfError("unsupported_filter")
 if filters:
  if len(raw)>MAX_STREAM_BYTES:raise PdfError("stream_too_large")
  try:raw=zlib.decompress(raw)
  except zlib.error:raise PdfError("broken_flate_stream")
  if len(raw)>MAX_STREAM_BYTES:raise PdfError("stream_too_large")
 return raw
def _page_order(objects):
 roots=[num for num,body in objects.items() if re.search(rb"/Type\s*/Pages\b",body)]
 if not roots:return None
 order=[]
 def walk(num,depth,seen):
  if depth>32 or num in order:return
  body=objects.get(num,b"")
  if re.search(rb"/Type\s*/Page\b",body) and not re.search(rb"/Type\s*/Pages\b",body):order.append(num);return
  kids=re.search(rb"/Kids\s*\[(.*?)\]",body,re.DOTALL)
  if not kids:return
  for kid in re.finditer(rb"(\d+)\s+\d+\s+R",kids[1]):walk(int(kid[1]),depth+1,order)
 walk(roots[0],0,order)
 return order or None
def _cmap(stream):
 mapping={}
 for body in re.findall(rb"beginbfchar(.*?)endbfchar",stream,re.DOTALL):
  for src,dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>",body):
   mapping[bytes.fromhex(src.decode())]=bytes.fromhex(dst.decode()).decode("utf-16-be","replace")
 for body in re.findall(rb"beginbfrange(.*?)endbfrange",stream,re.DOTALL):
  for s,e,d in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>",body):
   s_i,e_i,d_i=int(s,16),int(e,16),int(d,16)
   if e_i-s_i>10000:continue
   width=len(s)//2
   for code in range(s_i,e_i+1):
    mapping[code.to_bytes(width,"big")]=(d_i+code-s_i).to_bytes(max(2,len(d)//2),"big").decode("utf-16-be","replace")
  for s,e,array in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]",body,re.DOTALL):
   s_i=int(s,16);width=len(s)//2
   values=re.findall(rb"<([0-9A-Fa-f]+)>",array)
   if len(values)>10000:continue
   for offset,d in enumerate(values):
    mapping[(s_i+offset).to_bytes(width,"big")]=bytes.fromhex(d.decode()).decode("utf-16-be","replace")
 return mapping
def _fonts(objects,resources):
 fonts={}
 block=re.search(rb"/Font\s*<<(.*?)>>",resources,re.DOTALL)
 if not block:return fonts
 for name,ref in re.findall(rb"/(\w+)\s+(\d+)\s+\d+\s+R",block[1]):
  body=objects.get(int(ref),b"")
  cmap=None;to_unicode=re.search(rb"/ToUnicode\s+(\d+)\s+\d+\s+R",body)
  if to_unicode and int(to_unicode[1]) in objects:
   try:
    stream=_stream(objects[int(to_unicode[1])])
    if stream:cmap=_cmap(stream)
   except PdfError:pass
  fonts[name.decode()]={"cmap":cmap,"cid":b"/CIDFont" in body or b"/Type0" in body}
 return fonts
def _read_literal(buf,pos):
 out=bytearray();depth=1;pos+=1
 simple={0x6E:0x0A,0x72:0x0D,0x74:0x09,0x62:0x08,0x66:0x0C,0x28:0x28,0x29:0x29,0x5C:0x5C}
 while pos<len(buf) and depth:
  c=buf[pos]
  if c==0x5C:
   pos+=1
   if pos>=len(buf):break
   esc=buf[pos]
   if esc in simple:out.append(simple[esc]);pos+=1
   elif 0x30<=esc<=0x37:
    octal=bytes([esc]);pos+=1
    for _ in range(2):
     if pos<len(buf) and 0x30<=buf[pos]<=0x37:octal+=bytes([buf[pos]]);pos+=1
    out.append(int(octal,8)&0xFF)
   elif esc in (0x0D,0x0A):
    if esc==0x0D and pos+1<len(buf) and buf[pos+1]==0x0A:pos+=1
    pos+=1
   else:out.append(esc);pos+=1
  elif c==0x28:depth+=1;out.append(c);pos+=1
  elif c==0x29:
   depth-=1
   if depth:out.append(c)
   pos+=1
  else:out.append(c);pos+=1
 return bytes(out),pos
def _decode_bytes(raw,font):
 if raw.startswith(b"\xfe\xff"):return raw[2:].decode("utf-16-be","replace")
 if font and font["cmap"]:
  widths=sorted({len(k) for k in font["cmap"]},reverse=True);out=[];i=0
  while i<len(raw):
   for w in widths:
    key=raw[i:i+w]
    if key in font["cmap"]:out.append(font["cmap"][key]);i+=w;break
   else:i+=1
  return "".join(out)
 if font and font["cid"]:raise PdfError("glyph_ids_without_unicode_map")
 return raw.decode("latin-1","replace")
def _page_text(stream,fonts,notes):
 out=[];pos=0;current=None;current_name=None;pending=None
 def show(raw):
  try:out.append(_decode_bytes(raw,current))
  except PdfError:
   if "glyph_ids_without_unicode_map" not in notes:notes.append("glyph_ids_without_unicode_map")
 while pos<len(stream):
  c=stream[pos]
  if c==0x25:
   nl=stream.find(b"\n",pos);pos=len(stream) if nl<0 else nl+1;continue
  if c==0x28:
   raw,pos=_read_literal(stream,pos);pending=("string",raw);continue
  if c==0x3C and pos+1<len(stream) and stream[pos+1]!=0x3C:
   end=stream.find(b">",pos+1)
   if end<0:break
   try:pending=("string",bytes.fromhex(re.sub(rb"\s",b"",stream[pos+1:end]).decode()))
   except ValueError:pending=None
   pos=end+1;continue
  if c==0x5B:
   start=pos+1;i=pos+1
   while i<len(stream):
    if stream[i]==0x28:_,i=_read_literal(stream,i);continue
    if stream[i]==0x3C and i+1<len(stream) and stream[i+1]!=0x3C:
     end=stream.find(b">",i+1);i=len(stream) if end<0 else end+1;continue
    if stream[i]==0x5D:break
    i+=1
   pending=("array",stream[start:i]);pos=i+1;continue
  m=re.match(rb"\s*(/[^\s\[\]<>/()]+|[A-Za-z'\"*]{1,3})",stream[pos:])
  if not m:pos+=1;continue
  token=m[1];pos+=m.end()
  if token.startswith(b"/"):current_name=token[1:].decode("latin-1")
  elif token==b"Tf":current=fonts.get(current_name)
  elif token==b"Tj":
   if pending and pending[0]=="string":show(pending[1])
   pending=None
  elif token in (b"'",b'"'):
   out.append("\n")
   if pending and pending[0]=="string":show(pending[1])
   pending=None
  elif token==b"TJ":
   if pending and pending[0]=="array":
    for match in re.finditer(rb"\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]*>",pending[1]):
     chunk=match[0]
     if chunk.startswith(b"("):show(_read_literal(chunk,0)[0])
     else:
      try:show(bytes.fromhex(re.sub(rb"\s",b"",chunk[1:-1]).decode()))
      except ValueError:pass
   pending=None
  elif token in (b"Td",b"TD",b"T*",b"Tm",b"ET"):out.append("\n")
 return "".join(out)
def parse_pdf(data,notes,max_pages=MAX_PAGES):
 if not data.startswith(b"%PDF-"):raise PdfError("not_a_pdf")
 if b"/Encrypt" in data[-65536:] or b"/Encrypt" in data[:4096]:raise PdfError("encrypted_pdf_not_supported")
 if b"/ObjStm" in data or b"/XRef" in data:raise PdfError("compressed_object_streams_not_supported")
 objects=_objects(data)
 order=_page_order(objects)
 pages=[num for num,body in objects.items() if re.search(rb"/Type\s*/Page\b",body) and not re.search(rb"/Type\s*/Pages\b",body)]
 if order:pages=[num for num in order if num in objects]
 else:
  if pages:pages.sort();notes.append("page_order_inferred")
 if not pages:raise PdfError("no_pages")
 if len(pages)>max_pages:raise PdfError("too_many_pages")
 blocks=[];empty=0;total=0
 for number,num in enumerate(pages,1):
  body=objects[num];resources=body
  inherited=re.search(rb"/Parent\s+(\d+)\s+\d+\s+R",body)
  if inherited and b"/Font" not in body:resources=body+objects.get(int(inherited[1]),b"")
  fonts=_fonts(objects,resources)
  contents=re.search(rb"/Contents\s*(\[(.*?)\]|(\d+)\s+\d+\s+R)",body,re.DOTALL)
  refs=[]
  if contents:
   if contents[2]:refs=[int(m[1]) for m in re.finditer(rb"(\d+)\s+\d+\s+R",contents[2])]
   else:refs=[int(contents[3])]
  text=""
  for ref in refs:
   if ref not in objects:continue
   try:stream=_stream(objects[ref])
   except PdfError as error:
    if str(error) not in notes:notes.append(str(error))
    continue
   if stream is not None:text+=_page_text(stream,fonts,notes)
  text=text.strip()
  if not text:empty+=1;continue
  total+=len(text)
  if total>MAX_TEXT_BYTES:
   if "text_limit_reached" not in notes:notes.append("text_limit_reached")
   break
  blocks.append(("paragraph",text,{"kind":"page","page":number}))
 if empty:notes.append("some_pages_without_text")
 if not blocks:raise PdfError("no_text_layer")
 return blocks
