# astep-agent 官网

项目全称为「分阶约束·渐进引导：多智能体协同的前端开发智能助学环境」。

这是项目的独立官网，包含产品介绍、课程体系、助教角色图谱、工作台交互演示，以及三层进程信任边界（WebView2 + Rust Tauri + Python Sidecar）与五大工程细节（LangGraph 17 节点状态机、分阶 AST 策略内核、原子 Diff 事务与恢复、FTS5 双语检索与公平记忆、模型网关与离线安全）。首屏使用 P08 工作台截图的项目文件、代码和预览区域，并展示当前的助教协作流程。交互演示使用固定样例，包含提问、查看方案、按需生成、逐项审阅和应用。演示中的庐山瀑布是随页面打包的原创插画。

## 本地开发

在仓库根目录运行（Windows PowerShell 可用 `npm.cmd`）。

```bash
npm ci --ignore-scripts
npm run dev:showcase
```

浏览器打开 [本地官网](http://127.0.0.1:4174/)。

## 构建并部署

```bash
npm run build:showcase
npm run preview:showcase
```

将 `apps/showcase/dist/` 中的全部文件上传到服务器的站点目录，保留 `index.html` 与 `assets/` 的相对位置。让 Nginx、Caddy 或其他静态文件服务器提供 `index.html` 即可。官网支持部署在域名根目录或 `/showcase/` 这样的子目录，访问子目录时应保留结尾的 `/`。官网页面使用锚点导航，无需 SPA 路由回退。

官网默认跟随系统浅色或深色外观，页眉可手动选择浅色或深色；选择仅保存在当前浏览器。服务器只需要提供静态文件。页面中的 AI 助教与 Diff 使用预设案例，交互状态在刷新后重置。

## 开源与下载入口

官网包含以下外链（均以新标签页打开，`rel="noopener noreferrer"`）：

- GitHub 开源仓库：[`praxpur/AStep-Agent`](https://github.com/praxpur/AStep-Agent)
- Windows 桌面版 `v0.3.0` 发布说明与 SHA256 校验：[`releases/tag/v0.3.0`](https://github.com/praxpur/AStep-Agent/releases/tag/v0.3.0)
- Windows 桌面版 `v0.3.0` 安装包直链：[`FrontendLearningAgent-0.3.0-x64-setup.exe`](https://github.com/praxpur/AStep-Agent/releases/download/v0.3.0/FrontendLearningAgent-0.3.0-x64-setup.exe)
- 在线网页工作台：`/workbench/`

## 演示插画来源

[`lushan.webp`](src/assets/lushan.webp) 使用内置 ImageGen 生成，转为 WebP 随页面发布。

> Use case: illustration-story. Asset type: hero artwork inside a miniature example website about Tang poetry, for an educational web development workbench showcase. Create an original Chinese ink-and-color landscape illustration in wide landscape 3:2, a lone slender waterfall down pale rocky Lushan cliffs into a misty lake, layered mountains and a small pine branch. Modern editorial take on shanshui, tactile paper grain with sophisticated brush definition. Lavender blue, smoky indigo, pale amber and peach dawn, soft off-white mist. Keep main waterfall and richer cliffs in the right half, and the upper-left and middle-left luminous and low detail for a real HTML dark title overlay later. Increase visual contrast and give a few deeply colored foreground forms to the right and bottom. Full-bleed composition, with no lettering, seals, borders, mockup, or watermark.
