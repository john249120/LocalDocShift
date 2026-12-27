"""Conversion jobs and collision-safe publication. Never open a source for writing."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import csv
from .media import IMAGES
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Event
from zipfile import ZipFile, BadZipFile

from .formats import AUDIO_TARGETS, Task, extension, key
from .process import run_hidden, checkpoint, Cancelled
from .preflight import check_document, preflight, require_space, secure_profile
from .storage import Storage, FROZEN, ROOT, on_d, extended

OFFICE_TIMEOUT, PDF_TIMEOUT, AUDIO_TIMEOUT = 240, 600, 600
FILTERS = {
    "docx": "docx:Office Open XML Text",
    "doc": "doc:MS Word 97",
    "odt": "odt:writer8",
    "rtf": "rtf:Rich Text Format",
    "txt": "txt:Text (encoded):UTF8,CRLF",
    "html": "html:HTML (StarWriter):EmbedImages",
    "xlsx": "xlsx:Calc Office Open XML",
    "xls": "xls:MS Excel 97",
    "ods": "ods:calc8",
    "csv": "csv:Text - txt - csv (StarCalc):44,34,76",
    "pptx": "pptx:Impress Office Open XML",
    "ppt": "ppt:MS PowerPoint 97",
    "odp": "odp:impress8",
}
PACKAGES = {"docx": "word/document.xml", "xlsx": "xl/workbook.xml",
            "pptx": "ppt/presentation.xml", **dict.fromkeys(("odt", "ods", "odp"), "content.xml")}


@dataclass(frozen=True)
class Result:
    task: Task
    path: Path | None = None
    error: str = ""
    warning: str = ""
    extra: tuple = ()


def media_outputs(store, paths, options, dest, protected, overwrite=False, stop=None, password=None):
    preflight(store.tmp,paths)
    with tempfile.TemporaryDirectory(dir=store.tmp,prefix="job-",ignore_cleanup_errors=True) as tmp:
        job=Path(tmp)
        (job/".lds-job").touch()
        for n,path in enumerate(paths):
            copy_checked(path,job/f"input-{n:08d}.{extension(path)}")
        (job/"options.json").write_text(json.dumps(options),encoding="utf8")
        args=[sys.executable]
        if not FROZEN:
            args+=["-B",str(ROOT/"app.py")]
        mode=options["mode"]
        code=run_hidden(args+["--media-worker",str(job),mode],job,PDF_TIMEOUT,secret=password)
        report=job/"report.json"
        if not report.is_file():
            raise RuntimeError("图片或 PDF 组件退出，请检查文件和组件。")
        info=json.loads(report.read_text(encoding="utf8"))
        if code or "error" in info:
            raise ValueError(info.get("error","未生成有效输出"))
        guard=set(protected)|{key(p) for p in paths}
        results=[]
        for name in info["files"]:
            path=job/name
            if path.parent!=job or not path.is_file() or path.is_symlink():
                raise ValueError("输出路径异常。")
            if stop and stop.is_set():
                break
            suffix={"merge":"-合并","compress":"-压缩","extract":"-选页"}.get(mode,"")
            if name.startswith("page-"):
                suffix="-"+path.stem
            task=Task(Path(paths[0].stem+suffix+".src"),extension(path))
            published=publish(path,dest,task,overwrite,guard)
            guard.add(key(published))
            results.append(published)
        return results


def _pdf(job: Path, target: str, notify=None, password=None):
    args = [sys.executable]
    if not FROZEN:
        args += ["-B", str(ROOT / "app.py")]
    args += ["--pdf-worker", str(job), target]
    code = run_hidden(args, job, 45 if target == "probe" else PDF_TIMEOUT, notify,secret=password)
    report = job / "report.json"
    if not report.exists():
        raise RuntimeError(f"PDF 子进程异常退出（{code}），请检查 PDF 组件或文件。")
    info = json.loads(report.read_text(encoding='utf-8'))
    if code or "error" in info:
        raise RuntimeError(info.get("error", f"PDF 引擎异常（{code}）"))
    return info


def _audio(job: Path, target: str, notify=None):
    args = [sys.executable]
    if not FROZEN:
        args += ["-B", str(ROOT / "app.py")]
    args += ["--audio-worker", str(job), target]
    code = run_hidden(args, job, AUDIO_TIMEOUT, notify)
    report = job / "report.json"
    if not report.exists():
        raise RuntimeError(f"音频子进程异常退出（{code}），请检查安装和源文件。")
    info = json.loads(report.read_text(encoding='utf-8'))
    if code or "error" in info:
        raise RuntimeError(info.get("error", f"音频引擎异常（{code}）"))
    out = job / f"result.{target}"
    if not out.is_file():
        raise RuntimeError("音频引擎未生成目标文件。")
    return out, info.get("warning", "")


def probe_pdf(store: Storage):
    with tempfile.TemporaryDirectory(dir=store.tmp, prefix="job-") as tmp:
        return _pdf(Path(tmp), "probe")


def _prepare_csv(source: Path, target: str) -> str:
    """Normalize the private job copy only. Quoted fields import as literal text."""
    normalized = source.with_name("normalized.csv")
    rows, columns = (65536, 256) if target == "xls" else (1048576, 16384)
    with source.open("rb") as raw:
        bom = raw.read(3)
    encodings = ("utf-8-sig",) if bom == b"\xef\xbb\xbf" else ("utf-8", "gb18030")
    for encoding in encodings:
        try:
            with source.open(encoding=encoding, newline="") as src, \
                    normalized.open("w", encoding="utf-8", newline="") as dst:
                reader = csv.reader(src, strict=True)
                writer = csv.writer(dst, quoting=csv.QUOTE_ALL)
                for n, fields in enumerate(reader, 1):
                    if n > rows or len(fields) > columns:
                        raise ValueError("CSV 超过目标表格行列限制，请拆分或改用 XLSX。")
                    for field in fields:
                        if "\0" in field or "\ufffd" in field:
                            raise ValueError("CSV 包含异常字符，请检查编码并另存为 UTF-8。")
                        if len(field.encode("utf-16-le")) > 65534:
                            raise ValueError("CSV 字段超过表格单元格长度限制，请先拆分。")
                    writer.writerow(fields)
        except UnicodeDecodeError:
            continue
        except csv.Error:
            raise ValueError("CSV 结构异常，请检查逗号分隔、引号和字段长度。") from None
        normalized.replace(source)
        label = "GB18030（兼容 GBK）" if encoding == "gb18030" else "UTF-8"
        return f"CSV 按 {label} 读取，所有列按文本保留。请核对中文和编号，计算前请将所需列转为数值。"
    raise ValueError("CSV 编码无法识别，请检查后另存为 UTF-8。")


def _office(office, store, job, source, target):
    if not office:
        raise RuntimeError("找不到 LibreOffice")
    profile=secure_profile(job)
    args = [str(office), "-env:UserInstallation=" + profile.as_uri(),
            "--headless", "--nologo", "--nodefault", "--norestore", "--nolockcheck",
            "--nofirststartwizard"]
    if source.suffix == ".csv":
        args.append("--infilter=Text - txt - csv (StarCalc):44,34,76,1,,0,true,false")
    args += ["--convert-to", FILTERS.get(target, target), "--outdir", str(job), str(source)]
    try:
        code = run_hidden(args, job, OFFICE_TIMEOUT, external=True)
    finally:
        # LibreOffice creates nested extension caches longer than MAX_PATH.
        import time
        for wait in (0,0.1,0.3,0.6):
            time.sleep(wait)
            try:
                shutil.rmtree(extended(profile,force=True))
                break
            except FileNotFoundError:
                break
            except OSError:
                if wait==0.6:
                    raise RuntimeError("无法清理临时 Office 配置，请关闭占用程序后重新启动。")
    out = job / f"source.{target}"
    if code or not out.is_file():
        raise RuntimeError(f"LibreOffice 未生成 {target.upper()}（退出码 {code}）。"
                           "请检查源文件是否加密、损坏或实际格式与扩展名不符。")
    if target == 'html' and any(p.suffix.lower() in {".png", ".jpg", ".gif", ".bmp", ".svg"}
                                for p in job.iterdir()):
        raise RuntimeError("导出 HTML 时遇到无法内嵌的图片，请改用 PDF 或 DOCX。")
    return out


def verify(path: Path, ext: str):
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError("引擎未生成有效文件。")
    if ext in AUDIO_TARGETS:
        with path.open("rb") as f:
            head = f.read(12)
        valid = {
            "mp3": head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0),
            "flac": head[:4] == b"fLaC",
            "wav": head[:4] == b"RIFF" and head[8:12] == b"WAVE",
            "m4a": head[4:8] == b"ftyp",
            "ogg": head[:4] == b"OggS",
            "opus": head[:4] == b"OggS" or head[:8] == b"OpusHead",
        }[ext]
        if not valid:
            raise RuntimeError(f"音频文件头校验失败，可能未真正转换为 {ext.upper()}。")
    if ext == "pdf":
        with path.open("rb") as f:
            if f.read(5) != b"%PDF-":
                raise RuntimeError("导出文件缺少 PDF 文件头。")
    if ext in PACKAGES:
        try:
            with ZipFile(path) as z:
                from xml.etree.ElementTree import iterparse, ParseError
                if PACKAGES[ext] in z.namelist():
                    try:
                        with z.open(PACKAGES[ext]) as body:
                            first=True
                            for _,element in iterparse(body,events=("start",)):
                                if first:
                                    expected={"docx":"document","xlsx":"workbook","pptx":"presentation"}.get(ext,"document-content")
                                    if element.tag.split("}")[-1]!=expected:
                                        raise ValueError("文档类型与扩展名不符。")
                                    first=False
                                element.clear()
                    except ParseError:
                        raise ValueError("文档 XML 损坏。") from None
                if PACKAGES[ext] not in z.namelist():
                    raise RuntimeError(f"导出文件缺少 {ext.upper()} 文档结构。")
        except BadZipFile:
            raise RuntimeError("文档包不完整，请检查原文件。") from None


def _name(stem, index, target):
    tail = (f" ({index})" if index > 1 else "") + "." + target
    # The per-component NTFS limit is 255 UTF-16 code units even with long paths.
    short = stem.encode("utf-16-le")[:(255 - len(tail)) * 2].decode("utf-16-le", "ignore")
    return short + tail


def publish(generated: Path, dest: Path, task: Task, overwrite: bool, protected: set[str]):
    """Stage on the destination volume. On Windows rename without replace fails atomically."""
    checkpoint()
    dest = on_d(dest)
    require_space(dest,generated.stat().st_size)
    fd, tmp = tempfile.mkstemp(prefix=".lds-", suffix=".part", dir=dest)
    os.close(fd)
    partial = Path(tmp)
    try:
        copy_checked(generated, partial)
        checkpoint()
        i = 1
        while True:
            final = extended(dest / _name(task.src.stem, i, task.target))
            i += 1
            if final.is_symlink() or final.is_junction() or key(final) in protected or final.is_dir():
                continue
            if overwrite:
                partial.replace(final)
            else:
                try:
                    partial.rename(final)
                except FileExistsError:
                    continue
            return final
    finally:
        partial.unlink(missing_ok=True)


def copy_checked(source,dest):
    with source.open("rb") as src, dest.open("wb") as dst:
        while block:=src.read(1024*1024):
            checkpoint()
            dst.write(block)


def convert(task: Task, store: Storage, office, output: Path, overwrite=False, protected=(),
            notify=None, password=None):
    err = task.error(office=bool(office))
    if err:
        raise ValueError(err)
    warning = ""
    ext=extension(task.src)
    if ext in IMAGES or (task.pdf and task.target in ("jpg","png")):
        files=media_outputs(store,[task.src],{"mode":task.target},output,protected,overwrite,password=password)
        return Result(task,files[0],extra=tuple(files[1:]))
    preflight(store.tmp,[task.src])
    with tempfile.TemporaryDirectory(dir=store.tmp, prefix="job-", ignore_cleanup_errors=True) as tmp:
        job = Path(tmp)
        (job/".lds-job").touch()
        # Give legacy engines a short ASCII path. They can create sidecars only here.
        src = job / ("source." + extension(task.src))
        copy_checked(task.src,src)
        if ext in PACKAGES:
            verify(src,ext)
        check_document(src)
        if ext in {"doc","xls","ppt"}:
            with src.open("rb") as stream:
                if stream.read(8)!=bytes.fromhex("D0CF11E0A1B11AE1"):
                    raise ValueError("源文件与旧版 Office 格式不符，请用原软件另存为标准文档。")
        if task.pdf:
            info = _pdf(job, task.target, notify,password)
            warning = info.get("warning", "")
            out = job / ("result." + task.target)
        elif task.audio:
            out, warning = _audio(job, task.target, notify)
        else:
            if src.suffix == ".csv":
                warning = _prepare_csv(src, task.target)
            out = _office(office, store, job, src, task.target)
            if task.target=="csv":
                warning="仅导出首张工作表，其他工作表未包含。"
        verify(out, task.target)
        if task.target=="pdf":
            try:
                import pymupdf
            except (ImportError,OSError):
                warning+=" PDF 组件不可用，未复核页数。"
            else:
                with pymupdf.open(out) as doc:
                    if doc.is_repaired or not doc.is_pdf or not len(doc):
                        raise ValueError("PDF 输出损坏或无页面。")
                    for page in doc:
                        _=page.rect
        final = publish(out, output, task, overwrite, set(protected) | {key(task.src)})
    return Result(task, final, warning=warning)


def record(store, result):
    if not store.load().get("log_enabled", True):
        return
    entry = dict(source=extension(result.task.src), target=result.task.target,
                 failed=bool(result.error), warning=bool(result.warning))
    path = store.data / "logs" / f"anonymous-{date.today().isoformat()}.jsonl"
    if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
        raise ValueError("日志路径异常")
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def readable(exc):
    if isinstance(exc, PermissionError):
        return "文件被占用或没有读写权限，请关闭文档后重试。"
    if isinstance(exc, FileNotFoundError):
        return "找不到文件，请检查源文件、引擎和输出路径。"
    if isinstance(exc, (ValueError, RuntimeError, TimeoutError)):
        return str(exc)
    if isinstance(exc, OSError):
        return f"读写失败（{exc.errno}），请检查路径、磁盘空间与权限。"
    return f"引擎调用失败（{type(exc).__name__}，{getattr(exc, 'winerror', '未知')}）。"


def batch(tasks, store: Storage, office, output: Path, overwrite: bool, stop: Event,
          started=lambda *a: None, complete=lambda *a: None, protected=(), passwords=None):
    sources = {key(task.src) for task in tasks} | set(protected)
    results = []
    for task in tasks:
        if stop.is_set():
            break
        started(task, "转换中…")
        try:
            result = convert(task, store, office, output, overwrite, sources,
                             lambda text: started(task, text), passwords.pop(task,None) if passwords else None)
            # Preserve both outputs when two pending tasks share an output basename.
            sources.add(key(result.path))
            sources.update(key(p) for p in result.extra)
        except Cancelled:
            break
        except Exception as exc:
            result = Result(task, error=readable(exc))
        try:
            record(store, result)
        except (ValueError, OSError):
            result = Result(task, result.path, result.error, result.warning + " 日志写入失败。",result.extra)
        results.append(result)
        complete(result)
    return results
