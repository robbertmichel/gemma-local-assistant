"""Trial orchestration keeps references out of prompts and preserves partial work."""

import copy
from contextlib import nullcontext
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from benchmarks.source_revision_cases import fixtures, content_assess
from benchmarks import source_revision_trial as trial


class SourceRevisionTrialTests(unittest.TestCase):
    def test_existing_evidence_precedes_bundle_or_backend_access(self):
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)/'result.json'; output.write_text('prior')
            with patch.object(trial,'select_backend') as select, patch.object(trial,'Runtime') as runtime:
                with self.assertRaises(ValueError): trial.run(Path(temp)/'missing',output,'llama')
                select.assert_not_called(); runtime.assert_not_called()
            self.assertEqual(output.read_text(),'prior')

    def test_semantic_reference_not_sent_and_one_revision_only(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle=Path(temp)/'bundle.json'; output=Path(temp)/'result.json'
            cases=fixtures(3); cases[0]['expected']['name']='WITHHELD_REFERENCE'
            bundle.write_text(json.dumps(cases)); histories=[]
            def reply(runtime,history,**options):
                histories.append(copy.deepcopy(history))
                if options.get('cancel_on_content'):
                    return dict(answer='1',complete=False,cancellation_to_return_ms=1)
                if len(histories)>12:
                    return dict(answer='READY',complete=True)
                index=(len(histories)-1)//2
                answer='{}' if len(histories)%2 else json.dumps(cases[index]['expected'])
                return dict(answer=answer,complete=True)
            with patch.object(trial,'select_backend'), patch.object(trial,'Runtime') as runtime, \
                    patch.object(trial,'reply',side_effect=reply):
                runtime.return_value.reason=None; runtime.return_value.start.return_value={}
                runtime.return_value.summary.return_value={}
                runtime.return_value.get.return_value=[]
                trial.run(bundle,output,'llama')
            result=json.loads(output.read_text())
            self.assertEqual(len(histories),14)
            self.assertNotIn('WITHHELD_REFERENCE',json.dumps(histories))
            self.assertTrue(all(not r['first_pass'] and r['final_pass'] for r in result['cases']))
            self.assertEqual(result['status'],'complete')

    def test_revision_failure_preserves_completed_first_answer(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle=Path(temp)/'bundle.json'; output=Path(temp)/'result.json'
            cases=fixtures(7); bundle.write_text(json.dumps(cases))
            first=dict(answer=json.dumps(cases[0]['expected']),complete=True)
            with patch.object(trial,'select_backend'), patch.object(trial,'Runtime') as runtime, \
                    patch.object(trial,'reply',side_effect=[first,RuntimeError('test interruption')]):
                runtime.return_value.reason=None; runtime.return_value.start.return_value={}
                runtime.return_value.summary.return_value={}
                with self.assertRaises(RuntimeError): trial.run(bundle,output,'llama')
            result=json.loads(output.read_text())
            self.assertEqual(result['status'],'failed')
            self.assertEqual(result['cases'][0]['first'],first)
            self.assertIsNone(result['cases'][0]['revision'])

    def test_fence_diagnostic_preserves_bool_integer_distinction(self):
        self.assertTrue(content_assess('```json\n{"n":1}\n```',{'n':1}))
        self.assertFalse(content_assess('```json\n{"n":true}\n```',{'n':1}))
        self.assertFalse(content_assess('Prefix ```json\n{"n":1}\n```',{'n':1}))

    def test_intentional_stream_close_is_recorded_without_hiding_deadline(self):
        frame=b'data: {"choices":[{"delta":{"content":"1"},"finish_reason":null}]}\n'
        runtime=Mock(base='http://127.0.0.1:1')
        runtime.snapshot.return_value={'process':{'user_cpu_seconds':0,'system_cpu_seconds':0}}
        with patch.object(trial,'open_cancellable',return_value=nullcontext(io.BytesIO(frame))):
            row=trial.reply(runtime,[{'role':'user','content':'Count.'}],cancel_on_content=True)
        self.assertFalse(row['complete'])
        self.assertEqual(row['answer'],'1')
        self.assertIsNotNone(row['cancellation_to_return_ms'])
        with patch.object(trial,'open_cancellable',side_effect=InterruptedError('deadline')):
            with self.assertRaises(InterruptedError):
                trial.reply(runtime,[{'role':'user','content':'Count.'}])


if __name__ == '__main__': unittest.main()
