"""HTTP entry point for the browser workbench, using the existing agent dispatch."""

import asyncio
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import subprocess
import time
import zipfile
from concurrent.futures import CancelledError
from email import policy
from email.parser import BytesParser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from pydantic import ValidationError

from .browser import inject_project_assets
from .git_assist import git_status_summary
from .image_generation import ImageDrafts
from .main import METHODS, dispatch
from .paths import ALLOWED_EXT, inside, no_links, relative_name
from .protocol import Fault, MAX_LINE, Request
from .providers import is_allowed_provider_url
from .runtime.service import TaskService
from .workspace import MAX_FILE, MAX_FILES, MAX_PROJECT, Workspace


ROOT = Path(__file__).resolve().parents[3]
COOKIE = "astep_session"
TOKEN_RE = re.compile(r"[a-f0-9]{64}")
SESSION_DIR_RE = re.compile(r"[a-f0-9]{32}")
DENIED_METHODS = {
    "system.shutdown", "course.import", "workspace.open_external", "workspace.tools.save",
    "probe.provider", "probe.preview", "probe.delay", "probe.echo",
}
GRANT_METHODS = {
    "project_parent": "project.create", "project_derive": "project.derive",
    "project_open": "project.open", "asset": "asset.import",
    "export": "export.site", "release_export": "release.export",
}
def normalize_base_path(value):
    text = (value or "").strip()
    if not text or text == "/":
        return ""
    if not text.startswith("/"):
        text = "/" + text
    text = text.rstrip("/")
    if not re.fullmatch(r"/[a-zA-Z0-9._\-/]+", text) or ".." in text.split("/") or "//" in text:
        raise ValueError("FLA_WEB_BASE_PATH must be a clean URL path prefix such as /workbench")
    return text


def preview_csp(origin, capability, project_id, base_path=""):
    source = f"{origin}{base_path}/preview/{capability}/p/{quote(project_id, safe='')}/"
    return (
        f"sandbox allow-scripts; default-src 'none'; script-src {source} 'unsafe-inline'; "
        f"style-src {source} 'unsafe-inline'; img-src {source} data: blob:; media-src {source} blob:; "
        f"font-src {source} data:; connect-src 'none'; frame-src 'none'; worker-src 'none'; "
        "object-src 'none'; base-uri 'none'; form-action 'none'"
    )


def token():
    return secrets.token_hex(32)


def fault_result(exc):
    return {"code": exc.code, "message": exc.message, "details": exc.details, "retryable": False}


class BrowserWorkspace:
    def __init__(self, home, config, base_path=""):
        self.home = home
        self.config = config
        self.base_path = base_path
        self.work = Workspace(home / "agent", token())
        self.work.image_drafts = ImageDrafts()
        self.work.task_service = TaskService(self.work)
        self.work.background_task_dispatch = True
        self.tasks = {}
        self.grants = {}
        self.previews = {}
        self.downloads = {}
        self.projects = home / "projects"
        self.projects.mkdir(exist_ok=True)
        self.transfers = home / "transfers"
        self.transfers.mkdir(exist_ok=True)
        # Transfers are temporary; after a restart no grant or download ticket remains valid.
        for folder in self.transfers.iterdir():
            if TOKEN_RE.fullmatch(folder.name) and folder.is_dir() and not folder.is_symlink():
                self.remove_transfer(folder)
        # A web workspace always stays inside its own persistent session directory.
        self.work.setting("external_tools", {"sandbox_root": str(home / "sandboxes")})
        self.secrets_path = home / "provider_secrets.json"
        self.provider_secrets = self._load_provider_secrets()
        if config["base_url"] and self.work.provider_get("primary")["status"] != "configured":
            desired = (config["base_url"], config["model"], config["native_schema"])
            self.work.provider_save({"id": "primary", "base_url": desired[0], "model": desired[1],
                                     "native_schema": desired[2], "secret_reference": "not_configured",
                                     "_host_nonce": self.work.host_nonce})
            self.work.setting("active_provider", "primary")

    def _load_provider_secrets(self):
        if not self.secrets_path.is_file() or self.secrets_path.is_symlink():
            return {}
        try:
            data = json.loads(self.secrets_path.read_text(encoding="utf-8"))
            return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
        except (ValueError, OSError):
            return {}

    def _save_provider_secrets(self):
        tmp = self.secrets_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.provider_secrets, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.secrets_path)

    def _secret_for(self, profile_id):
        if profile_id in self.provider_secrets:
            return self.provider_secrets[profile_id]
        if profile_id == "primary" and self.config["base_url"] and self.config["key"]:
            return self.config["key"]
        return ""

    def provider(self, profile_id=None):
        profile = self.work.provider_get(profile_id)
        profile.pop("secret_reference", None)
        profile["secret_configured"] = bool(self._secret_for(profile["id"]))
        return profile

    def save_provider(self, params):
        if set(params) - {"id", "base_url", "model", "native_schema", "secret", "clear_secret"}:
            raise Fault("INVALID_PARAMS", "模型配置参数不合法")
        pid = self.work.provider_get(params.get("id", "primary"))["id"]
        base_url = str(params.get("base_url", "")).strip()
        model = str(params.get("model", "")).strip()
        native_schema = params.get("native_schema", True)
        secret = params.get("secret")
        clear_secret = bool(params.get("clear_secret", False))
        if not model:
            raise Fault("INVALID_PARAMS", "请填写模型 ID")
        allowed, reason = is_allowed_provider_url(base_url)
        if not allowed:
            raise Fault("PROVIDER_CONFIG", reason or "必须是无凭据 HTTPS 地址")
        if type(native_schema) is not bool:
            raise Fault("INVALID_PARAMS", "native_schema 必须为布尔值")
        if secret is not None and (not isinstance(secret, str) or len(secret) > 4096):
            raise Fault("INVALID_PARAMS", "API 密钥格式无效")
        if clear_secret:
            self.provider_secrets.pop(pid, None)
        elif secret:
            self.provider_secrets[pid] = secret.strip()
        self._save_provider_secrets()
        has_secret = bool(self._secret_for(pid))
        saved = self.work.provider_save({
            "id": pid,
            "base_url": base_url,
            "model": model,
            "native_schema": native_schema,
            "secret_reference": f"windows-credential:{pid}" if has_secret else "not_configured",
            "_host_nonce": self.work.host_nonce,
        })
        saved.pop("secret_reference", None)
        saved["secret_configured"] = has_secret
        return saved

    def inject_model(self, fields, require_key=True, profile_id=None):
        profile = self.provider(profile_id)
        key = self._secret_for(profile["id"])
        if not profile["base_url"] or (require_key and not key):
            raise Fault("PROVIDER_NOT_CONFIGURED", "请先在设置中配置你的模型 API 地址、模型 ID 和密钥")
        fields.update(_api_key=key, _host_nonce=self.work.host_nonce,
                      _provider={key_name: profile[key_name] for key_name in ("id", "base_url", "model", "native_schema")})

    def virtual_paths(self, result):
        if isinstance(result, list):
            return [self.virtual_paths(item) for item in result]
        if isinstance(result, dict):
            result = {key: self.virtual_paths(value) for key, value in result.items()}
            if isinstance(result.get("root"), str):
                root = Path(result["root"])
                if root.is_relative_to(self.home):
                    parts = root.relative_to(self.home).parts
                    if len(parts) == 3 and parts[0] == "projects" and TOKEN_RE.fullmatch(parts[1]):
                        parts = (parts[0], parts[2])
                    result["root"] = "/" + "/".join(parts)
        return result

    def remove_transfer(self, folder):
        if folder.parent == self.transfers and TOKEN_RE.fullmatch(folder.name):
            no_links(folder)
            if folder.is_dir():
                shutil.rmtree(folder)

    def expire_transfers(self):
        now = time.monotonic()
        for key, (method, path, expires) in list(self.grants.items()):
            if expires > now:
                continue
            self.grants.pop(key)
            if method == "asset.import":
                self.remove_transfer(path.parent)
            elif method in {"export.site", "release.export"}:
                self.remove_transfer(path)
            elif method == "project.open" and path.parent.parent == self.projects and path.parent.name == key:
                no_links(path.parent)
                shutil.rmtree(path.parent)
        for key, (path, _, expires) in list(self.downloads.items()):
            if expires <= now:
                self.downloads.pop(key)
                self.remove_transfer(path.parent)

    def grant(self, kind, body=None, content_type=""):
        self.expire_transfers()
        if kind not in GRANT_METHODS or len(self.grants) >= 32:
            raise Fault("PATH_DENIED", "无法创建文件授权")
        ticket = token()
        if kind in {"project_parent", "project_derive"}:
            path, display = self.projects, "我的项目"
        elif kind in {"export", "release_export"}:
            path = self.transfers / ticket
            path.mkdir()
            display = "浏览器下载（ZIP）"
        else:
            path, display = self.receive_upload(kind, ticket, body, content_type)
        self.grants[ticket] = (GRANT_METHODS[kind], path, time.monotonic() + 300)
        return {"token": ticket, "display_path": display}

    def receive_upload(self, kind, ticket, body, content_type):
        if not body or not content_type.startswith("multipart/form-data;"):
            raise Fault("INVALID_PARAMS", "请选择需要上传的文件")
        message = BytesParser(policy=policy.default).parsebytes(
            ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode("ascii") + body)
        files = []
        for item in message.iter_parts():
            name = item.get_filename()
            if name and item.get_param("name", header="content-disposition") == "files":
                files.append((name, item.get_payload(decode=True)))
        if not files or len(files) > MAX_FILES or sum(len(data) for _, data in files) > MAX_PROJECT:
            raise Fault("SIZE_LIMIT", "上传数量或文件总大小超限")
        folder = self.transfers / ticket if kind == "asset" else self.projects / ticket
        if kind == "asset" and len(files) != 1:
            raise Fault("INVALID_PARAMS", "请上传单个素材")
        names = set()
        project_folder = None
        for name, data in files:
            # Browser sends the relative folder path as the multipart filename.
            relative_name(name)
            if name.casefold() in names or len(data) > MAX_FILE:
                raise Fault("SIZE_LIMIT", "文件重复或超过大小限制")
            names.add(name.casefold())
            if kind == "asset" and "/" in name:
                raise Fault("PATH_DENIED", "素材文件名无效")
            if kind == "project_open":
                parts = name.split("/")
                if len(parts) < 2 or (project_folder is not None and project_folder != parts[0]):
                    raise Fault("INVALID_PARAMS", "请选择一个项目目录")
                project_folder = parts[0]
        folder.mkdir()
        try:
            for name, data in files:
                target = inside(folder, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        except Exception:
            shutil.rmtree(folder)
            raise
        if kind == "asset":
            return folder / files[0][0], files[0][0]
        return folder / project_folder, project_folder

    def preview(self, project_id, entry):
        _, root, manifest, rev = self.work.current(project_id, True)
        entries = [name for name in manifest if Path(name).suffix.lower() in {".html", ".htm"}]
        if not entries:
            raise Fault("FILE_NOT_FOUND", "项目中没有 HTML 入口文件")
        chosen = entry if entry in entries else ("index.html" if "index.html" in entries else entries[0])
        if project_id not in self.previews:
            self.previews[project_id] = token()
        prefix = f"{self.base_path}/preview/" + self.previews[project_id]
        return {"project_id": project_id, "entry": chosen, "entries": entries, "revision": rev,
                "fingerprint": rev, "origin": prefix,
                "url": f"{prefix}/p/{quote(project_id, safe='')}/{quote(chosen, safe='/')}"}

    def preview_file(self, capability, project_id, name):
        if self.previews.get(project_id) != capability:
            return None
        _, root = self.work.project(project_id, True)
        file = inside(root, name)
        if not file.is_file() or file.stat().st_size > MAX_FILE:
            return None
        data = file.read_bytes()
        suffix = file.suffix.lower()
        if suffix in {".html", ".htm"}:
            # Only inspect the two conventional companion scripts and the root stylesheet.
            assets = {name: b"" for name in ("style.css", "bridge.js", "app.js") if inside(root, name).is_file()}
            data = inject_project_assets(data, name, assets)
        return data, mimetypes.guess_type(name)[0] or "application/octet-stream"

    def terminal(self, params):
        if set(params) - {"project_id", "command", "cwd_rel"}:
            raise Fault("INVALID_PARAMS", "终端参数不合法")
        project_id = params.get("project_id", "")
        if not project_id:
            raise Fault("PROJECT_NOT_FOUND", "请先打开一个项目")
        _, root = self.work.project(project_id, True)
        command = params.get("command", "")
        cwd_rel = params.get("cwd_rel", "")
        if not isinstance(command, str) or len(command) > 2000 or not isinstance(cwd_rel, str) or len(cwd_rel) > 240:
            raise Fault("INVALID_PARAMS", "终端输入不合法")
        cwd = root / cwd_rel
        no_links(cwd)
        cwd = cwd.resolve()
        if not cwd.is_relative_to(root) or not cwd.is_dir():
            raise Fault("PATH_DENIED", "终端目录超出项目范围")
        try:
            args = shlex.split(command)
        except ValueError:
            raise Fault("INVALID_PARAMS", "命令引号不完整") from None
        out, err, code, cleared = "", "", 0, False
        if args in (["clear"], ["cls"]):
            cleared = True
        elif args == ["pwd"]:
            out = "/" + (cwd.relative_to(root).as_posix() if cwd != root else "") + "\n"
        elif args in (["ls"], ["dir"]):
            out = "\n".join(item.name for item in sorted(cwd.iterdir()) if not item.name.startswith(".")) + "\n"
        elif args and args[0] == "cd" and len(args) <= 2:
            next_dir = root if len(args) == 1 or args[1] in {"/", "~"} else cwd / args[1]
            no_links(next_dir)
            next_dir = next_dir.resolve()
            if not next_dir.is_relative_to(root) or not next_dir.is_dir() or any(part.startswith(".") for part in next_dir.relative_to(root).parts):
                raise Fault("PATH_DENIED", "目录不存在或超出项目范围")
            cwd = next_dir
        elif args and (args in (["git", "status"], ["git", "log", "--oneline"], ["git", "log", "--oneline", "-n", "5"], ["git", "diff"], ["git", "add", "."])
                       or (len(args) == 4 and args[:3] == ["git", "commit", "-m"])):
            if not (root / ".git").is_dir():
                raise Fault("GIT_COMMAND_DENIED", "请先使用一键部署 Git 初始化项目")
            proc = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
                                   "-c", "core.fsmonitor=false", "--no-pager", *args[1:]], cwd=root,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                                  env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
            out, err, code = proc.stdout[:16000], proc.stderr[:16000], proc.returncode
        else:
            raise Fault("TERMINAL_COMMAND_DENIED", "网页版项目终端支持 pwd、ls/dir、cd、clear 和常用本地 Git 指令")
        rel = "" if cwd == root else cwd.relative_to(root).as_posix()
        return {"command": command, "cwd": "/" + rel, "cwd_rel": rel, "stdout": out, "stderr": err,
                "exit_code": code, "cleared": cleared, "duration_ms": 0, "revision": None,
                "git_info": git_status_summary(root)}

    async def request(self, request):
        method, params = request.method, dict(request.params)
        if method not in METHODS or method in DENIED_METHODS or any(key.startswith("_") for key in params):
            raise Fault("METHOD_DENIED", "网页版不提供该服务端操作")
        if request.id in self.tasks:
            raise Fault("DUPLICATE_ID", "请求 ID 正在使用")
        if len(self.tasks) >= 8 and method not in {"probe.cancel", "task.cancel"}:
            raise Fault("BUSY", "工作区请求数已达上限，请稍后重试")
        self.tasks[request.id] = asyncio.current_task()
        transfer = None
        asset_transfer = None
        download_created = False
        try:
            if method in GRANT_METHODS.values():
                self.expire_transfers()
                ticket = params.pop("location_token", None)
                grant = self.grants.pop(ticket, None) if isinstance(ticket, str) else None
                if not grant or grant[0] != method or grant[2] < time.monotonic():
                    raise Fault("PATH_AUTHORIZATION_EXPIRED", "请重新选择文件或目录")
                params.update(_authorized_path=str(grant[1]), _host_nonce=self.work.host_nonce)
                if method in {"export.site", "release.export"}:
                    transfer = grant[1]
                elif method == "asset.import":
                    asset_transfer = grant[1].parent
            if method in {"task.start", "task.decide", "image.generate"}:
                self.inject_model(params)
            elif method == "provider.config.save":
                return self.save_provider(params)
            elif method == "provider.probe":
                if set(params) - {"id"}:
                    raise Fault("INVALID_PARAMS", "模型配置无效")
                pid = params.pop("id", None)
                self.inject_model(params, require_key=False, profile_id=pid)
            elif method == "provider.get":
                return self.provider(params.get("id"))
            elif method == "provider.list":
                data = self.work.provider_list()
                data["active"] = self.provider(data["active"]["id"])
                return data
            elif method == "provider.select":
                data = self.work.provider_select(params)
                data["active"] = self.provider(data["active"]["id"])
                return data
            elif method == "workspace.tools.get":
                return {"editor_preset": "auto", "editor_path": "", "preview_mode": "split", "browser_path": "",
                        "sandbox_root": "/sandboxes", "effective_sandbox_root": "/sandboxes", "detected": {}}
            elif method == "preview.live":
                return self.preview(params.get("project_id", ""), params.get("entry", "index.html"))
            elif method == "terminal.exec":
                return self.terminal(params)
            result = await dispatch(request.model_copy(update={"params": params}), self.tasks, self.work)
            if transfer:
                source = Path(result["destination"])
                zip_path = transfer / "download.zip"
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
                    for item in source.rglob("*"):
                        if item.is_file():
                            archive.write(item, item.relative_to(source).as_posix())
                download = token()
                filename = source.name + ".zip"
                self.downloads[download] = (zip_path, filename, time.monotonic() + 600)
                download_created = True
                result.update(destination=filename, download_url=f"{self.base_path}/api/download/{download}")
            return self.virtual_paths(result)
        finally:
            if asset_transfer:
                self.remove_transfer(asset_transfer)
            if transfer and not download_created:
                self.remove_transfer(transfer)
            self.tasks.pop(request.id, None)

    async def close(self):
        for task in list(self.tasks.values()):
            task.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)
        await self.work.task_service.drain()
        model = self.work.task_service.model
        if model is not None:
            model.close()
        self.work.close()


class WebApplication:
    def __init__(self, data, static, access_code, secure_cookie, public_origin, max_sessions, base_path=""):
        self.data = data.resolve()
        self.static = static.resolve()
        if self.static.is_relative_to(self.data) or self.data.is_relative_to(self.static):
            raise ValueError("Web data and static frontend must use separate directories")
        self.data.mkdir(parents=True, exist_ok=True)
        self.access_code = access_code
        self.secure_cookie = secure_cookie
        self.public_origin = public_origin.rstrip("/")
        if self.public_origin and not re.fullmatch(r"https?://[a-zA-Z0-9.\-\[\]:]+", self.public_origin):
            raise ValueError("FLA_WEB_PUBLIC_ORIGIN must be an HTTP(S) origin without a path")
        self.max_sessions = max_sessions
        self.base_path = normalize_base_path(base_path)
        self.workspaces = {}
        self.config = {"base_url": os.getenv("FLA_WEB_PROVIDER_URL", "").rstrip("/"),
                       "model": os.getenv("FLA_WEB_PROVIDER_MODEL", ""), "key": os.getenv("FLA_WEB_API_KEY", ""),
                       "native_schema": os.getenv("FLA_WEB_NATIVE_SCHEMA", "true").lower() == "true"}
        if self.config["base_url"] or self.config["model"] or self.config["key"]:
            if not is_allowed_provider_url(self.config["base_url"])[0] or not self.config["model"]:
                raise ValueError("Invalid FLA_WEB_PROVIDER_URL or FLA_WEB_PROVIDER_MODEL")

    def session_home(self, session):
        if not isinstance(session, str) or not TOKEN_RE.fullmatch(session):
            return None
        home = self.data / hashlib.sha256(session.encode()).hexdigest()[:32]
        return home if home.is_dir() else None

    async def login(self, access_code, session):
        if self.access_code and (not isinstance(access_code, str) or not hmac.compare_digest(access_code.encode(), self.access_code.encode())):
            raise Fault("ACCESS_DENIED", "访问码不正确")
        if self.session_home(session):
            return session
        if sum(1 for item in self.data.iterdir() if item.is_dir() and SESSION_DIR_RE.fullmatch(item.name)) >= self.max_sessions:
            raise Fault("SESSION_LIMIT", "服务器工作区已达上限，请联系管理员")
        session = token()
        (self.data / hashlib.sha256(session.encode()).hexdigest()[:32]).mkdir()
        return session

    async def workspace(self, session):
        home = self.session_home(session)
        if not home:
            raise Fault("AUTHORIZATION_REQUIRED", "请先登录工作台")
        if session not in self.workspaces:
            self.workspaces[session] = BrowserWorkspace(home, self.config, self.base_path)
        return self.workspaces[session]

    async def api(self, session, path, body, content_type):
        work = await self.workspace(session)
        if path == "/api/rpc":
            try:
                request = Request.model_validate_json(body)
            except ValidationError:
                raise Fault("INVALID_REQUEST", "请求必须使用严格 v1 协议") from None
            return await work.request(request)
        if path.startswith("/api/grant/"):
            return work.grant(path.removeprefix("/api/grant/"), body, content_type)
        raise Fault("METHOD_DENIED", "未知接口")

    async def preview(self, capability, project_id, name):
        # Only an issued random preview capability can read project files from its own workspace.
        for work in self.workspaces.values():
            if work.previews.get(project_id) == capability:
                return work.preview_file(capability, project_id, name)
        return None

    async def download(self, session, key):
        work = await self.workspace(session)
        work.expire_transfers()
        item = work.downloads.pop(key, None)
        if not item or item[2] < time.monotonic():
            raise Fault("PATH_DENIED", "下载链接已失效，请重新导出")
        path, filename, _ = item
        data = path.read_bytes()
        work.remove_transfer(path.parent)
        return data, filename


def serve_http(app, host, port, loop):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            # Never log upload paths, cookies, preview capabilities or request bodies.
            return

        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def session(self):
            try:
                jar = SimpleCookie(self.headers.get("Cookie", ""))
                return jar[COOKIE].value if COOKIE in jar else ""
            except ValueError:
                return ""

        def run_async(self, coro):
            future = asyncio.run_coroutine_threadsafe(coro, loop)
            try:
                return future.result(timeout=180)
            except TimeoutError:
                future.cancel()
                raise Fault("REQUEST_TIMEOUT", "服务器请求超时，请稍后重试") from None
            except CancelledError:
                raise Fault("CANCELLED", "任务已取消") from None

        def public_origin(self):
            host_header = self.headers.get("Host", "")
            if not re.fullmatch(r"[a-zA-Z0-9.\-\[\]:]+", host_header):
                raise Fault("INVALID_REQUEST", "Host 请求头无效")
            return app.public_origin or f"http://{host_header}"

        def respond(self, status, data, content_type, headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def json(self, result, status=200, headers=None):
            self.respond(status, json.dumps(result, ensure_ascii=False).encode(), "application/json; charset=utf-8", headers)

        def error(self, exc):
            status = 401 if exc.code in {"AUTHORIZATION_REQUIRED", "ACCESS_DENIED"} else 400
            self.json({"error": fault_result(exc)}, status)

        def strip_base(self, raw_path):
            if not app.base_path:
                return raw_path
            if raw_path == app.base_path:
                return None
            prefix = app.base_path + "/"
            if raw_path.startswith(prefix):
                return raw_path[len(app.base_path):]
            return False

        def do_GET(self):
            raw_path = urlsplit(self.path).path
            if raw_path == "/healthz":
                return self.json({"status": "ok"})
            path = self.strip_base(raw_path)
            if path is None:
                return self.respond(301, b"", "text/plain", {"Location": app.base_path + "/"})
            if path is False:
                return self.respond(404, b"Not found", "text/plain")
            try:
                if path == "/healthz":
                    self.json({"status": "ok"})
                elif path == "/api/session":
                    self.json({"authenticated": bool(app.session_home(self.session())), "access_required": bool(app.access_code)})
                elif path.startswith("/api/download/"):
                    data, filename = self.run_async(app.download(self.session(), path.removeprefix("/api/download/")))
                    self.respond(200, data, "application/zip", {"Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename)})
                elif path.startswith("/preview/"):
                    parts = path.split("/", 5)
                    if len(parts) != 6 or parts[3] != "p" or not TOKEN_RE.fullmatch(parts[2]):
                        return self.respond(404, b"Not found", "text/plain")
                    result = self.run_async(app.preview(parts[2], unquote(parts[4]), unquote(parts[5])))
                    if not result:
                        return self.respond(404, b"Not found", "text/plain")
                    data, mime = result
                    self.respond(200, data, mime + ("; charset=utf-8" if mime.startswith("text/") else ""),
                                 {"Content-Security-Policy": preview_csp(self.public_origin(), parts[2], unquote(parts[4]), app.base_path),
                                  "Access-Control-Allow-Origin": "*"})
                elif path.startswith("/api/"):
                    self.respond(404, b"Not found", "text/plain")
                else:
                    file = (app.static / (unquote(path).lstrip("/") or "index.html")).resolve()
                    if not file.is_relative_to(app.static) or not file.is_file():
                        return self.respond(404, b"Not found", "text/plain")
                    self.respond(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream",
                                 {"X-Frame-Options": "DENY"})
            except Fault as exc:
                self.error(exc)
            except Exception:
                self.json({"error": {"code": "INTERNAL_ERROR", "message": "服务器读取失败"}}, 500)

        def do_POST(self):
            path = self.strip_base(urlsplit(self.path).path)
            if not path:
                return self.respond(404, b"Not found", "text/plain")
            try:
                origin = self.headers.get("Origin", "")
                if origin != self.public_origin() or self.headers.get("Sec-Fetch-Site", "same-origin") not in {"same-origin", "none"}:
                    raise Fault("ACCESS_DENIED", "禁止跨来源请求")
                content_type = self.headers.get("Content-Type", "")
                limit = MAX_PROJECT + 2 * 1024 * 1024 if path in {"/api/grant/asset", "/api/grant/project_open"} else MAX_LINE
                length = int(self.headers.get("Content-Length", "-1"))
                if not 0 <= length <= limit:
                    raise Fault("SIZE_LIMIT", "请求大小超限")
                body = self.rfile.read(length)
                if path == "/api/login":
                    if not content_type.startswith("application/json"):
                        raise Fault("INVALID_REQUEST", "需要 JSON 请求")
                    decoded = json.loads(body)
                    session = self.run_async(app.login(decoded.get("access_code", ""), self.session()))
                    cookie = f"{COOKIE}={session}; Path={app.base_path or '/'}; HttpOnly; SameSite=Strict; Max-Age=31536000"
                    if app.secure_cookie:
                        cookie += "; Secure"
                    self.json({"authenticated": True}, headers={"Set-Cookie": cookie})
                else:
                    if not self.session() or not app.session_home(self.session()):
                        raise Fault("AUTHORIZATION_REQUIRED", "请先登录工作台")
                    if path == "/api/rpc" and not content_type.startswith("application/json"):
                        raise Fault("INVALID_REQUEST", "需要 JSON 请求")
                    self.json({"result": self.run_async(app.api(self.session(), path, body, content_type))})
            except Fault as exc:
                self.error(exc)
            except (ValueError, TypeError, AttributeError):
                self.error(Fault("INVALID_REQUEST", "请求格式不合法"))
            except Exception:
                self.json({"error": {"code": "INTERNAL_ERROR", "message": "服务器请求失败"}}, 500)

    return ThreadingHTTPServer((host, port), Handler)


async def main():
    host = os.getenv("FLA_WEB_HOST", "127.0.0.1")
    port = int(os.getenv("FLA_WEB_PORT", "8080"))
    access = os.getenv("FLA_WEB_ACCESS_CODE", "")
    allow_anonymous = os.getenv("FLA_WEB_ALLOW_ANONYMOUS", "false").lower() == "true"
    if host not in {"127.0.0.1", "localhost", "::1"} and not allow_anonymous and len(access) < 12:
        raise SystemExit("Set FLA_WEB_ACCESS_CODE (at least 12 characters) for network deployment.")
    app = WebApplication(Path(os.getenv("FLA_WEB_DATA_DIR", str(ROOT / "build" / "web-data"))),
                         Path(os.getenv("FLA_WEB_STATIC_DIR", str(ROOT / "apps" / "web" / "dist"))), access,
                         os.getenv("FLA_WEB_SECURE_COOKIE", "false").lower() == "true",
                         os.getenv("FLA_WEB_PUBLIC_ORIGIN", ""), int(os.getenv("FLA_WEB_MAX_SESSIONS", "32")),
                         os.getenv("FLA_WEB_BASE_PATH", ""))
    if not (app.static / "index.html").is_file():
        raise SystemExit("Web frontend missing. Run npm run build:web first.")
    server = serve_http(app, host, port, asyncio.get_running_loop())
    print(f"AStepAgent Web listening on http://{host}:{port}", flush=True)
    try:
        await asyncio.to_thread(server.serve_forever)
    finally:
        server.shutdown()
        server.server_close()
        await asyncio.gather(*(work.close() for work in app.workspaces.values()), return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
