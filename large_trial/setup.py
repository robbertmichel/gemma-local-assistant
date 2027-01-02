"""Explicit isolated setup; no system package upgrades, SSH or browser passwords."""
import configparser
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import urllib.request

from large_trial.core import ROOT,admission,facts,pins,sha256


def command(args,log,*,cwd=ROOT,env=None):
    with Path(log).open('ab') as stream:
        child=subprocess.Popen([str(a) for a in args],cwd=cwd,env=env,stdin=subprocess.DEVNULL,
            stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            code=child.wait(timeout=3600)
            if code:raise subprocess.CalledProcessError(code,args)
        except BaseException:
            try:os.killpg(child.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:os.killpg(child.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                child.wait(timeout=10)
            raise


def checkout(repository,revision,directory,log):
    directory=Path(directory)
    if not directory.exists():
        directory.mkdir()
        command(['git','init','--quiet'],log,cwd=directory)
        command(['git','remote','add','origin',repository],log,cwd=directory)
        command(['git','fetch','--depth','1','origin',revision],log,cwd=directory)
        command(['git','checkout','--detach','FETCH_HEAD'],log,cwd=directory)
    actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=directory,text=True).strip()
    dirty=subprocess.check_output(['git','diff','--name-only','HEAD'],cwd=directory,text=True).strip()
    if actual!=revision or dirty:raise ValueError('Pinned source changed; no overwrite')


def tools():
    env=os.environ.copy()
    developer=Path('/Applications/Xcode.app/Contents/Developer')
    if developer.is_dir():env['DEVELOPER_DIR']=str(developer)
    subprocess.run(['xcodebuild','-checkFirstLaunchStatus'],env=env,check=True,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    selected={}
    for name in ('clang++','metal','metallib'):
        selected[name]=subprocess.check_output(['xcrun','--find',name],env=env,text=True).strip()
    selected['sdk']=subprocess.check_output(['xcrun','--sdk','macosx','--show-sdk-path'],
        env=env,text=True).strip()
    if not Path(selected['sdk']).is_dir():raise RuntimeError('macOS SDK is unavailable')
    env['SDKROOT']=selected['sdk']
    if not shutil.which('cmake') or not shutil.which('git'):
        raise RuntimeError('Install CMake/Git before setup')
    return env,selected


def configure_new(root,pinned):
    ini=root/'gemma.ini'
    marker=root/'.native-runtime/large-test-owned.json'
    if ini.exists():
        if (ini.is_symlink() or marker.is_symlink() or not marker.is_file()
                or json.loads(marker.read_text())!=dict(version=1,large_test_only=True,
                    config_sha256=sha256(ini),pins_sha256=sha256(root/'benchmarks/large-provenance.json'))):
            raise ValueError('Use a fresh extracted package; existing INI is preserved')
        return
    config=configparser.ConfigParser(interpolation=None);config.read(root/'gemma.ini.example')
    config['installation']['profile']='full'
    config['model.full']['revision']=pinned['gemma']['revision']
    by_name={r['file']:r for r in pinned['gemma']['files']}
    config['model.full']['checksums']=' '.join(by_name[n]['sha256'] for n in config['model.full']['files'].split())
    config['programmer']['enabled']='false'
    for key,value in dict(package='.native-runtime/large-test/splash-package',
            cache='.native-runtime/large-test/hf-cache',data='.native-runtime/large-test/splash-data').items():
        config['programmer'][key]=value
    from large_trial.config import DEFAULTS
    config['large_trial']=DEFAULTS
    with ini.open('x') as stream:config.write(stream)
    ini.chmod(0o600);marker.parent.mkdir(exist_ok=True)
    mark_owned(root)


def mark_owned(root):
    marker=root/'.native-runtime/large-test-owned.json'
    marker.write_text(json.dumps(dict(version=1,large_test_only=True,
        config_sha256=sha256(root/'gemma.ini'),
        pins_sha256=sha256(root/'benchmarks/large-provenance.json')))+'\n')
    marker.chmod(0o600)


def ggml_source(data,store,log):
    archive=store/'ggml.tar.gz';directory=store/'ggml';manifest=store/'ggml-source.json'
    if not archive.exists():
        with urllib.request.urlopen(data['url'],timeout=60) as response,archive.open('xb') as stream:
            shutil.copyfileobj(response,stream,8*1024**2)
    if sha256(archive)!=data['sha256']:raise ValueError('Pinned GGML archive checksum differs')
    created=False
    if not directory.exists():
        extracted=store/'ggml-extract';extracted.mkdir()
        with tarfile.open(archive) as source:source.extractall(extracted,filter='data')
        entries=list(extracted.iterdir())
        if len(entries)!=1 or not entries[0].is_dir():raise ValueError('Unexpected source archive layout')
        entries[0].rename(directory);extracted.rmdir()
        created=True
    current={}
    for path in sorted(directory.rglob('*')):
        if not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError('Extracted GGML source escapes its directory')
        if path.is_file():current[str(path.relative_to(directory))]=sha256(path)
    if not current:raise ValueError('Missing extracted GGML source')
    if created:manifest.write_text(json.dumps(current,sort_keys=True)+'\n')
    elif not manifest.is_file() or json.loads(manifest.read_text())!=current:
        raise ValueError('Extracted GGML source changed; no overwrite')
    return directory


def build_native(pinned,store,log,env):
    prefix=store/'native';ggml=ggml_source(pinned['native']['ggml'],store,log)
    command(['cmake','-S',ggml,'-B',store/'ggml-build',
        '-DCMAKE_BUILD_TYPE=Release','-DGGML_NATIVE=ON','-DGGML_METAL=ON',
        '-DGGML_BACKEND_DL=OFF','-DBUILD_SHARED_LIBS=ON','-DGGML_BUILD_TESTS=OFF',
        '-DGGML_BUILD_EXAMPLES=OFF','-DCMAKE_INSTALL_PREFIX='+str(prefix)],log,env=env)
    command(['cmake','--build',store/'ggml-build','--parallel','2'],log,env=env)
    command(['cmake','--install',store/'ggml-build'],log,env=env)
    source=store/'llama';checkout(pinned['native']['repository'],pinned['native']['revision'],source,log)
    command(['cmake','-S',source,'-B',store/'llama-build','-DCMAKE_BUILD_TYPE=Release',
        '-DLLAMA_USE_SYSTEM_GGML=ON','-DLLAMA_BUILD_UI=OFF','-DLLAMA_OPENSSL=OFF',
        '-DLLAMA_BUILD_TESTS=OFF','-DCMAKE_PREFIX_PATH='+str(prefix),
        '-DCMAKE_INSTALL_PREFIX='+str(prefix),'-DCMAKE_INSTALL_RPATH='+str(prefix/'lib')],log,env=env)
    command(['cmake','--build',store/'llama-build','--target','llama-server','--parallel','2'],log,env=env)
    return store/'llama-build/bin/llama-server'


def model_files(group,*,cache,destination=None):
    from huggingface_hub import hf_hub_download
    for item in group['files']:
        path=Path(hf_hub_download(group['repository'],item['file'],
            revision=group['revision'],cache_dir=cache,local_dir=destination))
        if path.stat().st_size!=item['bytes'] or sha256(path)!=item['sha256']:
            raise ValueError('Pinned downloaded model differs')


def build_splash(pinned,store,log,env,toolchain):
    source=store/'splash';spec=pinned['splash_source'];qwen=pinned['qwen']
    checkout(spec['repository'],spec['revision'],source,log)
    environment=dict(env,HF_HOME=str(store/'hf-cache'),SPLASH_DATA_DIR=str(store/'splash-data'))
    command(['make','-j2','install','MODEL='+qwen['weights']['repository']+':UD-Q4_K_M',
        'REVISION='+qwen['weights']['revision'],'DRAFT_MODEL='+qwen['draft']['repository'],
        'DRAFT_REVISION='+qwen['draft']['revision'],'LANGUAGE_ONLY=1',
        'METAL='+toolchain['metal'],'METALLIB='+toolchain['metallib']],log,cwd=source,env=environment)
    for group in (qwen['weights'],qwen['draft']):
        command([store.parent.parent/'.venv-large-test/bin/python','-c',
            'import json,sys; from pathlib import Path; from large_trial.setup import model_files; '
            'model_files(json.loads(sys.argv[1]),cache=Path(sys.argv[2]))',
            json.dumps(group),store/'hf-cache'],log)
    package=store/'splash-package';package.mkdir(exist_ok=True)
    for folder in ('install','server'):
        shutil.copytree(source/folder,package/folder,dirs_exist_ok=True)
    (package/'engine').mkdir(exist_ok=True);(package/'python/bin').mkdir(parents=True,exist_ok=True)
    for name in ('splash','splash.metallib','host-step.metallib'):
        shutil.copy2(source/'build'/name,package/'engine'/name)
    python=package/'python/bin/python3'
    if not python.exists():python.symlink_to(source/'.venv/bin/python')
    (package/'release.json').write_text(json.dumps(dict(version=spec['version'],commit=spec['revision'],clean=True))+'\n')
    return package


def metal_environment(store,env,toolchain):
    # Some Xcode SDK selectors resolve a Metal stub despite installed tools.
    # Redirect just those executable requests; preserve all other xcrun options.
    directory=store/'toolchain';directory.mkdir(exist_ok=True)
    shim=directory/'xcrun'
    shim.write_text('#!'+sys.executable+'\nimport os,sys\n'
        +'tools='+repr({key:toolchain[key] for key in ('metal','metallib')})+'\n'
        +'args=sys.argv[1:]\n'
        +'for i,name in enumerate(args):\n'
        +' if name in tools and not any(v in args[:i] for v in ("--find","-f")):\n'
        +'  os.execv(tools[name],[tools[name],*args[i+1:]])\n'
        +'os.execv("/usr/bin/xcrun",["/usr/bin/xcrun",*args])\n')
    shim.chmod(0o700)
    return dict(env,PATH=str(directory)+os.pathsep+env.get('PATH',''))


def install(root=ROOT):
    hardware=facts()
    if admission(hardware) is not None:raise ValueError('Large hardware required before setup')
    pinned=pins();configure_new(root,pinned)
    store=root/'.native-runtime/large-test';store.mkdir(mode=0o700,parents=True,exist_ok=True)
    log=store/'setup.log';env,toolchain=tools()
    python=root/'.venv-large-test/bin/python'
    if not python.is_file():command([sys.executable,'-m','venv',python.parent.parent],log)
    command([python,'-m','pip','install','ollama==0.6.3','huggingface_hub==2.5.0','psutil==7.2.2'],log)
    probe=store/'hardware'
    command([toolchain['clang++'],'-std=c++17','-framework','Foundation','-framework','Metal',
             root/'large_trial/hardware.mm','-o',probe],log,env=env)
    family=int(subprocess.check_output([str(probe)],text=True,env=env,timeout=10).strip())
    from large_trial.core import storage_plan,splash_supported
    qwen_supported=splash_supported(hardware,family)
    disk=storage_plan(hardware,shutil.disk_usage(store).free,qwen_supported=qwen_supported)
    if disk['disk_free_bytes']<disk['minimum_download_bytes']*2+10*1024**3:
        raise RuntimeError('Insufficient disk for download, repacking and local builds')
    native=build_native(pinned,store,log,metal_environment(store,env,toolchain))
    config=configparser.ConfigParser(interpolation=None);config.read(root/'gemma.ini')
    config['chat']['llama_server']=str(native);config['chat']['batch_size']='256'
    config['chat']['ubatch_size']='256';config['installation']['core_only']='true'
    for key in ('architecture','cores','memory_bytes'):
        config['hardware'][key]=str(hardware[key])
    config['hardware']['cpu']=hardware['chip'];config['hardware']['os']=hardware['os_version']
    with (root/'gemma.ini').open('w') as stream:config.write(stream)
    mark_owned(root)
    directory=root/config['model.full']['directory'];directory.mkdir(parents=True,exist_ok=True)
    # Use the isolated venv for downloads; the bootstrap Python needs no packages.
    command([python,'-c','from large_trial.setup import model_files; from large_trial.core import pins; '
        'from pathlib import Path; model_files(pins()["gemma"],cache=Path(__import__("sys").argv[1]),'
        'destination=Path(__import__("sys").argv[2]))',store/'hf-cache',directory],log)
    package=build_splash(pinned,store,log,env,toolchain) if qwen_supported else None
    receipt=dict(version=1,hardware=hardware,gpu_family=family,qwen_supported=qwen_supported,
        native=str(native),splash=str(package) if package else None,config_sha256=sha256(root/'gemma.ini'))
    (store/'setup.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt
