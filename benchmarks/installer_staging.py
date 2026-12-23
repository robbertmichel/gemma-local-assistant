"""Rebuild installed native components/app into fresh ignored staging only.

No model download, model inference, recording, permission request or live install.
This checks the current toolchain/dependencies, not a clean dependency install.
"""

import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import plistlib
import subprocess
import sys
from unittest.mock import patch

import local_gemma as gemma
import native_build

ROOT = Path(__file__).resolve().parents[1]


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def protected_state():
    manifest = ROOT/'.native-runtime/builds.json'
    records = json.loads(manifest.read_text())
    paths = [ROOT/'gemma.ini', ROOT/'models/gemma-profile', ROOT/'.codex/config.toml',
             manifest, ROOT/'dist/Voice Assistant.app/Contents/Info.plist']
    paths += [ROOT/row['artifact'] for row in records.values()]
    return {str(path.relative_to(ROOT)): file_hash(path)
            for path in paths if path.is_file()}


def run(directory):
    directory = directory.resolve()
    if not directory.is_relative_to(ROOT/'.native-runtime'):
        raise ValueError('Use private .native-runtime staging')
    directory.mkdir()  # Refuse any earlier evidence/output directory.
    before = protected_state()
    pid = gemma._managed_pid(vision=False)
    installed = json.loads((ROOT/'.native-runtime/builds.json').read_text())
    runtime = directory/'.native-runtime'
    runtime.mkdir()
    report = {'status': 'running', 'architecture': platform.machine(), 'components': {}}
    try:
        with ExitStack() as stack:
            stack.enter_context(patch.multiple(native_build, RUNTIME=runtime,
                                               MANIFEST=runtime/'builds.json'))
            if 'audio-pcm-c' in installed:
                native_build.build_pcm('c')
                import numpy as np
                from voice import audio_pcm
                audio = np.linspace(-2, 2, 10001, dtype=np.float32)
                original = audio.copy()
                with patch.object(audio_pcm, 'ROOT', directory):
                    audio_pcm.converter.cache_clear()
                    actual = audio_pcm.pcm16(audio)
                audio_pcm.converter.cache_clear()
                assert np.array_equal(actual, (np.clip(audio, -1, 1)*32767).astype('<i2'))
                assert np.array_equal(audio, original)
                report['components']['audio-pcm-c'] = 'compiled locally; exact PCM/non-mutation pass'
            if 'apple-speech' in installed:
                from voice import build_apple_speech as apple
                bundle = runtime/'Gemma Speech.app'
                with patch.multiple(apple, ROOT=directory, BUNDLE=bundle,
                        EXECUTABLE=bundle/'Contents/MacOS/GemmaSpeech'):
                    executable = native_build.build_apple()
                result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15)
                assert result.returncode == 1 and json.loads(result.stdout)['code'] == 'arguments'
                report['components']['apple-speech'] = 'compiled/signed/verified locally; argument-error protocol pass'
            from voice import build_native_checker as whisper
            stack.enter_context(patch.multiple(whisper,
                EXECUTABLE=runtime/'whisper-checker/GemmaWhisperCheck',
                SMALL_EXECUTABLE=runtime/'whisper-small/GemmaWhisperSmall'))
            for name, size in (('whisper-checker', 'base'), ('whisper-small', 'small')):
                if name not in installed:
                    continue
                executable = whisper.build(prepare=False, model_size=size)
                result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15)
                assert result.returncode == 1 and 'Supply model' in result.stderr
                report['components'][name] = 'compiled locally against pinned installed source; dylib/argument-error pass; no transcription'
        if importlib.util.find_spec('py2app') is None:
            report['app_package'] = 'not performed: py2app absent from this installed environment'
        else:
            with (directory/'packaging.log').open('w') as log:
                subprocess.run([sys.executable, 'setup_app.py', 'py2app', '-A',
                    '--dist-dir', str(directory/'dist'), '--bdist-base', str(directory/'build')],
                    cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
            app = directory/'dist/Voice Assistant.app'
            info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
            assert info['CFBundleIdentifier'] == 'com.gemma.voiceassistant'
            assert info['NSLocalNetworkUsageDescription'].strip()
            assert (app/'Contents/Resources'/info['CFBundleIconFile']).is_file()
            report['app_package'] = 'fresh alias bundle metadata/icon pass; not launched or installed'
        records = json.loads((runtime/'builds.json').read_text())
        assert all(row['architecture'] == platform.machine() for row in records.values())
        report['local_native_receipts'] = len(records)
        report['status'] = 'complete'
    except BaseException as error:
        report.update(status='failed', error=type(error).__name__+': '+str(error))
        raise
    finally:
        report['installed_state_preserved'] = protected_state() == before
        report['model_pid_preserved'] = gemma._managed_pid(vision=False) == pid
        if not report['installed_state_preserved'] or not report['model_pid_preserved']:
            report.update(status='failed', error='Installed state/model changed during staged build')
        output = directory/'result.json'
        output.write_text(json.dumps(report, indent=2)+'\n')
        output.chmod(0o600)
    if not report['installed_state_preserved'] or not report['model_pid_preserved']:
        raise RuntimeError('Installed state/model changed during staged build')
    return report


if __name__ == '__main__':
    import signal
    def interrupted(*args):
        raise KeyboardInterrupt('Staged build interrupted by resource guard')
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    print(json.dumps(run(parser.parse_args().directory)))
