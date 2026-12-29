"""Installation-only Intel launcher build; no app/network/model startup."""

import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import plistlib
import py_compile
import shutil
import site
import subprocess
import sys
import sysconfig

BUNDLE_ID = 'com.gemma.voiceassistant.local'


def run(directory, label, arguments):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=90)
    (directory / (label + '.json')).write_text(json.dumps({
        'arguments': arguments, 'returncode': result.returncode,
        'stdout': result.stdout, 'stderr': result.stderr}, indent=2))
    if result.returncode:
        raise RuntimeError(f'App launcher {label} failed; see {directory}')
    return result.stdout.strip()


def materialize(bundle):
    """Keep the launcher's alias detection with a link inside this bundle."""
    lib = bundle / f'Contents/Resources/lib/python{sys.version_info.major}.{sys.version_info.minor}'
    config = lib / 'config'
    if not config.is_symlink():
        raise RuntimeError('Expected py2app alias configuration link')
    config.unlink()
    config.symlink_to(Path(sysconfig.get_config_var('LIBPL')), target_is_directory=True)
    compiled_site = lib / 'site.pyc'
    if not compiled_site.is_symlink():
        raise RuntimeError('Expected py2app alias site link')
    compiled_site.unlink()
    py_compile.compile(site.__file__, cfile=str(compiled_site), doraise=True)
    paths = [bundle/'Contents/MacOS/python', bundle/'Contents/Resources/Gemma.icns', config]
    for link in paths:
        if not link.is_symlink():
            raise RuntimeError('Unexpected alias resource layout')
        target = link.resolve(strict=True)
        files = list(target.rglob('*')) if target.is_dir() else [target]
        if sum(p.stat().st_size for p in files if p.is_file()) > 64 * 1024**2:
            raise RuntimeError('Alias resource exceeds the bounded copy budget')
        link.unlink()
        if target.is_dir():
            shutil.copytree(target, link, symlinks=False)
        else:
            shutil.copy2(target, link)
    python = bundle/'Contents/MacOS/python'
    runtime = python.with_name('python-runtime')
    python.rename(runtime)
    python.symlink_to(runtime.name)
    links = [p for p in bundle.rglob('*') if p.is_symlink()]
    if links != [python] or python.resolve() != runtime.resolve():
        raise RuntimeError('Unexpected or external bundle link')
    return runtime


def sign(bundle, directory, label):
    run(directory, label+'-sign', ['/usr/bin/codesign', '--force', '--sign', '-',
                                  '--timestamp=none', str(bundle)])
    run(directory, label+'-verify', ['/usr/bin/codesign', '--verify', '--deep',
                                    '--strict', str(bundle)])


def embedded_check(bundle, directory):
    info = bundle/'Contents/Info.plist'
    original = info.read_bytes()
    data = plistlib.loads(original)
    boot = bundle/'Contents/Resources/__boot__.py'
    original_boot = boot.read_bytes()
    check = boot.with_name('__candidate_selftest__.py')
    if check.exists():
        raise RuntimeError('Unexpected existing launcher self-test')
    try:
        check.write_text(
            "import ast,json,os;from pathlib import Path;"
            "p=Path(os.environ['RESOURCEPATH'])/'__boot__.py';"
            "tree=ast.parse(p.read_text());assert isinstance(tree.body[-1],ast.Try);"
            "tree.body.pop();exec(compile(tree,str(p),'exec'),"
            "{'__name__':'candidate_bootstrap_check','__file__':str(p)});"
            "import flask,AppKit,Foundation,app,helper_presence;"
            "assert app._server is None;print(json.dumps({'bootstrap_ok':True}))\n")
        data['PyMainFileNames'] = ['__candidate_selftest__']
        info.write_bytes(plistlib.dumps(data))
        sign(bundle, directory, 'selftest')
        result = run(directory, 'embedded-bootstrap', [str(bundle/'Contents/MacOS'/data['CFBundleExecutable'])])
        value = json.loads(result)
        if type(value) is not dict or set(value) != {'bootstrap_ok'} or value['bootstrap_ok'] is not True:
            raise RuntimeError('Unexpected launcher bootstrap self-test result')
    finally:
        info.write_bytes(original)
        check.unlink(missing_ok=True)
        sign(bundle, directory, 'final')
    if boot.read_bytes() != original_boot:
        raise RuntimeError('Launcher bootstrap changed during validation')


def prepare(bundle, root):
    """Rebuild only a newly staged Intel alias; leave installed bundles alone."""
    bundle, root = Path(bundle).absolute(), Path(root).absolute()
    if platform.machine() != 'x86_64' or platform.system() != 'Darwin':
        raise RuntimeError('This launcher build is qualified only for Intel macOS')
    if not bundle.resolve().is_relative_to((root/'.native-runtime').resolve()):
        raise ValueError('App launcher builds require an isolated runtime staging directory')
    if importlib.metadata.version('py2app') != '0.28.10':
        raise RuntimeError('Install the pinned py2app version before rebuilding')
    directory = bundle.parent/'launcher-evidence'
    directory.mkdir()
    info = bundle/'Contents/Info.plist'
    data = plistlib.loads(info.read_bytes())
    if data.get('CFBundleExecutable') != 'Voice Assistant':
        raise RuntimeError('Unexpected app executable')
    data['CFBundleIdentifier'] = BUNDLE_ID
    info.write_bytes(plistlib.dumps(data))
    runtime = materialize(bundle)
    run(directory, 'runtime-sign', ['/usr/bin/codesign', '--force', '--sign', '-',
        '--identifier', BUNDLE_ID+'.python', '--timestamp=none', str(runtime)])
    source = Path(importlib.util.find_spec('py2app').origin).parent/'apptemplate/src/main.c'
    identity = BUNDLE_ID + ':' + hashlib.sha256(str(root).encode()).hexdigest()
    header = directory/'identity.h'
    header.write_text('__attribute__((used,noinline)) const char *gemma_network_identity(void) { return '+json.dumps(identity)+'; }\n')
    executable = bundle/'Contents/MacOS'/data['CFBundleExecutable']
    run(directory, 'compile', ['/usr/bin/clang', '-arch', 'x86_64',
        '-mmacosx-version-min=10.13', '-O2', '-Wl,-rpath,@executable_path/../Frameworks',
        '-include', str(header), str(source), '-framework', 'Cocoa', '-o', str(executable)])
    if run(directory, 'architecture', ['/usr/bin/lipo', '-archs', str(executable)]) != 'x86_64':
        raise RuntimeError('App launcher has the wrong architecture')
    uuid = run(directory, 'uuid', ['/usr/bin/dwarfdump', '--uuid', str(executable)])
    embedded_check(bundle, directory)
    return {'compiler': run(directory, 'compiler', ['/usr/bin/clang', '--version']),
            'vendor_source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'identity_source_sha256': hashlib.sha256(header.read_bytes()).hexdigest(),
            'uuid': uuid.split()[1], 'py2app': '0.28.10', 'bundle_id': BUNDLE_ID,
            'strict_signature_verified': True, 'embedded_bootstrap_verified': True}
