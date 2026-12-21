"""Experimental OpenAI wire adapter; tools remain owned by the application."""

import base64
import json
import threading
from uuid import uuid4

from benchmarks.litert_messages import sdk_messages
from benchmarks.litert_qualification import stub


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


def stream(lm,engine,payload,state,cancelled,active):
    history=wire_messages(payload['messages'])
    if not history:raise ValueError('Messages must not be empty')
    while not state.lock.acquire(timeout=.05):
        if cancelled.is_set():raise InterruptedError('Caller stopped')
    try:
        state.busy=True;state.fragments=0
        with engine.create_conversation(messages=history[:-1],
                tools=[stub(lm,item) for item in payload.get('tools',[])],automatic_tool_calling=False,
                sampler_config=lm.SamplerConfig(temperature=payload.get('temperature',1),top_k=64,top_p=.95,seed=42),
                thinking_config=lm.ThinkingConfig(enable_thinking=bool(payload.get('chat_template_kwargs',{}).get('enable_thinking'))),
                max_output_tokens=min(int(payload.get('max_tokens',512)),12288)) as conversation:
            active['conversation']=conversation
            if cancelled.is_set():raise InterruptedError('Caller stopped')
            for chunk in conversation.send_message_stream(history[-1]):
                if cancelled.is_set():conversation.cancel_process();raise InterruptedError('Caller stopped')
                delta={};text=str(chunk)
                if text:delta['content']=text
                thought=''.join(chunk.channels.values())
                if thought:delta['reasoning_content']=thought
                if chunk.tool_calls:
                    delta['tool_calls']=[{'index':index,'id':call.id or 'sdk_'+uuid4().hex,'type':'function',
                        'function':{'name':call.name,'arguments':json.dumps(call.arguments)}}
                        for index,call in enumerate(chunk.tool_calls)]
                if delta:state.fragments+=1
                finish='length' if chunk.finish_reason=='max_tokens' else chunk.finish_reason
                yield {'choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
    finally:
        active.pop('conversation',None);state.busy=False;state.lock.release()
