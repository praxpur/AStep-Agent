"""P2-D retrieval evaluation. All text is maintainer-authored fixture data, not textbook content."""
import hashlib,importlib.util,json
from pathlib import Path
import pytest
from app.workspace import Workspace
ROOT=Path(__file__).resolve().parents[1]
REPORTS = ROOT.parent / "monitor" / "reports" / "desktop-runs"
if not (ROOT.parent / "monitor" / "server.py").is_file():
    REPORTS = ROOT / "artifacts" / "reports"
spec=importlib.util.spec_from_file_location("fixture_builder",ROOT/"scripts/create-course-fixture.py");builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
LABEL="人工夹具，非教材正文"
COLOR=["颜色是最直观的视觉属性，color 属性用来设置文字颜色。","背景颜色由 background-color 声明，可覆盖整个盒子区域。","边框颜色使用 border-color 设置，可与边框宽度配合。","线性渐变用 linear-gradient 函数生成，从一种颜色过渡到另一种。","盒阴影通过 box-shadow 添加，阴影可以带模糊与扩散半径。","opacity 属性控制元素的透明度，取值为零到一之间。","border-radius 用来设置圆角，四个角可以分别指定。","CSS 变量以双横线声明，例如 --main-color 便于统一修改。","color 具有继承性，子元素默认沿用父元素的文字颜色。","长度单位常用像素 px 与相对单位 em，选择取决于场景。","十六进制色值以井号开头，例如 #336699 表示一种蓝色。","文字与背景的对比度影响可读性，对比不足会增加阅读负担。","主题色应保持一致，按钮与链接使用同一套主色。","混合模式 mix-blend-mode 可以让两层颜色按规则叠加。"]
SELECTOR=["类选择器以点号开头，通过 class 属性选择元素。","标签选择器直接写元素名，例如段落标签会选中所有段落。","鼠标悬停时触发的状态称为伪类，常用 hover 表示。","伪元素以双冒号书写，before 可以在元素前插入装饰内容。","当多条规则冲突时，优先级决定最终生效的声明。","后代选择器用空格连接，表示某元素内部的匹配元素。","属性选择器用方括号匹配属性值，适合表单控件。","星号是通配选择器，会匹配页面上的所有元素。","多个选择器可以用逗号分组，共享同一组声明。","层叠规则规定来源、优先级与顺序共同决定结果。","大于号表示子选择器，只匹配直接子元素。","加号表示相邻兄弟选择器，只匹配紧随其后的一个兄弟。","感叹号加 important 会提高权重，但应谨慎使用。"]
LAYOUT=["盒模型由内容、内边距、边框与外边距四层组成。","margin 是外边距，用来推开相邻元素之间的距离。","padding 是内边距，决定内容与边框之间的留白。","display 设为 grid 时启用网格布局，按行列划分区域。","flex 弹性布局适合一维排列，主轴方向可以调整。","position 设为 absolute 可以相对定位祖先进行绝对定位。","float 浮动会让元素靠向一侧，文字环绕其周围。","clear 属性用于清除浮动，避免后续元素被挤压。","响应式设计要求页面在不同宽度下都保持可用。","媒体查询用 at 规则 media 编写，按屏幕宽度切换样式。","overflow 控制溢出内容的处理方式，可以滚动或隐藏。","视口单位 vw 与 vh 相对视口尺寸计算长度。","text-align 设置文本对齐方式，常用居中或两端对齐。"]
QUERIES=[("颜色","颜色"),("背景颜色","背景颜色"),("边框颜色","边框颜色"),("线性渐变","线性渐变"),("盒阴影","盒阴影"),("透明度","透明度"),("圆角","圆角"),("CSS变量","变量"),("继承性","继承性"),("长度单位","长度单位"),("十六进制色值","十六进制色值"),("对比度","对比度"),("主题色","主题色"),("混合模式","混合模式"),("类选择器","类选择器"),("标签选择器","标签选择器"),("伪类","伪类"),("伪元素","伪元素"),("优先级","优先级"),("后代选择器","后代选择器"),("属性选择器","属性选择器"),("通配选择器","通配选择器"),("逗号分组","逗号分组"),("层叠规则","层叠规则"),("子选择器","子选择器"),("相邻兄弟","相邻兄弟"),("权重","权重"),("盒模型","盒模型"),("外边距","外边距"),("内边距","内边距"),("网格布局","网格布局"),("弹性布局","弹性布局"),("绝对定位","绝对定位"),("浮动","浮动"),("清除浮动","清除浮动"),("响应式设计","响应式设计"),("媒体查询","媒体查询"),("溢出","溢出"),("视口单位","视口单位"),("文本对齐","文本对齐")]
IRRELEVANT=["量子纠缠","核聚变反应","唐诗宋词","光合作用","恐龙化石","交响乐团","天气预报","马拉松训练","咖啡烘焙","股票期权"]
# 学生口语化提问 → 期望命中的章节（内置课程包 ch01–ch10；ch03–ch10 走内置教学提要，ch01–ch02 走教材正文）
COLLOQUIAL_QUERIES=[
 # —— 原有 21 组（ch03–ch10 内置教学提要），逐字保留 ——
 ("怎么让盒子居中","ch04"),("两个卡片并排放","ch04"),("怎么让图片靠右","ch04"),("怎么统计作品数量","ch06"),("怎么写一个函数","ch06"),("怎么读取元素里的文字","ch07"),("怎么动态添加一条列表","ch07"),("点击按钮换文字","ch08"),("怎么记住用户的选择","ch08"),("本地保存数据","ch08"),("手机屏幕自适应怎么写","ch09"),("宽度变了怎么换布局","ch09"),("怎么让按钮慢慢变透明","ch05"),("keyframes 关键帧动画","ch05"),("怎么给图片加阴影","ch03"),("字体颜色怎么改","ch03"),("怎么去掉默认的边距","ch03"),("发布前要检查什么","ch10"),("flex 弹性布局","ch04"),("localStorage 本地存储","ch08"),("@media 媒体查询","ch09"),
 # —— ch01 教材正文 ——
 ("网页由哪些部分组成","ch01"),("一个网页由什么组成","ch01"),("网页里都能放哪些东西","ch01"),("html css javascript 各管什么","ch01"),("网址里的 http 和 https 差在哪","ch01"),("域名和 ip 是什么关系","ch01"),("react vue angular 都是啥","ch01"),("vscode 记事本 哪个好","ch01"),("浏览器 f12 能看什么","ch01"),("git 怎么提交代码","ch01"),("git init 和 add 区别","ch01"),("写提示词要说清楚哪几件事","ch01"),
 # —— ch02 教材正文 ——
 ("表格怎么写","ch02"),("表单怎么加输入框","ch02"),("图片写不出来怎么办","ch02"),("双标签和单标签怎么分","ch02"),("doctype 是干嘛的","ch02"),("meta charset 怎么写才不乱码","ch02"),("div 和 span 区别是啥","ch02"),("class 能写多个吗","ch02"),("语义化标签怎么选","ch02"),("视频标签怎么写","ch02"),("表格表头怎么和单元格关联","ch02"),("input required 怎么用","ch02"),("label for 怎么绑定","ch02"),("网页标题怎么写","ch02"),("图片的相对路径怎么写","ch02"),("表单分组 fieldset 怎么用","ch02"),
 # —— ch03 视觉设计 ——
 ("文字颜色怎么改","ch03"),("边框和列表样式怎么写","ch03"),("行高和字间距怎么调","ch03"),("怎么让文字继承父元素的颜色","ch03"),
 # —— ch04 盒模型与布局 ——
 ("flex 和 grid 该用哪个","ch04"),("浮动塌陷了怎么办","ch04"),("盒模型里的 content 和 padding 是啥","ch04"),("横向滚动条怎么去掉","ch04"),
 # —— ch05 动效与特效 ——
 ("hover 的时候怎么平滑过渡","ch05"),("怎么让图片变灰","ch05"),("transition 和 animation 有啥区别","ch05"),("怎么让元素旋转缩放","ch05"),
 # —— ch06 程序逻辑 ——
 ("变量该用 let 还是 const","ch06"),("怎么从数组里找出符合条件的","ch06"),("if else 判断怎么写","ch06"),("map filter 这两个方法咋用","ch06"),
 # —— ch07 DOM 操控 ——
 ("怎么删掉一个节点","ch07"),("怎么改元素的 class 名","ch07"),("怎么拿到某个元素的文字内容","ch07"),("怎么用选择器找到那个按钮","ch07"),
 # —— ch08 事件与交互 ——
 ("事件监听怎么加","ch08"),("怎么让弹出的提示对读屏也友好","ch08"),("点一下按钮就弹窗 怎么写","ch08"),("数据变了界面怎么跟着变","ch08"),
 # —— ch09 响应式适配 ——
 ("Bootstrap 栅格怎么用","ch09"),("断点应该怎么定","ch09"),("图片怎么跟着屏幕缩放","ch09"),("meta viewport 怎么写","ch09"),
 # —— ch10 整合发布 ——
 ("怎么规划网站栏目","ch10"),("素材版权要注意什么","ch10"),("提交信息怎么写","ch10"),("多个页面怎么保持导航一样","ch10"),
]
BUILTIN_COURSE_ID="frontend.builtin"
# 内置课程包含教材正文，通用双字词（如“作用”）会真实命中，因此无关查询需避开教材语料
BUILTIN_IRRELEVANT=["量子纠缠","核聚变","恐龙化石","交响乐团","天气预报","马拉松训练","咖啡烘焙","股票期权","半导体芯片","航天飞机","篮球战术板","做红烧肉","买车保险","旅游签证","麻将听牌","剪头发教程"]
COURSE={"course_id":"frontend.fixture","course_version":"0.0.1-test"}
# 首位精度阈值：第一条结果所属章节 == 期望章节的比例下限
FIRST_POSITION_RATE_FLOOR=0.8
# 前 5 条命中阈值：期望章节出现在前 5 条结果中的比例下限
TOP5_HIT_RATE_FLOOR=0.9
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
  target=REPORTS;target.mkdir(parents=True,exist_ok=True);(target/"p2d-eval.json").write_text(json.dumps(artifact,ensure_ascii=False,indent=2),encoding="utf-8")
  assert rate>=0.9,f"top5 命中率不足：{misses}"
  assert not leaked,f"无关查询返回了结果：{leaked}"
 finally:work.close()

def test_builtin_curriculum_colloquial_retrieval_hits_expected_chapter(tmp_path):
 from app.curriculum import ensure_builtin_curriculum
 work=Workspace(tmp_path/"data","course-host")
 try:
  info=ensure_builtin_curriculum(work)
  version=info["course_version"]
  detail=work.courses.get({"course_id":BUILTIN_COURSE_ID,"course_version":version})
  # 期望章节判定只依据 course_units 的 chapter_id（知识单元 id → chapter_id 映射），不靠标题字符串猜测
  chapter_of={unit["id"]:unit["chapter_id"] for unit in detail.get("knowledge",[]) if isinstance(unit,dict)}
  misses=[];hits=0
  first_misses=[];first_hits=0
  per_query=[]
  for text,chapter in COLLOQUIAL_QUERIES:
   results=work.dispatch("knowledge.query",{"course_id":BUILTIN_COURSE_ID,"course_version":version,"query":text,"limit":10})["results"]
   chapters=[chapter_of.get(item["knowledge_id"]) for item in results]
   returned=[item["knowledge_id"] for item in results[:3]]
   if chapter in chapters[:5]:hits+=1
   else:misses.append({"query":text,"expected_chapter":chapter,"returned":returned})
   first_chapter=chapters[0] if chapters else None
   if first_chapter==chapter:first_hits+=1
   else:first_misses.append({"query":text,"expected_chapter":chapter,"first_result":{"knowledge_id":results[0]["knowledge_id"] if results else None,"chapter":first_chapter},"returned":returned})
   per_query.append({"query":text,"expected_chapter":chapter,"first_result_chapter":first_chapter,"top5_chapters":chapters[:5],"returned":returned})
  leaked=[];empty=[]
  for text in BUILTIN_IRRELEVANT:
   results=work.dispatch("knowledge.query",{"course_id":BUILTIN_COURSE_ID,"course_version":version,"query":text,"limit":5})["results"]
   (empty if not results else leaked).append(text)
  rate=hits/len(COLLOQUIAL_QUERIES)
  first_rate=first_hits/len(COLLOQUIAL_QUERIES)
  covered=sorted({chapter for _text,chapter in COLLOQUIAL_QUERIES})
  target=REPORTS;target.mkdir(parents=True,exist_ok=True)
  artifact={"label":LABEL,"note":"评测查询为真实学生口语化提问；命中对象是内置课程包 ch01–ch10：ch01–ch02 为教材正文，ch03–ch10 为内置 AI 辅助教学提要。期望章节依据 course_units 的 chapter_id 判定。","course_id":BUILTIN_COURSE_ID,"course_version":version,"queries":len(COLLOQUIAL_QUERIES),"chapters_covered":covered,"chapter_hits":hits,"chapter_misses":misses,"chapter_hit_rate":round(rate,3),"chapter_hit_rate_top5":round(rate,3),"first_position_hits":first_hits,"first_position_misses":first_misses,"first_position_hit_rate":round(first_rate,3),"first_position_rate_floor":FIRST_POSITION_RATE_FLOOR,"top5_hit_rate_floor":TOP5_HIT_RATE_FLOOR,"per_query":per_query,"irrelevant_queries":len(BUILTIN_IRRELEVANT),"irrelevant_empty":len(empty),"irrelevant_leaked":leaked}
  (target/"p3-eval-colloquial.json").write_text(json.dumps(artifact,ensure_ascii=False,indent=2),encoding="utf-8")
  assert rate>=TOP5_HIT_RATE_FLOOR,f"口语化查询章节命中率不足（top5 < {TOP5_HIT_RATE_FLOOR}）：{misses}"
  assert first_rate>=FIRST_POSITION_RATE_FLOOR,f"口语化查询首位命中率不足（< {FIRST_POSITION_RATE_FLOOR}）：{first_misses}"
  assert not leaked,f"无关查询返回了结果：{leaked}"
 finally:work.close()
