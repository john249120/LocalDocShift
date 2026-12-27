"""Isolated audio worker. Uses the vendored mflac2mp3 engine and FFmpeg."""
from __future__ import annotations

import contextlib
import io
import json
import math
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

from .formats import (AUDIO_EXTS, AUDIO_TARGETS, OTHER_AUDIO_EXTS,
                      PLAIN_AUDIO_EXTS, QQ_AUDIO_EXTS)
from .storage import Storage, write_json

_DEVELOPMENT_FFMPEG = Path(r"D:\DeepSeek\tools\ffmpeg\bin")
_DEVELOPMENT_UNLOCK_MUSIC = Path(r"D:\DeepSeek\tools\unlock-music-cli\um.exe")
_ORIGINAL_RUN = subprocess.run


def _run_hidden_process(*args, **kwargs):
    if os.name == "nt":
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
    return _ORIGINAL_RUN(*args, **kwargs)


# The audio worker runs without a console. Keep ffmpeg/ffprobe children hidden too.
subprocess.run = _run_hidden_process


def _ffmpeg_tools(store: Storage):
    bases = [store.root / "engine/ffmpeg/bin"]
    if not getattr(sys, "frozen", False):
        bases.append(_DEVELOPMENT_FFMPEG)
    for base in bases:
        ffmpeg, ffprobe = base / "ffmpeg.exe", base / "ffprobe.exe"
        if ffmpeg.is_file() and ffmpeg.stat().st_size:
            return ffmpeg, ffprobe if ffprobe.is_file() and ffprobe.stat().st_size else None
    return None, None


def _profile_roots():
    profiles = []
    drive, path = os.environ.get("HOMEDRIVE"), os.environ.get("HOMEPATH")
    if drive and path:
        profiles.append(Path(drive + path))
    if os.environ.get("USERPROFILE"):
        profiles.append(Path(os.environ["USERPROFILE"]))
    username = os.environ.get("USERNAME")
    if username:
        system_drive = os.environ.get("SystemDrive", "C:")
        profiles.append(Path(system_drive + "\\") / "Users" / username)
    unique = []
    for profile in profiles:
        if profile not in unique:
            unique.append(profile)
    return unique


def _qqmusic_prefs():
    for profile in _profile_roots():
        ini = profile / "AppData/Roaming/Tencent/QQMusic/QQMusicServiceConfig.ini"
        if ini.is_file():
            return ini
    return None


def _kugou_db():
    for profile in _profile_roots():
        for rel in ("AppData/Roaming/KuGou8/KGMusicV3.db",
                    "AppData/Local/KuGou8/KGMusicV3.db",
                    "AppData/Roaming/KuGou/KGMusicV3.db"):
            database = profile / rel
            if database.is_file():
                return database
    return None


def _unlock_tool(store: Storage):
    bundled = store.root / "engine/unlock-music/um.exe"
    if bundled.is_file():
        return bundled
    if not getattr(sys, "frozen", False) and _DEVELOPMENT_UNLOCK_MUSIC.is_file():
        return _DEVELOPMENT_UNLOCK_MUSIC
    return None


def _unlock_error(text: str):
    clean = re.sub(r"\x1b\[[0-9;]*m", "", text or "")
    lines = [line.strip() for line in clean.splitlines() if line.strip()]
    for line in reversed(lines):
        low = line.lower()
        if any(token in low for token in ("error", "failed", "decode", "unsupported", "database", "missing")):
            return line[:320]
    return lines[-1][:320] if lines else "未知错误"


def _convert_other_platform(store, source, job, target, core):
    executable = _unlock_tool(store)
    if not executable:
        raise RuntimeError("音频引擎缺少 Unlock Music CLI，请恢复完整安装包。")
    decoded = job / "decoded"
    decoded.mkdir()
    args = [str(executable), "-o", str(decoded), "--overwrite"]
    if source.suffix.lower() == ".kgg":
        database = _kugou_db()
        if database:
            args += ["--kgg-db", str(database)]
    args.append(str(source))
    try:
        process = subprocess.run(
            args, cwd=job, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("其他平台音频解密超时（Unlock Music CLI）。") from exc
    if process.returncode:
        detail = _unlock_error((process.stderr or "") + "\n" + (process.stdout or ""))
        hint = ""
        if source.suffix.lower() == ".kgg":
            hint = " KGG 通常需要本机酷狗的 KGMusicV3.db，便携包不含个人数据库。缺少数据库或密钥时无法解密。"
        raise RuntimeError(f"其他平台音频解密失败：{detail}。{hint}".strip())
    files = [p for p in decoded.rglob("*") if p.is_file()]
    if len(files) != 1:
        raise RuntimeError("Unlock Music CLI 未生成单个解密音频，可能缺少该格式所需的密钥。")
    output = files[0]
    if output.suffix.lower() == "." + target:
        output.replace(job / f"result.{target}")
        return
    try:
        converted = core.convert_audio(str(output), target)
    except Exception as exc:
        raise RuntimeError(f"音频已解密，但转换为 {target.upper()} 失败：{exc}") from exc
    Path(converted).replace(job / f"result.{target}")


def _failure_detail(text: str, source: Path):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if "FAIL" in line or "错误" in line:
            line = line.replace(str(source), "")
            line = re.sub(r"^\[\d+/\d+\]\s*", "", line)
            line = re.sub(r"^FAIL\s*", "", line).strip()
            if line:
                return line[:400]
    return ""


def _friendly(detail: str):
    detail = detail or "未知错误"
    lower = detail.lower()
    if any(token in lower for token in ("authst", "cookie", "凭据", "登录", "ekey", "qq 音乐配置")):
        return (f"音频取密钥失败：{detail}。请保持 QQ 音乐桌面端运行，登录具备该歌曲及音质权限的账号。便携包不含登录态、会员或购买权限。")
    if "ffmpeg" in lower or "转换失败" in detail:
        return f"音频格式转换失败：{detail}"
    return f"音频转换失败：{detail}"


def _inspect(probe, path, target=None):
    run=subprocess.run([str(probe),"-v","error","-select_streams","a:0",
                        "-show_entries","stream=codec_name:format=duration","-of","json",str(path)],
                       capture_output=True,timeout=45)
    try:
        data=json.loads(run.stdout)
        codec=data["streams"][0]["codec_name"]
        duration=float(data["format"]["duration"])
        if run.returncode or not math.isfinite(duration) or duration<=0:
            raise ValueError
        if target and codec != {"wav":"pcm_s16le","ogg":"vorbis","m4a":"aac"}.get(target,target):
            if not (target=="wav" and codec.startswith("pcm_") or target=="m4a" and codec=="alac" or target=="ogg" and codec=="opus"):
                raise ValueError
        return duration
    except (ValueError,KeyError,IndexError,TypeError):
        raise RuntimeError("无法确认音频编码或时长，请检查文件完整性。") from None


def _wav_codec(probe, source):
    p=subprocess.run([str(probe),"-v","error","-select_streams","a:0",
        "-show_entries","stream=bits_per_raw_sample,bits_per_sample,sample_fmt,sample_rate",
        "-of","json",str(source)],capture_output=True,timeout=45)
    try:
        stream=json.loads(p.stdout)["streams"][0]
        bits=int(stream.get("bits_per_raw_sample") or stream.get("bits_per_sample") or 0)
        rate=int(stream["sample_rate"])
        if p.returncode or rate<=0:
            raise ValueError
    except (KeyError,ValueError,IndexError,TypeError):
        raise RuntimeError("无法确认源音频位深，请检查 FFprobe 或文件。") from None
    fmt=stream.get("sample_fmt","")
    if not bits and fmt.startswith(("flt","dbl")) and source.suffix.lower() in (".aif",".aiff"):
        return ("pcm_f64le" if fmt.startswith("dbl") else "pcm_f32le"),rate
    if bits==8:
        return "pcm_u8",rate
    return ("pcm_s32le" if bits>24 else "pcm_s24le" if bits>16 else "pcm_s16le"),rate


def plain_convert(ffmpeg,probe,source,target,job,options,info):
    dest=job/f"result.{target}"
    if target!="wav" and probe:
        from .audio_engine.qqmusic_decrypt import convert_audio
        Path(convert_audio(str(source),target)).replace(dest)
        return
    if target=="wav":
        if probe and options.get("preserve_wav",True):
            codec,rate=_wav_codec(probe,source)
            args=["-codec:a",codec,"-ar",str(rate)]
        else:
            args=["-codec:a","pcm_s16le"]
            info["warning"]="WAV 使用 16 位输出。"
    else:
        from .audio_engine.qqmusic_decrypt import CONVERT_ARGS
        args=CONVERT_ARGS[target]
    proc=subprocess.run([str(ffmpeg),"-nostdin","-v","error","-xerror","-y",
            "-protocol_whitelist","file,pipe","-i",str(source),"-map","0:a:0",
            "-map_metadata","0",*args,str(dest)],capture_output=True,timeout=600)
    if proc.returncode or not dest.is_file():
        raise RuntimeError("普通音频转码失败，请检查 FFmpeg、音频流和剩余空间。")


def audio_worker(store: Storage, directory: str, target: str):
    job = Path(directory).resolve()
    if (job.parent != store.tmp or not job.name.startswith("job-")
            or target not in AUDIO_TARGETS):
        return 2
    logging.disable(logging.CRITICAL)
    info = {}
    try:
        sources = [p for p in job.iterdir() if p.is_file()
                   and p.name.startswith("source.")
                   and p.suffix.lower().lstrip(".") in AUDIO_EXTS]
        if len(sources) != 1:
            raise RuntimeError("音频源文件不完整。")
        source = sources[0]
        if source.suffix[1:].lower() in QQ_AUDIO_EXTS | OTHER_AUDIO_EXTS and store.load().get("disable_special"):
            raise RuntimeError("设置中已禁用专用音频。")
        ffmpeg, ffprobe = _ffmpeg_tools(store)
        if not ffmpeg:
            raise RuntimeError("缺少 engine/ffmpeg/bin/ffmpeg.exe，请从原发行包恢复。")
        if not ffprobe and source.suffix[1:].lower() not in PLAIN_AUDIO_EXTS:
            raise RuntimeError("专用音频需要 engine/ffmpeg/bin/ffprobe.exe，请从原发行包恢复。")
        os.environ["QQMUSIC_FFMPEG"] = str(ffmpeg)
        if ffprobe:
            os.environ["QQMUSIC_FFPROBE"] = str(ffprobe)
        from .audio_engine import qqmusic_decrypt as core

        ext = source.suffix.lower().lstrip(".")
        if ext in QQ_AUDIO_EXTS:
            outdir = job / "audio"
            outdir.mkdir()
            args = ["--out-dir", str(outdir), "--format", target, "--no-ffprobe",
                    "--log-file", str(job / "audio.log"), str(source)]
            prefs = _qqmusic_prefs()
            if prefs:
                args[:0] = ["--prefs", str(prefs)]
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = int(core.main(args) or 0)
            if code:
                detail = _failure_detail(stderr.getvalue() + "\n" + stdout.getvalue(), source)
                raise RuntimeError(_friendly(detail))
            results = [p for p in outdir.iterdir()
                       if p.is_file() and p.suffix.lower() == "." + target]
            if len(results) != 1:
                if any(p.is_file() for p in outdir.iterdir()):
                    raise RuntimeError(
                        f"未能转换为 {target.upper()}，引擎已回退为源格式；请检查 FFmpeg 或改选其他格式。")
                raise RuntimeError("音频引擎未生成输出文件。")
            results[0].replace(job / f"result.{target}")
        elif ext in OTHER_AUDIO_EXTS:
            _convert_other_platform(store, source, job, target, core)
        elif ext in PLAIN_AUDIO_EXTS:
            plain_convert(ffmpeg,ffprobe,source,target,job,store.load(),info)
        else:
            raise RuntimeError("不支持的音频格式。")
        if not ffprobe:
            info["warning"]=info.get("warning","")+"缺少 FFprobe，已跳过时长和编码复核。请从原发行包恢复 ffprobe.exe。"
        else:
            seconds=_inspect(ffprobe,job/f"result.{target}",target)
        if ffprobe and ext in PLAIN_AUDIO_EXTS:
            original=_inspect(ffprobe,source)
            if abs(seconds-original)>max(0.5,original*0.02):
                raise RuntimeError("音频时长与原件差异过大，请检查文件。")
    except Exception as exc:
        info["error"] = str(exc) or "音频转换失败。"
    write_json(job / "report.json", info)
    return int("error" in info)
