"""Windows fixture-only job. Never opens/kills processes by name or PID.
Attach using the Popen-owned process handle, before releasing the Node preload.
The job is unnamed, non-inheritable, and no breakaway is enabled.
"""
import ctypes
import time
from ctypes import wintypes as W

class BasicLimit(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit',ctypes.c_int64),('PerJobUserTimeLimit',ctypes.c_int64),('LimitFlags',W.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),('ActiveProcessLimit',W.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',W.DWORD),('SchedulingClass',W.DWORD)]
class IOCounters(ctypes.Structure):
    _fields_ = [(k,ctypes.c_uint64) for k in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class ExtendedLimit(ctypes.Structure):
    _fields_ = [('BasicLimitInformation',BasicLimit),('IoInfo',IOCounters),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
class Accounting(ctypes.Structure):
    _fields_ = [(k,ctypes.c_int64) for k in ('TotalUserTime','TotalKernelTime','ThisPeriodTotalUserTime','ThisPeriodTotalKernelTime')]+[(k,W.DWORD) for k in ('TotalPageFaultCount','TotalProcesses','ActiveProcesses','TotalTerminatedProcesses')]

class WindowsJob:
    def __init__(self):
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        def api(name,args,ret=W.BOOL):
            f=getattr(k,name);f.argtypes=args;f.restype=ret;return f
        self.create=api('CreateJobObjectW',[W.LPVOID,W.LPCWSTR],W.HANDLE)
        self.set=api('SetInformationJobObject',[W.HANDLE,ctypes.c_int,W.LPVOID,W.DWORD])
        self.assign_api=api('AssignProcessToJobObject',[W.HANDLE,W.HANDLE])
        self.query=api('QueryInformationJobObject',[W.HANDLE,ctypes.c_int,W.LPVOID,W.DWORD,ctypes.POINTER(W.DWORD)])
        self.terminate=api('TerminateJobObject',[W.HANDLE,W.UINT])
        self.close_api=api('CloseHandle',[W.HANDLE])
        self.handle=self.create(None,None)
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        try:
            info=ExtendedLimit();info.BasicLimitInformation.LimitFlags=0x2000 # KILL_ON_JOB_CLOSE
            self.check(self.set(self.handle,9,ctypes.byref(info),ctypes.sizeof(info)))
        except BaseException:
            self.close();raise
    @staticmethod
    def check(ok):
        if not ok:raise ctypes.WinError(ctypes.get_last_error())
    def assign(self,p):
        # CPython Windows Popen retains this exact process handle until disposal.
        self.check(self.assign_api(self.handle,int(p._handle)))
    def counts(self):
        info=Accounting();self.check(self.query(self.handle,1,ctypes.byref(info),ctypes.sizeof(info),None))
        return {'total':int(info.TotalProcesses),'active':int(info.ActiveProcesses)}
    def stop(self,timeout=10):
        before=self.counts()
        if before['active']:self.check(self.terminate(self.handle,1))
        end=time.monotonic()+timeout
        while True:
            after=self.counts()
            if after['active']==0:return {'before':before,'after':after}
            if time.monotonic()>=end:raise TimeoutError('fixture job remains active')
            time.sleep(.025)
    def close(self):
        if self.handle:
            self.check(self.close_api(self.handle));self.handle=None
