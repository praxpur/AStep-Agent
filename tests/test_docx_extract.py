"""P2-B2 DOCX extraction: real paragraph/table locations, no DTD, no rendering, no guessed page numbers."""
import io,zipfile
import pytest
from app.text_extract import extract_text,EXTRACTOR_VERSION
def make_docx(document_xml,styles_xml=None,extra=None):
 buffer=io.BytesIO()
 with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
  archive.writestr("[Content_Types].xml",'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
  archive.writestr("word/document.xml",document_xml)
  if styles_xml is not None:archive.writestr("word/styles.xml",styles_xml)
  for name,data in (extra or {}).items():archive.writestr(name,data)
 return buffer.getvalue()
NS='xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
def para(text,style=None,deleted=None,image=False,numbered=False):
 ppr=""
 if style or numbered:
  inner=(f'<w:pStyle w:val="{style}"/>' if style else "")+('<w:numPr><w:ilvl w:val="0"/><w:numId w:val="7"/></w:numPr>' if numbered else "")
  ppr=f"<w:pPr>{inner}</w:pPr>"
 runs=f"<w:r><w:t>{text}</w:t></w:r>" if text else ""
 if deleted:runs+=f'<w:del><w:r><w:delText>{deleted}</w:delText></w:r></w:del>'
 if image:runs+='<w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"/></w:drawing></w:r>'
 return f"<w:p>{ppr}{runs}</w:p>"
def doc(*children):return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {NS}><w:body>{"".join(children)}</w:body></w:document>'
STYLES=f'<?xml version="1.0"?><w:styles {NS}><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style><w:style w:type="paragraph" w:styleId="H2CN"><w:name w:val="标题 2"/></w:style></w:styles>'
def test_paragraphs_and_headings_have_real_indices():
 data=make_docx(doc(para("第一章 标题","Heading1"),para("第一段正文。"),para("二级标题","H2CN"),para("第二段正文。")),STYLES)
 result=extract_text(data,"docx")
 assert result.status=="ready" and result.format=="docx" and result.extractor_version==EXTRACTOR_VERSION
 kinds=[b.kind for b in result.blocks];assert kinds==["heading","paragraph","heading","paragraph"]
 assert [b.locator.paragraph for b in result.blocks]==[1,2,3,4]
 assert all(b.locator.kind=="paragraph" for b in result.blocks)
 assert result.blocks[1].text=="第一段正文。"
def test_tables_report_cell_coordinates():
 table='<w:tbl><w:tr><w:tc><w:p><w:r><w:t>单元格一</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>单元格二</w:t></w:r></w:p></w:tc></w:tr><w:tr><w:tc><w:p><w:r><w:t>第二行</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
 result=extract_text(make_docx(doc(para("前文"),table)),"docx")
 cells=[b for b in result.blocks if b.locator.kind=="table_cell"]
 assert [(c.locator.table,c.locator.row,c.locator.column) for c in cells]==[(1,1,1),(1,1,2),(1,2,1)]
 assert cells[0].text=="单元格一" and result.blocks[0].locator.paragraph==1
def test_deleted_text_is_excluded_and_insertions_kept():
 data=make_docx(doc(para("保留文字",deleted="删除的旧文")))
 result=extract_text(data,"docx");assert result.blocks[0].text=="保留文字" and "删除的旧文" not in result.blocks[0].text
def test_images_and_lists_mark_partial():
 data=make_docx(doc(para("带图段落",image=True),para("列表项",numbered=True)),extra={"word/header1.xml":'<?xml version="1.0"?><w:hdr '+NS+"/>","word/footer1.xml":'<?xml version="1.0"?><w:ftr '+NS+"/>"})
 result=extract_text(data,"docx")
 assert result.status=="partial" and {"images_not_extracted","list_numbering_not_resolved","headers_footers_not_extracted"}<=set(result.notes)
def test_empty_body_is_honest():
 result=extract_text(make_docx(doc("")),"docx")
 assert result.status=="partial" and result.blocks==[] and "no_text_content" in result.notes
@pytest.mark.parametrize("data",["not a zip".encode(),make_docx('<?xml version="1.0"?><!DOCTYPE w:document [<!ENTITY boom "boom">]><w:document '+NS+'><w:body><w:p><w:r><w:t>&boom;</w:t></w:r></w:p></w:body></w:document>')])
def test_invalid_and_dtd_docx_rejected(data):
 result=extract_text(data,"docx");assert result.status=="unsupported" and result.blocks==[]
def test_missing_document_xml_rejected():
 buffer=io.BytesIO()
 with zipfile.ZipFile(buffer,"w") as archive:archive.writestr("word/other.xml","<x/>")
 result=extract_text(buffer.getvalue(),"docx")
 assert result.status=="unsupported" and "missing_document_xml" in result.notes
def test_unsafe_entry_names_rejected():
 buffer=io.BytesIO()
 with zipfile.ZipFile(buffer,"w") as archive:archive.writestr("../evil.xml","<x/>");archive.writestr("word/document.xml",doc(para("x")))
 result=extract_text(buffer.getvalue(),"docx");assert result.status=="unsupported" and "unsafe_entry_name" in result.notes
def test_direct_outline_level_detects_heading():
 data=make_docx(doc('<w:p><w:pPr><w:outlineLvl w:val="1"/></w:pPr><w:r><w:t>直接大纲级别</w:t></w:r></w:p>'))
 result=extract_text(data,"docx");assert result.blocks[0].kind=="heading"
