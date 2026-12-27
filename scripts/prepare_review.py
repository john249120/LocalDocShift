"""Prepare a fresh PyInstaller tree using reviewed notices and official Redist files."""
import csv
import hashlib
import io
from pathlib import Path
import shutil
import sys
import zipfile

KIT = "c1a2cf5af8dceeac616f50bbceea42d5c5fd5cc0f8c7e2aaf6595f979d470431"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def prepare(root, kit, vs):
    compliance = root / "engine/compliance"
    if (root != Path(__file__).resolve().parents[1] / "dist/LocalDocShift"
            or (compliance / "inventory.json").exists() or digest(kit) != KIT):
        raise ValueError("仅处理新构建目录及匹配的审阅资料。")
    with zipfile.ZipFile(kit) as z:
        rows = list(csv.DictReader(io.StringIO(z.read("windows.csv").decode("utf-8-sig"))))
        if len(rows) != 30:
            raise ValueError("运行库数量不符")
        files = []
        for row in rows:
            src, dst = vs / row["source"], root / row["path"]
            if (digest(src) != row["sha256"] or dst.stat().st_nlink != 1
                    or not dst.resolve().is_relative_to(root)
                    or digest(dst) not in (row["sha256"], row["previous_sha256"])):
                raise ValueError("运行库输入有变动，请重新审阅 " + row["path"])
            files.append((src, dst))
        for src, dst in files:
            shutil.copyfile(src, dst)
            if digest(src) != digest(dst):
                raise ValueError(dst.name)
        with zipfile.ZipFile(compliance / "rights.zip", "x", zipfile.ZIP_DEFLATED) as out:
            for n in z.namelist():
                if not n.startswith("evidence/") and n != "分发复核.md":
                    out.writestr(n, z.read(n))
        with (root / "THIRD_PARTY_NOTICES.md").open("ab") as f:
            f.write(b"\n" + z.read("MuPDF/IJG.txt") + b"\n" + z.read("evidence/Windows.md"))
            f.write("\n运行库条款及许可资料见 engine/compliance/VC-RUNTIME.txt 与 rights.zip。\n".encode())
    internal = root / "_internal"
    moved = root.parents[1] / "build" / "excluded-ucrt"
    for path in internal.iterdir():
        if path.name.lower().startswith("api-ms-win-") or path.name.lower() == "ucrtbase.dll":
            if not path.is_file() or path.suffix.lower() != ".dll":
                raise ValueError(path.name)
            backup = moved / digest(path) / path.name
            backup.parent.mkdir(parents=True, exist_ok=True)
            if backup.exists() and digest(path) != digest(backup):
                raise ValueError(path.name)
            path.replace(backup)


if __name__ == "__main__":
    prepare(*(Path(arg).resolve() for arg in sys.argv[1:]))
