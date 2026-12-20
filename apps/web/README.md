# AStepAgent 网页工作台

网页版复用桌面端 React 19、Monaco Editor 和 Python 智能体。部署后通过浏览器访问，课程和项目代码保存在服务器的独立学习工作区。

## Docker Compose 部署

在仓库根目录执行以下命令，需要 Docker 和 Compose。

```bash
cp apps/web/deploy.env.example .env
```

编辑 `.env`，将 `FLA_WEB_ACCESS_CODE` 设为至少 12 个字符的随机访问码，并按需配置 OpenAI 兼容接口。

```dotenv
FLA_WEB_ACCESS_CODE=替换成自己的随机访问码
FLA_WEB_PROVIDER_URL=https://your-model-gateway.example/v1
FLA_WEB_PROVIDER_MODEL=模型ID
FLA_WEB_API_KEY=模型密钥
FLA_WEB_NATIVE_SCHEMA=true
```

```bash
docker compose up -d --build
docker compose ps
```

在服务器本机访问 `http://127.0.0.1:8080/`，输入访问码即可进入工作台。无需模型接口也可使用课程、项目编辑、预览、素材导入、快照和导出。

### 域名和 HTTPS

生产部署时保留 Compose 默认回环端口，配置 `.env` 中的公开域名和安全 Cookie。

```dotenv
FLA_WEB_PUBLIC_ORIGIN=https://learn.example.com
FLA_WEB_SECURE_COOKIE=true
```

例如使用同一台服务器上的 Caddy，替换以下域名，并让 DNS 指向服务器。

```caddyfile
learn.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

更新环境变量后执行 `docker compose up -d`。访问页面、RPC、预览和下载都经由同一域名，当前版本部署在域名根路径。如果通过 Nginx 代理，上传体积上限至少设为 `102m`，代理读取超时建议设为 `180s`。

## 从源码运行（Windows 本地）

```powershell
uv sync --frozen
npm.cmd ci --ignore-scripts
npm.cmd run build:web
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\.venv\Scripts\python.exe -m playwright install chromium
$env:PYTHONPATH = "$PWD\services\agent"
.\.venv\Scripts\python.exe -m app.web_server
```

浏览器访问 `http://127.0.0.1:8080/`。在默认回环地址下且没有设置访问码时，浏览器自动建立独立工作区。配置模型时可在启动前设置 `FLA_WEB_PROVIDER_URL`、`FLA_WEB_PROVIDER_MODEL`、`FLA_WEB_API_KEY` 三个环境变量。

Linux 源码运行使用相同的构建命令，执行 Python 时用 `.venv/bin/python`，并以 `export PYTHONPATH="$PWD/services/agent"` 设置模块路径。

## 已支持的能力

- 十章十三项目和十三位智能体，章节知识检索、AI 问答和任务编排、代码提案与 Diff 逐项确认。
- 浏览器内 Monaco 编辑、项目上传和新建、项目派生、素材上传、实时 HTML/CSS/JS 预览。
- 学习画像、记录、快照与恢复、站点检查、浏览器 ZIP 下载。
- P01 Git 初始化、查看状态、暂存、提交以及有限的项目终端命令。

模型地址、模型 ID 和密钥由服务端统一配置。浏览器的设置页展示配置状态，提供连接测试。

## 工作区和数据

每个浏览器首次登录后得到一个专属 Cookie，对应服务器中一个随机标识的独立工作区。刷新浏览器和重启服务后，使用原 Cookie 可以继续打开自己的项目。当前版本采用共享访问码及浏览器工作区方式，适合课程试用、小规模受控部署，默认最多 32 个工作区。它没有独立学生账号、跨设备身份恢复和管理员面板。清理 Cookie、换浏览器或无痕窗口会分配新工作区。

Compose 使用 `astep_web_data` 持久化卷保存数据库、项目、快照和学习画像。源码运行默认目录为 `build/web-data`。可通过 `FLA_WEB_DATA_DIR` 自定义存储位置，部署管理员应按需备份数据卷。

## 浏览器环境差异

- 浏览器无法直接控制用户电脑上的外部编辑器和文件管理器。使用目录上传、素材上传和 ZIP 下载完成文件交换。
- Web 项目终端支持 `pwd`、`ls`/`dir`、`cd`、`clear`、`git status`、`git log --oneline`、`git diff`、`git add .`、`git commit -m "消息"`。服务器系统 Shell 不对学生开放。
- 实时预览在受限 iframe 内运行，允许项目页面脚本和同源静态素材，浏览器 `localStorage`、跨域资源请求和外部网络访问受到沙盒限制；课程中的存储与多视口检查可通过后端独立 Chromium 工具执行。
- 实时预览链接包含临时随机访问标识，请按需分享；服务重启后旧预览链接会失效。
- 后端独立 Chromium 需要已安装的对应浏览器组件，Docker 构建阶段会自动安装。

## 更新和运行状态

```bash
docker compose up -d --build
docker compose logs -f astep-web
```

`GET /healthz` 用于服务存活探测。更新时保留数据卷即可继续使用已建立的工作区。
