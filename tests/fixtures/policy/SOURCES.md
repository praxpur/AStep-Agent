# P3 策略夹具来源

## 候选策略：只有一份

`tests/fixtures/p3-corpus/ch03.policy.candidate.json`（语料线按第 3 章正文逐节提取）。
测试直接读取该文件，本目录**不再保留副本**，避免两份候选漂移。

### 与第一轮自拟候选的差异（本目录已整体切到语料线版本）

第一轮的 `policy/candidate_ch03.json`（52 个属性）已删除，采用语料线的 73 个属性。差异：

| 项 | 第一轮自拟 | 采用（语料线） |
|---|---|---|
| 属性总数 | 52 | 73 |
| `display` | `block/inline/inline-block/none/flow-root` | `none/block/inline/inline-block`（去掉 flow-root，C17） |
| `min-height` | 放行 | **未开放**（示例脚手架，正文未讲） |
| `overflow` | 放行 | **未开放**（第 4 章） |
| `outline` / `outline-offset` | 放行 | **未开放**（仅 3-14 示例出现） |
| `-moz-border-radius` | 放行 | **未开放**（厂商前缀非教学内容） |
| `list-style`（简写） | 放行 | **未开放**（正文只讲三个子属性） |
| `visibility` | `visible/hidden/collapse` | 仅 `hidden` |
| `font-weight` | 13 个关键字/数字 | 空（只限属性名，不限取值） |
| `border-style` / `background-repeat` / `background-clip` / `background-origin` / `border-collapse` / `border-image-repeat` | 空（不限取值） | 明确取值集合 |
| `text-align` | 含 `start/end` | `left/center/right/justify` |
| `list-style-type` | 5 值 | 12 值（取自正文表 3-7 的取值） |
| 新增属性 | — | `background-blend-mode`、`vertical-align`、`border-{top,right,bottom,left}` 及其 `-style/-width/-color`、四角 `border-*-radius`、`border-image-{source,slice,width,outset,repeat}`（共 27 个） |
| 标签 | 31 | 39（含 `h5/header/nav/main/footer/address`） |
| 属性（HTML） | 含 `target` | 不含 `target` |

## positive_teaching/：教学子集（18 个，必须 100% pass）

来自 `tests/fixtures/p3-corpus/positive/` 的逐份副本，改动只有"删掉正文未讲授的东西"，策略不放宽：

| 文件 | 删改 | 理由 |
|---|---|---|
| 13 个页面（3-3 … 3-15） | 删除公共 `.sample { min-height:32px; display:flow-root; }` 规则块 | C17：示例脚手架 vs 正文只讲四个 `display` 取值 |
| `3-4.text.html` | 删 `overflow:hidden;` | 第 4 章内容，仅示例出现 |
| `3-10.borders.html` | 删 `-moz-border-radius:25px;` | 厂商前缀，非教学内容 |
| `3-14.pseudo.html` | 删 `outline:…`、`outline-offset:…` | 仅示例出现，正文未讲 |
| `3-11.display.html` | 删 `target="_blank"`（3 处） | HTML 属性策略未开放 `target` |
| `3-13.attributes.html` | 3 个外链 `href` 改 `external-link.html` | C16：外链与 `external_network:false` 冲突；`<style>` 里的选择器字符串逐字保留 |
| `css/3-1.poem.css` | 删 `position/top/left` | 第 4 章盒模型与定位 |

每个文件的文件头都写了注释：

- HTML：`/* derived from ch3/xxx.html; .sample scaffold removed (textbook contradiction C17) */`（在自己的 `<style>` 内），
  body 级改动另有一条 `<!-- derived from ch3/xxx.html; … -->`；
- CSS：`/* derived from ch3/css/xxx.css; no .sample scaffold in this file */`。

`3-1.css-create.html`、`3-2.basic-selectors.html`、`css/3-1.poem-list.css`、`css/3-15.cascade-external.css`
本来就不含脚手架，只加了来源注释。

## p3-corpus/positive/：原样文件（锁定为 fail）

不复制、不修改；测试直接读语料线目录，用来锁 C17 与其余已知偏差：

- 13 个页面 fail，首条阻断恒为 `CSS_PROPERTY_DENIED`（`min-height`），随后必现 `display:flow-root` 的 `CSS_VALUE_DENIED`；
- `css/3-1.poem.css` fail，首条为 `CSS_PROPERTY_DENIED`（`position`）；
- `3-1.css-create.html`、`3-2.basic-selectors.html`、`css/3-1.poem-list.css`、`css/3-15.cascade-external.css` pass。

## p3-corpus/negative/：反例集（12 个）

`tests/test_policy_patch.py::test_corpus_negatives_are_blocked` 直接复用这 12 个文件（不再复制），
断言状态与必备错误码；`n06` 保持 `unknown`（同样阻断）。

## 待主实施者裁决

1. **CSS `url()` 口径**（未收紧，仅记录）：目前只拒绝带协议（`http:`/`https:`/`data:` 等）与协议相对 `//`，
   **允许** `../images/xxx`、`/i/eg_smile.gif` 这类相对/绝对路径引用。理由是 `poem.css`（`url("../images/timg1.jpg")`）
   与 `backgrounds.html`（`url('/i/eg_smile.gif')`）是真实示例，收紧会误杀。是否要在 P3 统一按项目根判定越界，等你定。
2. **`display` 第五值 `flow-root`**（C17）：教材要么补讲、要么示例改用本章写法；在那之前策略不开。
3. **`visibility` 只开 `hidden`**：`visible` 是默认值，写成显式声明也会被拒；是否要放行默认值。
4. **`target` 属性**：3-11 示例有，正文未讲；现未开放。
5. **C16 外链**：`attributes.html` 的教学价值依赖外链地址，示例侧是否改为项目内地址由教材/示例线决定。
