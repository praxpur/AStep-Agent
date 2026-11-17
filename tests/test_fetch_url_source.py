"""P2-C maintainer fetch tool: https-only, public-IP-only, size-capped, never executes page scripts."""
import hashlib,importlib.util,socket
from datetime import datetime
from pathlib import Path
import httpx
import pytest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fetch_url_source",ROOT/"scripts/fetch-url-source.py");fetch=importlib.util.module_from_spec(spec);spec.loader.exec_module(fetch)
def resolver(mapping):
 def fake(host,port,*args,**kwargs):return [(socket.AF_INET,socket.SOCK_STREAM,6,"",(mapping.get(host,"93.184.216.34"),port))]
 return fake
def transport(handler):return httpx.MockTransport(handler)
PAGE=b'<html><body><script>alert("never runs")</script><p>hello</p></body></html>'
def test_public_html_is_saved_with_json_summary(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 def handler(request):
  assert request.url.scheme=="https" and request.url.host=="example.com"
  return httpx.Response(200,headers={"content-type":"text/html; charset=utf-8"},content=PAGE)
 summary=fetch.save("https://example.com/docs/page.html",tmp_path/"out",transport(handler))
 path=tmp_path/"out"/"page.html"
 assert summary["file"]==str(path) and summary["bytes"]==len(PAGE)
 assert summary["sha256"]==hashlib.sha256(PAGE).hexdigest()
 assert summary["origin_url"]=="https://example.com/docs/page.html"
 assert datetime.fromisoformat(summary["fetched_at"]).tzinfo is not None
 assert path.read_bytes()==PAGE and b'alert("never runs")' in path.read_bytes()
def test_root_url_falls_back_to_index_html(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 summary=fetch.save("https://example.com/",tmp_path,transport(lambda request:httpx.Response(200,headers={"content-type":"text/html"},content=b"<p>x</p>")))
 assert Path(summary["file"]).name=="index.html" and Path(summary["file"]).read_bytes()==b"<p>x</p>"
def test_http_url_is_refused(tmp_path):
 with pytest.raises(fetch.FetchError,match="https"):fetch.save("http://example.com/a.html",tmp_path)
def test_redirect_chain_keeps_public_hosts(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 def handler(request):
  if request.url.path=="/old":return httpx.Response(301,headers={"location":"https://cdn.example.com/new"})
  return httpx.Response(200,headers={"content-type":"text/html"},content=b"<p>moved</p>")
 summary=fetch.save("https://example.com/old",tmp_path,transport(handler))
 assert summary["origin_url"]=="https://cdn.example.com/new" and Path(summary["file"]).name=="new"
@pytest.mark.parametrize("address",["127.0.0.1","10.1.2.3","192.168.0.7","::1"])
def test_non_public_addresses_are_refused(address,tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({"example.com":address}))
 def handler(request):raise AssertionError("must not reach the network")
 with pytest.raises(fetch.FetchError,match="非公网地址"):fetch.save("https://example.com/a.html",tmp_path,transport(handler))
def test_redirect_to_internal_host_is_refused(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({"internal.example":"10.0.0.5"}))
 def handler(request):return httpx.Response(302,headers={"location":"https://internal.example/admin"})
 with pytest.raises(fetch.FetchError,match="非公网地址"):fetch.save("https://example.com/a.html",tmp_path,transport(handler))
def test_redirect_to_plain_http_is_refused(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 def handler(request):return httpx.Response(302,headers={"location":"http://example.com/downgrade"})
 with pytest.raises(fetch.FetchError,match="https"):fetch.save("https://example.com/a.html",tmp_path,transport(handler))
def test_more_than_three_redirects_is_refused(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 def handler(request):return httpx.Response(307,headers={"location":"https://example.com/next"})
 with pytest.raises(fetch.FetchError,match="重定向超过 3 次"):fetch.save("https://example.com/a.html",tmp_path,transport(handler))
def test_non_html_content_type_is_refused(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 with pytest.raises(fetch.FetchError,match="text/html"):fetch.save("https://example.com/a.pdf",tmp_path,transport(lambda request:httpx.Response(200,headers={"content-type":"application/pdf"},content=b"%PDF-1.4")))
def test_oversized_body_is_refused(tmp_path,monkeypatch):
 monkeypatch.setattr(socket,"getaddrinfo",resolver({}))
 big=b"x"*(8*1024*1024+1)
 with pytest.raises(fetch.FetchError,match="8MiB"):fetch.save("https://example.com/big.html",tmp_path,transport(lambda request:httpx.Response(200,headers={"content-type":"text/html"},content=big)))
 assert not any(tmp_path.iterdir())
def test_usage_error_exits_nonzero_with_chinese_message(capsys):
 assert fetch.main([])==2 and "用法" in capsys.readouterr().err
