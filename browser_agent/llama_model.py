"""Use a local llama-server for Stagehand and agent decisions."""

import json
import os

import httpx
from stagehand import LLMMessageGenerateResult, LLMStructuredGenerateResult


from model_profiles import MEDIUM, SMALL, active_profile


HOST = os.getenv("LLAMA_SERVER_URL", "http://127.0.0.1:18082").rstrip("/")
MODEL = os.getenv("LLAMA_MODEL", active_profile().target.stem)


async def chat(messages, schema=None, temperature=0):
    payload = {
        "model": MODEL, "messages": messages, "stream": False,
        "temperature": temperature, "max_tokens": 768,
    }
    if MODEL in {SMALL.target.stem, MEDIUM.target.stem}:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    if schema is not None:
        payload["response_format"] = {"type": "json_schema", "schema": schema}
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(f"{HOST}/v1/chat/completions", json=payload)
        response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


async def stagehand_generate(params):
    """Adapt Stagehand's model request to llama-server chat completions."""
    messages = []
    if params.system_prompt:
        messages.append({"role": "system", "content": params.system_prompt})
    for message in params.messages:
        blocks = message.content if isinstance(message.content, list) else [message.content]
        content = []
        for block in blocks:
            value = block.root
            if value.type == "text":
                content.append({"type": "text", "text": value.text})
            else:
                content.append({"type": "image_url", "image_url": {
                    "url": f"data:{value.mime_type};base64,{value.data}"
                }})
        messages.append({"role": message.role.value, "content": content})

    schema = None
    if params.response_format and params.response_format.type == "json_schema":
        schema = params.response_format.schema_.model_dump(by_alias=True, exclude_none=True)
    content = await chat(messages, schema=schema, temperature=params.temperature or 0)
    common = {"role": "assistant", "content": {"type": "text", "text": content}}
    if schema is not None:
        return LLMStructuredGenerateResult(
            **common, output_format="json_schema", structured_content=json.loads(content)
        )
    return LLMMessageGenerateResult(**common, output_format="text")
