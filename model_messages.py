"""Translate chat messages without changing tool-result identity or model roles."""

import base64
import json


def tool_result(item,pending):
    name=item.get('tool_name') or item.get('name') or ''
    identifier=item.get('tool_call_id')
    if identifier is not None:
        if not isinstance(identifier,str) or not identifier:
            raise ValueError('Tool call ID must be a nonempty string')
        matches=[key for key,ids in pending.items() if identifier in ids]
        if len(matches)!=1 or (name and name!=matches[0]):
            raise ValueError('Unknown, consumed or mismatched tool call ID')
        pending[matches[0]].remove(identifier)
    else:
        ids=pending.get(name,[])
        if not ids:raise ValueError(f'Missing tool call ID for {name}')
        identifier=ids.pop(0)
    return {'role':'tool','tool_call_id':identifier,'content':item.get('content') or ''}


def messages_for_api(messages):
    items=[item if isinstance(item,dict) else item.model_dump(exclude_none=True) for item in messages]
    last_user=max((i for i,item in enumerate(items) if item['role']=='user'),default=-1)
    output=[];pending={};order={};responses=[];next_order=0
    def finish_results():
        if not responses:return
        if any(pending.values()):
            raise ValueError('Missing tool results before model continuation')
        # Gemma renders function names, not call IDs: keep results in request order.
        output.extend(sorted(responses,key=lambda row:order[row['tool_call_id']]))
        responses.clear()
    for position,item in enumerate(items):
        role=item['role']
        if role=='tool':
            responses.append(tool_result(item,pending));continue
        finish_results()
        message={'role':role,'content':item.get('content') or ''}
        if item.get('images'):
            content=[]
            for image in item['images']:
                url='data:image/png;base64,'+base64.b64encode(image).decode('ascii') if isinstance(image,bytes) else image
                content.append({'type':'image_url','image_url':{'url':url}})
            # Keep image order; native Gemma guidance places images before the prompt.
            content.append({'type':'text','text':message['content']})
            message['content']=content
        if item.get('tool_calls'):
            calls=[]
            for index,call in enumerate(item['tool_calls']):
                function=call['function']
                identifier=call.get('id')
                if identifier is None or identifier=='':identifier=f'call_{len(output)}_{index}'
                if not isinstance(identifier,str):raise ValueError('Tool call ID must be a string')
                if any(identifier in ids for ids in pending.values()):
                    raise ValueError('Duplicate pending tool call ID')
                pending.setdefault(function['name'],[]).append(identifier)
                order[identifier]=next_order;next_order+=1
                arguments=function.get('arguments') or {}
                calls.append({'id':identifier,'type':'function','function':{
                    'name':function['name'],'arguments':arguments if isinstance(arguments,str) else json.dumps(arguments)}})
            message['tool_calls']=calls
            # Only the unfinished agentic turn retains reasoning; never an older user turn.
            thought=item.get('reasoning_content') or item.get('reasoning') or item.get('thinking')
            if position>last_user and isinstance(thought,str) and thought:
                message['reasoning_content']=thought
        output.append(message)
    finish_results()
    return output


def has_images(messages):
    return any(isinstance(message.get('content'),list) and any(
        isinstance(part,dict) and part.get('type')=='image_url'
        for part in message['content']) for message in messages)
