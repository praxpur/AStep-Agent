"""Optional real API probe; use environment variables, never CLI arguments or source keys."""
import asyncio, json, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"services/agent"))
from app.providers import probe
from app.protocol import Fault
try:
 result=asyncio.run(probe(os.environ.get("FLA_API_BASE",""),os.environ.get("FLA_MODEL",""),os.environ.get("FLA_API_KEY",""),os.environ.get("FLA_NATIVE_SCHEMA","1")=="1"))
 print(json.dumps(result,ensure_ascii=False))
except Fault as error:
 print(json.dumps({"status":"failed","code":error.code,"message":error.message},ensure_ascii=False));sys.exit(1)
