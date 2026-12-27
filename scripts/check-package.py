import sys
from pathlib import Path
import pefile
from release_evidence import verify_inventory

root=Path(sys.argv[1]).resolve()
verify_inventory(root)
if (root/"engine/compliance/binary-pins.json").is_file():
    for name in ("LICENSE", "engine/compliance/signatures.json"):
        if not (root/name).is_file():
            raise FileNotFoundError(name)
exe=root/"LocalDocShift.exe"
for needed in ('engine/libreoffice/program/soffice.com','engine/libreoffice/program/soffice.bin',
               'engine/ffmpeg/bin/ffmpeg.exe','engine/ffmpeg/bin/ffprobe.exe',
               'engine/audio/mflac2mp3-LICENSE.txt','engine/audio/mflac2mp3-NOTICE.txt',
               'engine/ffmpeg/FFmpeg-LICENSE.txt',
               'engine/unlock-music/um.exe','engine/unlock-music/LICENSE',
               'engine/libreoffice/license.txt','_internal/python314.dll','README.md','THIRD_PARTY_NOTICES.md',
               'release.json','output','data'):
    if not (root/needed).exists():
        raise FileNotFoundError(needed)
assert not list((root/"engine").rglob("LibreOffice_*.msi"))
with pefile.PE(str(exe),fast_load=True) as pe:
    assert pe.OPTIONAL_HEADER.Subsystem == pefile.SUBSYSTEM_TYPE["IMAGE_SUBSYSTEM_WINDOWS_GUI"]
assert list((root/'_internal').glob('pdf2docx-*.dist-info/*/LICENSE'))
assert list((root/'_internal').glob('pymupdf-*.dist-info/*/GNU_AFFERO_GPL_3.0.txt'))
print('Verified GUI PE header, embedded engines, metadata and notices.')
