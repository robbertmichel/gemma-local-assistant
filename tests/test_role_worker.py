from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import role_worker


class RoleWorkerTests(unittest.TestCase):
    def test_requests_never_include_goldens_and_stop_requires_active_request(self):
        case = dict(id='sample', messages=[dict(role='user', content='Return JSON.')],
                    expected_json={'private_golden': 347})
        bundle = dict(cases=[case], manifest=dict(files={}, sources={}))
        bodies = []
        @contextmanager
        def fake_runtime(*_):
            yield dict(base='http://synthetic', key='', model='synthetic', effort='none',
                       pid=1, context=4096, load_seconds=.1, settle=lambda: None,
                       busy=lambda: True, engine=None)
        def fake_probe(base, supplied, model, effort, **kwargs):
            from benchmarks.role_probe import payload
            bodies.append(payload(supplied, model, effort, kwargs['tokens']).decode())
            if supplied['id'] == 'stop':
                self.assertTrue(kwargs['cancel'].wait(2))
                return dict(id='stop', answer='', finish_reason=None, reasoning_characters=0)
            return dict(id=supplied['id'], answer='READY' if supplied['id']=='ready' else '{}',
                        finish_reason='stop', tool_calls=[], reasoning_characters=0)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary); config = base/'config.json'
            config.write_text(json.dumps(dict(bundle=temporary, variant='synthetic')))
            with patch.object(role_worker, 'load', return_value=bundle), \
                 patch.object(role_worker, 'running', fake_runtime), \
                 patch.object(role_worker, 'probe', fake_probe), \
                 patch.object(role_worker, 'cpu_tree', return_value={'cpu_seconds': 0}):
                role_worker.run(config, base/'out')
            report = json.loads((base/'out/result.json').read_text())
            self.assertEqual(report['status'], 'complete')
            self.assertTrue(report['stop_active_observed'])
            self.assertTrue(report['stop_settled'])
            self.assertFalse(report['expected_answers_supplied_to_model'])
            self.assertNotIn('private_golden', ''.join(bodies))

    def test_existing_results_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary); config = base/'config.json'
            config.write_text(json.dumps(dict(bundle=temporary, variant='synthetic')))
            with patch.object(role_worker, 'load', return_value={}), \
                 patch.object(role_worker, 'running') as launch, \
                 self.assertRaises(FileExistsError):
                role_worker.run(config, base)
            launch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
