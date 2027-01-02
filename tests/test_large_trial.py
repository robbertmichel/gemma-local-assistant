"""Large preflight/export safety; no installs, model downloads or inference."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile
from large_trial import core,results,setup,package,preflight


def hardware(memory=32*core.GIB):
    return dict(system='Darwin',architecture='arm64',chip='Apple M4 Pro',
                memory_bytes=memory,cores=12,os_version='27.2.1')


def report():
    h=hardware();h.pop('system')
    return dict(version=1,status='blocked',blocked_reason='assets_unavailable',hardware=h,
        variants=[],checks={},hashes={},limitations=['no_large_default_adoption'])


class LargeTrialTest(unittest.TestCase):
    def test_device_family_and_os_are_both_required_for_splash(self):
        self.assertTrue(core.splash_supported(hardware(),9))
        self.assertFalse(core.splash_supported(hardware(),7))
        self.assertFalse(core.splash_supported(dict(hardware(),os_version='26.3'),9))
        self.assertTrue(core.splash_supported(dict(hardware(),os_version='26.4'),9))
        with self.assertRaises(ValueError):core.splash_supported(hardware(),True)

    def test_setup_timeout_cleans_only_its_owned_process_group(self):
        import subprocess
        import signal
        child=Mock(pid=321)
        child.wait.side_effect=[subprocess.TimeoutExpired('build',3600),
            subprocess.TimeoutExpired('build',2),None]
        with tempfile.TemporaryDirectory() as name,patch.object(setup.subprocess,'Popen',return_value=child) as start, \
                patch.object(setup.os,'killpg') as stop:
            with self.assertRaises(subprocess.TimeoutExpired):
                setup.command(['cmake','--build','owned'],Path(name)/'log')
            self.assertTrue(start.call_args.kwargs['start_new_session'])
            self.assertEqual(stop.call_args_list[0].args,(321,signal.SIGTERM))
            self.assertEqual(stop.call_args_list[1].args,(321,signal.SIGKILL))

    def test_direct_compiler_gets_sdk_without_changing_parent_environment(self):
        outputs=['/fake/clang++','/fake/metal','/fake/metallib','/fake/MacOSX.sdk']
        with patch.object(setup.subprocess,'run'), \
                patch.object(setup.subprocess,'check_output',side_effect=outputs), \
                patch.object(Path,'is_dir',return_value=True), \
                patch.object(setup.shutil,'which',return_value='/fake/tool'), \
                patch.dict(setup.os.environ,SDKROOT='unchanged'):
            environment,tools=setup.tools()
            self.assertEqual(environment['SDKROOT'],'/fake/MacOSX.sdk')
            self.assertEqual(tools['sdk'],'/fake/MacOSX.sdk')
            self.assertEqual(setup.os.environ['SDKROOT'],'unchanged')

    def test_host_monitor_distinguishes_used_remaining_and_swap(self):
        from large_trial.monitor import HostMonitor
        from types import SimpleNamespace
        fake=Mock();fake.virtual_memory.return_value=SimpleNamespace(available=100,used=200)
        fake.swap_memory.return_value=SimpleNamespace(used=10)
        monitor=HostMonitor()
        with patch.dict('sys.modules',psutil=fake):
            monitor.sample()
            fake.virtual_memory.return_value=SimpleNamespace(available=80,used=220)
            fake.swap_memory.return_value=SimpleNamespace(used=15);monitor.sample()
            self.assertEqual(monitor.summary(),dict(minimum_host_available_bytes=80,
                peak_host_used_bytes=220,host_swap_growth_bytes=5))
            fake.virtual_memory.return_value=SimpleNamespace(available=True,used=220)
            with self.assertRaises(ValueError):monitor.sample()

    def test_source_bundle_excludes_private_files_and_rejects_private_content(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);inventory=list(package.EXACT)+['gemma.ini','.git/config',
                '.native-runtime/secret.py','web/skills/personal-writing/SKILL.md','local_gemma.py']
            for file in inventory:
                path=root/file;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('safe')
            destination=root/'source.zip'
            entries=package.build(destination,root=root,inventory=inventory)
            self.assertNotIn('gemma.ini',entries);self.assertNotIn('.native-runtime/secret.py',entries)
            with zipfile.ZipFile(destination) as archive:
                self.assertIn('gemma-large-test/SOURCE-MANIFEST.json',archive.namelist())
                self.assertFalse(any('personal-writing' in p for p in archive.namelist()))
            with self.assertRaises(FileExistsError):package.build(destination,root=root,inventory=inventory)
            private_path=str(Path('/Users')/'sensitive'/'checkout')
            (root/'local_gemma.py').write_text('path = '+repr(private_path))
            with self.assertRaises(ValueError):package.build(root/'private.zip',root=root,inventory=inventory)
            self.assertFalse((root/'private.zip').exists())
            self.assertFalse(package.allowed('../secret.py'));self.assertFalse(package.allowed('/secret.py'))

    def test_preflight_below_32_gib_never_imports_runtime_or_runs_setup(self):
        from large_trial.__main__ import main
        with patch('large_trial.__main__.facts',return_value=hardware(24*core.GIB)), \
                patch('large_trial.preflight.facts',return_value=hardware(24*core.GIB)), \
                patch('large_trial.setup.install') as install,patch('builtins.print'):
            self.assertEqual(main(['--setup']),2)
            self.assertEqual(main(['--setup-run','--output','not-created']),2)
            install.assert_not_called()

    def test_trial_controller_defers_hidden_scores_and_exports_only_summary(self):
        from contextlib import contextmanager,nullcontext
        from large_trial import run as controller,runtimes
        from benchmarks import role_code_worker
        from benchmarks.role_code_bundle import cases
        from benchmarks.coding_bundle_v2 import private_json
        references={row['id']:row['reference'] for row in cases()};generated=[]
        @contextmanager
        def runtime(directory):
            yield dict(generate=None,load_seconds=1,cleanup_confirmed=True,
                checks=dict(stop_passed=True,recovery_passed=True),resource=lambda:dict(
                    peak_server_rss_bytes=10,peak_server_charged_bytes=5,guard_stop_reason=None))
        def solve(task,generate,output):
            generated.append(task['id']);output.mkdir()
            private_json(output/'proposal-1.json',dict(answer=references[task['id']]))
            return dict(id=task['id'],attempts=[dict(complete=True,public={'passed':True})],
                        task_seconds=1)
        actual_check=__import__('benchmarks.role_code_bundle',fromlist=['check']).check
        actual_popen=controller.subprocess.Popen
        def popen(args,*positional,**kwargs):
            if args[0]=='/usr/bin/caffeinate':return Mock()
            return actual_popen(args,*positional,**kwargs)
        def checked(task,answer,section='public'):
            # Fixture preflight happens before generation; subsequent hidden checks
            # cannot begin until all twelve trial answers have been generated.
            if generated and section=='hidden':self.assertEqual(len(generated),12)
            return actual_check(task,answer,section)
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);store=root/'.native-runtime/large-test';store.mkdir(parents=True)
            (root/'gemma.ini').write_text('private setting')
            (root/'native').write_text('fake executable')
            engine=store/'splash-package/engine/splash';engine.parent.mkdir(parents=True);engine.write_text('fake')
            (store/'setup.json').write_text(json.dumps(dict(config_sha256=core.sha256(root/'gemma.ini'),
                native=str(root/'native'),qwen_supported=True)))
            fake=Mock(PID_FILE=root/'benchmarks/gemma_mtp/server.pid')
            fake._healthy.return_value=False;fake.exclusive_model_runtime.side_effect=nullcontext
            monitor=Mock();monitor.__enter__=Mock(return_value=monitor);monitor.__exit__=Mock(return_value=False)
            monitor.failure=None;monitor.summary.return_value=dict(minimum_host_available_bytes=100,
                host_swap_growth_bytes=0)
            with patch.dict('sys.modules',local_gemma=fake),patch.object(controller,'ROOT',root), \
                    patch.object(controller,'prepare_run',return_value=hardware()), \
                    patch.object(controller,'workers_present',return_value=False), \
                    patch.object(controller,'verify_models',return_value={}), \
                    patch.object(controller,'HostMonitor',return_value=monitor), \
                    patch.object(runtimes,'native',runtime),patch.object(runtimes,'qwen',runtime), \
                    patch.object(controller.subprocess,'Popen',side_effect=popen), \
                    patch.object(role_code_worker,'solve',side_effect=solve), \
                    patch('benchmarks.role_code_bundle.check',side_effect=checked),patch('builtins.print'):
                value=controller.run(root/'output')
            self.assertEqual(value['status'],'complete');self.assertEqual(len(generated),12)
            self.assertTrue(all(row['status']=='passed' for row in value['variants']))
            with zipfile.ZipFile(root/'output/results.zip') as archive:
                self.assertEqual(set(archive.namelist()),{'README.txt','summary.json'})
                self.assertNotIn(b'private setting',archive.read('summary.json'))

    def test_completed_and_passed_claims_need_actual_full_evidence(self):
        value=report();value.update(status='complete',blocked_reason=None,
            checks={key:True for key in results.SAFETY})
        with self.assertRaises(ValueError):results.validate(value)
        value=report();task=dict(id='strict-eur-v1',first_correct=True,
            final_correct=False,proposals=0,metrics={})
        row=dict(name='gemma26b-native',repetition=0,status='failed',thinking='off',
            context=16384,metrics={},tasks=[task],checks={})
        value['variants']=[row]
        with self.assertRaises(ValueError):results.validate(value)
        task.update(first_correct=False,final_correct=True,proposals=1)
        results.validate(value)
        row['status']='passed'
        with self.assertRaises(ValueError):results.validate(value)
        row['status']='failed';row['tasks'].append(copy.deepcopy(task))
        with self.assertRaises(ValueError):results.validate(value)

    def test_disk_plan_skips_unsupported_qwen_assets(self):
        native=core.storage_plan(hardware(),0,qwen_supported=False)
        both=core.storage_plan(hardware(),0,qwen_supported=True)
        self.assertEqual(native['qwen_download_bytes'],0)
        self.assertLess(native['minimum_download_bytes'],both['minimum_download_bytes'])
        with self.assertRaises(ValueError):core.storage_plan(hardware(),0,qwen_supported=1)

    def test_setup_will_not_reuse_an_unrelated_or_changed_configuration(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);(root/'benchmarks').mkdir()
            for file in ('gemma.ini.example','benchmarks/large-provenance.json'):
                (root/file).write_bytes((core.ROOT/file).read_bytes())
            setup.configure_new(root,core.pins());before=(root/'gemma.ini').read_bytes()
            setup.configure_new(root,core.pins())
            self.assertEqual((root/'gemma.ini').read_bytes(),before)
            (root/'gemma.ini').write_bytes(before+b'\n# owner changed\n')
            with self.assertRaises(ValueError):setup.configure_new(root,core.pins())
            (root/'.native-runtime/large-test-owned.json').write_text('{}')
            with self.assertRaises(ValueError):setup.configure_new(root,core.pins())

    def test_isolated_ini_supplies_trial_parameters_without_enabling_production(self):
        from large_trial.config import settings
        import configparser
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);(root/'benchmarks').mkdir()
            for file in ('gemma.ini.example','benchmarks/large-provenance.json'):
                (root/file).write_bytes((core.ROOT/file).read_bytes())
            setup.configure_new(root,core.pins());value=settings(root)
            self.assertEqual(value['metal_bytes'],'auto');self.assertEqual(value['output_tokens'],6144)
            self.assertEqual(value['package'],root/'.native-runtime/large-test/splash-package')
            parser=configparser.ConfigParser();parser.read(root/'gemma.ini')
            for key,changed in (('metal_budget','9G'),('attempts','4'),('unknown','1')):
                original=dict(parser['large_trial']);parser['large_trial'][key]=changed
                with (root/'gemma.ini').open('w') as stream:parser.write(stream)
                with self.assertRaises(ValueError):settings(root)
                parser['large_trial']=original

    def test_exact_hardware_boundary_and_unsupported_architectures(self):
        self.assertIsNone(core.admission(hardware()))
        self.assertEqual(core.admission(hardware(32*core.GIB-1)),'memory_below_32_gib')
        for value in (True,32.0,'34359738368',None,-1):
            with self.subTest(value=value),self.assertRaises(ValueError):
                core.admission(dict(hardware(),memory_bytes=value))
        self.assertEqual(core.admission(dict(hardware(),architecture='x86_64')),'apple_silicon_required')
        for changed in (dict(hardware(),hostname='private'),{},None):
            with self.assertRaises(ValueError):core.admission(changed)

    def test_asset_manifest_uses_immutable_revisions_and_hashes(self):
        value=core.pins()
        self.assertEqual(len(value['gemma']['files']),3)
        self.assertEqual(value['qwen']['name'],'qwen4-35b-a3b')
        self.assertNotEqual(value['gemma']['revision'],'main')

    def test_private_and_freeform_fields_are_rejected_without_mutating_inputs(self):
        value=report();before=copy.deepcopy(value)
        checked=results.validate(value);checked['hardware']['chip']='unknown'
        self.assertEqual(value,before)
        for key in ('username','hostname','serial','password','raw_log','paths','ssh_address'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                results.validate(dict(value,**{key:'sensitive'}))
        for changed in (dict(value,hashes={'password':'a'*64}),
                        dict(value,hardware=dict(value['hardware'],chip='/Users/private')),
                        dict(value,hardware=dict(value['hardware'],os_version='private.local')),
                        dict(value,limitations=['no_large_default_adoption','arbitrary free text'])):
            with self.assertRaises(ValueError):results.validate(changed)

    def test_zip_contains_only_validated_summary_and_constant_readme(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'results.zip';value=report();results.export(path,value)
            original=path.read_bytes()
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(set(archive.namelist()),{'summary.json','README.txt'})
                self.assertEqual(json.loads(archive.read('summary.json')),value)
                self.assertNotIn(b'sensitive',archive.read('summary.json'))
            self.assertEqual(path.stat().st_mode & 0o077,0)
            with self.assertRaises(FileExistsError):results.export(path,value)
            self.assertEqual(path.read_bytes(),original)
            bad=Path(name)/'bad.zip'
            with self.assertRaises(ValueError):results.export(bad,dict(value,password='sensitive'))
            self.assertFalse(bad.exists())

    def test_nonfinite_bool_counts_and_unknown_metrics_fail(self):
        for key,value in [('cpu_core_seconds',True),('task_seconds',float('nan')),
                          ('task_seconds',float('inf')),('peak_rss_bytes',1.0),
                          ('completion_tokens',-1),('unknown',1)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                results.metrics({key:value})
        results.metrics({'first_content_ms':None,'task_seconds':0.01,'peak_rss_bytes':1})
