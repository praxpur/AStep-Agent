"""P2-C static HTML extraction: document order locators, no script/style text, honest gaps."""
import hashlib
import pytest
from app.text_extract import MAX_BLOCKS,extract_text
def test_title_is_first_heading_and_heading_path_tracks_levels():
 html='<html><head><title>页面标题</title></head><body><h1>第一章</h1><p>正文一。</p><h2>第一节</h2><p>正文二。</p><h3>小点</h3><p>正文三。</p><h2>第二节</h2><p>正文四。</p></body></html>'
 result=extract_text(html.encode(),"html")
 assert result.status=="partial" and result.format=="html" and result.encoding=="utf-8"
 assert result.notes==["line_numbers_not_available"]
 assert [b.kind for b in result.blocks]==["heading","heading","paragraph","heading","paragraph","heading","paragraph","heading","paragraph"]
 assert result.blocks[0].text=="页面标题" and result.blocks[0].locator.heading_path==[]
 assert result.blocks[1].text=="第一章" and result.blocks[1].locator.heading_path==["第一章"]
 assert result.blocks[2].text=="正文一。" and result.blocks[2].locator.heading_path==["第一章"]
 assert result.blocks[3].text=="第一节" and result.blocks[4].text=="正文二。" and result.blocks[4].locator.heading_path==["第一章","第一节"]
 assert result.blocks[5].text=="小点" and result.blocks[6].text=="正文三。" and result.blocks[6].locator.heading_path==["第一章","第一节","小点"]
 assert result.blocks[7].text=="第二节" and result.blocks[8].locator.heading_path==["第一章","第二节"] and result.blocks[8].text=="正文四。"
 assert [b.locator.paragraph for b in result.blocks]==list(range(1,10))
 assert [b.ordinal for b in result.blocks]==list(range(1,10))
 assert all(b.locator.kind=="paragraph" for b in result.blocks)
def test_paragraph_list_and_table_text_are_collected():
 html='<body><p>段落文字 <strong>加粗</strong> 结尾</p><ul><li>第一项</li><li>第二项</li></ul><table><tr><th>表头</th></tr><tr><td>单元格</td></tr></table><blockquote>引用</blockquote><pre>代码块</pre></body>'
 result=extract_text(html.encode(),"html")
 assert [b.text for b in result.blocks]==["段落文字 加粗 结尾","第一项","第二项","表头","单元格","引用","代码块"]
 assert [b.kind for b in result.blocks]==["paragraph"]*7 and result.status=="partial"
def test_script_and_style_are_excluded_and_flagged():
 html='<body><p>可见文字</p><script>window.secret="脚本报文";</script><style>.a{color:red}</style><noscript>备用文字</noscript></body>'
 result=extract_text(html.encode(),"html")
 assert result.status=="partial" and "scripts_styles_excluded" in result.notes
 assert "line_numbers_not_available" in result.notes
 assert [b.text for b in result.blocks]==["可见文字"]
 assert not any("脚本报文" in b.text or "color:red" in b.text or "备用文字" in b.text for b in result.blocks)
def test_images_are_flagged_not_extracted():
 result=extract_text('<body><p>图注</p><img src="a.png" alt="示意图"></body>'.encode(),"html")
 assert result.status=="partial" and "images_not_extracted" in result.notes
 assert [b.text for b in result.blocks]==["图注"]
def test_line_numbers_are_never_fabricated():
 result=extract_text(b"<html><body><p>only</p></body></html>","html")
 assert "line_numbers_not_available" in result.notes
 assert all(b.locator.start is None and b.locator.end is None for b in result.blocks)
def test_utf8_bom_is_reported():
 result=extract_text('\ufeff<body><p>带 BOM</p></body>'.encode("utf-8"),"html")
 assert result.encoding=="utf-8-bom" and [b.text for b in result.blocks]==["带 BOM"]
def test_block_limit_is_reported_without_silent_truncation():
 html="<body>"+"".join(f"<p>段落 {index}</p>" for index in range(1,MAX_BLOCKS+20))+"</body>"
 result=extract_text(html.encode(),"html")
 assert len(result.blocks)==MAX_BLOCKS and result.status=="partial" and "block_limit_reached" in result.notes
 assert result.blocks[0].text=="段落 1" and result.blocks[-1].text==f"段落 {MAX_BLOCKS}"
def test_content_hash_matches_text():
 result=extract_text(b"<body><h1>T</h1><p>body</p></body>","html")
 assert all(b.content_hash==hashlib.sha256(b.text.encode()).hexdigest() for b in result.blocks)
def test_html_without_markup_or_with_binary_is_refused():
 assert extract_text(b"plain text without tags","html").status=="unsupported"
 assert extract_text(b"<p>bad\x00byte</p>","html").status=="unsupported"
 assert extract_text(b"<p>\xff</p>","html").status=="unsupported"
def test_html_without_visible_text_is_partial_not_invented():
 result=extract_text(b"<body><script>var a=1;</script></body>","html")
 assert result.status=="partial" and result.blocks==[] and "no_text_content" in result.notes
