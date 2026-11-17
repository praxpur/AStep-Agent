"""Windows Job Object: closing handle kills worker and its Chromium/driver children."""
import ctypes, os
from ctypes import wintypes as w
class WindowsJob:
    def __init__(self, pid):
        self.handle = None
        if os.name != "nt":
            return
        class Basic(ctypes.Structure):
            _fields_=[("PerProcessUserTimeLimit",ctypes.c_int64),("PerJobUserTimeLimit",ctypes.c_int64),("LimitFlags",w.DWORD),("MinimumWorkingSetSize",ctypes.c_size_t),("MaximumWorkingSetSize",ctypes.c_size_t),("ActiveProcessLimit",w.DWORD),("Affinity",ctypes.c_size_t),("PriorityClass",w.DWORD),("SchedulingClass",w.DWORD)]
        class Io(ctypes.Structure):
            _fields_=[(n,ctypes.c_uint64) for n in ("ReadOperationCount","WriteOperationCount","OtherOperationCount","ReadTransferCount","WriteTransferCount","OtherTransferCount")]
        class Extended(ctypes.Structure):
            _fields_=[("BasicLimitInformation",Basic),("IoInfo",Io),("ProcessMemoryLimit",ctypes.c_size_t),("JobMemoryLimit",ctypes.c_size_t),("PeakProcessMemoryUsed",ctypes.c_size_t),("PeakJobMemoryUsed",ctypes.c_size_t)]
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.CreateJobObjectW.restype=w.HANDLE; k.OpenProcess.restype=w.HANDLE
        k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD]
        k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
        k.CloseHandle.argtypes=[w.HANDLE]
        self.k=k; self.handle=k.CreateJobObjectW(None,None)
        info=Extended(); info.BasicLimitInformation.LimitFlags=0x2000
        process=k.OpenProcess(0x0100|0x0001,False,pid)
        try:
            if not self.handle or not process or not k.SetInformationJobObject(self.handle,9,ctypes.byref(info),ctypes.sizeof(info)) or not k.AssignProcessToJobObject(self.handle,process):
                raise OSError(ctypes.get_last_error(),"Cannot contain browser worker in Windows Job")
        except BaseException:
            self.close(); raise
        finally:
            if process:k.CloseHandle(process)
    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle); self.handle=None
