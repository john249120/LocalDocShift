"""Portable state. Set process paths before importing Qt or PDF packages."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

FROZEN = bool(getattr(sys, 'frozen', False))
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]


def desktop_directory() -> Path:
    """Use the current Windows user's desktop, including redirected folders."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        try:
            get_folder = ctypes.windll.shell32.SHGetFolderPathW
            get_folder.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.HANDLE,
                                   wintypes.DWORD, wintypes.LPWSTR)
            buffer = ctypes.create_unicode_buffer(260)
            # CSIDL_DESKTOPDIRECTORY, current user. Do not create a directory.
            if get_folder(None, 0x10, None, 0, buffer) == 0 and buffer.value:
                return Path(buffer.value)
        except (AttributeError, OSError):
            pass
    return Path.home() / "Desktop"


DESKTOP = desktop_directory()
LOCAL = Path(os.environ["LOCALAPPDATA"]) if os.environ.get("LOCALAPPDATA") else Path.home() / "AppData/Local"
DEVELOPMENT = Path(r"D:\DeepSeek\tools\office-tools\libreoffice\program\soffice.com")


def display(path: Path):
    raw = str(path)
    if raw.startswith("\\\\?\\UNC\\"):
        return "\\\\" + raw[8:]
    return raw.removeprefix("\\\\?\\")


def extended(path: Path, force=False) -> Path:
    """Use Win32 extended paths without requiring a machine-wide policy change."""
    text = display(path)
    if not force and len(text.encode("utf-16-le")) < 440:
        return Path(text)
    absolute = os.path.abspath(text)
    if absolute.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + absolute[2:])
    return Path("\\\\?\\" + absolute)


def on_d(path: Path) -> Path:
    path = Path(display(path))
    if not path.is_absolute() or path.drive.upper() != "D:":
        raise ValueError("请在 D 盘选择绝对路径，应用数据和输出仅写入 D 盘。")
    resolved = extended(path).resolve()
    if Path(display(resolved)).drive.upper() != "D:":
        raise ValueError("该目录实际指向 D 盘外，请更换目录。")
    return resolved


def write_json(path: Path, payload: dict):
    # Do not follow an existing settings.json symlink or truncate an earlier save.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="lds-", delete=False) as f:
        tmp = Path(f.name)
        f.write(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@dataclass(frozen=True)
class Storage:
    root: Path = ROOT

    @property
    def data(self):
        return self.root / "data"

    @property
    def tmp(self):
        return self.data / "tmp"

    @property
    def profile(self):
        return self.data / "lo-profile"

    @property
    def bundled(self):
        return self.root / "engine/libreoffice/program/soffice.com"

    @property
    def settings(self):
        return self.data / "settings.json"

    def prepare(self):
        on_d(self.root)
        for path in [self.data, self.tmp, self.profile, self.data / "cache", self.data / "logs"]:
            if on_d(path) != path:
                raise ValueError(f"应用数据目录不能重定向到其他位置：{path}")
            path.mkdir(exist_ok=True, parents=True)
        cache = str(self.data / "cache")
        tmp = str(self.tmp)
        os.environ.update(TMPDIR=tmp, TEMP=tmp, TMP=tmp, XDG_CACHE_HOME=cache,
                          XDG_CONFIG_HOME=cache, APPDATA=cache, LOCALAPPDATA=cache,
                          PYTHONPYCACHEPREFIX=cache, PYTHONDONTWRITEBYTECODE="1",
                          QT_LOGGING_TO_CONSOLE="0", QT_ENABLE_SHADER_DISK_CACHE="0",
                          QML_DISABLE_DISK_CACHE="1", OPENCV_OPENCL_CACHE_DIR=cache,
                          MPLCONFIGDIR=cache, NUMBA_CACHE_DIR=cache, PYTHONNOUSERSITE="1")
        tempfile.tempdir = tmp

    def recover_jobs(self):
        # Called only by the GUI after acquiring the exclusive instance lock.
        import shutil
        from datetime import date
        for log in (self.data/"logs").glob("anonymous-????-??-??.jsonl"):
            try:
                day=date.fromisoformat(log.stem.removeprefix("anonymous-"))
                if (date.today()-day).days>=30 and not log.is_symlink() and log.is_file() and log.stat().st_nlink==1:
                    log.unlink()
            except (OSError, ValueError):
                continue
        for job in self.tmp.glob("job-*"):
            try:
                if job.is_symlink() or job.is_junction() or job.resolve() != job:
                    continue
                marker = job / ".lds-job"
                if marker.is_file() and not marker.is_symlink() and marker.stat().st_size == 0:
                    shutil.rmtree(extended(job,force=True))
            except OSError:
                continue

    def load(self) -> dict:
        if not self.settings.exists():
            return {}
        cfg = json.loads(self.settings.read_text(encoding="utf-8-sig"))
        if not isinstance(cfg, dict):
            raise ValueError("配置文件应为 JSON 对象")
        return cfg

    def output(self, custom="") -> Path:
        path = on_d(Path(custom) if custom else self.root / "output")
        if any(path.is_relative_to(self.root / sub) for sub in ["data", "engine", "_internal"]):
            raise ValueError("请选择程序数据和引擎目录以外的输出位置。")
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, prefix=".lds-check-"):
            pass
        return path

    def find_office(self, custom="") -> Path | None:
        for path in ((Path(custom), self.bundled) if FROZEN else (Path(custom), self.bundled, DEVELOPMENT)):
            if (path.is_absolute() and path.name.lower() == 'soffice.com'
                    and path.is_file() and path.with_suffix(".bin").is_file()):
                return path.resolve()
        return None


def take_password():
    import msvcrt
    token=os.environ.pop("LDS_PIPE_HANDLE",None)
    if token is None:
        return ""
    with os.fdopen(msvcrt.open_osfhandle(int(token),os.O_RDONLY|os.O_BINARY),"rb") as stream:
        return stream.read(1024).decode("utf8")


def version_of(exe: Path | None):
    if exe:
        import win32api
        try:
            info = win32api.GetFileVersionInfo(str(exe), "\\")
            ms, ls = info["FileVersionMS"], info["FileVersionLS"]
            return f"{ms >> 16}.{ms & 65535}.{ls >> 16}.{ls & 65535}"
        except win32api.error:
            return "版本未知"
    return "未找到"


def detect_wps():
    locations = [LOCAL, Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
                 Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))]
    found = [p for base in locations
             for p in (base / "Kingsoft/WPS Office").glob("*/office6/wps.exe") if p.is_file()]
    return version_of(max(found, key=lambda p: p.stat().st_mtime, default=None))
