"""Windows jobs keep soffice.bin and its launcher under the same timeout."""
import ctypes
from contextvars import ContextVar

cancel_event = ContextVar("cancel_event", default=None)


class Cancelled(Exception):
    pass


def checkpoint():
    event = cancel_event.get()
    if event is not None and event.is_set():
        raise Cancelled()

import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable

import win32api
import win32con
import win32event
import win32job
import win32process

from .storage import FROZEN


def run_hidden(args: list[str], job: Path, seconds: int, notify: Callable | None = None,
               external=False, secret=None):
    checkpoint()
    # Launch suspended, assign the whole process tree before a launcher can fork.
    limit = win32job.JobObjectExtendedLimitInformation
    group = win32job.CreateJobObject(None, "")
    proc = thread = None
    try:
        opts = win32job.QueryInformationJobObject(group, limit)
        opts["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(group, limit, opts)
        si = win32process.STARTUPINFO()
        si.dwFlags = win32con.STARTF_USESHOWWINDOW
        si.wShowWindow = win32con.SW_HIDE
        env = os.environ.copy()
        # An external executable needs its own DLLs, not Qt/Python's DLL search dir.
        if external:
            env.update(TMP=str(job),TEMP=str(job),TMPDIR=str(job),USERPROFILE=env["LOCALAPPDATA"], HOME=env["LOCALAPPDATA"],
                       HOMEDRIVE="D:", HOMEPATH=env["LOCALAPPDATA"][2:],
                       SAL_DISABLE_OPENCL="1", SAL_DISABLESKIA="1")
            env["PATH"] = os.pathsep.join([str(Path(args[0]).parent),
                                          str(Path(env["SYSTEMROOT"]) / "System32"), env["SYSTEMROOT"]])
            for k in ("PYTHONHOME", "PYTHONPATH", "URE_BOOTSTRAP", "UNO_PATH"):
                env.pop(k, None)
        read_fd = write_fd = None
        try:
            if secret:
                import msvcrt
                data=secret.encode("utf8")
                if len(data)>1024:
                    raise ValueError("密码过长。")
                read_fd,write_fd=os.pipe()
                os.write(write_fd,data)
                os.close(write_fd)
                write_fd=None
                os.set_inheritable(read_fd,True)
                env["LDS_PIPE_HANDLE"]=str(msvcrt.get_osfhandle(read_fd))
            if FROZEN and external:
                ctypes.windll.kernel32.SetDllDirectoryW(None)
            proc, thread, _, _ = win32process.CreateProcess(
                args[0], subprocess.list2cmdline(args), None, None, bool(secret),
                subprocess.CREATE_NO_WINDOW | win32con.CREATE_SUSPENDED |
                win32con.CREATE_UNICODE_ENVIRONMENT, env, str(job), si)
        finally:
            for fd in (read_fd,write_fd):
                if fd is not None:
                    os.close(fd)
            if FROZEN and external:
                ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
        try:
            win32job.AssignProcessToJobObject(group, proc)
            win32process.ResumeThread(thread)
        except Exception:
            win32api.TerminateProcess(proc, 1)
            raise
        deadline = time.monotonic() + seconds
        while win32event.WaitForSingleObject(proc, 140) == win32event.WAIT_TIMEOUT:
            if cancel_event.get() is not None and cancel_event.get().is_set():
                win32job.TerminateJobObject(group,1)
                win32event.WaitForSingleObject(proc,3000)
                raise Cancelled()
            if notify and (job / "scan").exists():
                notify("疑似扫描件。无 OCR，结果可能只有图片。")
                notify = None
            if time.monotonic() >= deadline:
                win32job.TerminateJobObject(group, 1)
                win32event.WaitForSingleObject(proc, 3000)
                raise TimeoutError(f"超过 {seconds} 秒，已停止该文件的转换。")
        return win32process.GetExitCodeProcess(proc)
    finally:
        for handle in (group, proc, thread):
            if handle is not None:
                handle.Close()
