"""P2-C static HTML extraction via html5lib. Scripts/styles are never executed or included."""
import html5lib
BLOCK={"p","li","td","th","pre","blockquote","figcaption","summary","h1","h2","h3","h4","h5","h6"}
HEADING_LEVEL={name:index+1 for index,name in enumerate(["h1","h2","h3","h4","h5","h6"])}
SKIP={"script","style","template","noscript"}
def _short(value):return value[:200]
def _inline_text(element):
 parts=[]
 def walk(node):
  if not isinstance(node.tag,str) or node.tag in SKIP:return
  if node.text:parts.append(node.text)
  for child in node:
   if isinstance(child.tag,str) and child.tag in BLOCK:parts.append(" ")
   walk(child)
   if child.tail:parts.append(child.tail)
 walk(element)
 return " ".join("".join(parts).split())
def parse_html(text,notes,max_blocks):
 """Returns list of (kind,text,locator_dict). Locator uses document order, never fake line numbers."""
 document=html5lib.parse(text,treebuilder="etree",namespaceHTMLElements=False)
 blocks=[];headings=[];ordinal=0;flagged=set()
 def flag(name):
  if name not in flagged:flagged.add(name);notes.append(name)
 def path():return [_short(title) for level,title in headings]
 def walk(element):
  nonlocal ordinal
  tag=element.tag if isinstance(element.tag,str) else ""
  if tag in SKIP:
   if tag in {"script","style"}:flag("scripts_styles_excluded")
   return
  if tag in ("img","video","audio","picture","svg","canvas"):flag("images_not_extracted")
  if tag in ("iframe","object","embed"):flag("embedded_content_not_extracted")
  if tag=="form":flag("forms_not_extracted")
  if tag=="title":
   content=_inline_text(element)
   if content and len(blocks)<max_blocks:
    ordinal+=1;blocks.append(("heading",content,{"kind":"paragraph","paragraph":ordinal,"heading_path":[]}))
   return
  if tag in BLOCK:
   content=_inline_text(element)
   if content:
    if len(blocks)>=max_blocks:
     flag("block_limit_reached");return
    ordinal+=1
    if tag in HEADING_LEVEL:
     level=HEADING_LEVEL[tag]
     while headings and headings[-1][0]>=level:headings.pop()
     headings.append((level,content))
     blocks.append(("heading",content,{"kind":"paragraph","paragraph":ordinal,"heading_path":path()}))
    else:blocks.append(("paragraph",content,{"kind":"paragraph","paragraph":ordinal,"heading_path":path()}))
   return
  for child in element:walk(child)
 walk(document)
 if not blocks:notes.append("no_text_content")
 notes.append("line_numbers_not_available")
 return blocks
