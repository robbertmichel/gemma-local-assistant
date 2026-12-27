"""Explicit native Dory 2 build/quantizer; preserves Dory 1 and production Gemma."""

from pathlib import Path
import platform
import subprocess

ROOT=Path(__file__).resolve().parents[1]
REVISION='c7a2009584dce855eb7dece379010e89f1ceb521'
REPOSITORY='https://github.com/shan18/llama.cpp.git'


def configuration(architecture,sdk,source,output):
    if architecture not in ('arm64','x86_64'):
        raise ValueError('Choose a supported destination Mac architecture')
    return ['cmake','-S',str(source),'-B',str(output),'-DCMAKE_BUILD_TYPE=Release',
        '-DCMAKE_OSX_ARCHITECTURES='+architecture,'-DCMAKE_OSX_SYSROOT='+str(sdk),
        '-DGGML_NATIVE=ON','-DGGML_METAL='+('ON' if architecture=='arm64' else 'OFF'),
        '-DGGML_METAL_EMBED_LIBRARY=ON','-DGGML_BLAS=ON','-DGGML_BLAS_VENDOR=Apple',
        '-DLLAMA_BUILD_SERVER=ON','-DLLAMA_BUILD_TOOLS=ON','-DLLAMA_BUILD_TESTS=OFF',
        '-DLLAMA_BUILD_EXAMPLES=OFF','-DLLAMA_BUILD_APP=OFF','-DLLAMA_BUILD_UI=OFF',
        '-DLLAMA_USE_PREBUILT_UI=OFF','-DLLAMA_CURL=OFF','-DLLAMA_OPENSSL=OFF']


def build():
    from native_build import record
    architecture=platform.machine()
    if platform.system()!='Darwin' or architecture not in ('arm64','x86_64'):
        raise RuntimeError('Build this optional backend on the destination Mac')
    source=ROOT/'.native-runtime/dory2/source';source.mkdir(parents=True,exist_ok=True)
    def git(*args):
        return subprocess.check_output(['git','-C',str(source),*args],text=True).strip()
    if not (source/'.git').exists():
        if any(source.iterdir()):raise RuntimeError('Keep unrelated files in the source folder')
        git('init');git('remote','add','origin',REPOSITORY)
    if git('remote','get-url','origin')!=REPOSITORY:
        raise RuntimeError('Unexpected Dory 2 source origin; files preserved')
    if git('status','--porcelain','--untracked-files=no'):
        raise RuntimeError('Dory 2 source has local changes; files preserved')
    try:head=git('rev-parse','--verify','HEAD')
    except subprocess.CalledProcessError:head=None
    if head!=REVISION:
        git('fetch','--depth','1','origin',REVISION);git('checkout','--detach',REVISION)
    if git('rev-parse','HEAD')!=REVISION:raise RuntimeError('Dory 2 source pin mismatch')
    sdk=subprocess.check_output(['xcrun','--sdk','macosx','--show-sdk-path'],text=True).strip()
    compiler=subprocess.check_output(['xcrun','clang','--version'],text=True).strip()
    output=source.parent/'build';command=configuration(architecture,sdk,source,output)
    subprocess.run(command,check=True)
    subprocess.run(['cmake','--build',str(output),'--parallel','2','--target','llama-server','llama-quantize'],check=True)
    for name in ('llama-server','llama-quantize'):
        artifact=output/'bin'/name
        record('dory2-'+name,artifact,[Path(__file__),source/'src/models/dory2.cpp'],
               revision=REVISION,repository=REPOSITORY,compiler=compiler,cmake=command)
    return output/'bin/llama-server'
