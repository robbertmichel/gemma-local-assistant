"""Share source through an explicit allowlist, never by zipping a checkout."""
import json
import os
from pathlib import Path,PurePosixPath
import re
import subprocess
import zipfile

from large_trial.core import ROOT,sha256

EXACT={'LICENSE','THIRD_PARTY_NOTICES.md','licenses/Apache-2.0.txt',
    'licenses/Splash-THIRD_PARTY_NOTICES.txt','gemma.ini.example','benchmarks/large-provenance.json',
    'benchmarks/splash-provenance.json','benchmarks/role-comparison-plan.json',
    'benchmarks/quality-release-gates.json','docs/LARGE_TEST.md','large_trial/hardware.mm',
    'tests/__init__.py','tests/test_large_trial.py','tests/test_gemma_thinking.py',
    'tests/coding_v2_references.py'}
EXACT.update('large_trial/'+name+'.py' for name in ('__init__','__main__','core',
    'preflight','setup','runtimes','run','monitor','results','package','config'))
EXACT.update({'local_gemma.py','model_profiles.py','programmer_runtime.py',
              'benchmarks/gemma_thinking.py','benchmarks/role_code_bundle.py'})


def allowed(name):
    path=PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name:return False
    if name in EXACT:return True
    return (path.suffix=='.py' and len(path.parts)==1
        or path.suffix=='.py' and len(path.parts)==2
        and path.parts[0] in {'benchmarks','inference_backends','large_trial'})


def build(destination,*,root=ROOT,inventory=None):
    if inventory is None:
        inventory=subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0')
    names=sorted({name for name in inventory if name and allowed(name)})
    if not EXACT<=set(names):raise ValueError('Required package source is missing or untracked')
    entries={}
    for name in names:
        path=root/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>1024**2:
            raise ValueError('Package source must be bounded regular files')
        if not path.resolve().is_relative_to(root.resolve()):raise ValueError('Source escapes checkout')
        data=path.read_bytes()
        if (re.search(rb'/[U]sers/[^/\s]+/',data)
                or re.search(rb'-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----',data)):
            raise ValueError('Private source content cannot be distributed')
        entries[name]=dict(sha256=sha256(path),bytes=len(data))
    descriptor=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(descriptor,'wb') as stream,zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            data=(root/name).read_bytes()
            import hashlib
            if hashlib.sha256(data).hexdigest()!=entries[name]['sha256']:
                raise ValueError('Source changed during packaging')
            archive.writestr('gemma-large-test/'+name,data)
        archive.writestr('gemma-large-test/README.md',
            '# Large Mac test\n\nRead docs/LARGE_TEST.md before starting. Use this separate folder; '
            'keep your working Gemma installation in place.\n\n'
            'Hardware check, without downloads or model loading:\n\n'
            '```bash\npython3.13 -m large_trial --preflight\n```\n\n'
            'Prepare and run explicitly:\n\n'
            '```bash\npython3.13 -m large_trial --setup-run --output .native-runtime/large-results-1\n```\n\n'
            'Review the resulting results.zip and send it manually. No automatic upload.\n')
        archive.writestr('gemma-large-test/SOURCE-MANIFEST.json',json.dumps(entries,indent=2)+'\n')
    return entries
