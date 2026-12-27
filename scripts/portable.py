"""Build and verify a deterministic, single-root portable release from an inventoried package."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

if __package__:
    from .release_evidence import INDEX, digest, verify_inventory
else:
    from release_evidence import INDEX, digest, verify_inventory

LIMIT = 2 * 1024**3
PREFIX = "LocalDocShift/"
REQUIRED_FILES = (
    "engine/ffmpeg/FFmpeg-9.1-source.zip",
    "LICENSE", "_internal/python314.dll", "_internal/PySide6/QtWidgets.pyd",
    "_internal/PySide6/Qt6Core.dll", "_internal/PIL/_imaging.cp314-win_amd64.pyd",
    "_internal/pymupdf/_mupdf.pyd", "engine/libreoffice/program/soffice.com",
    "engine/libreoffice/program/soffice.bin", "engine/ffmpeg/bin/ffmpeg.exe",
    "engine/ffmpeg/bin/ffprobe.exe", "engine/unlock-music/um.exe",
    "engine/compliance/VC-RUNTIME.txt", "engine/compliance/binary-pins.json", "engine/compliance/signatures.json",
)
BLOCK = {".git", ".venv", ".tmp", ".cache", "__pycache__", "tests", "test", "logs", "lo-profile"}


def version(root):
    meta = json.loads((root / "release.json").read_bytes())
    v = meta.get("version")
    if (meta.get("app") != "LocalDocShift" or meta.get("portable") is not True
            or not isinstance(v, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v)):
        raise ValueError("发行标识或版本号不正确")
    return v


def validate_names(names):
    seen = set()
    for name in names:
        parts = name.casefold().split("/")
        if (name.casefold() in seen or any(x in BLOCK or x in ("", ".", "..")
                or x.endswith((" ", ".")) for x in parts) or "\\" in name or ":" in name
                or parts[0] in ("data", "output")
                or parts[-1] in ("settings.json", ".env", "kgmusicv3.db", "qqmusicserviceconfig.ini")
                or Path(name).suffix.lower() in {".log", ".jsonl", ".pyc", ".pfx", ".tmp", ".bak"}):
            raise ValueError(f"不允许的包内路径：{name}")
        seen.add(name.casefold())


def check_zip(path, files):
    if path.stat().st_size >= LIMIT:
        raise ValueError("ZIP 达到或超过 2 GiB，禁止作为单个附件")
    names = {PREFIX + n for n in files} | {PREFIX + "data/", PREFIX + "output/"}
    with ZipFile(path) as z:
        if len(z.namelist()) != len(names) or set(z.namelist()) != names:
            raise ValueError("压缩包目录层级或清单不匹配")
        for name, expected in files.items():
            with z.open(PREFIX + name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"压缩文件内容校验失败：{name}")


def build(root, out, v):
    root, out = root.resolve(), out.resolve()
    if out.is_relative_to(root) or version(root) != v:
        raise ValueError("输出目录或版本号不正确")
    verify_inventory(root)
    index = root / INDEX
    files = json.loads(index.read_bytes())["files"]
    files[INDEX] = digest(index)
    validate_names(files)
    for name in REQUIRED_FILES:
        if name not in files or not (root / name).stat().st_size:
            raise ValueError("缺少必要文件：" + name)
    pins = json.loads((root / "engine/compliance/binary-pins.json").read_bytes())
    for name, value in pins.items():
        if files.get(name) != value:
            raise ValueError("组件与固定摘要不符：" + name)
    out.mkdir(exist_ok=True, parents=True)
    stem = f"LocalDocShift-v{v}-portable"
    with TemporaryDirectory(dir=out) as temp:
        archive = Path(temp) / (stem + ".zip")
        with ZipFile(archive, "x") as z:
            for folder in ("data/", "output/"):
                z.writestr(ZipInfo(PREFIX + folder), b"")
            for name in sorted(files):
                item = ZipInfo(PREFIX + name)
                item.compress_type = ZIP_DEFLATED
                with (root/name).open("rb") as src, z.open(item, "w") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
        check_zip(archive, files)
        size, sha = archive.stat().st_size, digest(archive)
        sigs = json.loads((root/"engine/compliance/signatures.json").read_bytes())
        info = json.loads((root/"engine/compliance/components.json").read_bytes())
        notes = f"""# 文档转档助手 v{v} · Windows x64 便携版

候选附件 `{archive.name}`，{size:,} 字节，低于 2 GiB。主程序签名状态为 {sigs['LocalDocShift.exe']}。

**SHA-256**  `{sha}`

仅本地构建，未上传。[源码仓库](https://github.com/john249120/LocalDocShift) · [发布页](https://github.com/john249120/LocalDocShift/releases)。项目采用 AGPL-3.0-or-later。
发布时在同一版本提供完整对应源码、构建脚本和各组件对应源码或适用的合规交付方式。
FFmpeg 与 FFprobe 对应源码和构建脚本随包放在 engine/ffmpeg/FFmpeg-9.1-source.zip。Qt、PyMuPDF、LibreOffice 和第三方音乐组件仍需完成分发审查。

## 交给部署 Agent 的指令

从上述仓库 Releases 的 v{v} 下载 `{archive.name}`，不要下载 Source code。未找到对应版本或附件时停止，不使用镜像或其他版本替代。
使用 Get-FileHash -Algorithm SHA256 核对上面的完整摘要，失败或不一致时停止，报告中文原因。
确认 D 盘可写。若 D:\\LocalDocShift 已存在，先询问用户是否更新，未获同意立即停止。
更新前确认程序关闭并完整备份旧目录，保留 data、output 和其他用户文件，失败回滚。
先在 D 盘空目录展开顶层 LocalDocShift，再放入 D:\\LocalDocShift，避免双层目录。
在当前用户实际桌面创建 文档转档助手.lnk，目标及图标均用 D:\\LocalDocShift\\LocalDocShift.exe，
起始位置为 D:\\LocalDocShift。不要覆盖冲突快捷方式。失败时说明路径和修复建议。
首次启动由本人阅读并决定是否接受运行库条款，Agent 不得代点。拒绝时停止。获同意后用合成文档验收，无需另装 Python、Office 或引擎。不改 PATH、注册表或文件关联。
专用音频可能联网，登录态、运行中的客户端、会员或购买权限及本机数据库均不随包提供。
不得自动登录或代替用户授权。无 OCR，CSV 仅首表，密码 PDF 输出未加密。

## 随包引擎与来源记录

"""
        for item in info["engines"]:
            notes += f"- {item['name']} {item['version']} · {item['source']} · SHA-256 `{item['sha256']}`\n"
        (Path(temp)/(stem+".md")).write_text(notes, encoding="utf-8")
        (Path(temp)/(stem+".sha256")).write_text(f"{sha}  {archive.name}\n", encoding="ascii")
        for path in (archive, archive.with_suffix(".sha256"), archive.with_suffix(".md")):
            path.replace(out / path.name)
    print(f"{archive.name} | {size} bytes | SHA-256 {sha}")
    return out / archive.name


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    v = version(project)
    tree = ast.parse((project/"localdocshift/__init__.py").read_bytes())
    if [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
        and any(isinstance(x, ast.Name) and x.id == "VERSION" for x in n.targets)] != [v]:
        raise ValueError("程序版本与 release.json 不一致")
    build(args.package, args.output, v)
