"""Collect local license evidence and hash the actual shipped binaries."""
from pathlib import Path
from importlib.metadata import distribution
import json
import os
import re
import win32api
from release_evidence import write_inventory,compare_zip,go_metadata
import hashlib
import shutil
import subprocess
import sys

pkg=Path(sys.argv[1]).resolve()
assert pkg.drive.upper()=="D:" and (pkg/"release.json").is_file()
target=pkg/"engine"/"compliance"
target.mkdir(parents=True,exist_ok=True)
deps=[]
for name in ("Pillow","PySide6","PySide6_Essentials","PySide6_Addons","shiboken6",
             "PyInstaller","pywin32","numpy","opencv-python-headless","pymupdf",
             "pdf2docx","python-docx","lxml","fonttools","networkx","fire","termcolor","typing_extensions"):
    dist=distribution(name)
    files=[]
    for item in dist.files or ():
        if ".dist-info/" not in str(item) or not any(k in item.name.lower() for k in ("license","copying","notice")):
            continue
        src=Path(dist.locate_file(item))
        if src.is_file():
            dst=target/name/str(item).split(".dist-info/",1)[1]
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,dst)
            files.append(dst.relative_to(target).as_posix())
    deps.append(dict(name=name,version=dist.version,source=f"https://pypi.org/project/{name}/{dist.version}/",
                     license=dist.metadata.get("License-Expression") or dist.metadata.get("License") or "见随附文件和项目主页",
                     evidence=files))
shutil.copyfile(Path(sys.base_prefix)/"LICENSE.txt",target/"Python-LICENSE.txt")
lo=(pkg/"engine/libreoffice/license.txt").read_text(encoding="utf-8-sig")
mark="# GNU LESSER GENERAL PUBLIC LICENSE"
start=lo.index(mark+"\n\nVersion 3,")
(target/"LGPL-3.0.txt").write_text(lo[start:lo.index(mark,start+len(mark))],encoding="utf8")
ff=pkg/"engine/ffmpeg/bin/ffmpeg.exe"
ver=subprocess.check_output([str(ff),"-version"],creationflags=subprocess.CREATE_NO_WINDOW).decode("utf8","replace")
(target/"FFmpeg-build.txt").write_text(ver,encoding="utf8")
probe=subprocess.check_output([str(ff.with_name("ffprobe.exe")),"-version"],creationflags=subprocess.CREATE_NO_WINDOW).decode("utf8","replace")
(target/"FFprobe-build.txt").write_text(probe,encoding="utf8")
if not ver.startswith("ffmpeg version ") or not probe.startswith("ffprobe version ") or ver.split()[2]!=probe.split()[2]:
    raise ValueError("FFmpeg and FFprobe do not match")
if "--enable-gpl" not in ver or "--enable-nonfree" in ver:
    raise ValueError("Unexpected FFmpeg build; review license before packaging")
details=win32api.GetFileVersionInfo(str(pkg/"engine/libreoffice/program/soffice.bin"),"\\")
lo_version=".".join(str(v) for key in ("FileVersionMS","FileVersionLS") for v in (details[key]>>16,details[key]&65535))
um=go_metadata(pkg/"engine/unlock-music/um.exe")
if um["version"]!="v0.2.20":
    raise ValueError("Review new CLI provenance and license first")
lock=Path(__file__).resolve().parents[1]/"requirements.lock"
shutil.copyfile(lock,target/"requirements.lock")
norm=lambda name:re.sub("[-_.]+","-",name.lower())
locked={norm(k):v for k,v in (line.split("==",1) for line in lock.read_text(encoding="utf8").splitlines() if "==" in line)}
for dep in deps:
    if locked.get(norm(dep["name"]))!=dep["version"] or not dep["evidence"]:
        raise ValueError("Check lock and license: "+dep["name"])
kit=pkg/"engine/ffmpeg/FFmpeg-9.1-source.zip"
import zipfile
with zipfile.ZipFile(kit) as z:
    outputs=json.loads(z.read("executables.json"))
    for name in ("ffmpeg.exe","ffprobe.exe"):
        if outputs[name]!=hashlib.sha256((ff.parent/name).read_bytes()).hexdigest():
            raise ValueError("FFmpeg source kit does not match "+name)
    for record in json.loads(z.read("inputs.json")):
        if hashlib.sha256(z.read(record["name"])).hexdigest()!=record["sha256"]:
            raise ValueError("FFmpeg source input mismatch")
archives={"ffmpeg_source":{"sha256":hashlib.sha256(kit.read_bytes()).hexdigest(),"outputs":outputs}}
archive=os.environ.get("LDS_FFMPEG_ZIP")
if archive:
    archives["ffmpeg"]=compare_zip(Path(archive),pkg,{"bin/ffmpeg.exe":"engine/ffmpeg/bin/ffmpeg.exe",
        "bin/ffprobe.exe":"engine/ffmpeg/bin/ffprobe.exe","LICENSE.txt":"engine/ffmpeg/FFmpeg-LICENSE.txt"})
archive=os.environ.get("LDS_UM_ZIP")
if archive:
    archives["um"]=compare_zip(Path(archive),pkg,{"um.exe":"engine/unlock-music/um.exe"},
        "a539b4f0ccb2c3238f977218693a99682d170eb700b012cf447f6f1cfe82cf88")
def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
packages=[("LibreOffice",lo_version,"libreoffice/program/soffice.bin","MPL-2.0 等","https://www.libreoffice.org/"),
          ("FFmpeg",ver.splitlines()[0],"ffmpeg/bin/ffmpeg.exe","GPL 构建，见 FFmpeg-build.txt","https://ffmpeg.org/"),
          ("FFprobe",probe.splitlines()[0],"ffmpeg/bin/ffprobe.exe","GPL 构建","https://ffmpeg.org/"),
          ("Unlock Music CLI",um["version"],"unlock-music/um.exe","MIT","https://git.um-react.app/um/cli"),
          ("mflac2mp3","NOTICE 上游版本 + 本地 TLS 修订","audio/source/qqmusic_decrypt.py","AGPL-3.0-or-later","https://github.com/StructuralRecomposition/mflac2mp3")]
engines=[dict(name=n,version=v,path=p,license=l,source=u,sha256=sha(pkg/"engine"/p)) for n,v,p,l,u in packages]
manifest={"archive_evidence":archives,"cli_identity":um,"redistribution_review":"pending",
          "python":sys.version.split()[0],"engines":engines,"environment_components":deps,
          "scope":"本机环境与程序文件证据。公开分发前仍须核验对应源码、构建来源及整体许可。",
          "binaries":{p.relative_to(pkg).as_posix():sha(p) for p in [pkg/"LocalDocShift.exe",*sorted((pkg/"_internal").rglob("*"))] if p.is_file()}}
(target/"components.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")
print("component evidence:",len(deps),len(engines),len(manifest["binaries"]))

write_inventory(pkg)
