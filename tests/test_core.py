import asyncio, json
import httpx, pytest
from app.validators import validate
from app.knowledge import KnowledgeIndex, DEMO, terms
from app.providers import extract_upstream_error, probe, parse_output
from app.protocol import Fault, Request
from app.graph import build_probe_graph
@pytest.mark.parametrize("kind,source",[("html",'<!doctype html><html lang="zh-CN"><title>你好</title><body><h1>李白</h1><p>中文</p></body></html>'),("css",'.poem { color: red; font-size: 18px; display: inline-block }'),("javascript",'function sum(a,b){ return a+b; } var result=sum(2,3);')])
def test_positive(kind,source):assert validate(kind,source)["status"]=="pass"
@pytest.mark.parametrize("kind,source",[("html",'<p onclick="alert(1)">x</p>'),("html",'<script>fetch("https://x")</script>'),("html",'<img src="&#106;avascript:alert(1)">'),("html",'<iframe src="a.html"></iframe>'),("css",'.x { display: gr\\69 d }'),("css",'@import "https://x";'),("css",'.x {color:var(--color)}'),("css",'.x{display:flex}'),("css",'.x{color: red; broken }'),("javascript",'var d=document;'),("javascript",'var x={}; x["fetch"]("x");'),("javascript",'eval("1")'),("javascript",'function f(eval){} eval("1");'),("javascript",'var f=Function; f("1")();'),("javascript",'var x = a?.b;'),("javascript",'import x from "x";')])
def test_fail_closed(kind,source):
 r=validate(kind,source);assert r["status"]=="fail";assert r["issues"][0]["line"]>=1

def test_chinese_retrieval_permission_and_delete():
 db=KnowledgeIndex()
 for row in DEMO:db.add(*row)
 assert db.query("文字颜色",["css.color"])[0]["chunk_id"]=="demo-color"
 assert db.query("Grid网格布局",["css.color"])==[]
 assert db.query("background-color",["css.color"])
 assert db.query("量子纠缠",["css.color"])==[]
 assert db.query("文字颜色",[])==[]
 db.delete("demo-color");assert db.query("文字颜色",["css.color"])==[]
 db.close()

def test_default_unicode_vs_bigram():
 import sqlite3
 db=sqlite3.connect(":memory:");db.execute("CREATE VIRTUAL TABLE f USING fts5(text)");db.execute("INSERT INTO f VALUES ('文字颜色用于表达层级')")
 assert not list(db.execute("SELECT * FROM f WHERE f MATCH '文字颜色'"))
 assert "文字" in terms("文字颜色") and "background-color" in terms("background-color")

def test_graph():assert build_probe_graph().invoke({"message":"中文路径 D:/项目","result":""})["result"].endswith("中文路径 D:/项目")

def test_schema_rejects_extra_and_eval():
 for content in ['{"status":"ok","message":"x","code":"evil"}', '__import__("os")','```json\n{}\n```']:
  with pytest.raises(Fault):parse_output(content)

def test_provider_without_key():assert asyncio.run(probe())["status"]=="not_configured"

def test_provider_structured_retry_and_auth():
 calls=[]
 def respond(request):
  calls.append(request)
  return httpx.Response(200,json={"choices":[{"message":{"content":"bad" if len(calls)==1 else '{"status":"ok","message":"中文结构输出"}'}}]})
 r=asyncio.run(probe("https://example.test/v1","fixture","not-a-real-key",transport=httpx.MockTransport(respond)))
 assert r["status"]=="ok" and not r["real_api_verified"] and len(calls)==2
 assert json.loads(calls[0].content)["response_format"]["type"]=="json_schema"
 calls.clear()
 def auth(request):calls.append(request);return httpx.Response(401)
 with pytest.raises(Fault) as fault:asyncio.run(probe("https://example.test/v1","fixture","private-test-key",transport=httpx.MockTransport(auth)))
 assert fault.value.code=="AUTH_FAILED" and "private-test-key" not in str(fault.value) and len(calls)==1

def test_protocol_strict():
 from pydantic import ValidationError
 for value in [{"v":2,"id":"a","method":"x"},{"v":1,"id":"../x","method":"x"},{"v":1,"id":"a","method":"x","unexpected":1}]:
  with pytest.raises(ValidationError):Request.model_validate(value)


def test_browser_source_default_path(monkeypatch):
 from pathlib import Path
 from app.browser import browser_path
 monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH",raising=False)
 assert browser_path()==Path(__file__).resolve().parents[1]/".tools/browsers"


def test_extract_upstream_error_formats_and_scrubbing():
 assert extract_upstream_error(b'{"error":{"message":"bad model name"}}') == "bad model name"
 assert extract_upstream_error(b'{"error":"bad   request\\n  details"}') == "bad request details"
 assert extract_upstream_error(b'[{"error":{"message":"vertex style"}}]') == "vertex style"
 assert extract_upstream_error(b'{"detail":"not allowed"}') == "not allowed"
 assert extract_upstream_error(b'{"message":"gateway timeout"}') == "gateway timeout"
 assert extract_upstream_error(b"plain text failure") == "plain text failure"
 assert extract_upstream_error(b"{}") == ""

 scrubbed = extract_upstream_error(
  b'{"error":{"message":"invalid key my-secret-value Bearer other-tok-123 and sk-proj1234567890abcd"}}',
  api_key="my-secret-value",
 )
 assert "my-secret-value" not in scrubbed
 assert "other-tok-123" not in scrubbed
 assert "sk-proj1234567890abcd" not in scrubbed
 assert "[已隐藏凭据]" in scrubbed

 assert extract_upstream_error(b'{"error":"leaked AKIAIOSFODNN7EXAMPLE here"}') == ""
 clipped = extract_upstream_error(("x" * 100).encode(), limit=20)
 assert len(clipped) <= 20 and clipped.endswith("…")


def test_probe_error_sanitization_and_non_native_schema_prompt():
 def fail_400(request):
  return httpx.Response(400, json={"error": {"message": "unsupported key my-live-key and sk-abc1234567890xyz"}})

 with pytest.raises(Fault) as fault:
  asyncio.run(probe("https://example.test/v1", "fixture", "my-live-key", transport=httpx.MockTransport(fail_400)))
 assert fault.value.code == "PROVIDER_UNAVAILABLE"
 assert "my-live-key" not in str(fault.value)
 assert "sk-abc1234567890xyz" not in str(fault.value)
 assert "unsupported key" in str(fault.value)

 def fail_429(request):
  return httpx.Response(429, json={"detail": "rate limit hit"})

 with pytest.raises(Fault) as fault_429:
  asyncio.run(probe("https://example.test/v1", "fixture", "my-live-key", transport=httpx.MockTransport(fail_429)))
 assert fault_429.value.code == "RATE_LIMITED"
 assert "rate limit hit" in str(fault_429.value)

 captured = []
 def non_native_ok(request):
  captured.append(json.loads(request.content))
  return httpx.Response(200, json={"choices": [{"message": {"content": '{"status":"ok","message":"探测成功"}'}}]})

 res = asyncio.run(probe("https://example.test/v1", "fixture", "my-live-key", native_schema=False, transport=httpx.MockTransport(non_native_ok)))
 assert res["status"] == "ok"
 assert "response_format" not in captured[0]
 assert '{"status":"ok","message":"简短中文说明"}' in captured[0]["messages"][0]["content"]
