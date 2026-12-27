"""Windows CI 的离线检查。只用标准库，不导入应用。"""
import ast
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parents[1]
errors = []
sources = [root / "app.py"]
for folder in ("tests", "scripts", "localdocshift"):
    sources.extend((root / folder).rglob("*.py"))
for path in sources:
    compile(path.read_bytes(), str(path), "exec")

module = ast.parse((root / "localdocshift/__init__.py").read_bytes())
version, = [ast.literal_eval(item.value) for item in module.body
            if isinstance(item, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "VERSION" for t in item.targets)]
if version != json.loads((root / "release.json").read_text("utf-8"))["version"]:
    errors.append("release.json 与应用版本不一致")

documents = list(root.glob("*.md"))
for folder in ("docs", ".github"):
    documents.extend((root / folder).rglob("*.md"))
count = 0
for doc in documents:
    body = doc.read_text("utf-8")
    if not body.strip() or body.count("```") % 2:
        errors.append(f"{doc.name} 为空或代码围栏未闭合")
    for link in re.findall(r"\]\(([^)\s]+)\)", body):
        url = urlsplit(link)
        if url.scheme in ("https", "http") or not url.path:
            continue
        count += 1
        path = (doc.parent / unquote(url.path)).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            errors.append(f"{doc.name} 找不到 {link}")
        elif path.suffix == ".png" and path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            errors.append(f"{link} 缺少 PNG 文件头")
if errors:
    raise SystemExit("\n".join(errors))
print(f"{version} | Python {len(sources)} | Markdown {len(documents)} | 相对链接 {count}")
