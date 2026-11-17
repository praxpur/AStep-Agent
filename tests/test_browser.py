import asyncio, base64, time
import pytest
from app.browser import capture
from app.protocol import Fault
def test_real_browser_screenshot_and_isolation():
 html='<html><meta charset="utf-8"><h1>中文截图</h1><img src="https://example.com/blocked.png"><script>localStorage.setItem("favorite","李白");fetch("https://example.com/should-not-leave")</script></html>'
 r=asyncio.run(capture(html))
 assert base64.b64decode(r["png_base64"]).startswith(b"\x89PNG")
 assert r["storage_isolated"] and r["storage_restored"] and r["storage_reload_persisted"] and r["storage_origins"]==1 and r["blocked_requests"]+r["csp_violations"]>=1
 assert r["trusted_webview"] is False

def test_infinite_loop_is_killed():
 started=time.monotonic()
 with pytest.raises(Fault) as error:asyncio.run(capture('<script>while(true){}</script>',timeout=3))
 assert error.value.code=="TOOL_TIMEOUT" and time.monotonic()-started<8
 # A fresh preview still works after force-terminating the bad worker tree.
 assert asyncio.run(capture())["status"]=="pass"
