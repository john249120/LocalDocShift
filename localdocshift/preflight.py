"""Preflight checks for staged files. Never resolve or fetch external resources."""
import re
import shutil
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
from zipfile import ZipFile

class HTMLCheck(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in {"script","iframe","frame","embed","object","base","applet","form"}:
            raise ValueError("网页包含活动内容，请在可信浏览器中打印为 PDF。")
        for key,val in attrs:
            if key.startswith("on") or (tag=="meta" and key=="http-equiv" and (val or "").lower()=="refresh"):
                raise ValueError("网页包含脚本或跳转，请先保存为静态网页。")
            if val and (key in {"src","background","srcset","poster","data"} or
                        (key.endswith("href") and tag!="a")):
                if not (tag=="img" and key=="src" and re.match(r"data:image/(png|jpeg|gif|webp);base64,",val,re.I)):
                    raise ValueError("HTML 引用了外部或相对资源，无法保证图片和样式完整。请先嵌入资源或打印为 PDF。")


def check_document(path):
    ext=path.suffix
    if ext in (".html",".htm"):
        raw=path.read_bytes()
        if b"\0" in raw:
            raise ValueError("请将网页保存为 UTF-8 后再试。")
        text=raw.decode("latin1")
        if re.search(r"@import|url\s*\(|javascript\s*:",text,re.I):
            raise ValueError("网页包含样式资源或脚本，请先内嵌资源或使用浏览器打印。")
        parser=HTMLCheck()
        parser.feed(text)
        parser.close()
    elif ext in (".docx",".xlsx",".pptx",".odt",".ods",".odp"):
        with ZipFile(path) as z:
            for item in z.infolist():
                name=item.filename.lower()
                if name.endswith(("vbaproject.bin","vbadata.xml")) or name.startswith(("basic/","scripts/")) or "/externallinks/" in name:
                    raise ValueError("检测到宏或外部链接数据，请另存为无宏、无外部数据的文档。")
                if name.endswith(".rels") or name in ("content.xml","styles.xml"):
                    with z.open(item) as stream:
                        for _,node in ET.iterparse(stream,events=("end",)):
                            if node.get("TargetMode","").lower()=="external" and not node.get("Type","").endswith("/hyperlink"):
                                raise ValueError("文档依赖外部资源，请先嵌入图片或移除外部链接。")
                            link=node.get("{http://www.w3.org/1999/xlink}href","")
                            if link and not node.tag.endswith("}a") and (":" in link or link.startswith(("/",".."))):
                                raise ValueError("文档引用外部文件，请先嵌入资源。")
                            node.clear()


def require_space(folder, needed):
    free=shutil.disk_usage(folder).free
    if free < needed:
        raise ValueError(f"D 盘空间不足，预计至少需要 {(needed+1048575)//1048576} MB，可用 {free//1048576} MB。")


def preflight(folder,paths):
    require_space(folder,32*1024**2+3*sum(p.stat().st_size for p in paths))


def secure_profile(job):
    profile=job/"lo"
    user=profile/"user"
    user.mkdir(parents=True)
    # A new profile for every job, with no inherited trusted locations.
    (user/"registrymodifications.xcu").write_text(
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
        '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
        '<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>'
        '</item></oor:items>',encoding="utf8")
    return profile
