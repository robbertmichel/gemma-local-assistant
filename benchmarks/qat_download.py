"""Explicit benchmark-only pinned download; no app configuration changes."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
STORE=ROOT/'.native-runtime/qat12b'


def main():
    provenance=json.loads((ROOT/'benchmarks/qat-provenance.json').read_text())
    for record in provenance:
        folder=STORE/('assistant' if record['repo'].endswith('assistant') else 'target')
        folder.mkdir(parents=True,exist_ok=True)
        for entry in record['files']:
            name=entry['rfilename'];target=folder/name
            expected=entry.get('lfs',{}).get('sha256')
            if target.exists():
                sha=hashlib.file_digest(target.open('rb'),'sha256').hexdigest()
                if expected and sha!=expected: raise ValueError(f'Existing asset mismatch: {target}')
            else:
                url=f'https://huggingface.co/{record["repo"]}/resolve/{record["revision"]}/{name}'
                partial=target.with_suffix(target.suffix+'.part')
                print('Downloading',name,flush=True)
                with urlopen(url,timeout=60) as response,partial.open('wb') as stream:
                    while block:=response.read(4*1024**2): stream.write(block)
                sha=hashlib.file_digest(partial.open('rb'),'sha256').hexdigest()
                if expected and sha!=expected: raise ValueError(f'Download hash mismatch: {name}')
                partial.replace(target)
            entry['verified_sha256']=sha;entry['local_bytes']=target.stat().st_size
            print('Verified',name,target.stat().st_size,flush=True)
    (ROOT/'benchmarks/qat-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')


if __name__=='__main__':main()
