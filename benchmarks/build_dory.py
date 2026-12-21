"""Optional installation-time Dory fork build; never selects production weights."""

from pathlib import Path
import platform
import subprocess

ROOT=Path(__file__).resolve().parents[1]
REVISION='98a74c97ea09ac72f6ceda1559808fc0a2f447ce'
REPOSITORY='https://github.com/brianchmielNV/llama.cpp.git'


def build() -> Path:
    from native_build import record
    architecture=platform.machine()
    if platform.system()!='Darwin' or architecture not in {'arm64','x86_64'}:
        raise RuntimeError('Build Dory on the destination Mac')
    source=ROOT/'.native-runtime/dory/source'
    source.mkdir(parents=True,exist_ok=True)
    def git(*args: str) -> str:
        return subprocess.check_output(['git','-C',str(source),*args],text=True).strip()
    if not (source/'.git').exists():
        git('init');git('remote','add','origin',REPOSITORY)
    if git('remote','get-url','origin')!=REPOSITORY:
        raise RuntimeError('Unexpected Dory source origin; previous build preserved')
    if git('status','--porcelain','--untracked-files=no'):
        raise RuntimeError('Dory source has local changes; previous build preserved')
    git('fetch','--depth','1','origin',REVISION)
    git('checkout','--detach',REVISION)
    if git('rev-parse','HEAD')!=REVISION:
        raise RuntimeError('Dory source revision mismatch')
    sdk=subprocess.check_output(['xcrun','--sdk','macosx','--show-sdk-path'],text=True).strip()
    compiler=subprocess.check_output(['xcrun','clang','--version'],text=True).strip()
    output=source.parent/'build'
    command=['cmake','-S',str(source),'-B',str(output),'-DCMAKE_BUILD_TYPE=Release',
        f'-DCMAKE_OSX_ARCHITECTURES={architecture}',f'-DCMAKE_OSX_SYSROOT={sdk}',
        '-DGGML_METAL='+('ON' if architecture=='arm64' else 'OFF'),
        '-DGGML_METAL_EMBED_LIBRARY=ON','-DGGML_BLAS=ON','-DGGML_BLAS_VENDOR=Apple',
        '-DLLAMA_BUILD_SERVER=ON','-DLLAMA_BUILD_TESTS=OFF','-DLLAMA_BUILD_EXAMPLES=OFF',
        '-DLLAMA_BUILD_APP=OFF','-DLLAMA_BUILD_UI=OFF','-DLLAMA_USE_PREBUILT_UI=OFF',
        '-DLLAMA_CURL=OFF','-DLLAMA_OPENSSL=OFF']
    subprocess.run(command,check=True)
    subprocess.run(['cmake','--build',str(output),'--parallel','2','--target','llama-server'],check=True)
    artifact=output/'bin/llama-server'
    record('dory-experiment',artifact,[Path(__file__),source/'src/models/dory.cpp'],
           revision=REVISION,repository=REPOSITORY,compiler=compiler,cmake=command)
    return artifact
