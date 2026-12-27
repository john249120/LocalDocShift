"""Isolated PDF worker. No printing of source data or library exception messages."""
from __future__ import annotations

import logging
import sys
from importlib.metadata import version
from pathlib import Path

from .storage import Storage, write_json, take_password


def pdf_worker(store: Storage, directory: str, mode: str):
    job = Path(directory).resolve()
    if job.parent != store.tmp or not job.name.startswith("job-") or mode not in {"probe", "docx", "txt"}:
        return 2
    logging.disable(logging.CRITICAL)
    info = {}
    try:
        import pymupdf
        from pdf2docx import Converter
        if mode == "probe":
            info = {"version": version("pdf2docx"), "mupdf": version("pymupdf")}
        else:
            src = job / "source.pdf"
            dst = job / f"result.{mode}"
            password=take_password()
            with pymupdf.open(str(src)) as pdf:
                if not pdf.is_pdf or pdf.is_repaired or not pdf.page_count:
                    raise ValueError
                if pdf.needs_pass and (not password or not pdf.authenticate(password)):
                    info["error"] = "PDF 需要正确的打开密码，请重试并输入密码。"
                else:
                    missing = [str(i) for i,page in enumerate(pdf,1) if not page.get_text().strip()]
                    if missing:
                        info["warning"] = ("无 OCR，第 " + "、".join(missing) +
                                           " 页无可提取文字，可能为扫描件或空白页，请对照原件。")
                        (job / "scan").touch()
                if mode == "txt" and "error" not in info:
                    with dst.open("w", encoding="utf-8-sig") as out:
                        written = False
                        for number, page in enumerate(pdf):
                            text = page.get_text()
                            written |= bool(text.strip())
                            if number:
                                out.write("\f")
                            out.write(text)
                        if not written:
                            info["error"] = "没有可提取的文字，可能为扫描件。本应用无 OCR。"

            if mode == "docx" and "error" not in info:
                conv = Converter(str(src),password=password)
                try:
                    conv.convert(str(dst), multi_processing=False, ignore_page_error=False)
                finally:
                    conv.close()
    except (ModuleNotFoundError, ImportError, OSError) as exc:
        info["error"] = f"PDF 组件加载或文件读写失败（{type(exc).__name__}），请检查安装和磁盘空间。"
    except Exception as exc:
        info["error"] = f"PDF 解析失败（{type(exc).__name__}），请检查文件是否损坏或加密。"
    write_json(job / "report.json", info)
    return int("error" in info)
