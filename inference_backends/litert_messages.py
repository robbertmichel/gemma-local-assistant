"""Synthetic SDK bridge: validate host tool IDs, then emit typed tool responses."""

import json

from model_messages import messages_for_api


def sdk_messages(history: list[dict]) -> list[dict]:
    result=[];names={}
    for message in messages_for_api(history):
        for call in message.get('tool_calls',[]):names[call['id']]=call['function']['name']
        if message['role']=='tool':
            identifier=message['tool_call_id'];content=message['content']
            try:response=json.loads(content)
            except (ValueError,TypeError):response=content
            result.append({'role':'tool','content':[{'type':'tool_response',
                           'name':names[identifier],'response':response}]})
        else:result.append(message)
    return result
