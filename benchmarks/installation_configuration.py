"""Read-only installed provenance plus fresh full/core INIs in temporary files."""
import argparse,hashlib,json,os,platform,shutil,stat,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch
from configure_install import configure,detect_hardware
from gemma_config import config_path,load,validate
from voice.retention import warm_enabled


def run():
 root=Path.cwd();original=config_path();before=original.read_bytes()
 installed=load(original);selected=installed['installation']['profile']
 facts=detect_hardware();assert int(facts['memory_bytes'])>0 and int(facts['cores'])>0
 assert facts['system_model']!='unknown' and facts['cpu']!='unknown'
 saved_executable=Path(installed['chat']['llama_server'])
 install_bins=([str(saved_executable.parent)] if saved_executable.is_absolute() else [])
 install_bins+=['/opt/homebrew/bin','/opt/local/bin','/opt/local/sbin','/usr/local/bin']
 os.environ['PATH']=os.pathsep.join(install_bins+[os.environ.get('PATH','')])
 rows=[]
 for core in (False,True):
  with tempfile.TemporaryDirectory(prefix='gemma-install-config-') as name:
   path=Path(name)/'gemma.ini'
   configure(path,profile=selected,core_only=core,hardware=facts)
   c=load(path);validate(c)
   assert c.getboolean('installation','core_only') is core
   assert c['installation']['profile']==selected
   assert dict(c['hardware'])==facts
   intel=facts['architecture']=='x86_64'
   assert c.getboolean('chat','cpu_only') is intel
   assert c['tts']['runtime']==('onnx' if intel else 'mlx')
   executable=shutil.which(c['chat']['llama_server'])
   assert executable and Path(executable).is_absolute()
   help_text=subprocess.check_output([executable,'--help'],text=True,stderr=subprocess.STDOUT,timeout=15)
   if c[f'model.{selected}']['draft']:assert 'draft-mtp' in help_text
   assert stat.S_IMODE(path.stat().st_mode)==0o600
   with patch.dict(os.environ,GEMMA_CONFIG=str(path)):
    load.cache_clear();assert warm_enabled()==(int(facts['memory_bytes'])>=16*1024**3)
   load.cache_clear();c=load(path)
   c['tts'].update(voice='bf_emma',speed='1.3',keep_warm='off')
   c['chat'].update(batch_size='256',ubatch_size='256')
   custom=str(Path(name)/'custom models');c[f'model.{selected}']['directory']=custom
   c['extension.test']={'preserve':'literal % value and spaces'}
   with path.open('w') as stream:c.write(stream)
   load.cache_clear();snapshot=load(path)
   preserved={s:dict(snapshot[s]) for s in snapshot.sections() if s not in ('hardware','installation')}
   configure(path,profile=selected,core_only=not core,hardware=facts)
   after=load(path);validate(after)
   assert after.getboolean('installation','core_only') is (not core)
   assert all(dict(after[s])==values for s,values in preserved.items())
   assert after[f'model.{selected}']['directory']==custom
   rows.append({'initial_core_only':core,'fresh_configuration_passed':True,'flip_preserved_custom_fields':True,'mode_600':True})
 load.cache_clear();assert original.read_bytes()==before
 manifest=json.loads((root/'.native-runtime/builds.json').read_text());checked=[]
 for component,record in manifest.items():
  path=(root/record['artifact']).resolve();assert path.is_relative_to(root)
  assert path.is_file() and record['architecture']==platform.machine()
  with path.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==record['artifact_sha256']
  checked.append(component)
 assert checked,'No installed native build records'
 return {'status':'passed','architecture':facts['architecture'],'memory_bytes':int(facts['memory_bytes']),'cores':int(facts['cores']),'profile':selected,'configurations':rows,'native_records_checked':checked,'original_ini_unchanged':True,'limits':'Temporary configuration/installed-artifact smoke; no package installation, rebuild or fresh VM acceptance'}


if __name__ == "__main__":
 parser=argparse.ArgumentParser(description=__doc__)
 parser.parse_args()
 print(json.dumps(run()))
