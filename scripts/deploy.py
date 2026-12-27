"""Install only named program payloads, leaving user-owned siblings in place."""
import json
from pathlib import Path
import shutil
import tempfile

PROJECT=Path(__file__).resolve().parents[1]
RELEASE=PROJECT/"dist/LocalDocShift"
DEST=Path(r"D:\LocalDocShift")
PAYLOAD=("engine","_internal","LICENSE","README.md","THIRD_PARTY_NOTICES.md","release.json","LocalDocShift.exe")
USER_DIRS=("output","data","data/cache","data/lo-profile","data/logs","data/tmp")


def safe_child(parent, sub):
    child=parent/sub
    if child.is_symlink() or child.is_junction() or child.resolve()!=child or not child.is_relative_to(parent):
        raise RuntimeError(f"路径重定向，已停止：{child}")
    return child


def verify(target, *, installing=True):
    if target.drive.upper()!="D:" or not target.is_absolute() or target.resolve()!=target:
        raise RuntimeError("目标必须是 D 盘的普通绝对路径。")
    if not target.exists():
        return
    if not target.is_dir() or target.is_junction():
        raise RuntimeError("目标已存在且不是普通目录。")
    marker=safe_child(target,"release.json")
    exe=safe_child(target,"LocalDocShift.exe")
    if not marker.is_file() or not exe.is_file() or json.loads(marker.read_text(encoding="utf-8")).get("app")!="LocalDocShift":
        raise RuntimeError(f"无法识别现有目录 {target}，未覆盖任何文件。")
    for name in (*PAYLOAD,*USER_DIRS):
        p=safe_child(target,name)
        if name in USER_DIRS and p.exists() and not p.is_dir():
            raise RuntimeError(f"目标类型冲突：{p}")
    if installing and (target/"data/tmp/running.lock").exists():
        raise RuntimeError("请先退出已安装的程序。")


def changed_payload(source, target):
    """Keep unchanged component trees in place. Fall back on layout changes."""
    import hashlib
    def inventory(root):
        files=set()
        for name in PAYLOAD:
            entry=safe_child(root,name)
            if not entry.exists():
                return None
            for path in (entry.rglob("*") if entry.is_dir() else [entry]):
                if path.is_junction() or path.is_symlink():
                    raise RuntimeError("组件目录包含重定向，请先核对安装目录。")
                if path.is_file():
                    files.add(path.relative_to(root))
        return files

    def digest(path):
        with path.open("rb") as f:
            return hashlib.file_digest(f,"sha256").digest()

    before,after=inventory(target),inventory(source)
    if before is None or before!=after:
        return None
    return [p for p in sorted(after,key=lambda p:(p.name=="LocalDocShift.exe",str(p)))
            if digest(target/p)!=digest(source/p)]


def install(source=RELEASE,target=DEST):
    verify(target)
    verify(source, installing=False)
    if target==source or not source.is_dir():
        raise RuntimeError("发布包不存在或部署路径冲突。")
    temp=PROJECT/".tmp"
    work=Path(tempfile.mkdtemp(prefix="install-",dir=temp)).resolve()
    if work.parent!=temp or work.drive.upper()!="D:":
        raise RuntimeError("构建临时目录异常。")
    stage=work/"new"
    stage.mkdir()
    changed=changed_payload(source,target) if target.exists() else None
    payload=PAYLOAD if changed is None else changed
    for name in payload:
        (stage/name).parent.mkdir(parents=True,exist_ok=True)
        path=safe_child(source,name)
        if path.is_dir():
            shutil.copytree(path,stage/name)
        else:
            shutil.copy2(path,stage/name)
    verify(target)
    if not target.exists():
        for sub in USER_DIRS:
            (stage/sub).mkdir(exist_ok=True)
        # Windows can temporarily deny moving a directory while a scanner holds
        # a newly copied file open. Never merge into a concurrently created path.
        import time
        for delay in (0.2,0.5,1,2,3):
            try:
                stage.rename(target)
                return
            except PermissionError:
                if target.exists():
                    raise
                time.sleep(delay)
        shutil.copytree(stage,target,dirs_exist_ok=False)
        return
    backup=work/"previous"
    backup.mkdir()
    for name in USER_DIRS:
        safe_child(target,name).mkdir(exist_ok=True)
    old,new=[],[]
    try:
        for name in reversed(payload):
            (backup/name).parent.mkdir(parents=True,exist_ok=True)
            path=safe_child(target,name)
            if path.exists():
                path.rename(backup/name)
                old.append(name)
        for name in payload:
            safe_child(stage,name).rename(target/name)
            new.append(name)
    except Exception:
        for name in reversed(new):
            safe_child(target,name).rename(stage/name)
        for name in reversed(old):
            safe_child(backup,name).rename(target/name)
        raise
    print("旧版程序备份：",backup)


if __name__=="__main__":
    install()
    print("已部署：", DEST)
