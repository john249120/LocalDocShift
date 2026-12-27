"""Windows entry point for the UI and the isolated PDF conversion process."""
import ctypes
import os
import sys

from localdocshift.storage import Storage


def main():
    worker = len(sys.argv) == 4 and sys.argv[1] in ("--pdf-worker", "--audio-worker", "--media-worker")
    for stream in ("stdout", "stderr"):
        if getattr(sys, stream) is None:
            setattr(sys, stream, open(os.devnull, "w", encoding="utf-8"))
    store = Storage()
    if worker and not getattr(sys, "frozen", False):
        from pathlib import Path
        testroot = Path(sys.argv[2]).resolve().parents[2]
        if testroot.is_relative_to(store.root / ".tmp"):
            store = Storage(testroot)
    try:
        if getattr(sys, "frozen", False):
            from localdocshift.vc_consent import confirm, local_receipt, prompt
            if not confirm(store.root, local_receipt(store.root), prompt, worker):
                return 1
        store.prepare()
        if worker:
            if sys.argv[1] == "--media-worker":
                from localdocshift.media import media_worker
                return media_worker(store, *sys.argv[2:])
            if sys.argv[1] == "--pdf-worker":
                from localdocshift.worker import pdf_worker
                return pdf_worker(store, *sys.argv[2:])
            from localdocshift.audio import audio_worker
            return audio_worker(store, *sys.argv[2:])
        # Prevent concurrently running instances from sharing the same LO profile.
        import win32file, win32con, pywintypes
        try:
            guard = win32file.CreateFile(str(store.tmp / "running.lock"),
                win32con.GENERIC_WRITE, 0, None, win32con.OPEN_ALWAYS,
                win32con.FILE_FLAG_DELETE_ON_CLOSE, None)
        except pywintypes.error as e:
            if e.winerror == 32:
                raise RuntimeError("该目录中的程序已在运行，请切换到已打开的窗口。")
            raise
        store.recover_jobs()
        from localdocshift.ui import launch
        try:
            return launch(store)
        finally:
            guard.Close()
    except Exception as exc:
        if worker:
            return 1
        if os.environ.get("LDS_TEST_RAISE") == "1":
            raise
        ctypes.windll.user32.MessageBoxW(None, f"启动失败，请检查目录权限和组件。\n{exc}",
                                        "文档转档助手", 16)
        return 1


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
