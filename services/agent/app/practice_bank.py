"""内置课程的形成性微练习。题目 ID 是证据键，改动评分标准需要换版本。"""
from dataclasses import dataclass
from hashlib import sha256

DIMENSIONS = {
    "concept": "概念理解",
    "implementation": "代码实现",
    "debug": "调试验证",
    "review": "AI 协作与审查",
}

TOPICS = {
    "P01": ("ch01.4_2_and_1_6.git_archive", "Git 与版本记录"),
    "P02": ("ch02.5.hyperlinks", "超链接与相对路径"),
    "P03": ("ch02.7_1_to_3.forms_controls_a11y", "表单与标签关联"),
    "P04": ("ch03.3.typography_color", "字体与颜色"),
    "P05": ("ch03.4.box_display_cascade", "选择器与层叠"),
    "P06": ("ch04.2.float_position", "定位与参照物"),
    "P07": ("ch04.5.layout_case", "布局与换行"),
    "P08": ("ch05.4.transform", "变形与交互"),
    "P09": ("ch06.5.array_object", "数组与对象"),
    "P10": ("ch07.3.create_insert_remove", "DOM 节点增删"),
    "P11": ("ch08.3.localstorage_state", "本地存储与恢复"),
    "P12": ("ch09.2.media_queries", "媒体查询与断点"),
    "P13": ("ch10.3.design_release_check", "发布检查"),
}


@dataclass(frozen=True)
class Item:
    assignment: str
    dimension: str
    form: str
    prompt: str
    hint: str
    answer: str
    options: tuple[str, ...] = ()
    cases: tuple[tuple[str, str, int | float], ...] = ()

    @property
    def id(self):
        return f"{self.assignment}.{self.dimension}.{self.form}.v1"

    @property
    def knowledge(self):
        return TOPICS[self.assignment][0]

    @property
    def kind(self):
        return "code" if self.cases else "choice" if self.options else "blank"

    def public(self):
        return dict(id=self.id, dimension=self.dimension, form=self.form, kind=self.kind,
                    prompt=self.prompt, options=list(self.options))


BANK: dict[str, Item] = {}


def _unit(assignment, concept, implementation, debug, review, *, form="base", cases=()):
    for dim, (prompt, hint, answer, *distractors) in zip(
        DIMENSIONS, (concept, implementation, debug, review), strict=True
    ):
        options = []
        if distractors:
            options = [answer, *distractors]
            options.sort(key=lambda value: sha256((assignment + dim + form + value).encode()).digest())
        item = Item(assignment, dim, form, prompt, hint, answer, tuple(options),
                    cases if dim == "implementation" else ())
        BANK[item.id] = item


_unit("P01",
    ("执行 git add index.html 后，当前修改在哪里？", "想想提交前用来暂存文件的位置。", "暂存区", "远端仓库", "浏览器缓存"),
    ("补全查看工作区状态的命令 git ____，只填子命令。", "需要查看状态，不修改文件。", "status"),
    ("提交遗漏了新增图片，先查什么？", "检查文件是否被跟踪。", "用 git status 查看未跟踪文件", "刷新网站", "换一个提交说明"),
    ("AI 说本地 commit 后同伴就能拉取，如何审查？", "区分本地和远端。", "先确认提交已推送到共享分支", "只检查本地页面", "有提交编号就同意"))

_unit("P02",
    ("pages/a.html 中的 ../index.html 指向哪里？", "两个点返回上一级。", "pages 的父目录", "pages 目录", "pages 的子目录"),
    ("从 pages/a.html 链接到同目录 b.html，填最短相对路径。", "同目录无需目录前缀。", "b.html"),
    ("链接上线后 404，本地正常，先核对哪项？", "不同服务器处理大小写可能不同。", "文件路径和名称大小写", "正文字号", "标题颜色"),
    ("AI 把同站链接写成本机磁盘路径，如何处理？", "考虑另一台设备。", "改为站内相对路径并验证", "本机能打开就接受", "只修改链接文字"))

_unit("P03",
    ("label 的 for 属性应匹配控件的哪个属性？", "需要页面内唯一的标识。", "id", "name", "value"),
    ('补全 <label for="____">姓名</label><input id="user" name="name">。', "查找目标控件的唯一标识。", "user"),
    ("点击第二个标签却聚焦第一个输入框，先查什么？", "检查关联是否唯一。", "是否有重复 id 或错误的 for", "表单背景色", "提交按钮文字"),
    ("AI 想用 placeholder 替代可见标签，怎么决定？", "考虑已经填入内容的状态。", "保留关联标签，提示可补充示例", "提示文字够长就接受", "删掉输入框的 id 即可"))

_unit("P04",
    ("只改变文字前景色用哪个属性？", "区分文字和背景。", "color", "background-color", "font-weight"),
    ("用属性名补全 p { ____: 18px; }，要求设置字号。", "属性属于 font 系列。", "font-size"),
    ("正文在白底上几乎看不清，先验证什么？", "从可读性入手。", "检查实际前景色与背景色的对比", "移除所有段落", "只增加行数"),
    ("AI 建议用浅灰小字弱化重要说明，怎样审查？", "重要内容仍需清晰。", "先在实际背景上检查字号和对比度", "配色统一就通过", "把提示换成纯图片"))

_unit("P05",
    ("同源同层普通规则中，.poem 和 p 同时命中，谁的优先级更高？", "比较类选择器与类型选择器。", ".poem", "p", "永远是后出现的规则"),
    ("只用类选择器选中 class 为 poem 的元素，填选择器。", "类选择器有前缀。", ".poem"),
    ("样式在开发者工具中被划掉，先查什么？", "看最终获胜的声明。", "匹配规则和层叠顺序", "文件总行数", "图片格式"),
    ("AI 给全部样式加 !important，怎么评审？", "找出冲突的最小范围。", "先定位冲突并局部调整选择器", "全加以提高维护性", "只改 HTML 标题"))

_unit("P06",
    ("无其他包含块因素时，绝对定位元素通常相对谁定位？", "沿祖先链向上查找。", "最近的非 static 定位祖先", "前一个兄弟元素", "任意后代元素"),
    ("让父元素保留文档流位置并作为定位参照，填 position: ____。", "相对定位保留原来的占位。", "relative"),
    ("徽章跑到页面角落，先检查哪里？", "检查定位参照物。", "卡片父元素的 position", "徽章字体", "页脚文字"),
    ("AI 用固定坐标摆放每段正文，如何审查？", "考虑内容高度变化。", "增加一段长文本检查重叠", "只看一张静态图", "统一换成更大的坐标"))

_unit("P07",
    ("Flex 容器默认是否允许子项换行？", "回忆 flex-wrap 的初值。", "默认不换行", "默认换行", "由背景颜色决定"),
    ("允许 Flex 子项正向换行，补全 flex-wrap: ____。", "与 nowrap 对应。", "wrap"),
    ("宽屏卡片正常，缩窄后溢出，先怎么复现？", "同时考虑内容和容器。", "缩窄窗口并加入长标题", "只替换颜色", "清空全部卡片"),
    ("AI 用 overflow: hidden 遮住超宽内容，怎么审查？", "判断是否丢失信息。", "检查文字是否被裁切，再调整布局", "滚动条消失就通过", "直接删除长文字"))

_unit("P08",
    ("transform: scale(1.2) 对相邻元素正常流占位有什么影响？", "区分视觉变化和布局尺寸。", "不重排相邻元素", "自动多留 20% 空间", "必定换行"),
    ("使用 rotate 顺时针旋转 15 度，在默认从左到右书写下填正角度值和 deg 单位。", "度数后接单位。", "15deg"),
    ("放大卡片后盖住正文，怎么验证原因？", "临时关闭一项声明作对照。", "禁用 transform 对比遮挡", "更换页面语言", "删除正文"),
    ("AI 用持续大幅缩放突出标题，怎样审查？", "考虑低动态偏好与阅读。", "检查静态可读性并提供减弱动态的方案", "加快速度", "隐藏全部标题"))

_unit("P09",
    ("total 初值为 0，依次加上 20 和一条对象中缺失的 words，结果是什么？", "缺失属性的值是 undefined。", "NaN", "20", "undefined"),
    ("写出函数 sumWords(rows)，累加对象数组中非负整数 words。字段缺失按 0，空数组返回 0。", "从 0 开始，逐条判断字段再累加。", ""),
    ("程序直接累加 words，哪个最小输入能暴露缺字段问题？", "要进入循环且取不到字段。", "[{}]", "[]", "[{words:0}]"),
    ("AI 直接使用 rows.length 作为总字数，怎样评审？", "记录数与字数可能不同。", "用一篇 20 字的作品反驳，应累加 words", "空数组结果正确就接受", "把 length 换成数组最后一项即可"),
    cases=(("常规", "sumWords([{words:20},{words:40}])", 60), ("空数组", "sumWords([])", 0),
           ("缺失字段", "sumWords([{}, {words:7}, {}])", 7), ("零值", "sumWords([{words:0},{words:3}])", 3)))

_unit("P09",
    ("统计有字数记录的作品，0 算有效，缺失不算。[{words:0},{},{words:5}] 有几条有效记录？", "字段存在和字段为真不同。", "2", "1", "3"),
    ("写出函数 countWords(rows)，返回具有 words 字段的记录条数。字段只可能缺失或为非负整数，0 也有效。", "只在字段存在时给计数器加一。", ""),
    ("if (row.words) count++ 漏计，哪个输入最能复现？", "数字 0 在条件中是假值。", "[{words:0}]", "[{words:1}]", "[]"),
    ("只统计有字数记录的篇数，AI 返回数组长度，如何验证？", "加入一个缺失属性的对象。", "用 [{}] 检查应为 0 而不是 1", "只测每项都有字数的数组", "只看变量名"),
    form="parallel",
    cases=(("常规", "countWords([{words:20},{words:15}])", 2), ("空数组", "countWords([])", 0),
           ("缺失字段", "countWords([{}, {words:7}, {}])", 1), ("零值", "countWords([{words:0},{}])", 1)))

_unit("P09",
    ("图书借阅时长依次为 0、缺失、20 分钟。只跳过缺失记录，平均时长是多少？", "0 对总和没有影响，但要计入分母。", "10 分钟", "20 分钟", "约 6.67 分钟"),
    ("写出函数 meanMinutes(rows)，每条借阅记录用 value 表示分钟数，求平均借阅时长。非负数含 0，跳过缺字段的项，没有有效记录返回 0。不要取整。", "分别维护有效记录数和总和，除法前判断分母。", ""),
    ("平均时长代码错误地用数组长度作分母，哪组数据能暴露问题？", "要有缺失项，且总和不为 0。", "[{value:8},{}]", "[{value:0},{}]", "[{value:8}]"),
    ("AI 先用 if (row.value) 再统计平均值，如何评审？", "找出有意义的假值。", "会漏掉 0 分钟，导致分母偏小", "会将缺失项计为 0 分钟", "只要数组非空就正确"),
    form="transfer",
    cases=(("常规", "meanMinutes([{value:2},{value:3}])", 2.5), ("空数组", "meanMinutes([])", 0),
           ("无有效记录", "meanMinutes([{},{}])", 0), ("缺失与零值", "meanMinutes([{value:0},{},{value:20}])", 10),
           ("小数", "meanMinutes([{value:0.5},{value:2.5},{}])", 1.5)))

_unit("P10",
    ("document.createElement('p') 之后，新节点在哪里？", "创建和插入分两步。", "已创建但尚未插入页面", "已进入 body", "替换了第一个段落"),
    ("使用只接收一个节点的传统 DOM 方法把新节点加入末尾，填 parent.____(node)。", "方法名由 append 和 Child 组成。", "appendChild"),
    ("循环加入多条作品只剩最后一条，先查什么？", "同一个节点再次插入会移动。", "是否每轮都新建了节点", "是否更改了字号", "是否使用了深色主题"),
    ("AI 为显示用户输入的纯文本使用 innerHTML，应如何改？", "不需要解析标记。", "改用 textContent", "拼接更多标签", "给文本加粗即可"))

_unit("P11",
    ("localStorage.getItem 对不存在的键返回什么？", "与对象缺少属性不同。", "null", "undefined", "空数组"),
    ("用 JSON 的方法把收藏数组序列化，填 JSON.____(items)。", "写入前将值转换成字符串。", "stringify"),
    ("刷新后收藏列表丢失，先检查什么？", "分别验证保存和读取。", "存储键、写入值和初始化读取逻辑", "图标颜色", "鼠标速度"),
    ("AI 在每次加载时把收藏重置为空数组，如何审查？", "已有数据应被保留。", "仅在无有效记录时初始化，并测试刷新恢复", "刷新后页面整洁就通过", "增加一次重复写入"))

_unit("P12",
    ("@media (max-width: 600px) 在 600px 时生效吗？", "边界包含等号。", "生效", "只在小于 600px 时生效", "只在大于 600px 时生效"),
    ("用传统媒体特性表示视口宽度至少 768px，填 @media (____: 768px)。", "需要宽度下限。", "min-width"),
    ("断点设在 768px，如何检查边界冲突？", "比较边界两侧和相等处。", "测试 767、768、769px", "仅测 1920px", "只测最高设备像素比"),
    ("AI 直接套用某款手机宽度作为断点，如何审查？", "观察内容何时无法正常排列。", "连续缩放，按内容拥挤的位置调整", "只看设备品牌", "所有页面固定同一宽度"))

_unit("P13",
    ("静态站点成功导出能说明什么？", "导出和公网部署分开。", "本地已生成发布文件", "域名已生效", "外部链接永久可用"),
    ("首页在根目录，封面在同站 images/cover.jpg，填写从首页出发最短的相对路径。", "路径不以斜杠开头。", "images/cover.jpg"),
    ("导出后有图片不显示，先检查什么？", "用导出目录复现。", "引用路径、大小写和资源是否包含", "开发机器的壁纸", "重新配色"),
    ("AI 提议把整个工作目录打包发布，如何审查？", "核对实际交付清单。", "只发布必要静态资源并核对来源", "包含本地学习数据库", "把调试日志一起部署"))
