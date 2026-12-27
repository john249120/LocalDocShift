"""Local runtime terms. No network or automatic acceptance."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime, timezone

REVISION = "review-1"
DIGEST = "4f92b28236f56a725ef0d2023907f5238bd3a3b3c4e3c08decd117737ad68c6b"
RELATIVE = "engine/compliance/VC-RUNTIME.txt"


def local_receipt(root):
    folder = root / "data" / "consent"
    if not folder.resolve().is_relative_to(root.resolve()) or folder.is_junction() or folder.is_symlink():
        raise ValueError("请使用程序目录下的普通 data 文件夹。")
    return folder / "runtime.bin"


def protect(raw):
    import win32crypt
    return win32crypt.CryptProtectData(raw, None, None, None, None, 1)


def unprotect(raw):
    import win32crypt
    import pywintypes
    try:
        return win32crypt.CryptUnprotectData(raw, None, None, None, 1)[1]
    except pywintypes.error as exc:
        raise ValueError("当前用户无法读取此确认记录") from exc


def accepted(path):
    try:
        r = json.loads(unprotect(path.read_bytes()))
        return (isinstance(r, dict) and r.get("revision") == REVISION
                and r.get("sha256") == DIGEST
                and datetime.fromisoformat(r["accepted_utc"]).tzinfo is not None)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def prompt(text):
    # Yes/No/Cancel, default No. Only IDYES counts.
    return ctypes.windll.user32.MessageBoxW(None, text, "文档转档助手 · 最终用户确认", 0x143) == 6


def confirm(root, receipt, ask, worker=False):
    data = (root / RELATIVE).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("运行库条款不匹配，请重新校验便携包。")
    if accepted(receipt):
        return True
    if worker or ask(data.decode("utf8")) is not True:
        return False
    record = dict(revision=REVISION, sha256=DIGEST,
                  accepted_utc=datetime.now(timezone.utc).isoformat())
    receipt.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=receipt.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_bytes(protect(json.dumps(record).encode()))
        os.replace(temp, receipt)
    finally:
        temp.unlink(missing_ok=True)
    return True
