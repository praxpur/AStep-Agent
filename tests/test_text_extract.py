import hashlib
import pytest
from app.text_extract import extract_text

def test_txt_keeps_real_line_positions_and_unicode():
 data='第一行中文\r\n第二行\r\n\r\n下一段\r\n'.encode();result=extract_text(data,"txt")
 assert result.status=="ready" and result.source_hash==hashlib.sha256(data).hexdigest()
 assert result.blocks[0].text=='第一行中文\r\n第二行\r\n' and result.blocks[0].locator.start==1 and result.blocks[0].locator.end==2
 assert result.blocks[1].locator.start==4 and result.blocks[1].text=='下一段\r\n'
def test_markdown_heading_path_and_fence_are_preserved():
 code='```javascript\n# 这不是标题\nconst text = "中文";\n```\n';text='# 第一章\n\n## 小节\n\n正文。\n\n'+code+'\n段落。\n'
 result=extract_text(text.encode(),"markdown");blocks=result.blocks
 assert result.status=="ready" and [b.kind for b in blocks]==['heading','heading','paragraph','code','paragraph']
 assert blocks[3].text==code and blocks[3].locator.heading_path==['第一章','小节'] and blocks[3].locator.start==7 and blocks[3].locator.end==10
 assert blocks[-1].locator.start==12
 assert all(b.content_hash==hashlib.sha256(b.text.encode()).hexdigest() for b in blocks)
def test_unclosed_code_is_not_silently_cut():
 result=extract_text(b'# Title\n```\nline 1\nline 2',"markdown")
 assert result.status=="partial" and 'unclosed_code_fence' in result.notes and result.blocks[-1].text=='```\nline 1\nline 2'
def test_setext_and_indented_code():
 result=extract_text('一级标题\n===\n\n    a = 1\n    b = 2\n\n## 二级\n'.encode(),"markdown")
 assert result.blocks[0].kind=="heading" and result.blocks[0].locator.end==2
 assert result.blocks[1].kind=="code" and '    a = 1\n    b = 2\n' in result.blocks[1].text
 assert result.blocks[-1].locator.heading_path==['一级标题','二级']
def test_images_mark_partial_and_urls_are_only_data():
 result=extract_text(b'# Image\n![alt](http://127.0.0.1/metadata)\n',"markdown")
 assert result.status=="partial" and result.notes==['images_not_extracted'] and '127.0.0.1' in result.blocks[-1].text
@pytest.mark.parametrize('data,label',[(b'\xef\xbb\xbfhello\n','utf-8-bom'),('中文\n'.encode('utf-16'),'utf-16-bom')])
def test_explicit_bom_encodings(data,label):assert extract_text(data,'txt').encoding==label
@pytest.mark.parametrize('data',[b'\xffbad',b'has\x00binary'])
def test_invalid_encoding_and_binary_are_not_guessed(data):assert extract_text(data,'txt').status=='unsupported'
def test_empty_and_deferred_formats_are_honest():
 assert extract_text(b'','txt').status=='partial'
 for format in ['docx','pdf','html']:assert extract_text(b'any bytes',format).status=='unsupported'
def test_large_code_is_not_split():
 code='```\n'+'x'*100000+'\n```\n';result=extract_text(code.encode(),'markdown')
 assert result.blocks[0].text==code and len(result.blocks)==1
