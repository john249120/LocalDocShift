"""Generate only synthetic inputs, never load a user's documents."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / ".tmp" / "samples"
PLAIN_SAMPLES = ROOT / ".tmp" / "plain-audio-samples"
TEXT = "LocalDocShift 7429"


def standard(folder=SAMPLES):
    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation
    from PIL import Image
    import pymupdf

    folder.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_heading("格式转换验证", 0)
    doc.add_paragraph(TEXT + " 本地文档")
    doc.save(folder / "中文 样本🧀.docx")
    sheet = Workbook()
    sheet.active.append([TEXT, "转换", 829])
    sheet.active.column_dimensions["A"].width = 32
    sheet.save(folder / "清单 02.XLSX")
    ppt = Presentation()
    page = ppt.slides.add_slide(ppt.slide_layouts[0])
    page.shapes.title.text = TEXT
    page.placeholders[1].text = "演示文件"
    ppt.save(folder / "发布会 03.pptx")
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 75), TEXT, fontsize=24)
        page.insert_text((60, 127), "可提取文字 测试", fontsize=18, fontname="china-s")
        pdf.save(folder / "手册 04.pdf")
        pdf.save(folder / "加密.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="sample", user_pw="sample")
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        from io import BytesIO
        buf = BytesIO()
        Image.new("RGB", (170, 70), "#00a388").save(buf, format="PNG")
        page.insert_image(pymupdf.Rect(30, 30, 200, 100), stream=buf.getvalue())
        pdf.save(folder / "图片.pdf")
    (folder / "不支持.docm").write_bytes(b"unsupported")
    (folder / "损坏.pdf").write_bytes(b"invalid")


def wps():
    """Optional integration fixture step on a machine with WPS installed."""
    import psutil
    import win32com.client
    folder = SAMPLES / "wps"
    folder.mkdir(parents=True, exist_ok=True)
    if any((p.info["name"] or "").lower() in {"wps.exe", "wpp.exe", "et.exe"}
           for p in psutil.process_iter(["name"])):
        raise RuntimeError("WPS 正在使用中，跳过样本生成，避免影响已有会话")
    for prog, ext in (("KWPS", "wps"), ("KET", "et"), ("KWPP", "dps")):
        path = folder / f"原生 {ext}.{ext}"
        if path.exists():
            raise FileExistsError(path)
        app = win32com.client.DispatchEx(prog + ".Application")
        doc = None
        try:
            if ext == "wps":
                app.DisplayAlerts = 0
                doc = app.Documents.Add()
                doc.Content.Text = TEXT + " WPS"
            elif ext == "et":
                app.DisplayAlerts = False
                doc = app.Workbooks.Add()
                doc.Worksheets(1).Cells(1, 1).Value = TEXT
                doc.Worksheets(1).Columns(1).ColumnWidth = 30
            else:
                doc = app.Presentations.Add(False)
                page = doc.Slides.Add(1, 1)
                page.Shapes.Title.TextFrame.TextRange.Text = TEXT
            doc.SaveAs(str(path))
            print(path, path.stat().st_size, path.read_bytes()[:8].hex(), flush=True)
        finally:
            if doc is not None:
                if ext == 'dps':
                    doc.Close()
                else:
                    doc.Close(False)
            # WPS Presentation can exit when its last hidden presentation closes.
            try:
                app.Quit()
            except AttributeError:
                if ext != "dps":
                    raise


def audio(folder=SAMPLES):
    """Create a synthetic QTag .mgg with a real Ogg Vorbis payload."""
    import base64
    import random
    import struct
    import subprocess
    import tempfile
    from localdocshift.audio_engine import qqmusic_decrypt as core

    folder.mkdir(parents=True, exist_ok=True)
    ffmpeg = Path(os.environ.get("QQMUSIC_FFMPEG",
                                 r"D:\DeepSeek\tools\ffmpeg\bin\ffmpeg.exe"))
    if not ffmpeg.is_file():
        raise FileNotFoundError(ffmpeg)
    with tempfile.TemporaryDirectory(dir=ROOT / ".tmp") as temp:
        seed = Path(temp) / "seed.ogg"
        subprocess.run([str(ffmpeg), "-v", "error", "-y", "-f", "lavfi",
                        "-i", "sine=frequency=440:duration=1",
                        "-c:a", "libvorbis", str(seed)], check=True)
        plain = seed.read_bytes()
    rnd = random.Random(7429)
    header = bytes(rnd.randrange(256) for _ in range(8))
    body = bytes(rnd.randrange(256) for _ in range(300))
    key = header + body
    ekey = base64.b64encode(header + core.tc_tea_encrypt(body, core.derive_tea_key(header)))
    cipher = bytes(core.qmc2_decrypt(plain, key))
    meta = ekey + b",123456,2"
    path = folder / "音乐 样本.mgg"
    path.write_bytes(cipher + meta + struct.pack(">I", len(meta)) + b"QTag")
    return path


def plain(folder=PLAIN_SAMPLES):
    """Create synthetic common audio inputs with the bundled FFmpeg."""
    import subprocess
    import tempfile

    folder.mkdir(parents=True, exist_ok=True)
    ffmpeg = Path(os.environ.get("QQMUSIC_FFMPEG",
                                 r"D:\DeepSeek\tools\ffmpeg\bin\ffmpeg.exe"))
    if not ffmpeg.is_file():
        raise FileNotFoundError(ffmpeg)
    formats = {
        "mp3": ["-c:a", "libmp3lame", "-b:a", "128k"],
        "flac": ["-c:a", "flac"],
        "wav": ["-c:a", "pcm_s16le"],
        "m4a": ["-c:a", "aac", "-b:a", "128k"],
        "aac": ["-c:a", "aac", "-b:a", "128k"],
        "ogg": ["-c:a", "libvorbis"],
        "opus": ["-c:a", "libopus", "-b:a", "96k"],
        "wma": ["-c:a", "wmav2", "-b:a", "128k"],
        "aiff": ["-c:a", "pcm_s16be"],
    }

    def make(path, arguments):
        subprocess.run([str(ffmpeg), "-v", "error", "-y", "-f", "lavfi",
                        "-i", "sine=frequency=660:duration=0.5", "-t", "0.5",
                        *arguments, str(path)], check=True)

    files = []
    for ext, arguments in formats.items():
        path = folder / f"普通音频 样例.{ext}"
        make(path, arguments)
        files.append(path)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        seed = Path(temp) / "alac.m4a"
        make(seed, ["-c:a", "alac"])
        alac = folder / "普通音频 ALAC.alac"
        alac.write_bytes(seed.read_bytes())
        files.append(alac)
    for name, source in (("普通音频 有声书.m4b", "m4a"),
                         ("普通音频 流媒体.oga", "ogg"),
                         ("普通音频 母带.aif", "aiff")):
        path = folder / name
        path.write_bytes((folder / f"普通音频 样例.{source}").read_bytes())
        files.append(path)
    return tuple(sorted(files))


if __name__ == '__main__':
    (ROOT / ".tmp").mkdir(exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = str(ROOT / ".tmp")
    if "--wps" in sys.argv:
        wps()
    else:
        standard()
