"""All installers share this atomic configuration writer; safe to run alone."""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

from gemma_config import ALIASES, ROOT, config_path, load, validate


def _sysctl(key: str) -> str:
    try:
        return subprocess.check_output(['/usr/sbin/sysctl', '-n', key], text=True,
                                       timeout=3, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return 'unknown'


def detect_hardware() -> dict[str, str]:
    darwin = platform.system() == 'Darwin'
    memory = _sysctl('hw.memsize') if darwin else '0'
    return dict(system_model=_sysctl('hw.model') if darwin else platform.node(),
                cpu=_sysctl('machdep.cpu.brand_string') if darwin else platform.processor(),
                architecture=platform.machine(), os=platform.platform(),
                cores=str(os.cpu_count() or 0), memory_bytes=memory if memory.isdigit() else '0')


def configure(path: Path, *, profile: str | None = None,
              core_only: bool | None = None, hardware: dict | None = None) -> None:
    existing = path.is_file()
    load.cache_clear()
    config = load(path)
    facts = hardware if hardware is not None else detect_hardware()
    config['hardware'].update(facts)
    if profile is not None:
        config['installation']['profile'] = ALIASES.get(profile, profile)
    elif not existing:
        legacy = ROOT / 'models/gemma-profile'
        if legacy.is_file():
            name = legacy.read_text().strip()
            config['installation']['profile'] = ALIASES.get(name, name)
    selected = config['installation']['profile']
    config['installation']['profile'] = ALIASES.get(selected, selected)
    if (config['installation']['profile'] != 'medium' or facts.get('cpu') != 'Apple M5'
            or facts.get('architecture') != 'arm64' or facts.get('memory_bytes') != str(24*1024**3)):
        config['programmer']['enabled'] = 'false'
    if config['installation']['profile'] != 'medium':
        config['chat']['backend'] = 'llama'
        config['chat']['work_backend'] = ''
    if core_only is not None:
        config['installation']['core_only'] = str(core_only).lower()
    if not existing:
        intel = facts['architecture'] == 'x86_64'
        config['chat']['cpu_only'] = str(intel).lower()
        native = ROOT / '.native-runtime/llama.cpp/build-native/bin/llama-server'
        config['chat']['llama_server'] = str(native) if intel else shutil.which('llama-server') or 'llama-server'
        config['tts']['runtime'] = 'onnx' if intel else 'mlx'
        major = platform.mac_ver()[0].split('.')[0]
        config['asr']['backend'] = 'apple' if platform.system() == 'Darwin' and major.isdigit() and int(major) >= 26 else 'whisper'
    validate(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            config.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        load.cache_clear()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-runtime', action='store_true')
    parser.add_argument('--profile', choices=('small', 'medium', 'full', 'large', 'e2b'))
    parser.add_argument('--core-only', action='store_true', default=None)
    parser.add_argument('--full-install', dest='core_only', action='store_false', default=None)
    args = parser.parse_args()
    path = config_path()
    configure(path, profile=args.profile, core_only=args.core_only)
    if args.check_runtime:
        config = load(path)
        executable = config['chat']['llama_server']
        help_text = subprocess.check_output([executable, '--help'], text=True,
                                            stderr=subprocess.STDOUT, timeout=30)
        name = config['installation']['profile']
        if config[f'model.{name}']['draft'] and 'draft-mtp' not in help_text:
            raise RuntimeError('Selected model needs a llama-server build with draft-mtp')
    from web.personal_context import prepare_files
    from gemma_config import resolve_path

    prepare_files(resolve_path(load(path)['personal_context']['directory']))
    row = load(path)['hardware']
    if row['memory_bytes'] == '0':
        print('Hardware RAM could not be read; memory-based warming stays disabled. Rerun configuration with hardware access.')
    print(f'Configuration: {path} — {row["system_model"]}, {row["cpu"]}, {row["memory_bytes"]} bytes RAM')


if __name__ == '__main__':
    main()
