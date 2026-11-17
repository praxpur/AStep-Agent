"""P2-C PDF text-layer extraction: real page locators, honest refusals, no OCR or rendering."""
import hashlib,zlib
import pytest
from app.text_extract import extract_text
def build(objects,trailer_extra=b""):
 out=bytearray(b"%PDF-1.4\n");offsets={}
 for num,body in objects:
  offsets[num]=len(out);out+=f"{num} 0 obj\n".encode()+body+b"\nendobj\n"
 xref=len(out);size=max(offsets)+1
 out+=f"xref\n0 {size}\n".encode()+b"0000000000 65535 f \n"
 for num in range(1,size):out+=f"{offsets.get(num,0):010d} 00000 n \n".encode()
 out+=f"trailer\n<< /Size {size} /Root 1 0 R ".encode()+trailer_extra+b">>\nstartxref\n"+str(xref).encode()+b"\n%%EOF\n"
 return bytes(out)
def stream(content,dictionary=b""):
 return b"<< "+dictionary+b" /Length "+str(len(content)).encode()+b" >>\nstream\n"+content+b"\nendstream"
def font_body(subtype=b"/Type1",extra=b""):return b"<< /Type /Font /Subtype "+subtype+b" /BaseFont /Helvetica "+extra+b">>"
def page(content_ref,resources=b"<< /Font << /F1 5 0 R >> >>"):return b"<< /Type /Page /Parent 2 0 R /Resources "+resources+b" /Contents "+content_ref+b" >>"
def pages(kids):return b"<< /Type /Pages /Kids ["+kids+b"] /Count "+str(len(kids.split(b" 0 R"))-1).encode()+b" >>"
CATALOG=b"<< /Type /Catalog /Pages 2 0 R >>"
def test_single_page_literal_string_has_real_page_locator():
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,page(b"6 0 R")),(5,font_body()),(6,stream(b"BT /F1 12 Tf 72 720 Td (Hello PDF) Tj ET"))])
 result=extract_text(data,"pdf")
 assert result.status=="ready" and result.format=="pdf" and result.notes==[]
 assert [b.text for b in result.blocks]==["Hello PDF"] and result.blocks[0].kind=="paragraph"
 assert result.blocks[0].locator.kind=="page" and result.blocks[0].locator.page==1
 assert result.blocks[0].ordinal==1 and result.blocks[0].content_hash==hashlib.sha256(b"Hello PDF").hexdigest()
def test_two_pages_follow_kids_order_with_flate_streams():
 first=zlib.compress(b"BT /F1 12 Tf 72 720 Td (First page) Tj ET");second=zlib.compress(b"BT /F1 12 Tf 72 720 Td (Second page) Tj ET")
 data=build([(1,CATALOG),(2,pages(b"4 0 R 3 0 R")),(3,page(b"7 0 R")),(4,page(b"6 0 R")),(5,font_body()),(6,stream(first,b"/Filter /FlateDecode ")),(7,stream(second,b"/Filter /FlateDecode "))])
 result=extract_text(data,"pdf")
 assert [b.text for b in result.blocks]==["First page","Second page"] and [b.locator.page for b in result.blocks]==[1,2]
 assert [b.ordinal for b in result.blocks]==[1,2] and result.status=="ready"
CMAP=b"""/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
1 begincodespacerange
<0000> <FFFF>
endcodespacerange
2 beginbfchar
<0001> <4E2D>
<0002> <6587>
endbfchar
endcmap
end
end
"""
def test_type0_font_with_tounicode_bfchar_maps_chinese():
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,page(b"6 0 R",b"<< /Font << /F1 5 0 R >> >>")),(5,font_body(b"/Type0",b"/Encoding /Identity-H /ToUnicode 7 0 R ")),(6,stream(b"BT /F1 12 Tf 72 720 Td <00010002> Tj ET")),(7,stream(CMAP))])
 result=extract_text(data,"pdf")
 assert result.status=="ready" and [b.text for b in result.blocks]==["中文"]
def test_bfrange_cmap_maps_sequential_chinese():
 cmap=b"begincmap\n1 beginbfrange\n<0001> <0003> <4E00>\nendbfrange\nendcmap\n"
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,page(b"6 0 R")),(5,font_body(b"/Type0",b"/ToUnicode 7 0 R ")),(6,stream(b"BT /F1 12 Tf 72 720 Td <000100020003> Tj ET")),(7,stream(cmap))])
 result=extract_text(data,"pdf")
 assert [b.text for b in result.blocks]==["一丁丂"] and result.status=="ready"
def test_encrypted_pdf_is_refused():
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,page(b"6 0 R")),(5,font_body()),(6,stream(b"BT /F1 12 Tf 72 720 Td (Secret) Tj ET"))],b"/Encrypt 9 0 R ")
 result=extract_text(data,"pdf")
 assert result.status=="unsupported" and result.notes==["encrypted_pdf_not_supported"] and result.blocks==[]
def test_object_streams_are_refused_instead_of_guessed():
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,page(b"6 0 R")),(5,font_body()),(6,stream(b"BT /F1 12 Tf 72 720 Td (Text) Tj ET")),(8,b"<< /Type /ObjStm /N 1 /First 0 >>")])
 result=extract_text(data,"pdf")
 assert result.status=="unsupported" and result.notes==["compressed_object_streams_not_supported"]
def test_page_without_text_layer_is_not_fabricated():
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,b"<< /Type /Page /Parent 2 0 R /Resources << >> >>")])
 result=extract_text(data,"pdf")
 assert result.status=="unsupported" and result.notes==["no_text_layer"] and result.blocks==[]
def test_unsupported_filter_marks_partial_and_keeps_text_pages():
 jpeg=b"\xff\xd8\xff\xe0fake-jpeg-bytes"
 data=build([(1,CATALOG),(2,pages(b"3 0 R 4 0 R")),(3,page(b"6 0 R")),(4,page(b"8 0 R")),(5,font_body()),(6,stream(b"BT /F1 12 Tf 72 720 Td (Readable page) Tj ET")),(8,stream(jpeg,b"/Filter /DCTDecode "))])
 result=extract_text(data,"pdf")
 assert result.status=="partial" and "unsupported_filter" in result.notes
 assert [b.text for b in result.blocks]==["Readable page"] and result.blocks[0].locator.page==1
def test_missing_header_is_not_a_pdf():
 result=extract_text(b"this is not a pdf at all","pdf")
 assert result.status=="unsupported" and result.notes==["not_a_pdf"]
def test_size_limit_is_reported_before_parsing():
 result=extract_text(b"%PDF-1.4"+b"0"*(25*1024*1024),"pdf")
 assert result.status=="unsupported" and result.notes==["pdf_exceeds_25mib"]
def test_glyph_ids_without_unicode_map_are_not_guessed():
 data=build([(1,CATALOG),(2,pages(b"3 0 R")),(3,page(b"6 0 R")),(5,font_body(b"/Type0",b"/Encoding /Identity-H ")),(6,stream(b"BT /F1 12 Tf 72 720 Td <00010002> Tj ET"))])
 result=extract_text(data,"pdf")
 assert result.status=="unsupported" and result.notes==["no_text_layer"]
