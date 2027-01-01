"""One malformed peer must not erase the other available computers."""

import json
import subprocess
import unittest
from unittest.mock import patch

import helper_presence as presence


class PresenceValidationTest(unittest.TestCase):
    def setUp(self):
        recorder = patch.object(presence, '_record_status')
        recorder.start(); self.addCleanup(recorder.stop)
        self.peer={'id':'saved', 'label':'Saved label',
                   'address':'owner@peer.invalid', 'project':'/project'}
        self.valid={'available':True, 'ready':True,
                    'model':'test.gguf', 'context':8192}

    def probe(self, payload):
        with patch.object(presence.subprocess,'run') as run:
            run.return_value.returncode=0
            run.return_value.stdout=json.dumps(payload)
            return presence.probe(self.peer)

    def test_non_objects_and_incomplete_responses_are_unavailable(self):
        for value in (None, [], True, 1, 'ready', {}, {'available':True},
                      dict(self.valid, available=1), dict(self.valid, ready=1)):
            with self.subTest(value=value):
                self.assertEqual(self.probe(value), {'id':'saved','available':False,
                                 'ready':False,'status':'invalid_response'})
        for field in ('model','context','ready','available'):
            value=dict(self.valid); del value[field]
            with self.subTest(missing=field):
                self.assertFalse(self.probe(value)['available'])

    def test_model_and_context_types_and_boundaries(self):
        for field,values in (
            ('model',('', '   ', None, 7, [], 'x'*257)),
            ('context',(None, False, True, 0, -1, 1.5, '8192', []))):
            for value in values:
                with self.subTest(field=field,value=value):
                    self.assertFalse(self.probe(dict(self.valid,**{field:value}))['available'])
        for context in (1,8192):
            self.assertTrue(self.probe(dict(self.valid,model='x'*256,context=context))['ready'])

    def test_identity_is_local_unknown_fields_are_ignored_and_input_is_unchanged(self):
        payload=dict(self.valid,id='forged',label='Forged',setup_pending=True,
                     command='do not run',extra={'nested':[]})
        before=json.dumps(payload,sort_keys=True)
        saved=dict(self.peer)
        result=self.probe(payload)
        self.assertEqual(result,dict(self.valid,id='saved',label='Saved label',programmer_enabled=False))
        self.assertEqual(json.dumps(payload,sort_keys=True),before)
        result['label']='Changed'
        self.assertEqual(self.peer,saved)

    def test_bad_peer_does_not_remove_local_or_healthy_peer(self):
        peers=[self.peer,dict(self.peer,id='healthy')]
        def response(args,**kwargs):
            value=[] if 'bad.invalid' in args else self.valid
            return subprocess.CompletedProcess(args,0,json.dumps(value),'')
        with patch.object(presence,'directory',return_value=peers), \
             patch.object(presence,'local_status',return_value=self.valid), \
             patch.object(presence,'connection',side_effect=lambda address,root:
                          {'command':'ssh','args':['bad.invalid' if address=='bad' else 'good.invalid','remote -m web.gemma_helper_mcp_server']}), \
             patch.object(presence.subprocess,'run',side_effect=response), \
             patch.object(presence,'_snapshot',{}):
            peers[0]=dict(self.peer,address='bad')
            presence._refresh()
            self.assertEqual([x['id'] for x in presence._snapshot['servers']],['local','saved','healthy'])
            self.assertFalse(presence._snapshot['servers'][1]['available'])
            self.assertTrue(presence._snapshot['servers'][2]['available'])
            self.assertEqual(presence._snapshot['unavailable'],1)

    def test_transport_json_and_size_failures_stay_local_to_peer(self):
        for error in (OSError('offline'), subprocess.TimeoutExpired('ssh',5)):
            with self.subTest(error=type(error).__name__), \
                 patch.object(presence.subprocess,'run',side_effect=error):
                expected='timeout' if isinstance(error,subprocess.TimeoutExpired) else 'unavailable'
                self.assertEqual(presence.probe(self.peer),{'id':'saved','available':False,
                                 'ready':False,'status':expected})
        for code,stdout in ((255,''),(0,'not JSON'),(0,'x'*4097),
                            (0,'['*1500+'0'+']'*1500)):
            with self.subTest(code=code,stdout_length=len(stdout)), \
                 patch.object(presence.subprocess,'run') as run:
                run.return_value.returncode=code;run.return_value.stdout=stdout
                self.assertFalse(presence.probe(self.peer)['available'])

    def test_inactive_valid_peer_is_online_and_does_not_inherit_extra_fields(self):
        result=self.probe(dict(self.valid,ready=False,setup_pending=True))
        self.assertTrue(result['available'])
        self.assertIs(result['ready'],False)
        self.assertNotIn('setup_pending',result)

    def test_programmer_capability_requires_true_without_hiding_ordinary_models(self):
        for value in (True,False,None,1,'true',{},[]):
            result=self.probe(dict(self.valid,programmer_enabled=value))
            self.assertTrue(result['available']);self.assertTrue(result['ready'])
            self.assertIs(result['programmer_enabled'],value is True)
