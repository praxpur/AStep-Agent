"""Maintainer-only offline helper: download one public https HTML page as raw bytes.

Never executes page scripts, never renders, never follows non-https hops. Every hop is
re-resolved and must land on public addresses only; the body is capped at 8MiB.
"""
import hashlib,ipaddress,json,socket,sys
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import unquote,urljoin,urlsplit
import httpx
MAX_REDIRECTS=3
MAX_BYTES=8*1024*1024
TIMEOUT=httpx.Timeout(20.0,connect=5.0)
HEADERS={"Accept":"text/html","User-Agent":"frontend-learning-agent-source-fetcher"}
class FetchError(ValueError):pass
def check_public(host):
 try:infos=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
 except socket.gaierror:raise FetchError(f"无法解析主机 {host}") from None
 if not infos:raise FetchError(f"无法解析主机 {host}")
 for info in infos:
  try:address=ipaddress.ip_address(str(info[4][0]).split("%")[0])
  except (ValueError,IndexError):raise FetchError(f"主机 {host} 返回了无法识别的地址") from None
  if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast or address.is_unspecified:raise FetchError(f"主机 {host} 解析到非公网地址 {address}，已拒绝访问")
def check_url(url):
 parts=urlsplit(url)
 if parts.scheme!="https":raise FetchError("只允许 https 地址")
 if not parts.hostname:raise FetchError("地址缺少主机名")
 check_public(parts.hostname)
 return parts
def target_name(url):
 name=unquote(urlsplit(url).path.rsplit("/",1)[-1])
 name="".join(char for char in name if char.isalnum() or char in "._-")
 if not name or name.startswith(".") or ".." in name:return "index.html"
 return name
def download(url,transport=None):
 client=httpx.Client(transport=transport,follow_redirects=False,timeout=TIMEOUT,headers=HEADERS)
 try:
  for hop in range(MAX_REDIRECTS+1):
   check_url(url)
   with client.stream("GET",url) as response:
    if response.status_code in {301,302,303,307,308}:
     location=response.headers.get("location","")
     if not location:raise FetchError("重定向响应缺少 Location")
     if hop==MAX_REDIRECTS:raise FetchError(f"重定向超过 {MAX_REDIRECTS} 次，已停止")
     url=urljoin(url,location);continue
    if response.status_code!=200:raise FetchError(f"服务器返回 HTTP {response.status_code}")
    if "text/html" not in response.headers.get("content-type","").lower():raise FetchError("响应不是 text/html，已拒绝保存")
    body=bytearray()
    for chunk in response.iter_bytes():
     body+=chunk
     if len(body)>MAX_BYTES:raise FetchError("响应超过 8MiB 上限，已停止")
    return url,bytes(body)
 finally:client.close()
def save(url,output_dir,transport=None):
 final,body=download(url,transport)
 directory=Path(output_dir);directory.mkdir(parents=True,exist_ok=True)
 path=directory/target_name(final);path.write_bytes(body)
 return {"file":str(path),"sha256":hashlib.sha256(body).hexdigest(),"bytes":len(body),"origin_url":final,"fetched_at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
def main(argv):
 if len(argv)!=2:
  print("用法：python scripts/fetch-url-source.py <url> <输出目录>",file=sys.stderr);return 2
 try:summary=save(argv[0],argv[1])
 except FetchError as error:
  print(f"抓取失败：{error}",file=sys.stderr);return 1
 except httpx.HTTPError as error:
  print(f"网络请求失败：{error}",file=sys.stderr);return 1
 except OSError as error:
  print(f"写入失败：{error}",file=sys.stderr);return 1
 print(json.dumps(summary,ensure_ascii=False))
 return 0
if __name__=="__main__":sys.exit(main(sys.argv[1:]))
