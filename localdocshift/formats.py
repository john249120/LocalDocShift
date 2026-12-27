"""The conversion matrix is shared by the queue, validation and execution."""
import os
from pathlib import Path
from dataclasses import dataclass
from typing import Callable
from .media import IMAGES
from .storage import extended, display

QQ_AUDIO_INPUTS = "mgg mflac mggl mgg0 mgg1 mflac0 mflac1 qmc0 qmc2 qmc3 qmcflac qmcogg tkm"
OTHER_AUDIO_INPUTS = ("ncm kgm kgma kgg vpr kwm xm x2m x3m mmp4 "
                      "bkcape bkcmp3 bkcflac bkcm4a bkcogg bkcwav bkcwma "
                      "tm0 tm2 tm3 tm6 qmc4 qmc6 qmc8")
PLAIN_AUDIO_INPUTS = "mp3 flac m4a m4b aac ogg oga opus wav aiff aif wma ape alac"
AUDIO_OUTPUTS = "mp3 flac wav m4a ogg opus"
QQ_AUDIO_EXTS = frozenset(QQ_AUDIO_INPUTS.split())
OTHER_AUDIO_EXTS = frozenset(OTHER_AUDIO_INPUTS.split())
PLAIN_AUDIO_EXTS = frozenset(PLAIN_AUDIO_INPUTS.split())
AUDIO_EXTS = QQ_AUDIO_EXTS | OTHER_AUDIO_EXTS | PLAIN_AUDIO_EXTS
AUDIO_TARGETS = frozenset(AUDIO_OUTPUTS.split())

GROUPS = (
    ("doc docx wps odt rtf txt html htm", "pdf docx doc odt rtf txt html", "文字"),
    ("xls xlsx et ods csv", "pdf xlsx xls ods csv", "表格"),
    ("ppt pptx dps odp", "pdf pptx ppt odp", "演示"),
    ("pdf", "docx txt jpg png", "PDF"),
    ("jpg jpeg png webp bmp tif tiff", "pdf jpg png webp bmp tiff", "图片"),
    (PLAIN_AUDIO_INPUTS, AUDIO_OUTPUTS, "音频（常见格式）"),
    (QQ_AUDIO_INPUTS, AUDIO_OUTPUTS, "QQ 音乐加密音频"),
    (OTHER_AUDIO_INPUTS, AUDIO_OUTPUTS, "其他平台加密音频"),
)
FORMATS = {ext: tuple(targets.split()) for inputs, targets, _ in GROUPS for ext in inputs.split()}
TARGETS = tuple(dict.fromkeys(t for group in FORMATS.values() for t in group))


def extension(path):
    return path.suffix[1:].lower()


def default(path):
    ext = extension(path)
    if ext in AUDIO_EXTS:
        if ext == 'mp3':
            return 'wav'
        return 'mp3'
    return 'docx' if ext == 'pdf' else 'pdf'


ALIASES = {"jpeg":"jpg", "tif":"tiff", "htm":"html"}


def legal_targets(path):
    ext = extension(path)
    return tuple(target for target in FORMATS.get(ext, ()) if ALIASES.get(target,target) != ALIASES.get(ext,ext))


def key(path: Path):
    return os.path.normcase(display(extended(path).resolve()))


@dataclass(frozen=True)
class Task:
    src: Path
    target: str

    @property
    def pdf(self):
        return extension(self.src) == 'pdf'

    @property
    def audio(self):
        return extension(self.src) in AUDIO_EXTS

    def error(self, office=True, pdf=True, audio=True):
        ext = extension(self.src)
        if ext not in FORMATS:
            return "不支持此文件格式"
        if ALIASES.get(ext,ext) == ALIASES.get(self.target,self.target):
            return "目标格式与源文件相同"
        if self.target not in legal_targets(self.src):
            return f"{ext.upper()} 不支持转为 {self.target.upper()}"
        if (self.pdf or (ext in IMAGES and self.target=="pdf")) and not pdf:
            return "PDF 引擎不可用，请检查安装"
        if self.audio and not audio:
            return "音频引擎不可用，请检查安装"
        if ext not in IMAGES and not self.pdf and not self.audio and not office:
            return "未找到 LibreOffice，请在设置中检查路径"
        if not self.src.is_file():
            return "找不到源文件，可能已移动或删除"
        return ""


def collect(items, seen=(), stop: Callable[[], bool] = lambda: False):
    known = set(seen)
    result, errors, duplicates = [], [], 0

    def accept(path):
        nonlocal duplicates
        try:
            real = extended(extended(path).resolve(strict=True))
            if not real.is_file():
                errors.append(f"{path}　不是普通文件")
            elif extension(path) not in FORMATS or extension(real) not in FORMATS:
                errors.append(f"{path}　不支持 {path.suffix or '无扩展名'} 文件")
            elif key(real) in known:
                duplicates += 1
            else:
                known.add(key(real))
                result.append(real)
        except (ValueError, OSError) as exc:
            errors.append(f"{path}　{exc}")

    for item in items:
        if stop():
            break
        path = extended(Path(item))
        if not path.is_dir():
            accept(path)
            continue
        count = len(result) + len(errors) + duplicates
        for folder, dirs, files in extended(path, force=True).walk(on_error=lambda e: errors.append(str(e))):
            if stop():
                break
            dirs[:] = sorted(d for d in dirs if not (folder / d).is_junction())
            for name in sorted(files):
                if stop():
                    break
                accept(folder / name)
        if count == len(result) + len(errors) + duplicates:
            errors.append(f"{path}　文件夹为空")
    return result, errors, duplicates
