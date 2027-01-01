"""Qualification, job privacy and exact-input boundaries; no models loaded."""

import configparser
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import gemma_config
import programmer_config as config
import programmer_jobs as jobs


def fixture():
    value = configparser.ConfigParser(interpolation=None)
    value.read(gemma_config.TEMPLATE)
    value['hardware'].update(cpu='Apple M5', architecture='arm64', memory_bytes=str(24*1024**3))
    return value


class ProgrammerJobsTest(unittest.TestCase):
    def test_declared_mode_is_frozen_across_default_changes(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(jobs, 'STORE', Path(temp)/'jobs'), \
             patch.object(jobs, 'settings', return_value=dict(model='qwen', response_seconds=30,
                 output_tokens=128, reasoning_effort='low')) as settings, \
             patch.object(jobs.subprocess, 'Popen', return_value=Mock(pid=321)) as launch, \
             patch.object(jobs.subprocess, 'run', return_value=Mock(returncode=0,
                 stdout='python programmer_work.py --job '+'a'*32)):
            identifier = 'a'*32
            jobs.submit('Propose a fix', identifier)
            request = jobs.directory(identifier)/'request.json'
            original = request.read_bytes()
            self.assertEqual(jobs.read(request)['reasoning_effort'], 'low')
            settings.return_value['reasoning_effort'] = 'none'
            jobs.submit('Propose a fix', identifier)
            self.assertEqual(request.read_bytes(), original)
            launch.assert_called_once()

    def test_reasoning_configuration_is_explicit_atomic_and_strict(self):
        import configure_programmer
        self.assertEqual(fixture()['programmer']['reasoning_effort'], 'low')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'gemma.ini'
            source = fixture()
            with path.open('w') as stream:
                source.write(stream)
            with patch.object(configure_programmer, 'settings'):
                configure_programmer.configure(path, True, reasoning_effort='none')
                gemma_config.load.cache_clear()
                changed = gemma_config.load(path)
                self.assertEqual(changed['programmer']['reasoning_effort'], 'none')
                for section in source.sections():
                    for key, value in source[section].items():
                        if (section, key) not in {('programmer', 'enabled'), ('programmer', 'reasoning_effort')}:
                            self.assertEqual(changed[section][key], value)
                before = path.read_bytes()
                for mode in (True, 1, '', 'high', 'LOW', ' low'):
                    with self.subTest(mode=mode), self.assertRaises(ValueError):
                        configure_programmer.configure(path, True, reasoning_effort=mode)
                    self.assertEqual(path.read_bytes(), before)
                configure_programmer.configure(path, True, reasoning_effort='low')
                gemma_config.load.cache_clear()
                self.assertEqual(gemma_config.load(path)['programmer']['reasoning_effort'], 'low')

    def test_submission_id_reuses_one_controller_and_rejects_conflicting_tasks(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(jobs, 'STORE', Path(temp)/'jobs'), \
             patch.object(jobs, 'settings', return_value=dict(model='qwen', response_seconds=30, output_tokens=128)), \
             patch.object(jobs.subprocess, 'Popen', return_value=Mock(pid=321)) as launch, \
             patch.object(jobs.subprocess, 'run', return_value=Mock(returncode=0,
                 stdout='python programmer_work.py --job '+'a'*32)):
            first = jobs.submit('Propose a fix', 'a'*32)
            second = jobs.submit('Propose a fix', 'a'*32)
            self.assertEqual(first['job_id'], second['job_id'])
            self.assertEqual(second['status'], 'submitted')
            with self.assertRaises(ValueError):
                jobs.submit('Different request', 'a'*32)
            launch.assert_called_once()

    def test_bad_submission_ids_and_wrong_action_combinations_do_not_start(self):
        with patch.object(jobs, 'settings') as settings, patch.object(jobs.subprocess, 'Popen') as launch:
            for value in (True, None, 'A'*32, 'a'*31, 'a'*33, '../outside'):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    jobs.submit('code', value)
            for action in ('status', 'cancel'):
                with self.assertRaises(ValueError):
                    jobs.handle(action, job_id='a'*32, request_id='b'*32)
            settings.assert_not_called(); launch.assert_not_called()

    def test_exact_pins_hardware_and_settings_bounds(self):
        original = fixture()
        original['programmer']['enabled'] = 'true'
        config.validate(original)
        changes = [('programmer', 'context', '8192'), ('programmer', 'response_seconds', 'true'),
                   ('programmer', 'output_tokens', '4097'), ('programmer', 'metal_bytes', '1'),
                   ('programmer', 'revision', 'main'), ('programmer', 'surprise', '1'),
                   ('hardware', 'cpu', 'Apple M1'), ('hardware', 'architecture', 'x86_64'),
                   ('installation', 'profile', 'full'), ('chat', 'cpu_only', 'true')]
        for section, key, value in changes:
            changed = fixture(); changed['programmer']['enabled'] = 'true'
            changed[section][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                config.validate(changed)
        self.assertEqual(original['programmer']['context'], '16384')
        disabled = fixture(); disabled['installation']['profile'] = 'small'
        config.validate(disabled)

    def test_submit_does_not_start_on_bad_task_or_disabled_config(self):
        with patch.object(jobs, 'settings', side_effect=ValueError('disabled')), \
             patch.object(jobs.subprocess, 'Popen') as launch:
            for value in (None, True, '', ' ', 'x'*9001, '€'*3001, 'code'):
                with self.subTest(value=type(value).__name__), self.assertRaises(ValueError):
                    jobs.submit(value)
            launch.assert_not_called()

    def test_private_submission_final_result_cancel_and_path_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)/'jobs'
            with patch.object(jobs, 'STORE', store), \
                 patch.object(jobs, 'settings', return_value=dict(model='qwen', response_seconds=30, output_tokens=128)), \
                 patch.object(jobs.subprocess, 'Popen', return_value=Mock(pid=321)):
                result = jobs.submit('Propose a fix')
                identifier = result['job_id']; directory = jobs.directory(identifier)
                self.assertEqual(directory.stat().st_mode & 0o077, 0)
                self.assertEqual(jobs.read(directory/'request.json')['task'], 'Propose a fix')
                with patch.object(jobs.subprocess, 'run', return_value=Mock(returncode=0,
                        stdout='python programmer_work.py --job '+identifier)):
                    self.assertTrue(jobs.cancel(identifier)['cancellation_requested'])
                self.assertTrue((directory/'cancel.json').is_file())
                from tests.test_programmer_receipts import example
                jobs.atomic(directory/'result.json', example(identifier))
                self.assertEqual(jobs.status(identifier)['proposal'], 'code')
                for bad in ('../outside', identifier.upper(), '', True, '0'*31):
                    with self.assertRaises(ValueError):
                        jobs.directory(bad)
                link = 'f'*32; (store/link).symlink_to(directory)
                with self.assertRaises(ValueError):
                    jobs.directory(link)

    def test_artifact_duplicates_permissions_and_action_arguments_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'bad.json'
            path.write_text('{"a":1,"a":2}'); path.chmod(0o600)
            with self.assertRaises(ValueError):
                jobs.read(path)
            path.write_text('{}'); path.chmod(0o644)
            with self.assertRaises(ValueError):
                jobs.read(path)
        with patch.object(jobs, 'submit') as submit, patch.object(jobs, 'status') as status:
            for args in [('oops', '', ''), ('submit', 'code', 'f'*32), ('status', 'code', 'f'*32),
                         ('submit', 1, ''), (True, '', '')]:
                with self.assertRaises(ValueError):
                    jobs.handle(*args)
            event = threading.Event(); event.set()
            with self.assertRaises(InterruptedError):
                jobs.handle('submit', 'code', cancelled=event)
            submit.assert_not_called(); status.assert_not_called()

    def test_enable_is_atomic_preserves_unrelated_values_and_profile_switch_disables(self):
        import configure_programmer
        import configure_install
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'gemma.ini'; source = fixture()
            with path.open('w') as stream:
                source.write(stream)
            with patch.object(configure_programmer, 'settings') as prepared:
                configure_programmer.configure(path, True)
                prepared.assert_called_once()
            gemma_config.load.cache_clear(); enabled = gemma_config.load(path)
            self.assertTrue(enabled.getboolean('programmer', 'enabled'))
            for section in source.sections():
                for key, value in source[section].items():
                    if (section, key) != ('programmer', 'enabled'):
                        self.assertEqual(enabled[section][key], value)
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                configure_programmer.configure(path, 1)
            self.assertEqual(path.read_bytes(), before)
            configure_install.configure(path, profile='full', hardware=dict(source['hardware']))
            gemma_config.load.cache_clear()
            self.assertFalse(gemma_config.load(path).getboolean('programmer', 'enabled'))

    def test_failed_preparation_leaves_private_ini_unchanged(self):
        import configure_programmer
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'gemma.ini'; source = fixture()
            with path.open('w') as stream:
                source.write(stream)
            before = path.read_bytes()
            with patch.object(configure_programmer, 'settings', side_effect=ValueError('missing files')):
                with self.assertRaises(ValueError):
                    configure_programmer.configure(path, True)
            self.assertEqual(path.read_bytes(), before)

    def test_progress_cannot_expose_a_proposal_or_impersonate_a_final_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            store=Path(temp);identifier='a'*32;path=store/identifier;path.mkdir(mode=0o700)
            original=dict(job_id=identifier,status='generating',model='Qwen4')
            corrupt=[dict(original,proposal='unverified code'),dict(original,status='unverified_proposal'),
                     dict(original,job_id='b'*32),dict(original,status=True),dict(original,model=' '),
                     dict(original,model='Qwen\nother'),dict(original,model=True),
                     dict(job_id=identifier,status='failed',error_type='UnknownFailure')]
            with patch.object(jobs,'STORE',store):
                for row in corrupt:
                    jobs.atomic(path/'state.json',row)
                    with self.subTest(row=row),self.assertRaises(ValueError):
                        jobs.status(identifier)
                jobs.atomic(path/'state.json',original)
                self.assertEqual(jobs.status(identifier),original)
                jobs.atomic(path/'process.json',dict(pid=1,unexpected=True))
                with self.assertRaises(ValueError):
                    jobs.status(identifier)
