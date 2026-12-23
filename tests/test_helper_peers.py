"""Private INI registration and changing peer availability."""

import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import gemma_config
import helper_config
import helper_presence as presence


class PeerTest(unittest.TestCase):
    def setUp(self):
        recorder = patch.object(presence, '_record_status')
        recorder.start(); self.addCleanup(recorder.stop)

    def test_registration_preserves_config_and_deduplicates_addresses(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'gemma.ini'
            path.write_text('[tts]\nvoice=bf_emma\n')
            with patch.dict(os.environ,GEMMA_CONFIG=str(path)), patch.object(helper_config,'ROOT',Path(temp)):
                gemma_config.load.cache_clear()
                row={'id':str(uuid4()),'address':'owner@peer.invalid','project':'/a project','label':'Test peer'}
                helper_config.save({'client_id':str(uuid4()),'client_address':'owner@self.invalid'},[row])
                helper_config.save(peers=[dict(row,id=str(uuid4()))])
                self.assertEqual(len(helper_config.directory()),1)
                self.assertEqual(gemma_config.setting('tts','voice'),'bf_emma')
                original=path.read_bytes()
                with self.assertRaises(ValueError):
                    helper_config.save(peers=[dict(row,address='host;command')])
                self.assertEqual(path.read_bytes(),original)
            gemma_config.load.cache_clear()

    def test_offline_peers_remain_saved_without_blocking_status_request(self):
        peers=[{'id':'one'},{'id':'two'}]
        with patch.object(presence,'directory',return_value=peers), \
             patch.object(presence,'local_status',return_value={'available':True,'ready':False}), \
             patch.object(presence,'probe',side_effect=lambda row,**kwargs:dict(row,available=row['id']=='one',ready=True)):
            presence._refresh()
            self.assertEqual(len(presence.snapshot()['servers']),3)
            self.assertEqual(presence.snapshot()['unavailable'],1)
            with patch.object(presence,'probe',return_value={'available':False}):
                presence._refresh()
                self.assertEqual(len(presence.snapshot()['servers']),3)
                self.assertEqual(presence.snapshot()['unavailable'],2)
        with patch.object(presence,'_updated',0), patch.object(presence,'_running',True):
            began=time.perf_counter();self.assertTrue(presence.snapshot()['checking'])
            self.assertLess(time.perf_counter()-began,.1)

    def test_address_only_peer_is_pending_not_model_ready(self):
        _,row=helper_config.peer({'id':str(uuid4()),'address':'owner@pending.invalid','label':'Pending'})
        row['id']='pending'
        self.assertEqual(row['project'],'')
        with patch.object(presence.subprocess,'run') as run:
            run.return_value.returncode=0;run.return_value.stdout=''
            result=presence.probe(row)
            self.assertTrue(result['available'])
            self.assertTrue(result['setup_pending'])
            self.assertFalse(result['ready'])
            self.assertEqual(run.call_args.args[0][-1],'/usr/bin/true')

    def test_probe_never_prompts_or_disables_host_verification(self):
        row={'id':'one','address':'owner@peer.invalid','project':'/a project','label':'Peer'}
        with patch.object(presence.subprocess,'run') as run:
            run.return_value.returncode=0
            run.return_value.stdout=json.dumps({'available':True,'ready':False,
                                               'model':'test.gguf','context':8192})
            self.assertTrue(presence.probe(row)['available'])
            args=run.call_args.args[0]
            self.assertIn('BatchMode=yes',args)
            self.assertIn('StrictHostKeyChecking=yes',args)
            self.assertEqual(run.call_args.kwargs['timeout'],5)
        from web.app import app
        with patch.object(presence,'snapshot',return_value={'servers':[],'checking':False}):
            self.assertEqual(app.test_client().get('/api/helper/servers').status_code,200)
