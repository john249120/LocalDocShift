"""Bounded image and PDF operations, run in a disposable worker."""
from pathlib import Path
import io
import json
from .storage import write_json, take_password

IMAGES = frozenset("jpg jpeg png webp bmp tif tiff".split())
KINDS = {"jpg":"JPEG", "jpeg":"JPEG", "png":"PNG", "bmp":"BMP",
         "tif":"TIFF", "tiff":"TIFF", "webp":"WEBP"}


def picture(path, opt):
    from PIL import Image, ImageOps
    with Image.open(path) as src:
        if src.format != KINDS[path.suffix.lower()[1:]]:
            raise ValueError("图片内容与扩展名不符。")
        if getattr(src, "n_frames", 1) != 1:
            raise ValueError("多帧或多页图片请先拆分，以免丢页。")
        if src.width * src.height > 40000000:
            raise ValueError("图片超过 4000 万像素，请先缩小。")
        image = ImageOps.exif_transpose(src)
        if opt.get("edge"):
            image.thumbnail((opt["edge"],)*2, Image.Resampling.LANCZOS)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            if opt["mode"] not in ("png","webp","tiff"):
                bg = Image.new("RGB", image.size, opt.get("background","white"))
                bg.paste(image, mask=image.getchannel("A"))
                image = bg
        else:
            image = image.convert("RGB")
        image.info.clear()
        return image


def encode(im, path, opt):
    from PIL import Image
    quality = opt.get("quality",90)
    limit = opt.get("kb",0)*1024
    while True:
        im.save(path, quality=quality)
        if not limit or path.stat().st_size <= limit:
            break
        if opt["mode"] not in ("jpg","webp") or quality <= 10:
            raise ValueError("未达到体积上限，请降低长边像素或放宽 KB 限制。")
        quality = max(10,quality-5)
    with Image.open(path) as check:
        check.load()
        if check.size != im.size or check.format != KINDS[opt["mode"]]:
            raise ValueError("图片输出校验失败。")


def pages(spec, count):
    if not spec.strip():
        return range(count)
    result = []
    for item in spec.replace("，",",").split(","):
        bounds = item.split("-")
        if len(bounds)>2 or not all(t.strip().isdecimal() for t in bounds):
            raise ValueError("页码示例：1,3-5")
        a,b = int(bounds[0]),int(bounds[-1])
        if not 1 <= a <= b <= count or len(result)+b-a+1>count:
            raise ValueError("页码重复、倒序或超出范围。")
        result.extend(range(a-1,b))
    if len(set(result))!=len(result):
        raise ValueError("请勿重复选择页面。")
    return result


def pdfwork(job, sources, opt):
    import pymupdf as fitz
    mode = opt["mode"]
    password=take_password()
    def save(doc, name):
        path = job / (name+".pdf")
        doc.save(path,garbage=4,deflate=True,deflate_images=True,deflate_fonts=True)
        if mode=="compress" and path.stat().st_size>=sources[0].stat().st_size:
            raise ValueError("无损优化未减小体积，原件已保留，未发布更大的副本。")
        with fitz.open(path) as check:
            if not check.is_pdf or check.is_repaired or len(check)!=len(doc):
                raise ValueError("PDF 页数或结构校验失败。")
            for page in check:
                _ = page.rect
        return path
    with fitz.open() as combined:
        for src in sources:
            if src.suffix != ".pdf":
                image=picture(src,opt)
                buf=io.BytesIO()
                image.save(buf,"PNG")
                page=combined.new_page(width=image.width*.75,height=image.height*.75)
                page.insert_image(page.rect,stream=buf.getvalue())
                continue
            with fitz.open(src) as pdf:
                if pdf.needs_pass and (not password or not pdf.authenticate(password)):
                    raise ValueError("PDF 需要正确的打开密码，请输入密码后重试。")
                if not pdf.is_pdf or pdf.is_repaired or not len(pdf):
                    raise ValueError("PDF 加密、损坏或无可用页面。")
                if mode=="compress":
                    return [save(pdf,"result")]
                if mode=="merge":
                    combined.insert_pdf(pdf)
                    continue
                selected=pages(opt.get("pages",""),len(pdf))
                paths=[]
                for index in selected:
                    name=f"page-{index+1:04d}"
                    if mode=="split":
                        with fitz.open() as single:
                            single.insert_pdf(pdf,from_page=index,to_page=index)
                            paths.append(save(single,name))
                    elif mode=="extract":
                        combined.insert_pdf(pdf,from_page=index,to_page=index)
                    else:
                        page=pdf[index]
                        dpi=opt.get("dpi",150)
                        if page.rect.get_area()*(dpi/72)**2>40000000:
                            raise ValueError("页面过大，请降低分辨率。")
                        pix=page.get_pixmap(dpi=dpi,alpha=False)
                        path=job/(name+"."+mode)
                        pix.save(str(path), jpg_quality=90)
                        with fitz.open(path) as reopened:
                            if len(reopened)!=1:
                                raise ValueError("页面图片校验失败。")
                        paths.append(path)
                if paths:
                    return paths
        return [save(combined,"result")]


def media_worker(store, directory, mode):
    job=Path(directory).resolve()
    if job.parent!=store.tmp or not job.name.startswith("job-"):
        return 2
    try:
        opt=json.loads((job/"options.json").read_text(encoding="utf8"))
        sources=sorted(p for p in job.glob("input-*") if p.is_file() and not p.is_symlink())
        if not sources or mode!=opt["mode"] or mode not in {"jpg","png","webp","bmp","tiff","pdf","split","extract","merge","compress"}:
            raise ValueError("请选择有效的图片或 PDF 操作。")
        if sources[0].suffix!=".pdf" and mode in KINDS:
            path=job/("result."+mode)
            encode(picture(sources[0],opt),path,opt)
            paths=[path]
        else:
            paths=pdfwork(job,sources,opt)
        info={"files":[p.name for p in paths]}
    except ValueError as exc:
        info={"error":str(exc)}
    except Exception as exc:
        info={"error":f"处理失败（{type(exc).__name__}），请检查格式、组件和剩余空间。"}
    write_json(job/"report.json",info)
    return int("error" in info)
