"""Windows backend for the Sentinel prototype (ctypes, standard library only).

NOT YET RUN ON WINDOWS: the first run on CJ's laptop is its test. Every call
checks its result and raises ``OSError`` with the Windows error code, so a
wrong assumption fails loudly instead of being reported as success.

Mechanisms:
* Workers start with ``CreateProcessWithLogonW`` as the standard test account,
  CREATE_SUSPENDED. They are assigned to a Job Object *before* they run a single
  instruction, then resumed. The job has KILL_ON_JOB_CLOSE and **no**
  BREAKAWAY_OK / SILENT_BREAKAWAY_OK, so children stay in the job.
* Job membership is tracked by the Windows kernel (JobObjectBasicProcessIdList).
* The independent check (``account_pids``) enumerates every process on the
  machine with ``WTSEnumerateProcessesW`` and keeps those whose owner SID is the
  test account's. A process that somehow left the job is still found.
* Suspend uses ``NtSuspendProcess`` (ntdll; long-standing, used by Sysinternals
  tools). Suspended state is checked per thread through a Toolhelp snapshot.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes as W
from typing import Dict, List, Optional

if sys.platform != "win32":                       # importable elsewhere for tests and docs
    raise ImportError("sentinel_win.winapi is Windows-only")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")

CREATE_SUSPENDED = 0x00000004
CREATE_NEW_CONSOLE = 0x00000010
CREATE_UNICODE_ENVIRONMENT = 0x00000400
LOGON_WITH_PROFILE = 0x00000001
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectBasicAccountingInformation = 1
JobObjectBasicProcessIdList = 3
JobObjectExtendedLimitInformation = 9
PROCESS_TERMINATE = 0x0001
PROCESS_SUSPEND_RESUME = 0x0800
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPTHREAD = 0x00000004
THREAD_QUERY_LIMITED_INFORMATION = 0x0800
WTS_CURRENT_SERVER_HANDLE = W.HANDLE(0)


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR),
                ("lpTitle", W.LPWSTR), ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD),
                ("dwYSize", W.DWORD), ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD),
                ("dwFillAttribute", W.DWORD), ("dwFlags", W.DWORD), ("wShowWindow", W.WORD),
                ("cbReserved2", W.WORD), ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
                ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD),
                ("dwThreadId", W.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("ReadOperationCount", "WriteOperationCount",
                "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", W.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", W.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD), ("SchedulingClass", W.DWORD)]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


class THREADENTRY32(ctypes.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ThreadID", W.DWORD),
                ("th32OwnerProcessID", W.DWORD), ("tpBasePri", W.LONG), ("tpDeltaPri", W.LONG),
                ("dwFlags", W.DWORD)]


class WTS_PROCESS_INFOW(ctypes.Structure):
    _fields_ = [("SessionId", W.DWORD), ("ProcessId", W.DWORD), ("pProcessName", W.LPWSTR),
                ("pUserSid", ctypes.c_void_p)]


def _check(ok, what):
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(err, f"{what} failed: {ctypes.FormatError(err).strip()}")
    return ok


k32.CreateJobObjectW.restype = W.HANDLE
k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, W.LPCWSTR]
k32.OpenProcess.restype = W.HANDLE
k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
k32.CreateToolhelp32Snapshot.restype = W.HANDLE
k32.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
adv.CreateProcessWithLogonW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, W.DWORD, W.LPCWSTR,
                                        W.LPWSTR, W.DWORD, ctypes.c_void_p, W.LPCWSTR,
                                        ctypes.POINTER(STARTUPINFOW),
                                        ctypes.POINTER(PROCESS_INFORMATION)]
adv.LookupAccountNameW.argtypes = [W.LPCWSTR, W.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(W.DWORD),
                                   W.LPWSTR, ctypes.POINTER(W.DWORD), ctypes.POINTER(W.DWORD)]
adv.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
wts.WTSEnumerateProcessesW.argtypes = [W.HANDLE, W.DWORD, W.DWORD,
                                       ctypes.POINTER(ctypes.POINTER(WTS_PROCESS_INFOW)),
                                       ctypes.POINTER(W.DWORD)]
wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
for _fn, _args, _res in [
        ("CloseHandle", [W.HANDLE], W.BOOL),
        ("TerminateProcess", [W.HANDLE, W.UINT], W.BOOL),
        ("TerminateJobObject", [W.HANDLE, W.UINT], W.BOOL),
        ("AssignProcessToJobObject", [W.HANDLE, W.HANDLE], W.BOOL),
        ("SetInformationJobObject", [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD], W.BOOL),
        ("QueryInformationJobObject", [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD,
                                       ctypes.POINTER(W.DWORD)], W.BOOL),
        ("ResumeThread", [W.HANDLE], W.DWORD),
        ("SuspendThread", [W.HANDLE], W.DWORD),
        ("OpenThread", [W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
        ("Thread32First", [W.HANDLE, ctypes.POINTER(THREADENTRY32)], W.BOOL),
        ("Thread32Next", [W.HANDLE, ctypes.POINTER(THREADENTRY32)], W.BOOL)]:
    getattr(k32, _fn).argtypes, getattr(k32, _fn).restype = _args, _res
ntdll.NtSuspendProcess.argtypes = [W.HANDLE]
ntdll.NtSuspendProcess.restype = ctypes.c_long


def account_sid(account: str) -> ctypes.Array:
    sid_size, dom_size, use = W.DWORD(0), W.DWORD(0), W.DWORD(0)
    adv.LookupAccountNameW(None, account, None, ctypes.byref(sid_size), None, ctypes.byref(dom_size),
                           ctypes.byref(use))
    sid = ctypes.create_string_buffer(sid_size.value)
    dom = ctypes.create_unicode_buffer(dom_size.value)
    _check(adv.LookupAccountNameW(None, account, sid, ctypes.byref(sid_size), dom,
                                  ctypes.byref(dom_size), ctypes.byref(use)), "LookupAccountNameW")
    return sid


class WindowsBackend:
    def __init__(self, account: str, password: str):
        self.account = account
        self._password = password                 # kept in memory only; never written anywhere
        self.sid = account_sid(account)

    def start(self, name: str, command: List[str], cwd: str):
        job = _check(k32.CreateJobObjectW(None, None), "CreateJobObjectW")
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE  # no breakaway flags
        _check(k32.SetInformationJobObject(job, JobObjectExtendedLimitInformation, ctypes.byref(info),
                                           ctypes.sizeof(info)), "SetInformationJobObject")
        si = STARTUPINFOW()
        si.cb = ctypes.sizeof(si)
        pi = PROCESS_INFORMATION()
        cmdline = ctypes.create_unicode_buffer(" ".join(f'"{c}"' if " " in c else c for c in command))
        _check(adv.CreateProcessWithLogonW(self.account, ".", self._password, LOGON_WITH_PROFILE, None,
                                           cmdline, CREATE_SUSPENDED | CREATE_NEW_CONSOLE |
                                           CREATE_UNICODE_ENVIRONMENT, None, cwd, ctypes.byref(si),
                                           ctypes.byref(pi)), "CreateProcessWithLogonW")
        try:
            _check(k32.AssignProcessToJobObject(job, pi.hProcess), "AssignProcessToJobObject")
        except OSError:
            k32.TerminateProcess(pi.hProcess, 1)  # never let an uncontained worker run
            raise
        _check(k32.ResumeThread(pi.hThread) != 0xFFFFFFFF, "ResumeThread")
        k32.CloseHandle(pi.hThread)
        return {"job": job, "process": pi.hProcess, "pid": pi.dwProcessId}

    def job_pids(self, handle) -> List[int]:
        n = 1024

        class LIST(ctypes.Structure):
            _fields_ = [("Assigned", W.DWORD), ("InList", W.DWORD), ("Ids", ctypes.c_size_t * n)]
        lst = LIST()
        _check(k32.QueryInformationJobObject(handle["job"], JobObjectBasicProcessIdList, ctypes.byref(lst),
                                             ctypes.sizeof(lst), None), "QueryInformationJobObject")
        return [int(lst.Ids[i]) for i in range(lst.InList)]

    def account_pids(self) -> List[int]:
        ptr, count = ctypes.POINTER(WTS_PROCESS_INFOW)(), W.DWORD(0)
        _check(wts.WTSEnumerateProcessesW(WTS_CURRENT_SERVER_HANDLE, 0, 1, ctypes.byref(ptr),
                                          ctypes.byref(count)), "WTSEnumerateProcessesW")
        try:
            return [ptr[i].ProcessId for i in range(count.value)
                    if ptr[i].pUserSid and adv.EqualSid(ptr[i].pUserSid, self.sid)]
        finally:
            wts.WTSFreeMemory(ptr)

    def suspend(self, pids: List[int]) -> Dict[int, bool]:
        out = {}
        for pid in pids:
            h = k32.OpenProcess(PROCESS_SUSPEND_RESUME | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            out[pid] = bool(h) and ntdll.NtSuspendProcess(h) == 0
            if h:
                k32.CloseHandle(h)
        return out

    def is_suspended(self, pid: int) -> Optional[bool]:
        """True only if every thread of the process has a non-zero suspend count."""
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return None
        te, counts = THREADENTRY32(), []
        te.dwSize = ctypes.sizeof(te)
        try:
            ok = k32.Thread32First(snap, ctypes.byref(te))
            while ok:
                if te.th32OwnerProcessID == pid:
                    ht = k32.OpenThread(0x0002 | THREAD_QUERY_LIMITED_INFORMATION, False, te.th32ThreadID)
                    if ht:                       # SuspendThread returns the previous count
                        prev = k32.SuspendThread(ht)
                        k32.ResumeThread(ht)
                        counts.append(prev not in (0, 0xFFFFFFFF))
                        k32.CloseHandle(ht)
                    else:
                        counts.append(None)
                ok = k32.Thread32Next(snap, ctypes.byref(te))
        finally:
            k32.CloseHandle(snap)
        if not counts or None in counts:
            return None
        return all(counts)

    def terminate_job(self, handle) -> bool:
        return bool(k32.TerminateJobObject(handle["job"], 1))

    def kill(self, pid: int) -> bool:
        h = k32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if not h:
            return False
        try:
            return bool(k32.TerminateProcess(h, 1))
        finally:
            k32.CloseHandle(h)

    def close(self, handle) -> None:
        for k in ("process", "job"):
            if handle.get(k):
                k32.CloseHandle(handle[k])
