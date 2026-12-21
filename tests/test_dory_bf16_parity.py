"""Tokenizer IDs must match; an older embedded template needs an explicit override."""

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from benchmarks.dory_bf16_parity import tokenizer_parity


class TokenizerParityTest(unittest.TestCase):
    def test_padding_id_and_template_change_are_distinguished_from_weight_parity(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            (path/'tokenizer.json').write_text(json.dumps({'model':{'vocab':{'eos':0,'bos':1}}}))
            (path/'tokenizer_config.json').write_text(json.dumps({'eos_token':'eos','bos_token':'bos',
                'pad_token':{'content':'eos'}}))
            (path/'chat_template.jinja').write_text('official template')
            fields={'tokenizer.ggml.tokens':['eos','bos'],'tokenizer.ggml.eos_token_id':0,
                'tokenizer.ggml.bos_token_id':1,'tokenizer.ggml.padding_token_id':0,
                'tokenizer.chat_template':'older template'}
            def field(name):
                return SimpleNamespace(contents=lambda:fields[name]) if name in fields else None
            reader=SimpleNamespace(get_field=field)
            result=tokenizer_parity(reader,path)
            self.assertTrue(result['vocabulary_and_special_ids_match'])
            self.assertTrue(result['requires_official_template_override'])
            fields['tokenizer.ggml.padding_token_id']=1
            with self.assertRaisesRegex(ValueError,'pad'):tokenizer_parity(reader,path)
            fields['tokenizer.ggml.padding_token_id']=0;fields['tokenizer.ggml.tokens'][1]='wrong'
            with self.assertRaisesRegex(ValueError,'vocabulary'):tokenizer_parity(reader,path)
