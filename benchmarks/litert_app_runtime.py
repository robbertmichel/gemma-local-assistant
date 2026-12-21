"""Scope an experimental SDK worker to an already exclusive benchmark caller."""

from contextlib import contextmanager
import dataclasses
from pathlib import Path
from unittest.mock import patch

import local_gemma as gemma

ROOT=Path(__file__).resolve().parents[1]
SDK_PYTHON=ROOT/'.native-runtime/litert-qualification/venv/bin/python'
ASSET=ROOT/'.native-runtime/litert-qualification/assets/gemma-4-12B-it-gpu.litertlm'


def command(*,vision=False):
    result=[str(SDK_PYTHON),'-m','benchmarks.litert_http','--model',str(ASSET),
            '--context','16384','--port','18082']
    # One bundle handles text and images; preserve it across modality changes.
    result+=['--mmproj',str(ASSET)]
    return result


@contextmanager
def configured():
    original=gemma._managed_pid
    profile=dataclasses.replace(gemma.PROFILE,repo='litert-community/gemma-4-12B-it-litert-lm',
        directory=ASSET.parent,files=(ASSET.name,),draft=None,projector=ASSET.name,
        context=16384,checksums=())
    def managed(target=None,*,vision=None):
        process=gemma._process
        if (target is None or Path(target)==ASSET) and process is not None and process.poll() is None:
            arguments=process.args
            if isinstance(arguments,list) and str(ASSET) in arguments and 'benchmarks.litert_http' in arguments:
                try:recorded=int(gemma.PID_FILE.read_text().strip())
                except (OSError,ValueError):return None
                if recorded==process.pid:return process.pid
        return original(target,vision=vision)
    with patch.multiple(gemma,PROFILE=profile,TARGET=ASSET,DRAFT=None,MMPROJ=ASSET,
                        _server_command=command,_managed_pid=managed):yield
