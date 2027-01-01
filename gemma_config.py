"""Shared, dependency-free installation settings; no hardware probes at runtime."""

import configparser
from functools import lru_cache
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / 'gemma.ini.example'
ALIASES = {'large': 'full', 'e2b': 'small', 'small-q4': 'small'}


def config_path() -> Path:
    return Path(os.environ.get('GEMMA_CONFIG', ROOT / 'gemma.ini')).expanduser()


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def validate(config: configparser.ConfigParser) -> None:
    from programmer_config import validate as validate_programmer
    validate_programmer(config)
    if config.getint('installation', 'schema') != 1:
        raise ValueError('Unsupported gemma.ini schema; rerun installation')
    name = config['installation']['profile']
    if ALIASES.get(name, name) not in {'small', 'medium', 'full'}:
        raise ValueError('gemma.ini profile must be small, medium or full')
    for section, key, choices in (
        ('chat', 'backend', {'llama', 'litert'}),
        ('chat', 'work_backend', {'', 'litert'}),
        ('tts', 'runtime', {'mlx', 'onnx'}),
        ('tts', 'keep_warm', {'auto', 'on', 'off'}),
        ('tts', 'voice', {'af_bella', 'af_heart', 'bf_emma'}),
        ('asr', 'backend', {'auto', 'apple', 'whisper'}),
        ('asr', 'small_backend', {'cpp', 'python'}),
        ('asr', 'checker_backend', {'cpp', 'python'}),
    ):
        if config[section][key] not in choices:
            raise ValueError(f'Invalid gemma.ini [{section}] {key}')
    if not 0.8 <= config.getfloat('tts', 'speed') <= 1.6:
        raise ValueError('gemma.ini speech speed must be 0.8–1.6')
    if not config['tts']['onnx_worker_python'].strip():
        raise ValueError('gemma.ini ONNX worker interpreter must not be empty')
    config.getboolean('chat', 'cpu_only')
    if config['chat']['work_backend'] and config['chat']['backend'] != 'llama':
        raise ValueError('Work routing requires Native conversation backend')
    if 'litert' in (config['chat']['backend'], config['chat']['work_backend']):
        if (ALIASES.get(name, name) != 'medium' or config.getboolean('chat', 'cpu_only')
                or config['hardware']['architecture'] != 'arm64'
                or config.getint('hardware', 'memory_bytes') < 16*1024**3
                or config.getint('model.medium', 'context') != 16384):
            raise ValueError('LiteRT requires a qualified ARM medium/16K GPU installation with at least 16 GiB')
        if any(not config['litert'][key].strip() for key in ('python', 'model')):
            raise ValueError('LiteRT interpreter/model paths must not be empty')
    config.getboolean('installation', 'core_only')
    config.getboolean('personal_context', 'enabled')
    if set(config['personal_context']) != {'enabled', 'directory'}:
        raise ValueError('Unknown personal_context setting; use enabled and directory')
    if not config['personal_context']['directory'].strip():
        raise ValueError('Personal context directory must not be empty')
    # Legacy web.session_hours is ignored: owner sessions have no elapsed timeout.
    if config['web']['password_hash']:
        identity=config['web']['instance_id']
        if (len(config['web']['session_secret'])<32 or len(identity)!=16
                or any(c not in '0123456789abcdef' for c in identity)):
            raise ValueError('Incomplete web credentials; rerun configure_web_access.py')
    for section, key, minimum in (
        ('hardware', 'memory_bytes', 0), ('hardware', 'cores', 0),
        ('chat', 'batch_size', 1), ('chat', 'ubatch_size', 1), ('chat', 'cache_ram', 0),
        *((f'model.{name}', 'context', 1) for name in ('small', 'medium', 'full')),
    ):
        if config.getint(section, key) < minimum:
            raise ValueError(f'Invalid gemma.ini [{section}] {key}')
    for name in ('small', 'medium', 'full'):
        row = config[f'model.{name}']
        files, checksums = row['files'].split(), row['checksums'].split()
        if not files or any(Path(f).is_absolute() or '..' in Path(f).parts for f in files):
            raise ValueError(f'Invalid model.{name} repository filenames')
        if not row['repo'].strip() or not row['directory'].strip():
            raise ValueError(f'Invalid model.{name} repository/directory')
        derived = row['draft'] and row['draft'] not in files
        if derived and (row.get('draft_build') != 'qat12b'
                        or row['repo'] != 'google/gemma-4-12B-it-qat-q4_0-gguf'
                        or Path(row['draft']).name != row['draft']
                        or len(row.get('draft_checksum', '')) != 64
                        or any(c not in '0123456789abcdef' for c in row['draft_checksum'])):
            raise ValueError(f'Invalid model.{name} derived draft recipe')
        if row['projector'] and row['projector'] not in files:
            raise ValueError(f'Invalid model.{name} draft/projector filename')
        if checksums and len(checksums) != len(files):
            raise ValueError(f'Invalid model.{name} checksum count')


@lru_cache(maxsize=4)
def load(path: Path) -> configparser.ConfigParser:
    config = configparser.ConfigParser(interpolation=None)
    try:
        with TEMPLATE.open() as stream:
            config.read_file(stream)
        if path.exists():
            with path.open() as stream:
                config.read_file(stream)
        validate(config)
    except (configparser.Error, ValueError, OSError) as exc:
        raise ValueError(f'Cannot read configuration {path}: {exc}') from exc
    return config


def setting(section: str, key: str, env: str | None = None) -> str:
    if env and env in os.environ:
        return os.environ[env]
    return load(config_path())[section][key]


def path_setting(section: str, key: str) -> Path:
    return resolve_path(setting(section, key))


def cpu_only() -> bool:
    value = setting('chat', 'cpu_only', 'GEMMA_CPU_ONLY').lower()
    if value not in {'true', 'false', '1', '0'}:
        raise ValueError('CPU-only setting must be true, false, 1 or 0')
    return value in {'true', '1'}
