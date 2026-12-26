import ctypes,json,sys,time
from ctypes import wintypes as w
from pathlib import Path
class Entry(ctypes.Structure):
 _fields_=[("dwSize",w.DWORD),("cntUsage",w.DWORD),("pid",w.DWORD),("heap",ctypes.c_size_t),("module",w.DWORD),("threads",w.DWORD),("parent",w.DWORD),("priority",w.LONG),("flags",w.DWORD),("name",w.WCHAR*260)]
k=ctypes.WinDLL("kernel32",use_last_error=True);k.CreateToolhelp32Snapshot.restype=w.HANDLE;k.OpenProcess.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE];k.Process32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(Entry)];k.Process32NextW.argtypes=[w.HANDLE,ctypes.POINTER(Entry)];k.GetExitCodeProcess.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD)]
ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT.parent / "monitor" / "reports" / "desktop-runs"
if not (ROOT.parent / "monitor" / "server.py").is_file():
    REPORTS = ROOT / "artifacts" / "reports"
report = REPORTS / "process-cleanup.json"
report.parent.mkdir(parents=True, exist_ok=True)
if sys.argv[1]=="snapshot":
 handle=k.CreateToolhelp32Snapshot(2,0);entry=Entry();entry.dwSize=ctypes.sizeof(entry);processes=[];ok=k.Process32FirstW(handle,ctypes.byref(entry))
 while ok:processes.append(dict(pid=entry.pid,parent=entry.parent,name=entry.name));ok=k.Process32NextW(handle,ctypes.byref(entry))
 k.CloseHandle(handle);ids={int(sys.argv[2])}
 for _ in range(12):ids.update(p["pid"] for p in processes if p["parent"] in ids)
 tree=[p for p in processes if p["pid"] in ids];report.write_text(json.dumps({"before":tree},ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(tree,ensure_ascii=False))
else:
 data=json.loads(report.read_text(encoding="utf-8"));alive=[]
 for _ in range(50):
  alive=[]
  for process in data["before"]:
   h=k.OpenProcess(0x1000,False,process["pid"])
   if h:
    code=w.DWORD();k.GetExitCodeProcess(h,ctypes.byref(code));k.CloseHandle(h)
    if code.value==259:alive.append(process)
  if not alive:break
  time.sleep(.1)
 data["still_running"]=alive;data["all_exited"]=not alive;report.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(data,ensure_ascii=False));assert not alive
