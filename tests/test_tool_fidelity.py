"""Source-preserving, backend-independent tool instruction preparation."""

import copy
from unittest import TestCase
from tool_fidelity import INSTRUCTIONS, messages_with_fidelity


class ToolFidelityTest(TestCase):
    def test_existing_system_policy_and_nested_source_are_preserved(self):
        source=[{'role':'system','content':'Keep existing permissions.'},
            {'role':'user','content':[{'type':'text','text':'Quote "x". Path C:\\r.txt.\n'}]}]
        before=copy.deepcopy(source);value=messages_with_fidelity(source)
        self.assertEqual(value[0]['content'],'Keep existing permissions.\n\n'+INSTRUCTIONS)
        self.assertEqual(source,before);self.assertEqual(value[1],before[1])
        value[1]['content'][0]['text']='changed'
        self.assertEqual(source,before)

    def test_repeated_application_is_idempotent_and_empty_history_is_independent(self):
        for history in ([],[{'role':'user','content':'Nora paid 17.'}],
                        [{'role':'system','content':INSTRUCTIONS}]):
            before=copy.deepcopy(history);once=messages_with_fidelity(history)
            self.assertEqual(messages_with_fidelity(once),once)
            self.assertEqual(history,before)
            self.assertEqual(once[0]['role'],'system')
            self.assertIn(INSTRUCTIONS,once[0]['content'])

    def test_native_client_adds_guidance_only_for_tool_requests(self):
        from contextlib import nullcontext
        import io
        from unittest.mock import patch
        import local_gemma as gemma
        payload={'choices':[{'message':{'content':'ready'},'finish_reason':'stop'}]}
        import json
        for tools in (None,[{'type':'function','function':{'name':'synthetic'}}]):
            with patch.object(gemma,'ensure_server'), \
                 patch.object(gemma,'exclusive_model_runtime',lambda **_:nullcontext()), \
                 patch.object(gemma,'_request',return_value=io.BytesIO(json.dumps(payload).encode())) as request:
                gemma._chat('test',[{'role':'user','content':'copy'}],tools=tools)
                messages=request.call_args.args[1]['messages']
                self.assertEqual(INSTRUCTIONS in str(messages),bool(tools))

    def test_sdk_uses_the_same_rule_for_declared_tools(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from inference_backends.litert_protocol import State,stream
        from tests.test_litert_qualification import Chunk
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kw:kw,ThinkingConfig=lambda **kw:kw)
        engine=MagicMock();conversation=engine.create_conversation.return_value.__enter__.return_value
        conversation.send_message_stream.return_value=[Chunk('ready'),Chunk(finish_reason='max_tokens')]
        list(stream(lm,engine,{'messages':[{'role':'user','content':'copy'}],
            'tools':[{'type':'function','function':{'name':'synthetic'}}]},State(),threading.Event(),{}))
        self.assertIn(INSTRUCTIONS,str(engine.create_conversation.call_args.kwargs['messages']))
