"""Exercise the exact copied binaries. Run only on an isolated package under .tmp."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from fixtures import ROOT,SAMPLES
sys.path.insert(0,str(ROOT))
from localdocshift.storage import Storage
from localdocshift.convert import convert, publish, verify, run_hidden
from localdocshift.formats import Task

pkg=Path(sys.argv[1]).resolve()
assert pkg.parent==ROOT/".tmp" and (pkg/"release.json").is_file()
store=Storage(pkg)
store.prepare()
assert store.bundled.is_file() and store.find_office()==store.bundled
exe=pkg/'LocalDocShift.exe'
out=store.output()
assert out==pkg/"output"
src=SAMPLES/"中文 样本🧀.docx"
import pymupdf
from unittest.mock import patch
from zipfile import ZipFile
def check_office_launch(args, job, *rest, **kwargs):
    # Inspect the actual invocation, then run the real bundled executable.
    assert job.parent == store.tmp and job.name.startswith("job-")
    assert Path(args[0]).resolve() == store.bundled.resolve()
    profile = job / "lo"
    assert [a for a in args if a.startswith("-env:UserInstallation=")] == [
        "-env:UserInstallation=" + profile.as_uri()]
    assert (profile / "user" / "registrymodifications.xcu").is_file()
    return run_hidden(args, job, *rest, **kwargs)


assert not (store.profile / "user").exists(), "Use a fresh portable copy"
with patch("localdocshift.convert.run_hidden", side_effect=check_office_launch) as launch:
    pdf = convert(Task(src, "pdf"), store, store.bundled, out).path
    launch.assert_called_once()
assert pdf.parent == out
assert not any(store.tmp.iterdir()), "Office task directory was not removed"
with pymupdf.open(pdf) as doc:
    assert 'LocalDocShift' in doc[0].get_text()
print("PASS DOCX -> PDF via",store.bundled,pdf,flush=True)
for target in ('probe','docx','txt'):
    with tempfile.TemporaryDirectory(dir=store.tmp,prefix='job-') as jobname:
        job=Path(jobname)
        shutil.copyfile(pdf,job/'source.pdf')
        code=run_hidden([str(exe),"--pdf-worker",str(job),target],job,600)
        info=json.loads((job/'report.json').read_text(encoding='utf-8'))
        print(target,code,info,flush=True)
        assert code==0 and 'error' not in info
        if target!='probe':
            generated=job/('result.'+target)
            verify(generated,target)
            result=publish(generated,out,Task(pdf,target),False,set())
            if target=='docx':
                with ZipFile(result) as z:
                    assert b'LocalDocShift' in z.read('word/document.xml')
            else:
                assert "LocalDocShift" in result.read_text(encoding="utf-8-sig")
            print("PASS PDF ->",target,result,flush=True)
assert not any(store.tmp.iterdir())
assert not (store.profile / "user").exists(), "Unexpected shared LibreOffice profile"
print("PASS per-job Office profile, temporary cleanup, local output")
