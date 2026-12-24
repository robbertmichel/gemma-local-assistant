"""Select a locally qualified chat backend; never download or start a model."""

import argparse
import configparser
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from gemma_config import ROOT, config_path, load, resolve_path, validate
from inference_backends.selection import pinned_model


def configure(path, backend, work_backend=None):
    store=ROOT/'.native-runtime/gemma-helper'
    store.mkdir(parents=True,exist_ok=True)
    with (store/'ini.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        load.cache_clear()
        _configure(path,backend,work_backend)


def _configure(path, backend, work_backend=None):
    if backend not in ('llama','litert'):
        raise ValueError('Choose llama or litert')
    source=load(path)
    config=configparser.ConfigParser(interpolation=None)
    config.read_dict({name:dict(source[name]) for name in source.sections()})
    config['chat']['backend']=backend
    if work_backend is not None:
        config['chat']['work_backend']=work_backend
    validate(config)
    if 'litert' in (backend,config['chat']['work_backend']):
        asset=resolve_path(config['litert']['model']);python=resolve_path(config['litert']['python'])
        pinned=pinned_model()
        if not python.is_file() or not asset.is_file() or asset.name!=pinned['file'] or asset.stat().st_size!=pinned['bytes']:
            raise ValueError('Qualified LiteRT interpreter/model missing; Native remains available')
        with asset.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=pinned['sha256']:
                raise ValueError('LiteRT model checksum mismatch')
        manifest=json.loads((Path(__file__).parent/'benchmarks/litert-provenance.json').read_text())
        names=('litert-lm-nightly','coreai-core','litert-lm-api-nightly')
        command='import importlib.metadata as m,json;print(json.dumps({n:m.version(n) for n in '+repr(names)+'}))'
        actual=json.loads(subprocess.check_output([str(python),'-c',command],text=True,timeout=30))
        expected={row['name']:row['version'] for row in manifest['packages'] if row['name'] in names}
        if actual!=expected:
            raise ValueError('LiteRT package versions differ from qualification')
    # All unrelated private settings retain their values. Cached config is never mutated.
    intended={('chat','backend')} | ({('chat','work_backend')} if work_backend is not None else set())
    for section in source.sections():
        for key,value in source[section].items():
            if (section,key) not in intended and config[section][key]!=value:
                raise ValueError('Unrelated configuration changed')
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as stream:
            temporary=Path(stream.name);config.write(stream);stream.flush();os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
        load.cache_clear()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=('llama','litert'),required=True)
    parser.add_argument('--work-backend',choices=('', 'litert'),default=None,
                        help='Optional M5 work routing; empty string disables it')
    args=parser.parse_args()
    configure(config_path(),args.backend,args.work_backend)
    print('Chat backend saved:',args.backend+'. Restart Gemma. To disable work routing use --backend llama --work-backend '+repr('')+'. No model was started.')
