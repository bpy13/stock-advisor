"""Settings for a detached headless job process on the owner's PC (working agreement)."""
from __future__ import annotations

import sys

JOB_CPUS = 0xFFFF0  # logical CPUs 4-19: CPUs 0-3 stay free for the owner's own work


def run_unthrottled_on_job_cpus() -> None:
    """Pin to JOB_CPUS and opt out of Windows power throttling, which otherwise cuts a
    detached headless process to a fraction of a core. Does nothing off Windows."""
    if sys.platform != "win32":
        return
    import ctypes
    import ctypes.wintypes as wt

    class PowerThrottlingState(ctypes.Structure):
        _fields_ = [("Version", wt.ULONG), ("ControlMask", wt.ULONG), ("StateMask", wt.ULONG)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.SetProcessInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    k32.SetProcessAffinityMask.argtypes = [wt.HANDLE, ctypes.c_size_t]
    handle = k32.GetCurrentProcess()
    state = PowerThrottlingState(1, 1, 0)  # ProcessPowerThrottling (class 4): execution speed off
    k32.SetProcessInformation(handle, 4, ctypes.byref(state), ctypes.sizeof(state))
    k32.SetProcessAffinityMask(handle, JOB_CPUS)
