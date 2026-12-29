"""Experimental OpenAI wire adapter; tools remain owned by the application."""

import base64
import json
import threading
from uuid import uuid4

from inference_backends.litert_messages import sdk_messages
from inference_backends.litert_requests import DEFAULT_OUTPUT_TOKENS
def stub(lm, definition):
    class HostOwnedTool(lm.Tool):
        def get_tool_description(self):
            return definition
        def execute(self, parameters):
            raise RuntimeError('Automatic SDK tool execution is forbidden')
    return HostOwnedTool()


def wire_messages(history: list[dict]) -> list[dict]:
    result=sdk_messages(history)
    for message in result:
        if not isinstance(message['content'],list):continue
        content=[]
        for item in message['content']:
            if item.get('type')=='image_url':
                url=item.get('image_url',{}).get('url','')
                if not isinstance(url,str) or not url.startswith('data:image/') or ';base64,' not in url:
                    raise ValueError('Only inline image data is supported')
                blob=url.split(';base64,',1)[1];base64.b64decode(blob,validate=True)
                content.append({'type':'image','blob':blob})
            elif item.get('type')=='image':
                if 'path' in item or 'blob' not in item:raise ValueError('Image file paths are not accepted')
                base64.b64decode(item['blob'],validate=True);content.append(item.copy())
            else:content.append(item)
        message['content']=content
    return result


class State:
    def __init__(self):
        self.lock=threading.Lock();self.busy=False;self.fragments=0

    def slots(self):
        return [{'id':0,'is_processing':self.busy,'n_decoded':self.fragments,
                 'n_prompt_tokens':0,'decoded_unit':'stream_fragments'}]


def completion_reason(conversation, reason, limit):
    if reason is None:
        return None
    if reason == 'max_tokens':
        return 'length'  # SDK context-window exhaustion.
    if reason != 'stop':
        raise RuntimeError('Unexpected SDK completion reason')
    # SDK stop includes max_output_tokens exhaustion; it is not OpenAI stop.
    count = conversation.get_benchmark_info().last_decode_token_count
    if type(count) is not int or count <= 0:
        raise RuntimeError('Missing SDK decoded-token accounting')
    return 'length' if count >= limit else 'stop'


def stream(lm,engine,payload,state,cancelled,active):
    from inference_backends import litert_constraints as constraints
    definition=constraints.schema(payload['response_format']) if 'response_format' in payload else None
    conversation_options,send_options=constraints.options(lm,definition)
    history=wire_messages(payload['messages'])
    if payload.get('tools'):
        from tool_fidelity import messages_with_fidelity
        history=messages_with_fidelity(history)
    if not history:raise ValueError('Messages must not be empty')
    while not state.lock.acquire(timeout=.05):
        if cancelled.is_set():raise InterruptedError('Caller stopped')
    try:
        state.busy=True;state.fragments=0
        structured_text=''
        with engine.create_conversation(messages=history[:-1],
                tools=[stub(lm,item) for item in payload.get('tools',[])],automatic_tool_calling=False,
                sampler_config=lm.SamplerConfig(temperature=payload.get('temperature',1),top_k=64,top_p=.95,seed=42),
                thinking_config=lm.ThinkingConfig(enable_thinking=bool(payload.get('chat_template_kwargs',{}).get('enable_thinking'))),
                max_output_tokens=min(int(payload.get('max_tokens',DEFAULT_OUTPUT_TOKENS)),12288),
                **conversation_options) as conversation:
            active['conversation']=conversation
            if cancelled.is_set():raise InterruptedError('Caller stopped')
            for chunk in conversation.send_message_stream(history[-1],**send_options):
                if cancelled.is_set():conversation.cancel_process();raise InterruptedError('Caller stopped')
                delta={};text=str(chunk)
                if text:delta['content']=text
                if definition is not None:
                    structured_text+=text
                    if len(structured_text.encode('utf-8'))>65536:
                        conversation.cancel_process()
                        raise ValueError('Structured response exceeds 64 KiB')
                thought=''.join(chunk.channels.values())
                if thought:delta['reasoning_content']=thought
                if chunk.tool_calls:
                    delta['tool_calls']=[{'index':index,'id':call.id or 'sdk_'+uuid4().hex,'type':'function',
                        'function':{'name':call.name,'arguments':json.dumps(call.arguments)}}
                        for index,call in enumerate(chunk.tool_calls)]
                if delta:state.fragments+=1
                finish=completion_reason(conversation,chunk.finish_reason,
                                         min(int(payload.get('max_tokens',DEFAULT_OUTPUT_TOKENS)),12288))
                if finish=='stop' and definition is not None:
                    constraints.validate_result(structured_text,definition)
                frame={'choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                if finish:
                    info=conversation.get_benchmark_info()
                    count,prefill=info.last_decode_token_count,info.last_prefill_token_count
                    if all(type(value) is int and value>=0 for value in (count,prefill)):
                        frame['usage']={'completion_tokens':count,'prompt_tokens':prefill,
                                        'total_tokens':count+prefill}
                yield frame
    finally:
        active.pop('conversation',None);state.busy=False;state.lock.release()


def budget_request(lm, engine, state, path, payload):
    """Use the SDK's own template/tokenizer for the read-only helper contract."""
    if type(payload) is not dict:
        raise ValueError('Expected an object')
    if path == '/tokenize':
        if (set(payload) != {'content', 'parse_special'} or payload['parse_special'] is not True
                or type(payload['content']) is not str or len(payload['content']) > 262144):
            raise ValueError('Invalid tokenization request')
    else:
        if set(payload) != {'messages', 'chat_template_kwargs'}:
            raise ValueError('Invalid template request')
        history = payload['messages']
        if (payload['chat_template_kwargs'] != {'enable_thinking': False}
                or type(payload['chat_template_kwargs'].get('enable_thinking')) is not bool
                or type(history) is not list or len(history) != 2):
            raise ValueError('Helper requires thinking-off system/user text')
        for message, role in zip(history, ('system', 'user')):
            if (type(message) is not dict or set(message) != {'role', 'content'}
                    or message['role'] != role or type(message['content']) is not str
                    or not 0 < len(message['content']) <= 16000):
                raise ValueError('Invalid helper message')
    if not state.lock.acquire(timeout=2):
        raise RuntimeError('Model is busy; retry when idle')
    try:
        if path == '/tokenize':
            return {'tokens': engine.tokenize(payload['content'])}
        with engine.create_conversation(messages=history[:-1], automatic_tool_calling=False,
                thinking_config=lm.ThinkingConfig(enable_thinking=False), max_output_tokens=1) as conversation:
            prompt = conversation.render_message_to_string(history[-1])
        if type(prompt) is not str or not all(message['content'] in prompt for message in history):
            raise RuntimeError('SDK template did not include complete helper context')
        return {'prompt': prompt}
    finally:
        state.lock.release()
