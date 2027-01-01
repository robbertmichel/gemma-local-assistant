"""Enable prepared, qualified Qwen jobs in private INI; no downloads or model start."""

import argparse
import configparser
import fcntl
import os
import tempfile

from gemma_config import ROOT, config_path, load, validate
from programmer_config import settings


def configure(path, enabled, *, reasoning_effort=None):
    if type(enabled) is not bool:
        raise ValueError('Programmer enabled must be an exact boolean')
    if reasoning_effort is not None and (type(reasoning_effort) is not str or reasoning_effort not in ('none', 'low')):
        raise ValueError('Programmer reasoning_effort must be none or low')
    store = ROOT/'.native-runtime/gemma-helper'; store.mkdir(parents=True, exist_ok=True)
    with (store/'ini.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        load.cache_clear()
        source = load(path)
        config = configparser.ConfigParser(interpolation=None)
        config.read_dict({name: dict(source[name]) for name in source.sections()})
        config['programmer']['enabled'] = str(enabled).lower()
        if reasoning_effort is not None:
            config['programmer']['reasoning_effort'] = reasoning_effort
        validate(config)
        if enabled:
            settings(config)  # Prepared files and qualification before publication.
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
                from pathlib import Path
                temporary = Path(stream.name)
                config.write(stream); stream.flush(); os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            load.cache_clear()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--enable', action='store_true')
    group.add_argument('--disable', action='store_true')
    parser.add_argument('--reasoning-effort', choices=('none', 'low'))
    args = parser.parse_args()
    configure(config_path(), args.enable, reasoning_effort=args.reasoning_effort)
    print('Programmer jobs '+('enabled' if args.enable else 'disabled')+' in private gemma.ini. '
          'Conversation/file routing unchanged; no model was started.')
