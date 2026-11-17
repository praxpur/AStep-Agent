"""Compatible Chat Completions schema probe. Credentials are memory-only, never logged."""
import json
from urllib.parse import urlparse
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from .protocol import Fault
class ProbeResult(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    status: str = Field(pattern="^ok$")
    message: str = Field(min_length=1,max_length=120)
def parse_output(content):
    try:return ProbeResult.model_validate_json(content).model_dump()
    except (ValidationError,ValueError,TypeError) as exc:raise Fault("SCHEMA_INVALID","模型输出未通过JSON Schema校验") from None
async def probe(base_url="",model="",api_key="",native_schema=True,transport=None):
    if not base_url or not model or not api_key:return {"status":"not_configured","real_api_verified":False}
    parsed=urlparse(base_url)
    if parsed.scheme!="https" or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:raise Fault("PROVIDER_CONFIG","API地址必须是无凭据的HTTPS地址")
    if len(api_key)>8192 or len(model)>256:raise Fault("PROVIDER_CONFIG","模型配置超过限制")
    body={"model":model,"messages":[{"role":"system","content":"Return only a JSON object with status=ok and a short message. Do not call tools."},{"role":"user","content":"Test structured output; reply in Chinese."}],"max_tokens":150}
    if native_schema:body["response_format"]={"type":"json_schema","json_schema":{"name":"p0_probe","strict":True,"schema":ProbeResult.model_json_schema()}}
    async with httpx.AsyncClient(timeout=15,follow_redirects=False,transport=transport) as client:
        for attempt in range(2):
            try:response=await client.post(base_url.rstrip("/")+"/chat/completions",headers={"Authorization":"Bearer "+api_key},json=body)
            except httpx.HTTPError:raise Fault("PROVIDER_UNAVAILABLE","模型连接失败（未记录请求或凭据）") from None
            if response.status_code in {401,403}:raise Fault("AUTH_FAILED","模型认证失败")
            if response.status_code==429:raise Fault("RATE_LIMITED","模型限流，请稍后手动重试")
            if response.status_code>=400:raise Fault("PROVIDER_UNAVAILABLE",f"模型服务HTTP {response.status_code}")
            if len(response.content)>256000:raise Fault("SIZE_LIMIT","模型响应超过限制")
            try:content=response.json()["choices"][0]["message"]["content"]; result=parse_output(content)
            except (KeyError,IndexError,TypeError,ValueError,Fault):
                if attempt==1:raise Fault("SCHEMA_INVALID","连续两次模型输出未通过Schema校验") from None
                body["messages"].append({"role":"user","content":"Invalid output. Return the exact required JSON schema; no Markdown."});continue
            return {"status":"ok","real_api_verified":transport is None,"result":result,"capabilities":{"text":True,"structured_output":True,"native_schema_requested":native_schema,"vision":"not_tested","tools":"not_tested"}}
