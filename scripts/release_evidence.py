"""Inventory the portable program, never data, output, or unrelated siblings."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import zipfile

INDEX="engine/compliance/inventory.json"
HEAD=("LocalDocShift.exe","release.json","README.md","THIRD_PARTY_NOTICES.md")
REQUIRED=("engine/compliance/components.json","engine/compliance/FFmpeg-build.txt",
          "engine/compliance/FFprobe-build.txt","engine/compliance/LGPL-3.0.txt",
          "engine/compliance/Python-LICENSE.txt","engine/audio/source/qqmusic_decrypt.py",
          "engine/audio/mflac2mp3-NOTICE.txt","engine/audio/mflac2mp3-LICENSE.txt",
          "engine/ffmpeg/FFmpeg-LICENSE.txt","engine/unlock-music/LICENSE",
          "engine/libreoffice/license.txt","engine/compliance/requirements.lock")

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def entries(root):
    # Old installed inventories predate the root project license.
    extra = ("LICENSE",) if (root/"LICENSE").exists() else ()
    for name in (*HEAD,*extra,"engine","_internal"):
        path=root/name
        if path.is_symlink() or path.is_junction():
            raise ValueError("Redirected program path: "+name)
        if name in HEAD or name in extra:
            if not path.is_file():
                raise FileNotFoundError(name)
            yield name
            continue
        if not path.is_dir():
            raise FileNotFoundError(name)
        def fail(error):
            raise error
        for parent,dirs,files in path.walk(on_error=fail):
            for entry in dirs+files:
                child=parent/entry
                if child.is_symlink() or child.is_junction():
                    raise ValueError("Redirected program component")
            for entry in files:
                rel=(parent/entry).relative_to(root).as_posix()
                if rel!=INDEX:
                    yield rel

def inventory(root):
    names=sorted(entries(root))
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        return dict(zip(names,pool.map(lambda n:digest(root/n),names)))

def write_inventory(root):
    hashes=inventory(root)
    path=root/INDEX
    if path.exists() and path.stat().st_nlink!=1:
        raise ValueError("Unexpected inventory hard link")
    path.write_text(json.dumps({"schema":1,"algorithm":"SHA-256","files":hashes},indent=2,
                               ensure_ascii=False)+"\n",encoding="utf8")
    print("Inventory",len(hashes),digest(path))

def verify_inventory(root):
    got=inventory(root)
    info=json.loads((root/INDEX).read_text(encoding="utf8"))
    if info.get("schema")!=1 or info.get("algorithm")!="SHA-256":
        raise ValueError("Unrecognized inventory")
    expect=info["files"]
    diff=[k for k in sorted(got.keys()|expect.keys()) if got.get(k)!=expect.get(k)]
    if diff:
        raise ValueError(f"Inventory mismatch ({len(diff)}): {diff[:3]}")
    for name in REQUIRED:
        if name not in got or not (root/name).stat().st_size:
            raise ValueError("Missing evidence: "+name)
    doc=json.loads((root/"engine/compliance/components.json").read_text(encoding="utf8"))
    for item in doc["engines"]:
        if got.get("engine/"+item["path"])!=item["sha256"]:
            raise ValueError("Engine mismatch: "+item["name"])
    if doc["binaries"]!={k:v for k,v in got.items() if k.startswith("_internal/") or k==HEAD[0]}:
        raise ValueError("Binary list mismatch")
    for dep in doc["environment_components"]:
        if not dep["evidence"] or any("engine/compliance/"+p not in got for p in dep["evidence"]):
            raise ValueError("License evidence missing: "+dep["name"])
    print("Verified SHA-256 inventory:",len(got))

def compare_zip(path,root,targets,expected=None):
    actual=digest(path)
    if expected and actual.lower()!=expected.lower():
        raise ValueError("Archive SHA-256 mismatch")
    matches={}
    with zipfile.ZipFile(path) as archive:
        for suffix,dest in targets.items():
            items=[item for item in archive.infolist() if ("/"+item.filename).lower().endswith("/"+suffix.lower())]
            if len(items)!=1 or items[0].file_size!=(root/dest).stat().st_size:
                raise ValueError("Missing, ambiguous or different archive member: "+suffix)
            with archive.open(items[0]) as f:
                h=hashlib.file_digest(f,"sha256").hexdigest()
            if h!=digest(root/dest):
                raise ValueError("Archive member mismatch: "+suffix)
            matches[dest]=h
    return {"archive_sha256":actual,"members":matches,"assurance":"local byte comparison only"}

def go_metadata(path):
    raw=path.read_bytes()
    def find(pattern):
        values=set(re.findall(pattern,raw))
        return values.pop().decode("ascii") if len(values)==1 else None
    version=find(rb"mod\tgit\.um-react\.app/um/cli\t(v[0-9.]+)\t")
    revision=find(rb"build\tvcs.revision=([a-f0-9]{40})\n")
    modules=sorted({line.decode("ascii") for line in re.findall(rb"dep\t([!-~]+\t[!-~]+)\t",raw)})
    return {"version":version,"revision":revision,"go_dependencies":modules,
            "assurance":"embedded metadata only, not publisher authentication"}
