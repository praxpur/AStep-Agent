"""P2-D retrieval evaluation. All text is maintainer-authored fixture data, not textbook content."""
import hashlib,importlib.util,json
from pathlib import Path
import pytest
from app.workspace import Workspace
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fixture_builder",ROOT/"scripts/create-course-fixture.py");builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
LABEL="人工夹具，非教材正文"
COLOR=["颜色是最直观的视觉属性，color 属性用来设置文字颜色。","背景颜色由 background-color 声明，可覆盖整个盒子区域。","边框颜色使用 border-color 设置，可与边框宽度配合。","线性渐变用 linear-gradient 函数生成，从一种颜色过渡到另一种。","盒阴影通过 box-shadow 添加，阴影可以带模糊与扩散半径。","opacity 属性控制元素的透明度，取值为零到一之间。","border-radius 用来设置圆角，四个角可以分别指定。","CSS 变量以双横线声明，例如 --main-color 便于统一修改。","color 具有继承性，子元素默认沿用父元素的文字颜色。","长度单位常用像素 px 与相对单位 em，选择取决于场景。","十六进制色值以井号开头，例如 #336699 表示一种蓝色。","文字与背景的对比度影响可读性，对比不足会增加阅读负担。","主题色应保持一致，按钮与链接使用同一套主色。","混合模式 mix-blend-mode 可以让两层颜色按规则叠加。"]
SELECTOR=["类选择器以点号开头，通过 class 属性选择元素。","标签选择器直接写元素名，例如段落标签会选中所有段落。","鼠标悬停时触发的状态称为伪类，常用 hover 表示。","伪元素以双冒号书写，before 可以在元素前插入装饰内容。","当多条规则冲突时，优先级决定最终生效的声明。","后代选择器用空格连接，表示某元素内部的匹配元素。","属性选择器用方括号匹配属性值，适合表单控件。","星号是通配选择器，会匹配页面上的所有元素。","多个选择器可以用逗号分组，共享同一组声明。","层叠规则规定来源、优先级与顺序共同决定结果。","大于号表示子选择器，只匹配直接子元素。","加号表示相邻兄弟选择器，只匹配紧随其后的一个兄弟。","感叹号加 important 会提高权重，但应谨慎使用。"]
LAYOUT=["盒模型由内容、内边距、边框与外边距四层组成。","margin 是外边距，用来推开相邻元素之间的距离。","padding 是内边距，决定内容与边框之间的留白。","display 设为 grid 时启用网格布局，按行列划分区域。","flex 弹性布局适合一维排列，主轴方向可以调整。","position 设为 absolute 可以相对定位祖先进行绝对定位。","float 浮动会让元素靠向一侧，文字环绕其周围。","clear 属性用于清除浮动，避免后续元素被挤压。","响应式设计要求页面在不同宽度下都保持可用。","媒体查询用 at 规则 media 编写，按屏幕宽度切换样式。","overflow 控制溢出内容的处理方式，可以滚动或隐藏。","视口单位 vw 与 vh 相对视口尺寸计算长度。","text-align 设置文本对齐方式，常用居中或两端对齐。"]
QUERIES=[("颜色","颜色"),("背景颜色","背景颜色"),("边框颜色","边框颜色"),("线性渐变","线性渐变"),("盒阴影","盒阴影"),("透明度","透明度"),("圆角","圆角"),("CSS变量","变量"),("继承性","继承性"),("长度单位","长度单位"),("十六进制色值","十六进制色值"),("对比度","对比度"),("主题色","主题色"),("混合模式","混合模式"),("类选择器","类选择器"),("标签选择器","标签选择器"),("伪类","伪类"),("伪元素","伪元素"),("优先级","优先级"),("后代选择器","后代选择器"),("属性选择器","属性选择器"),("通配选择器","通配选择器"),("逗号分组","逗号分组"),("层叠规则","层叠规则"),("子选择器","子选择器"),("相邻兄弟","相邻兄弟"),("权重","权重"),("盒模型","盒模型"),("外边距","外边距"),("内边距","内边距"),("网格布局","网格布局"),("弹性布局","弹性布局"),("绝对定位","绝对定位"),("浮动","浮动"),("清除浮动","清除浮动"),("响应式设计","响应式设计"),("媒体查询","媒体查询"),("溢出","溢出"),("视口单位","视口单位"),("文本对齐","文本对齐")]
IRRELEVANT=["量子纠缠","核聚变反应","唐诗宋词","光合作用","恐龙化石","交响乐团","天气预报","马拉松训练","咖啡烘焙","股票期权"]
COURSE={"course_id":"frontend.fixture","course_version":"0.0.1-test"}
def refresh(package):
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"));manifest["file_hashes"]={p.relative_to(package).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in package.rglob("*") if p.is_file() and p!=file};file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
def test_search_quality_on_fixture_text(tmp_path):
 package=builder.build_fixture(tmp_path/"package");sources=[]
 for name,title,paragraphs in [("colors","人工颜色讲义",COLOR),("selectors","人工选择器讲义",SELECTOR),("layout","人工布局讲义",LAYOUT)]:
  path=f"sources/eval-{name}.md";(package/path).write_text("# "+title+"\n\n"+"\n\n".join(paragraphs)+"\n",encoding="utf-8");sources.append({"id":f"fixture.eval-{name}","title":title,"format":"markdown","path":path,"material_state":"available","origin":"maintainer_fixture","license_note":"maintainer-written test data"})
 file=package/"manifest.json";manifest=json.loads(file.read_text(encoding="utf-8"));manifest["sources"]+=sources;file.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
 unit=package/"knowledge/fixture.unit01.json";data=json.loads(unit.read_text(encoding="utf-8"))
 data.update(material_state="available",source_refs=[{"source_id":source["id"],"locator":{"kind":"lines","start":1,"end":3}} for source in sources]);unit.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 refresh(package)
 work=Workspace(tmp_path/"data","course-host")
 try:
  work.dispatch("course.import",{"_authorized_path":str(package),"_host_nonce":"course-host"})
  for source in sources:work.dispatch("knowledge.extract",{**COURSE,"source_id":source["id"]})
  indexed=work.dispatch("knowledge.index",COURSE)
  hits=[];misses=[]
  for text,needle in QUERIES:
   results=work.dispatch("knowledge.query",{**COURSE,"query":text,"limit":5})["results"]
   hit=any(needle in item["snippet"] or needle in item["title"] for item in results)
   (hits if hit else misses).append(text)
  empty=[];leaked=[]
  for text in IRRELEVANT:
   results=work.dispatch("knowledge.query",{**COURSE,"query":text,"limit":5})["results"]
   (empty if not results else leaked).append(text)
  rate=len(hits)/len(QUERIES)
  artifact={"label":LABEL,"note":"评测文本为人工编写的夹具数据，不是教材正文；仅用于验证检索链路。","index":{key:indexed[key] for key in ["indexed_chunks","indexed_units","extracted_sources","pending_sources","index_version"]},"queries":len(QUERIES),"relevant_hits":len(hits),"relevant_misses":misses,"hit_rate_top5":round(rate,3),"irrelevant_queries":len(IRRELEVANT),"irrelevant_empty":len(empty),"irrelevant_leaked":leaked}
  target=ROOT/"artifacts"/"reports";target.mkdir(parents=True,exist_ok=True);(target/"p2d-eval.json").write_text(json.dumps(artifact,ensure_ascii=False,indent=2),encoding="utf-8")
  assert rate>=0.9,f"top5 命中率不足：{misses}"
  assert not leaked,f"无关查询返回了结果：{leaked}"
 finally:work.close()
