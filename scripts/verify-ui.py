"""Headless UI suite entry: runs the P1 workspace flow and the P2-E course flow in order.
Each script is self-contained (own temp data under artifacts/); this wrapper only sets the
bundled Chromium path and aggregates the two JSON reports.
"""
import json,os,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
env=dict(os.environ);env.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(root/".tools/browsers"))
reports={}
for name,script,output in [("p1","verify-p1-ui.py","p1-ui-report.json"),("p2e","verify-p2e-ui.py","p2e-ui-report.json")]:
 result=subprocess.run([sys.executable,str(root/"scripts"/script)],cwd=str(root),env=env,capture_output=True,text=True,encoding="utf-8",errors="replace")
 tail=(result.stdout or "").strip().splitlines()
 print(f"[{name}] exit={result.returncode} {(tail[-1] if tail else '')[:400]}")
 if result.returncode!=0:print((result.stderr or "")[-2000:])
 path=root/"artifacts"/output
 reports[name]=json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"status":"missing"}
summary={"status":"pass" if all(item.get("status")=="pass" for item in reports.values()) and len(reports)==2 else "fail","reports":{key:{"status":value.get("status"),"checks":len(value.get("checks",[]))} for key,value in reports.items()},"native_gui_tested":False}
(root/"artifacts/ui-suite-report.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(summary,ensure_ascii=False))
sys.exit(0 if summary["status"]=="pass" else 1)
