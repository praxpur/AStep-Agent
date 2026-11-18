# 第 3 章真实教材语料提取与策略候选

生成时间：2026-11-17。范围：`D:/学习/前端教材/New/第三章/`（只读）。
配套产出：`tests/fixtures/p3-corpus/ch03.policy.candidate.json`、`tests/fixtures/p3-corpus/positive/`、`tests/fixtures/p3-corpus/negative/`。

本文只记录证据，不修改教材、不修改课程包、不调和矛盾。凡正文与示例不一致处，
一律在「矛盾清单」中并列原文，交由教材侧决定，语料线不做取舍。

## 0 提取方法与证据等级

### 0.1 提取命令（仓库现成提取器，未自写解析）

```bash
cd D:/Codes/Projects/FrontendLearningAgent && .venv/Scripts/python.exe -c "
import sys;sys.path.insert(0,'services/agent')
from app.docx_extract import parse_docx
data=open(r'D:/学习/前端教材/New/第三章/第三章 11-16.docx','rb').read()
for k,t,l in parse_docx(data,[],20000):print(k,'|',l,'|',t)
"
```

- 共 1685 块：35 个 `heading` + 1650 个 `paragraph`（正文段落与表格单元格都归为 `paragraph`）。
- 表格不是独立块类型：`docx_extract.py` 把每个单元格输出为 `paragraph`，`locator` 为
  `{"kind":"table_cell","table":N,"row":R,"column":C}`。**按 `locator["paragraph"]` 过滤会整体漏掉表格**，
  本文所有表题取值均来自 `table_cell` 定位（见 0.3）。
- 全文分节读取，未整篇灌入上下文。

### 0.2 定位写法

- 正文段落：`p.23` 表示 `{"kind":"paragraph","paragraph":23}`。
- 表格单元格：`t.18/2/1` 表示 `{"kind":"table_cell","table":18,"row":2,"column":1}`（表内序号，非“表3-7”编号）。

### 0.3 证据等级（四档）

| 等级 | 含义 | 是否进 `css_rules.properties` |
|---|---|---|
| 【正文明确】 | 正文用文字讲授了该属性的作用，并给出取值（含“取值可以是……”式说明、属性值表格） | 是 |
| 【正文代码块】 | 只在正文的代码片段/项目步骤里出现，正文未讲其作用与取值 | 否 |
| 【仅示例出现】 | 只在 `ch3/*.html`、`ch3/css/*.css` 里出现 | 否 |
| 【未出现】 | 正文与示例都没有 | 否 |

第四档是为了把“3.2.1 的 `position` 片段”和“项目六的 `@font-face` 步骤”与真正的属性讲授区分开：
这两处看起来在正文里，但正文没有讲它们是什么、能取什么值，按契约 §8 的口径不能视为“讲授”。
凡标【正文代码块】的项，在策略里的处理与【仅示例出现】相同：不开放。

## 1 章节覆盖情况

**教材只有 3.1–3.10，没有 3.11–3.14。** 本科目录（`D:/学习/前端教材/New/本科目录+ai.docx`）第 62–92 段
与正文标题都止于 `3.10.2 层叠`，任务描述中的“3.1–3.14”与教材不符，详见矛盾清单 C1。
因此本文按实际存在的 3.1–3.10 逐节列举，不虚构 3.11–3.14。

| 节 | 正文标题（locator） | 段落区间 | 小节 | 对应示例 | 该节新增可开放属性数 |
|---|---|---|---|---|---|
| 3.1 | 3.1 CSS概述（p.23） | 23–43 | 3.1.1（p.28）、3.1.2（p.32） | 无 | 0 |
| 3.2 | 3.2 CSS的创建（p.44） | 44–211 | 3.2.1（p.58）、3.2.2（p.109）、3.2.3（p.133） | 示例3-1 `css-create.html` + `css/poem.css`、`css/poem-list.css` | 10 |
| 3.3 | 3.3 基础选择器（p.212） | 212–299 | — | 示例3-2 `basic-selectors.html` | 4 |
| 3.4 | 3.4 字体属性及继承（p.300） | 300–492 | 3.4.1（p.303）、3.4.2（p.347） | 示例3-3 `font-inherit.html` | 3 |
| 3.5 | 3.5 文本属性（p.493） | 493–646 | — | 示例3-4 `text.html` | 6 |
| 3.6 | 3.6 颜色与背景（p.647） | 647–966 | 3.6.1（p.648）、3.6.2（p.704）、3.6.3（p.892） | 示例3-5 `colors.html`、3-6 `backgrounds.html`、3-7 `gradients.html` | 13 |
| 3.7 | 3.7 表格、列表及边框（p.967） | 967–1216 | 3.7.1（p.970）、3.7.2（p.1043）、3.7.3（p.1082） | 示例3-8 `table.html`、3-9 `list.html`、3-10 `borders.html` | 33 |
| 3.8 | 3.8 元素显示类型（p.1217） | 1217–1280 | 3.8.1（p.1226）、3.8.2（p.1251） | 示例3-11 `display.html` | 2 |
| 3.9 | 3.9 进阶选择器（p.1281） | 1281–1574 | 3.9.1（**p.1284，无标题样式**）、3.9.2（p.1363）、3.9.3（p.1436） | 示例3-12 `relations.html`、3-13 `attributes.html`、3-14 `pseudo.html` | 1 |
| 3.10 | 3.10 优先级（p.1575） | 1575–1631 | 3.10.1（p.1578）、3.10.2（p.1611） | 示例3-15 `cascade.html` + `css/cascade-external.css` | 0 |
| 项目六 | 项目六 李白个人成就页面（p.1632） | 1632–1682 | — | 教材素材未提供 | 0（只有【正文代码块】项） |
| 扩展阅读 | 媒介素养之视觉素养（一）（p.1683） | 1683–1701 | — | 无 | 0 |
| 习题 | 习题（p.1702） | 1702–1820 | 一．选择题（p.1703）、二．讨论题（p.1768） | 无 | 0 |

“新增可开放属性数”为去重后首次出现的属性数，合计 73（不重复计）。

## 2 逐节语料

### 2.1 §3.1 CSS概述（p.23–43）

正文只讲背景与优势，**没有讲授任何 CSS 属性**。唯一出现的声明是 3.1 为对比旧式属性而举的反例：

> 例如，p元素起始标签中的align属性，`<p align="center">`，其作用就是设置段落文本居中，这与CSS代码`p{text-align:center;}`的显示效果相同。（p.25）

| 项 | 内容 | 证据 | 等级 |
|---|---|---|---|
| `text-align: center` | 仅作“效果相同”的对照，无取值说明 | p.25 | 【正文代码块】 |
| HTML `p` 的 `align` 属性 | 明确判为“旧式表现属性，现代HTML应使用CSS设置样式” | p.25 | 【正文明确】（作为反面） |

对应示例：无。示例 3-1 从 3.2 开始（`示例对照.txt` 第 5 行）。
该节对策略的贡献：只有 `text-align` 的取值集合需要后文补证（在 3.5 补足）。

### 2.2 §3.2 CSS的创建（p.44–211）

#### 3.2.1 文档与样式规则（p.58–108）

正文讲“内容/结构/表现/行为”四层，给出“登鹳雀楼”结构代码（p.74–83）与 `css/poem.css` 片段（p.92–104）。

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `font` | `bold 25px "黑体"` | p.93 | 【正文代码块】 |
| `color` | `#220000` | p.94 | 【正文代码块】 |
| `background` | `url("../images/timg1.jpg") no-repeat` | p.95 | 【正文代码块】 |
| `text-align` | `center` | p.96 | 【正文代码块】 |
| `position` / `top` / `left` | `relative` / `10px` / `380px` | p.97–102 | 【正文代码块】 |
| `background-color` | `rgba(220, 220, 220, 0.5)` | p.103 | 【正文代码块】 |
| HTML 标签 | `div`、`h3`、`p`、`ul`、`li` | p.74–83 | 【正文明确】 |

**注意**：该片段与 `ch3/css/poem.css` 完全一致，但 3.2.1 与全书正文都没有讲授定位属性
（作用、取值、包含块）。这些声明按【正文代码块】处理，不进策略；反例 `n07.position.css` 即据此构造。

#### 3.2.2 编写规则（p.109–132）

明确讲授“选择器 + 属性 + 值”三部分与书写规则：

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `background-color` | `#FF0000`（“代表红色”） | p.117、p.114 | 【正文明确】 |
| `text-align` | `center` | p.121 | 【正文明确】 |
| `color` | `red` | p.121 | 【正文明确】 |
| `font-family` | `"Times New Roman", serif`；`Arial` | p.123、p.128 | 【正文明确】 |
| 书写规则 | 多声明用分号分隔；字体名含空格可加引号、`sans-serif` 不加引号；换行缩进不影响解析 | p.119–128 | 【正文明确】 |

#### 3.2.3 附加方式（p.133–211）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| 内联样式 | `style` 属性：`<p style="font-style: italic;">` | p.136–137 | 【正文明确】 |
| 文档样式表 | `<style>` 元素内写规则 | p.144–147 | 【正文明确】 |
| `margin` | `5px 0`（“上下5px，左右0”） | p.146、p.148 | 【正文明确】 |
| 链接式外部样式表 | `<link rel="stylesheet" href="css/poem.css">` | p.160 | 【正文明确】 |
| 导入式外部样式表 | `@import url("css/poem-list.css");`；`@import "css/poem-list.css";` | p.171、t.5/1/2 | 【正文明确】 |
| `list-style-type` | `none`（`ul li { list-style-type: none; }`） | p.177 | 【正文明确】 |
| `font-style` | `italic` | p.137 | 【正文明确】 |
| HTML 标签/属性 | `style`、`link` 的 `rel`/`href`、`p[style]` | p.137、p.160 | 【正文明确】 |

对应示例：`ch3/css-create.html`（示例3-1）、`ch3/css/poem.css`、`ch3/css/poem-list.css`。

### 2.3 §3.3 基础选择器（p.212–299）

讲授 `element`、`.class`、`#id`、`element,element`、`*` 五类基础选择器（表 3-2 见 t.7），
以及“复合选择器 `p.special`”“多类名”用法（t.9/1/2）。

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `font-size` | `14px`、`25px`、`20px`、`small` | p.249、275、277、280 | 【正文明确】 |
| `text-align` | `center` | p.273 | 【正文明确】 |
| `font-family` | `"Microsoft YaHei"` | p.274 | 【正文明确】 |
| `font-style` | `italic` | p.276 | 【正文明确】 |
| `font-weight` | `bold`、`lighter` | p.278、281 | 【正文明确】 |
| `color` | `orange` | p.279 | 【正文明确】 |
| HTML | `h1`、`p` 的 `id`/`class`、`span[class]`、`hr`、`br` | p.283–292 | 【正文明确】 |

对应示例：`ch3/basic-selectors.html`（示例3-2）。

### 2.4 §3.4 字体属性及继承（p.300–492）

#### 3.4.1 字体属性（p.303–346）

| 项 | 取值（正文实际出现） | 证据 | 等级 |
|---|---|---|---|
| `font-family` | 字体名/字族名，逗号分隔；通用族 `Serif/Sans-serif/Monospace/Cursive/Fantasy`、`system-ui`；`"微软雅黑","楷体_GB2312","黑体"`；`Verdana, Arial, Helvetica, sans-serif` | p.307、308、311、t.10 | 【正文明确】 |
| `font-size` | 绝对关键字 `xx-small/x-small/small/medium/large/x-large/xx-large`；`pt`；相对 `smaller/larger/em/rem/%`；`1.5em`、`150%`、`12px`、`0.85em`、`80%`、`85%`、`200%` | p.318、319、323、324、458–461 | 【正文明确】 |
| `font-weight` | `normal/bold/bolder/lighter`；数值 1–1000（`900`）；`normal=400`、`bold=700` | p.326、330 | 【正文明确】 |
| `font-style` | `normal`、`italic`、`oblique` | p.332、334–336 | 【正文明确】 |
| `font-variant` | `normal`、`small-caps` | p.338、340 | 【正文明确】 |
| `font` | `bold italic 12px/20px Arial,sans-serif`；取值顺序表（weight/style/variant、size/line-height、family） | p.343、t.11 | 【正文明确】 |
| `border` | `1px solid red`（讲“border 不能继承”） | p.374 | 【正文明确】 |
| `color` | `blue`、`red`（讲继承与覆盖） | p.382、385 | 【正文明确】 |
| HTML | `p`、`em`、`body`、`table`、`td` | p.355–356、380–387 | 【正文明确】 |

#### 3.4.2 继承（p.347–492）

讲授继承机制、可继承/不可继承属性对照、`font-size` 传递“计算值”（表 3-3～3-6：
t.13、t.14、t.15、t.16）。该节没有新增属性，只确认：`font-style、font-family、font-size、font-variant、font-weight`
默认可继承，`border`、`background` 默认不继承（p.368、p.378）。

对应示例：`ch3/font-inherit.html`（示例3-3，含 `1.5em`/`1.5rem`/`700` 与 `display:flow-root` 脚手架）。

### 2.5 §3.5 文本属性（p.493–646）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `text-align` | `left`、`center`、`right`、`justify` | p.496 | 【正文明确】 |
| `text-indent` | `2em`、`-5em`、`20%`（百分比以包含块宽度为参照） | p.501、503、507 | 【正文明确】 |
| `line-height` | 数字 `2`、`2em`、`200%`（三种写法继承结果不同） | p.511–514 | 【正文明确】 |
| `word-spacing` | `normal`、`6px`、`-3px`（只调分词间隔） | p.517–520 | 【正文明确】 |
| `letter-spacing` | 正负长度，`20px`、`6px` | p.522、526、556 | 【正文明确】 |
| `text-decoration` | `none`、`underline`、`overline`、`line-through` | p.540、542–547 | 【正文明确】 |
| `text-transform` | `none`、`uppercase`、`lowercase`、`capitalize` | p.549–551 | 【正文明确】 |
| `white-space` | `normal`、`pre`、`nowrap`、`pre-wrap`、`pre-line`（表3-7） | t.18（2–6 行）、p.588 | 【正文明确】 |
| `text-overflow` | `clip`、`ellipsis`（`string` 明确“本节使用 clip 和 ellipsis”） | t.19、p.610–611 | 【正文明确】 |
| `text-shadow` | `10px 10px 5px #777`；参数 h-shadow/v-shadow/blur/color | p.641、t.33 | 【正文明确】 |
| `width` | `250px`（text-overflow 演示容器） | p.606 | 【正文代码块】 |
| `overflow` | `hidden` | p.607 | 【正文代码块】 |

`width`/`overflow` 在此只出现在“单行省略”代码里，正文没有讲盒子尺寸与溢出处理（那属第 4 章），
故候选策略不开放 `overflow`；`width` 的正式讲授在 3.7.1（见 2.7）。
表3-8 中 `string` 一行正文自己写明“属于扩展语法……本节使用 clip 和 ellipsis”（t.19/4/2），
因此 `text-overflow` 只列两个值是有原文依据的取舍，不是遗漏。

对应示例：`ch3/text.html`（示例3-4）。

### 2.6 §3.6 颜色与背景（p.647–966）

#### 3.6.1 颜色（p.648–703）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `color` | 颜色名（`darkblue`，忽略大小写）、`rgb(255,0,0)`/`rgb(100%,0,0)`、`#FF00FF`/`#F0F`、`rgba(255,0,0,0.3)` | p.654、674、676–677、682 | 【正文明确】 |
| `background-color` | `#808080`、`rgb(50%,50%,50%)` | p.688–689 | 【正文明确】 |
| `background` | `rgba(255, 0, 0, 0.3)`、`rgb(255, 0, 0)` | p.690–691 | 【正文明确】 |

#### 3.6.2 背景（p.704–891）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `color` | `red`（前景色，“适用于所有元素，可以继承”） | p.707–709 | 【正文明确】 |
| `background-color` | `yellow`、`#00ff00`、`transparent`、`rgb(250,0,255)`、`gray`、`lightyellow` | p.715–720、814 | 【正文明确】 |
| `background-image` | `url(images/back1.png)`、`url(images/back2.png)`、`url(images/back3.jpg)` | p.724、726、803 | 【正文明确】 |
| `background-repeat` | `repeat`（默认）、`repeat-x`、`repeat-y`、`no-repeat`；多图 `no-repeat, repeat` | p.742–745、873 | 【正文明确】 |
| `background-position` | `left top`、`80% 80%`；关键字 `left/center/right/top/bottom`、长度、百分比（表3-11） | p.759、788、t.25 | 【正文明确】 |
| `background-attachment` | `scroll`（默认）、`fixed`、`inherit` | p.798–800、805 | 【正文明确】 |
| `background` | `rgba(6,249,213,0.3) url(images/bg1.jpg) repeat-x`、`lightyellow`、`#D098D4` | p.812、814、1106 | 【正文明确】 |
| `background-size` | `length` / `percentage` / `cover` / `contain` 四类；`cover`；单值另一为 `auto` | p.826–827、833 | 【正文明确】 |
| `background-blend-mode` | `normal`、`lighten`、`multiply`、`screen`、`overlay`、`darken`、`color-dodge`、`saturation`、`color`、`luminosity`（表3-12；语法行以“……”收尾） | p.838、t.27 | 【正文明确】 |
| `background-clip` | `border-box`、`padding-box`、`content-box` | p.879–880 | 【正文明确】 |
| `background-origin` | `padding-box`、`border-box`、`content-box` | p.887–888 | 【正文明确】 |
| `padding` | `20px`、`2em`、`4em` | p.720、727、750 | 【正文明确】 |
| `padding-top` | `40px` | p.813 | 【正文明确】 |
| `width` / `height` | `300px`、`500px`、`200px` | p.830、871–872、929 | 【正文代码块】 |

`width`/`height` 在 3.6.2 只作容器尺寸出现，正式讲授见 3.7.1（p.989）。

#### 3.6.3 渐变（p.892–966）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `background` + `linear-gradient()` | `linear-gradient(blue, pink)`、`to right`、`to bottom right`、`70deg`、多色标 `red, yellow, blue, orange`、`lime 28px, red 77%, cyan` | p.898–910 | 【正文明确】 |
| `background` | `linear-gradient(to left, lime 20%, red 30%, red 45%, cyan 55%, cyan 70%, yellow 80%)` | p.916 | 【正文明确】 |
| `background-image` + `repeating-linear-gradient()` | `repeating-linear-gradient(red, yellow 10%, green 20%)`、`45deg` 变体 | p.922–923 | 【正文明确】 |
| `background-image` + `linear-gradient()` + `rgba()` | `linear-gradient(to right, rgba(255,0,0,0), rgba(255,0,0,1))` | p.938 | 【正文明确】 |
| `background-image` + `radial-gradient()` | `radial-gradient(shape size at position, start-color, ..., last-color)`；`red, yellow, green`；`red 5%, yellow 15%, green 60%`；`closest-side/farthest-side/closest-corner/farthest-corner`；`closest-side at 60% 55%`；`circle`/`ellipse` | p.948–958 | 【正文明确】 |
| `background-image` + `repeating-radial-gradient()` | `repeating-radial-gradient(red, yellow 10%, green 15%)` | p.963 | 【正文明确】 |

对应示例：`ch3/colors.html`（3-5）、`ch3/backgrounds.html`（3-6）、`ch3/gradients.html`（3-7）。

### 2.7 §3.7 表格、列表及边框（p.967–1216）

#### 3.7.1 表格样式（p.970–1042）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `border` | `1px solid blue`、`1px solid green` | p.974、1007 | 【正文明确】 |
| `border-collapse` | `separate`（默认）、`collapse` | p.980、982、986 | 【正文明确】 |
| `width` | `500px`、`100%` | p.991、1015 | 【正文明确】 |
| `height` | `50px` | p.992 | 【正文明确】 |
| `text-align` | `left`、`center`、`right` | p.996–997 | 【正文明确】 |
| `vertical-align` | `top`、`middle`、`bottom`（“不是普通块级盒子的通用垂直居中属性”） | p.999–1001 | 【正文明确】 |
| `padding` | `10px`、`3px 7px 2px 7px` | p.1004、1020 | 【正文明确】 |
| `padding-top` | `5px` | p.1024 | 【正文明确】 |
| `padding-bottom` | `4px` | p.1025 | 【正文明确】 |
| `color` | `white`、`#ffffff` | p.1008、1027 | 【正文明确】 |
| `background-color` | `green`、`#A7C942`、`#EAF2D3` | p.1008、1026、1030 | 【正文明确】 |
| `border-color` | （“取值同 color 属性”） | p.1006、1095 | 【正文明确】 |
| `font-family` | `"Trebuchet MS", Arial` | p.1014 | 【正文明确】 |
| `font-size` | `1em`、`1.1em` | p.1018、1022 | 【正文明确】 |
| HTML | `table[id]`、`tr[class]`、`th`、`td` | p.1033–1039 | 【正文明确】 |

#### 3.7.2 列表样式（p.1043–1081）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `list-style-type` | `none`、`disc`、`circle`、`square`、`decimal`、`decimal-leading-zero`、`lower-alpha`、`upper-alpha`、`lower-latin`、`upper-latin`、`lower-roman`、`upper-roman` | p.1048、t.31 | 【正文明确】 |
| `list-style-position` | `inside`、`outside`（默认 outside） | p.1059、t.32 | 【正文明确】 |
| `list-style-image` | `url(图像文件)` | p.1065、1072 | 【正文明确】 |
| HTML | `ul[id]`、`ol[id]`、`li` | p.1075–1077 | 【正文明确】 |

#### 3.7.3 边框（p.1082–1216）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `border-style` | `none`、`dotted`、`dashed`、`solid`、`double`、`groove`、`ridge`、`inset`、`outset`（“等”） | p.1086 | 【正文明确】 |
| `border-width` | 关键字 `thin`、`medium`、`thick`；长度 `10px` | p.1091–1093 | 【正文明确】 |
| `border-color` | 颜色名、RGB、`#` 十六进制；`maroon aqua` | p.1095、1112 | 【正文明确】 |
| `border` | `2px dashed blue` | p.1100 | 【正文明确】 |
| `border-top` / `border-right` / `border-bottom` / `border-left` | 单边“样式、宽度和颜色” | p.1101 | 【正文明确】 |
| `border-*-style`（4 个） | 取值同 `border-style` | p.1089 | 【正文明确】 |
| `border-*-width`（4 个） | 取值同 `border-width` | p.1092 | 【正文明确】 |
| `border-*-color`（4 个） | 取值同 `border-color` | p.1095 | 【正文明确】 |
| `border-radius` | `15px` | p.1121、1133 | 【正文明确】 |
| `border-top-left-radius` 等 4 个角 | 角半径 | p.1122–1125 | 【正文明确】 |
| `box-shadow` | `-10px -10px 5px #888`；参数 h-shadow/v-shadow/blur/color，可设扩展半径与 `inset` | p.1141、1162、t.33 | 【正文明确】 |
| `border-image` | `url(border.png) 30 30 30 30 repeat` | p.1185 | 【正文明确】 |
| `border-image-source` | 图片路径 | p.1172 | 【正文明确】 |
| `border-image-slice` | `[<number> / <percentage>]{1,4} && fill?` | p.1173、1181 | 【正文明确】 |
| `border-image-width` | 边框图像宽度 | p.1175 | 【正文明确】 |
| `border-image-outset` | 超出边框的量 | p.1176 | 【正文明确】 |
| `border-image-repeat` | `stretch`、`repeat`、`round`、`space` | p.1177 | 【正文明确】 |
| `padding` | `1em 3em`、`10px 40px`、`10px 20px` | p.1104、1130、1196 | 【正文明确】 |
| `width` / `height` | `400px`、`100px`、`270px`、`200px`、`80px`、`320px` | p.1109–1110、1128、1158、1195 | 【正文明确】 |
| `background` | `#D098D4`、`#C2F670`、`#ccc` | p.1106、1111、1131 | 【正文明确】 |
| `background-color` | `#999900` | p.1160 | 【正文明确】 |
| `margin` | `10px` | p.1161 | 【正文明确】 |
| `text-align` | `center` | p.1129 | 【正文明确】 |

对应示例：`ch3/table.html`（3-8）、`ch3/list.html`（3-9）、`ch3/borders.html`（3-10）。

### 2.8 §3.8 元素显示类型（p.1217–1280）

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `display` | `none`、`block`、`inline`、`inline-block` —— **只有这四个** | p.1221–1224 | 【正文明确】 |
| `visibility` | `hidden`（“仍需占用与未隐藏之前一样的空间”） | p.1228–1234 | 【正文明确】 |
| HTML | `h1[class]`、`li`、`span`、`a[href]`、`ul`、`h2` | p.1236–1274 | 【正文明确】 |

正文原话（p.1219–1224）：

> display属性有以下几个常用的值： none：此元素不被显示； block：此元素按块级元素显示；
> inline：此元素按行内元素显示； inline-block：此元素按行内块元素显示。

【未出现】：`flex`、`grid`、`inline-flex`、`flow-root`、`table`、`contents`、`list-item`。
全书仅有两处提到 Flex，且都是“把 Flex 题移出本章”的说明（p.1737、p.1747）。
因此 `display` 的取值集合就是四个，`flow-root` 必须被拒绝——这条与示例文件冲突，见 C17。

对应示例：`ch3/display.html`（示例3-11）。

### 2.9 §3.9 进阶选择器（p.1281–1574）

选择器本身不是属性，但决定了“哪些声明算合法用法”。本节讲授：

- 3.9.1 层次选择器（p.1284–1362，**标题未用标题样式**）：后代 `element element`、子代 `element > element`、
  相邻兄弟 `element + element`、复合 `element#id`/`element.class`。
- 3.9.2 属性选择器（p.1363–1435）：`[attr]`、`[attr=value]`、`[*=]`/`[~=]`、`[^=]`/`[|=]`、`[$=]`。
- 3.9.3 伪类与伪元素（p.1436–1574）：`:link/:visited/:hover/:active`、`::first-line`、`::first-letter`、
  `::before`、`::after`、`:nth-child()`、`:nth-of-type()`，`:is()/:where()/:has()` 只作简介（p.1572）。

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `color` | `red`、`blue`、`#999`、`#ff0000` | p.1292–1294、1450、1482 | 【正文明确】 |
| `font-weight` | `bold` | p.1338、1458 | 【正文明确】 |
| `border-style` | `solid`、`dashed` | p.1347、1355 | 【正文明确】 |
| `border-width` | `8px` | p.1348 | 【正文明确】 |
| `border-color` | `blue`、`green` | p.1349、1352 | 【正文明确】 |
| `margin` | `20px` | p.1350 | 【正文明确】 |
| `background` | `#ccc`、`#fff2cc`、`#ff0000` | p.1353、1397、1536 | 【正文明确】 |
| `text-decoration` | `none`、`underline` | p.1451、1455 | 【正文明确】 |
| `font-style` | `italic` | p.1458 | 【正文明确】 |
| `font-variant` | `small-caps` | p.1483 | 【正文明确】 |
| `font-size` | `2em` | p.1494 | 【正文明确】 |
| `content` | `"文字"`、`url(images/heart.png)` | p.1499–1501、1509、1525 | 【正文明确】 |
| `background-color` | `#fff2cc` | p.1397、1413 | 【正文明确】 |
| `outline` / `outline-offset` | `2px solid #254e2d` / `3px` | 示例 `pseudo.html` 的 `:focus-visible` | 【仅示例出现】 |
| `:focus-visible` | 伪类 | 示例 `pseudo.html` | 【仅示例出现】 |

对应示例：`ch3/relations.html`（3-12）、`ch3/attributes.html`（3-13）、`ch3/pseudo.html`（3-14）。

### 2.10 §3.10 优先级（p.1575–1631）

讲授层叠判断顺序：`!important` → 选择器特殊性（ID, 类/属性/伪类, 元素/伪元素 三项逐项比较）→ 声明顺序；
行内样式与样式表的比较条件；`:where()` 特殊性为零、`:is()/:has()` 按参数计算（p.1594）。
该节没有新增属性，只重复使用 `font-size`（p.1587–1621）与 `color`（p.1619–1622）。
`!important` 是声明级修饰，不是属性，判定层已按“剥离后仍要过取值检查”处理（`app/policy/css.py` 文档第 10 行）。

对应示例：`ch3/cascade.html`（3-15）+ `ch3/css/cascade-external.css`。

### 2.11 项目六（p.1632–1682）与扩展阅读、习题

项目六“李白个人成就页面”按步骤要求设置样式，出现的声明一律为【正文代码块】（操作步骤，不是属性讲授）：

| 项 | 取值 | 证据 | 等级 |
|---|---|---|---|
| `overflow-x` | `hidden` | p.1653 | 【正文代码块】 |
| `background-position` | `80% 80%` | p.1654 | 【正文代码块】 |
| `width` | `98.7vw`、`1200px`、`500px` | p.1656、1665、1676 | 【正文代码块】 |
| `height` | `50px`、`450px` | p.1656、1675 | 【正文代码块】 |
| `color` | `#254E2D`、`inherit`、`#6e4f54`、`black` | p.1658、1666、1664、1675 | 【正文代码块】 |
| `@font-face` + `font-family`/`src` | `@font-face { font-family:'三极行楷简体'; src: url(...) format('truetype'); }` | p.1660–1663 | 【正文代码块】 |
| `font-size` | `20px` | p.1666 | 【正文代码块】 |
| `overflow-wrap` | `break-word` | p.1668 | 【正文代码块】 |
| `text-indent` | `2em` | p.1669 | 【正文代码块】 |
| `text-align` | `center` | p.1672、1675 | 【正文代码块】 |
| `line-height` | `50px`、`30px` | p.1672、1676 | 【正文代码块】 |
| `letter-spacing` | `10px` | p.1676 | 【正文代码块】 |
| `margin` | `50px` | p.1677 | 【正文代码块】 |
| `background` | 线性渐变（`rgb(173,166,166), white, rgb(173,166,166)`） | p.1678 | 【正文代码块】 |

`overflow-x`、`overflow-wrap`、`@font-face`、`vw` 单位、`@font-face` 的 `src` 都不在本章属性讲授范围内，
候选策略不开放；反例 `n10.font-face.css` 即据此构造。

扩展阅读（p.1683–1701）与习题（p.1702–1786）不含属性讲授。习题第 10 题（p.1746–1755）用
`display:none` / `visibility:hidden` / `color:transparent` / `background-color:transparent` 作选项，
可作 3.8 取值的旁证。

## 3 仅示例出现（不进策略）的属性与取值

下表全部来自 `ch3/*.html`、`ch3/css/*.css`，正文未讲授，因此**不写进候选策略**。

| 属性/取值 | 出现位置 | 正文状况 |
|---|---|---|
| `min-height` | 13 个示例的 `.sample { min-height:32px; }` | 【未出现】 |
| `display: flow-root` | 同上 | 【未出现】（3.8 只有四个取值） |
| `outline`、`outline-offset` | `pseudo.html` `:focus-visible` | 【未出现】 |
| `:focus-visible` | `pseudo.html` | 【未出现】 |
| `-moz-border-radius` | `borders.html` `#case-24` | 【未出现】（正文 1139 主张移除厂商前缀） |
| `overflow` | `text.html` `#case-8` | 【正文代码块】（p.607） |
| `position`、`top`、`left` | `css/poem.css`（= 正文 p.97–102 片段） | 【正文代码块】 |
| `font-size: 1.5rem` | `font-inherit.html`（`rem` 单位在 p.319 讲授，取值 `1.5rem` 是示例新增组合） | 属性讲授，取值组合仅示例 |

## 4 候选策略

文件：`tests/fixtures/p3-corpus/ch03.policy.candidate.json`（`review_state` 保持 `needs_review`）。

- 结构完全等同 `courses/frontend/package/policies/ch03.json`（同字段、同顺序无关），仅改 `id` 为
  `ch03.policy.candidate` 以区分“候选”与“已安装”。
- `css_rules.properties`：**73 个属性**，其中 24 个带**精确取值集合**（共 121 个取值），其余 49 个用 `[]`（不限取值）。
- `css_rules.at_rules`：仅 `import`（3.2.3 讲授，p.169–171）。
- `js_rules`：`node_types`、`globals`、`allowed_members` 全空，`member_access: "deny"` —— 第 3 章不教 JS，
  空规则在 `app/policy/js.py` 中即“全部阻断”。
- `html_rules.tags` 39 个、`attributes` 12 个、`url_kinds = [relative, fragment]`。

### 4.1 精确取值清单（24 项）

| 属性 | 取值数 | 依据 |
|---|---|---|
| `display` | 4 | p.1221–1224 |
| `visibility` | 1（`hidden`） | p.1228–1234（正文只讲 hidden） |
| `text-align` | 4 | p.496 |
| `text-decoration` | 4 | p.540 |
| `text-transform` | 4 | p.549 |
| `text-overflow` | 2 | t.19 + p.610（`string` 被正文排除） |
| `white-space` | 5 | t.18 |
| `vertical-align` | 3 | p.999 |
| `font-style` | 3 | p.332 |
| `font-variant` | 2 | p.338 |
| `background-repeat` | 5（含 `no-repeat,repeat`） | p.742–745 + p.873 的双图层写法 |
| `background-attachment` | 3 | p.798–800 |
| `background-clip` | 3 | p.879 |
| `background-origin` | 3 | p.887 |
| `background-blend-mode` | 10 | t.27 |
| `border-style` / 4 个 `border-*-style` | 9 ×5 | p.1086、p.1089 |
| `border-collapse` | 2 | p.980 |
| `border-image-repeat` | 4 | p.1177 |
| `list-style-type` | 12 | p.1048、t.31 |
| `list-style-position` | 2 | p.1059 |

### 4.2 为什么 49 个属性用 `[]`（不限取值）而不是精确枚举

`properties` 的 `[]` 语义是“该属性不限取值”（`compiler.py` 的 `_property_values` 把空列表编译成 `None`），
必须给出理由才能用。本文只对下列两类用 `[]`，其余一律精确列举：

1. **正文以“类型/范围”讲授，而非以枚举讲授**：`color`、`background-color`、`border-color`（颜色名/十六进制/rgb/rgba）、
   `font-family`（字体名或字族名）、`font-size`（关键字 + 长度 + 百分比）、`font-weight`（明确“1～1000 范围内的数值”）、
   `width`/`height`/`margin`/`padding`/`padding-top`/`padding-bottom`/`text-indent`/`line-height`/`letter-spacing`/
   `word-spacing`/`border-width`/`border-*-width`（长度与百分比）、`background-position`（关键字 + 长度 + 百分比，表3-11）、
   `background-size`（`length` / `percentage` / `cover` / `contain` 四类）。
   这类属性的取值是连续量，枚举具体数值会拒绝正文同样允许的写法（例如 p.319 的 `1.5em` 与 p.460 的 `150%` 同属百分比）。
2. **正文以“一次设置多个子属性”讲授的简写**：`font`（p.342–343）、`background`（p.807）、`border`（p.1097–1098）、
   `border-top/right/bottom/left`（p.1101）、`border-image`（p.1170）、`box-shadow`（p.1141）、
   `text-shadow`（p.626）、`border-radius` 与四个角半径、`border-image-source/slice/width/outset`、
   `list-style-image`、`content`（p.1498–1501）。
   简写的子值组合由 CSS 语法约束，无法用扁平列表穷举；这里保留属性名白名单，取值交给 CSS 语法本身。

### 4.3 刻意不开放的项与理由

| 未开放 | 理由 |
|---|---|
| `flex`、`grid`、`inline-flex`、`flow-root`、`justify-content`、`gap`、`flex-flow`、`grid-*`、`inset` | 3.8 只有四个 display 取值；正文其余部分从未讲授（C17、C18） |
| `position`、`top`、`right`、`bottom`、`left`、`z-index` | 只在 3.2.1 的代码片段里（p.97–102），正文未讲授 |
| `float` | 只在 `::first-letter` 可用属性清单里（p.1487），不是普通属性讲授 |
| `overflow`、`overflow-x`、`overflow-wrap`、`max-*`、`min-height`、`min-width` | 第 4 章内容；只有 3.5 代码里一处 `overflow:hidden`（p.607）与项目六步骤 |
| `outline`、`outline-offset` | 仅示例出现（`pseudo.html`） |
| `transition`、`transform`、`animation`、`@keyframes` | 第 5 章内容，本章未出现 |
| `@font-face`、`@media`、`@supports`、`@layer`、`@container`、`@charset` | 3.2.3 只讲授 `@import`；`@font-face` 仅项目六步骤出现 |
| `-webkit-*`、`-moz-*` 等厂商前缀 | 正文明确按标准写法讲授（p.1139），前缀仅示例残留 |
| `list-style`（简写） | 正文只讲三个子属性（p.1046–1065），未讲简写 |
| `padding-left`、`padding-right`、`margin-top` 等 | **证据缺口**：正文只出现 `padding`（p.1004）、`padding-top`（p.1024）、`padding-bottom`（p.1025）和 `margin`（p.146），从未出现 `padding-left/right`、`margin-*`。按“只列正文出现过的”未开放；审查时若认为应由简写推导，需要正文补证或明确授权（见 §8） |

## 5 正例集（`positive/`）

15 组示例按编号复制（原教材文件未改动），外部样式表放入 `positive/css/`：

```
3-1.css-create.html   3-2.basic-selectors.html  3-3.font-inherit.html  3-4.text.html
3-5.colors.html       3-6.backgrounds.html      3-7.gradients.html     3-8.table.html
3-9.list.html         3-10.borders.html         3-11.display.html      3-12.relations.html
3-13.attributes.html  3-14.pseudo.html          3-15.cascade.html
css/3-1.poem.css      css/3-1.poem-list.css     css/3-15.cascade-external.css
```

`images/` 未复制：原教材图片是二进制素材，判定只检查 `href/src` 是否为项目内相对地址，不要求文件存在；
图片缺失不影响策略判定，但会让浏览器预览空白（属素材问题，不是语料问题）。

### 5.1 用候选策略实测正例（这是本轮最重要的结论）

| 文件 | 判定 | 触发的错误码 |
|---|---|---|
| `3-1.css-create.html` | **pass** | `HTML_EXTERNAL_SHEET`（提示性，不阻断） |
| `3-2.basic-selectors.html` | **pass** | — |
| `css/3-1.poem-list.css` | **pass** | — |
| `css/3-15.cascade-external.css` | **pass** | — |
| `3-3.font-inherit.html` | fail | `min-height`、`display:flow-root` |
| `3-4.text.html` | fail | 同上 + `overflow` |
| `3-5.colors.html` | fail | 同上 |
| `3-6.backgrounds.html` | fail | 同上 |
| `3-7.gradients.html` | fail | 同上 |
| `3-8.table.html` | fail | 同上 |
| `3-9.list.html` | fail | 同上 |
| `3-10.borders.html` | fail | 同上 + `-moz-border-radius` |
| `3-11.display.html` | fail | 同上 + `target` 属性 |
| `3-12.relations.html` | fail | 同上 |
| `3-13.attributes.html` | fail | 同上 + 外链 `href`（`HTML_URL_DENIED`） |
| `3-14.pseudo.html` | fail | 同上 + `outline`、`outline-offset` |
| `3-15.cascade.html` | fail | 同上（另有 `HTML_EXTERNAL_SHEET` 提示） |
| `css/3-1.poem.css` | fail | `position`、`top`、`left` |

13 个 html 正例全部失败，第一条阻断都相同：`.sample { min-height:32px; display:flow-root; }`
（第 14 个失败文件 `css/3-1.poem.css` 的首条阻断是 `position`）。
这不是判定实现的缺陷，而是示例脚手架与本章讲授范围的冲突（C17）。语料线不为了让正例通过而放宽
`display`；是否修改示例脚手架或补讲 `flow-root`，由教材侧决定。

可用于“不误杀”回归的最小正例：`3-1.css-create.html`、`3-2.basic-selectors.html`、
`css/3-1.poem-list.css`、`css/3-15.cascade-external.css`（4 个，全部 pass）。

## 6 反例集（`negative/`）

12 个文件，每个旁边有同名 `.md` 说明越界点、期望错误码与教材证据。均实测为 `fail`，
唯一例外 `n06` 为 `unknown`（同样阻断）。

| 文件 | 越界类型 | 实测首条错误码 |
|---|---|---|
| `n01.display-flex.html` | `display:flex` + `justify-content` | `CSS_VALUE_DENIED` |
| `n02.display-grid.css` | `display:grid` + `grid-template-columns` + `gap` | `CSS_VALUE_DENIED` |
| `n03.display-var.css` | `var(--mode)`、`var(foo, grid)`、自定义属性 | `CSS_PROPERTY_DENIED` / `CSS_UNKNOWN` |
| `n04.escaped-property.css` | `d\69 splay`、`dis/**/play`、`DISPLAY: FLEX` | `CSS_VALUE_DENIED` / `CSS_UNKNOWN` |
| `n05.at-media.css` | `@media` 内藏 flex | `CSS_AT_RULE_DENIED` |
| `n06.import-remote.css` | `@import` 外部 https 地址 | `CSS_UNKNOWN` |
| `n07.position.css` | `position/top/left/z-index` | `CSS_PROPERTY_DENIED` |
| `n08.flex-shorthand.css` | `flex`、`flex-flow`、`grid-area`、`gap`、`inset` | `CSS_PROPERTY_DENIED` |
| `n09.float-animation.css` | `float`、`transition`、`transform`、`animation` | `CSS_PROPERTY_DENIED` |
| `n10.font-face.css` | `@font-face` + `src` | `CSS_AT_RULE_DENIED` |
| `n11.script-inline.html` | `<script>` + 内联 `style="display:grid"` | `HTML_TAG_DENIED` / `CSS_VALUE_DENIED` |
| `n12.forbidden-tags.html` | `iframe`、`form`、`input`、`button` | `HTML_TAG_DENIED` |

## 7 矛盾清单（保留原文证据，不自行调和）

### C1 章节范围：不存在 3.11–3.14

任务描述按 3.1–3.14 分节，但教材目录与正文都止于 `3.10.2 层叠`：

- 目录：`D:/学习/前端教材/New/本科目录+ai.docx` 第 62 段“第3章 CSS常用属性”至第 92 段“3.10.2 层叠 ”，
  之后第 106 段已是“4.3.1 Flex容器与项目”。
- 正文：最后一个第 3 章标题为 `3.10.2  层叠（p.1611）`，`p.1632` 起是“项目六”。

即第 3 章只有 **10 个二级节、共 35 个标题**。本文不虚构 3.11–3.14。

### C2 `3.9.1` 在正文里不是标题

- 目录第 87 段：`3.9.1 层次选择器`。
- 正文 `p.1284`：文本是 `3.9.1  层次选择器`，但样式是**普通段落**，35 个 `heading` 中没有它
  （`3.9 进阶选择器（p.1281）` 之后直接是 `3.9.2 属性选择器（p.1363）`）。

影响：按标题切分章节的实现会把 3.9.1 的内容并进 3.9，或整体漏掉这一小节的边界。

### C3 目录里残留编辑批注

目录第 89 段原文：`3.9.3 伪类与伪元素选择器（:is()、:where()、:has()可以放在3.9.3末尾）`，
括号内是写给作者的安排说明，不是标题文字。

### C4 前言的任务分配漏掉 3.7

- `p.18`：项目六“针对3.1-3.6节”。
- `p.19`：项目七“复杂选择器、优先级、表格及边框：针对3.8-3.10”。

项目七标题含“表格及边框”（对应 3.7），但给的区间 3.8–3.10 不含 3.7。3.7 无项目归属。

### C5 项目编号与课程包不一致

- 正文：`项目六 李白个人成就页面（p.1632）`、`项目七 李白代表作品页面（3）`（p.19）。
- 课程包：`assignments/P04/assignment.json` 标题为“项目四 杜甫个人成就页面（1）——字体、文本、颜色与背景”，
  `P05` 为“项目五 李白代表作品页面（2）——选择器、优先级、表格与边框”。

两处项目号、人物、序号都对不上（正文项目六=李白成就，课程包 P04=杜甫成就；正文项目七=李白作品（3），课程包 P05=李白作品（2））。

### C6 3.2.1 引用定位属性却不讲

`p.97–102`：

```
    position: relative;
    ...
    position: absolute;
    top: 10px;
    left: 380px;
```

3.2.1 的正文只在讲“表现层”，从未说明 `position/top/left` 的作用与取值；全书也没有其他位置讲授定位。
同一片段在 `ch3/css/poem.css` 中原样存在。

### C7 3.6.2 的 `background-size` 与示例不符

- 正文 `p.830–833`：`div{ width:300px;height:300px;border:1px solid lightblue; background-image:url(images/back2.gif);
  background-repeat:no-repeat; background-size:cover; }`
- 示例 `backgrounds.html` `#case-size .sample div`：同样的宽高与图片，但写的是 `background-size:80px 60px;`

### C8 3.6.2 §9 的混合模式示例在示例文件中不存在

正文 `p.870–875` 给出 `#myDIV { ... background-image:url("images/bdd.jpg") ,url("images/bx.jpg");
background-blend-mode:multiply; }`，并称“示例3-6的原示例3-16区块”。
`backgrounds.html` 里没有 `myDIV`、没有 `background-blend-mode`，只有 `#case-16` 的 `background-origin` 演示。

### C9 3.6.3 两处“代码见 gradients.html”落空

- `p.953`：“可以通过size参数来定义渐变的大小……代码见ch3/gradients.html文件。”
- `p.955`：`radial-gradient(closest-side at 60% 55%, red, yellow, black);`
- `p.958`：`radial-gradient(circle, red, yellow, green);`

`gradients.html` 只有 `#case-17`～`#case-20` 四个区块（线性、重复线性、透明、重复径向），
没有 `closest-side`/`at 60% 55%`/`circle` 的任何演示。

### C10 项目六的三处笔误/自相矛盾

- `p.1659`：“使用@font-fice{}引入本地字体”——`@font-fice` 不是合法 at 规则。
- `p.1659` 写“三级行楷简体”，`p.1660` 的代码写 `font-family:'三极行楷简体'`，同段两处不一致。
- `p.1651` 要求“固定在页面右下侧80% 90%的位置”，`p.1654` 的代码是 `background-position: 80% 80%;`。

### C11 项目六素材未随教材提供

`p.1643` 要求打开“libai-achievement.html”，`p.1674` 要求使用“空白的外部样式表libai-achievement.css”，
`p.1661` 引用 `./font/三极行楷简体-粗.ttf`。`D:/学习/前端教材/New/第三章/` 下只有 `ch3/`（含 `images/`），
没有这三个文件。

### C12 圆角半径：正文 15px，示例 5px 且仍带厂商前缀

- 正文 `p.1133`：`border-radius:15px;`，`p.1135`：“将圆角半径设为15px”。
- 示例 `borders.html` `#case-24 .sample div`：`border-radius:5px;` 且紧跟 `-moz-border-radius:25px;`。
- 正文 `p.1139` 的修改说明称“合并边框相关演示并移除为旧浏览器重复罗列的厂商前缀”，与示例文件的实际内容相反。

### C13 `border-image` 切片个数不一致

- 正文 `p.1185`：`border-image:url(border.png) 30 30 30 30 repeat;`
- 正文 `p.1199`：`border-image:url(images/border.png) 30 30 round;`
- 示例 `borders.html` `#case-26`：`border-image:url(images/border.png) 30 round;`（单值）

单值 `30` 与正文的 `30 30`/`30 30 30 30` 在切片参数个数上不同。

### C14 表格示例的颜色值与正文不同

- 正文 `p.1029`：`#test tr.even td { color:#000fff; ... }`
- 示例 `table.html`：`color:#000000;`

`#000fff` 与 `#000000` 是两种颜色，正文文字（p.1040“效果如图3-28所示”）无法同时对应两份代码。

### C15 3.5 的文字片段与 `text.html` 不一致

- 正文 `p.557–558`：`li { text-transform: capitalize; text-indent: 2em; }`；示例 `text.html` `#case-7 .sample li`
  只有 `text-transform: capitalize;`，没有 `text-indent`。
- 正文 `p.519–520` 用 `h1 { word-spacing: 6px; }`、`p { word-spacing: -3px; }` 演示字间隔；
  示例改用 `pre#p11 { word-spacing: 6px; }` 与 `pre#p12 { letter-spacing: -3px; }` ——
  第二个规则从 `word-spacing` 换成了 `letter-spacing`，`-3px` 的演示对象变了。

### C16 属性选择器示例使用外部链接

`attributes.html` 中 `a[href="https://www.ujn.edu.cn"]`、`href="http://w3school.com.cn"`、
`href="https://www.tsinghua.edu.cn"` 均为带协议的外部地址；正文 `p.722` 建议“由于网站在部署时会改变存放位置，
建议使用相对地址”，课程包 `external_network: false`。判定结果是 `HTML_URL_DENIED`（示例无法通过自身策略）。

### C17 13 个示例共用 `display:flow-root` 脚手架（本轮最大的策略冲突）

`font-inherit.html`、`text.html`、`colors.html`、`backgrounds.html`、`gradients.html`、`table.html`、
`list.html`、`borders.html`、`display.html`、`relations.html`、`attributes.html`、`pseudo.html`、`cascade.html`
共 13 个文件都含：

```css
.sample {
    min-height:32px;
    display:flow-root;
}
```

而 3.8 只讲授 `none/block/inline/inline-block`（`p.1221–1224`），`flow-root` 与 `min-height` 全章未出现。
按契约 §8 与本次判定规则，`flow-root` 一律不进策略，于是这 13 个文件全部被拒。
**这是教材示例与教材讲授范围之间的冲突，不是判定实现的 bug。** 可选处置（需教材侧决定）：

1. 示例脚手架改用本章已讲授的写法（例如用 `overflow:hidden` 或直接去掉 `.sample` 的两条声明）；
2. 在 3.8 补讲 `flow-root`（同时要补 `min-height`），再放开策略；
3. 承认「示例脚手架」不属于教学内容，在语料侧为脚手架单独建一份“非教学用例外”清单。

### C18 习题参考答案多出一种题型

- 正文习题只有 `一．选择题（p.1703）` 与 `二．讨论题（p.1768）`。
- `习题参考答案.txt` 第 6 行有“三、读代码写出运行结果”，并给出两小题答案（`li + li` 与 `:nth-child` 计数）。

正文没有对应的第三大题。

### C19 表3-12 的取值集合以省略号收尾

正文 `p.838`：`background-blend-mode: normal|multiply|lighten|color-dodge|saturation|color|……;`，
表3-12（`t.27`）列出 10 个值（含 `screen/overlay/darken/luminosity`，但语法行未列）。
候选策略取表3-12 的 10 个值；这属于“表与语法行不一致”，不是遗漏。

### C20 既有候选 `tests/fixtures/policy/candidate_ch03.json` 与本次取证不一致

该文件（策略线产出）开放了正文未讲授的项：

- `display` 含 `flow-root`（C17 的冲突项）；
- `min-height`、`outline`、`outline-offset`、`overflow`、`-moz-border-radius`；
- `visibility` 含 `visible`/`collapse`，正文只有 `hidden`（`p.1228–1234`）；
- `text-align` 含 `start`/`end`，正文四值（`p.496`）；
- `list-style-type` 只列 5 个，正文列 12 个（`p.1048`、`t.31`）；
- `border-style`/`border-width`/`border-collapse`/`border-image-repeat` 用 `[]` 不限取值，而正文有明确关键字表；
- 未开放 `background-blend-mode`、`border-top-left-radius` 等正文明确讲授的项；
- `js_rules` 为 `{}`（语义等价于全阻断，与本文 `{node_types:[], globals:[], member_access:"deny", allowed_members:[]}` 等价，
  但显式写出四项更便于审查）。

本文件不做评分，只列出差异，供策略线合并时对照。

## 8 策略仍缺的证据

1. **`display` 的第五值**：`.sample` 脚手架用了 `flow-root`。要么教材补讲，要么示例改用本章写法（C17）。
2. **定位属性归属**：`position/top/left` 在 3.2.1 出现却不讲（C6）。第 4 章是否承接、3.2 是否收窄示例，需要教材侧定。
3. **`padding-left/right`、`margin-*` 缺失**：正文只有 `padding`、`padding-top`、`padding-bottom`、`margin`。
   若第 4 章才讲盒子四边，本章 P04/P05 的学生代码会用到 `padding-left` 而被拒——需要明确“本章允许的边距写法”。
4. **`overflow` 的边界**：3.5 的单行省略标准写法（`t.20`“常见的单行省略号写法是限定宽度，并组合
   white-space:nowrap、overflow:hidden 和 text-overflow:ellipsis”）**要求** `overflow:hidden` 才能复现效果，
   但 `overflow` 从未被讲授。这是“示例可运行”与“策略严格”之间的硬冲突，比 C17 更难绕开。
5. **`@font-face` 的定位**：项目六给了完整写法（`p.1660–1663`），3.4 却不讲；如果项目六要能被 AI 辅助完成，
   至少需要一处正文说明或把它列入“素材引入”白名单。
6. **`background-blend-mode` 值域不完整**（C19），且 §9 的示例区块在示例文件中缺失（C8），无法用示例交叉验证。
7. **`text-decoration` 的组合写法**：正文说“还可以组合设置线型和颜色”（`p.540`），但没有给任何组合示例，
   候选只列 4 个单值，`none red`/`underline dotted` 之类会被拒；需要正文补一个组合示例才能放开。
8. **`width`/`height` 的适用范围**：正文在 3.7.1 只对 `table`/`tr` 讲，在 3.6.2/3.7.3 的容器里用。
   候选按“属性级”开放，没有按选择器限定——现有 schema 表达不了“只允许在表格上用”，这是结构限制，不是证据缺失。
9. **`vertical-align` 的其余取值**：正文只给 `top/middle/bottom`（`p.999`），表3-2 之外没有取值表；
   若 P05 要用 `baseline`，需要正文补证。
10. **HTML 标签的边界**：正文没有一处集中列出“第 3 章允许的标签”，候选的 39 个标签是从
    3.2.1 结构代码、3.2.3 附加方式、项目六语义元素、3.9 选择器示例反推的；建议教材或课程包给出一份显式清单，
    否则 `dl/dt/dd`、`figure/figcaption`、`code` 这类第 2 章已学的标签会被无故拒绝。
