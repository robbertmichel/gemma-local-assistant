"""SDK-only diagnostic process; no app or controller dependencies."""
import math
from inference_backends import litert_http as server
from inference_backends.litert_protocol import wire_messages,stub
from inference_backends.litert_requests import chat
_budget=server.budget_request
_stream=server.stream

def budget_request(lm,engine,state,path,payload):
    if path not in ('/tokenize','/apply-template'):
        raise ValueError('Unknown diagnostic endpoint')
    if path=='/tokenize':
        value=dict(payload)
        if value.pop('add_special',None) is not True:
            raise ValueError('Declared diagnostic tokenization required')
        return _budget(lm,engine,state,path,value)
    chat(payload)
    history=wire_messages(payload['messages'])
    if (not history or history[-1].get('role')!='user'
            or type(history[-1].get('content')) is not str):
        raise ValueError('Text diagnostic requires final user text')
    if not state.lock.acquire(timeout=2):raise RuntimeError('Model busy')
    try:
        with engine.create_conversation(messages=history[:-1],
                tools=[stub(lm,item) for item in payload.get('tools',[])],
                automatic_tool_calling=False,max_output_tokens=1,
                thinking_config=lm.ThinkingConfig(enable_thinking=
                    payload.get('chat_template_kwargs',{}).get('enable_thinking',False))) as conversation:
            prompt=conversation.render_message_to_string(history[-1])
        if type(prompt) is not str or not all(message['content'] in prompt
                for message in history if type(message.get('content')) is str):
            raise RuntimeError('Incomplete diagnostic template')
        return {'prompt':prompt}
    finally:state.lock.release()


def stream(lm,engine,payload,state,cancelled,active):
    source=_stream(lm,engine,payload,state,cancelled,active)
    try:
        for frame in source:
            if any(choice.get('finish_reason') for choice in frame.get('choices',[])):
                info=active['conversation'].get_benchmark_info()
                names=('last_prefill_token_count','last_decode_token_count',
                       'last_prefill_tokens_per_second','last_decode_tokens_per_second')
                data={name:getattr(info,name,None) for name in names}
                for name,value in data.items():
                    if value is None:continue
                    if (type(value) not in (int,float) or not math.isfinite(value) or value<0
                            or name.endswith('_count') and type(value) is not int):
                        raise ValueError('Invalid SDK benchmark counter')
                frame=dict(frame,metrics=dict(litert_benchmark=data,
                    speculative_token_counters_available=False))
            yield frame
    finally:source.close()



def main():
    from unittest.mock import patch
    with patch.multiple(server,budget_request=budget_request,stream=stream):server.main()


if __name__=='__main__':main()
