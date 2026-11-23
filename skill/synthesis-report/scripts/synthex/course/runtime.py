"""Local Windows/OpenAI integration; upstream SynthEx is not modified."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import Field
from synthex.artifacts import ArtifactReference, ArtifactStore
from synthex.config import LLMConfig, ManuscriptConfig
from synthex.llm import LLMRequest, LLMResponse, LLMUsage, ToolCall


def clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k != 'encrypted_content'}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        secret = os.environ.get('OPENAI_API_KEY')
        if secret:
            value = value.replace(secret, '[REDACTED]')
        return re.sub(r'sk-[A-Za-z0-9_-]{15,}', '[REDACTED]', value)
    return value


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(clean(value), ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


class PortableArtifactStore(ArtifactStore):
    """Hash the exact UTF-8 bytes written, without Windows CRLF translation."""

    def write_checkpoint(self, name, payload, parent_sha256=None):
        filename = f'{name}.json'
        path = self.root / filename
        data = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
        digest = hashlib.sha256(data).hexdigest()
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError(f'immutable checkpoint {filename} already exists with different content')
        else:
            with path.open('xb') as stream:
                stream.write(data)
        return ArtifactReference(path=filename, sha256=digest, parent_sha256=parent_sha256)


def enable_windows_checkpoints() -> None:
    import synthex.pipeline
    synthex.pipeline.ArtifactStore = PortableArtifactStore


class OpenAILLMConfig(LLMConfig):
    provider: Literal['openai'] = 'openai'
    model: str = 'gpt-6.1-sol'


class OpenAIConfig(ManuscriptConfig):
    llm: OpenAILLMConfig = Field(default_factory=OpenAILLMConfig)


class OpenAIClient:
    """Responses adapter with bounded calls and preserved Editor tool history."""

    def __init__(self, model: str, output: Path, *, max_calls=20,
                 timeout=120, max_output_tokens=8192, sdk=None):
        if sdk is None:
            from openai import AsyncOpenAI
            sdk = AsyncOpenAI(base_url='https://api.openai.com/v1',
                              timeout=timeout, max_retries=0)
        self.sdk = sdk
        self.model = model
        self.output = output
        self.max_calls = max_calls
        self.max_output_tokens = max_output_tokens
        self.calls = 0
        self.stop_reason = None
        self.error_category = None
        self.outputs = {}

    def payload(self, request: LLMRequest) -> dict:
        items = []
        for msg in request.messages:
            if msg.role == 'tool':
                items.append({'type': 'function_call_output', 'call_id': msg.tool_call_id,
                              'output': msg.content})
            elif msg.role == 'assistant' and msg.model_dump_json() in self.outputs:
                items.extend(self.outputs[msg.model_dump_json()])
            else:
                if msg.content:
                    items.append({'role': msg.role, 'content': msg.content})
                for call in msg.tool_calls:
                    items.append({'type': 'function_call', 'call_id': call.id, 'name': call.name,
                                  'arguments': json.dumps(call.arguments)})
        system = request.system
        payload = {'model': self.model, 'input': items, 'store': False,
                   'max_output_tokens': self.max_output_tokens}
        reasoning_model = self.model.startswith(('gpt-5', 'gpt-6', 'o1', 'o3', 'o4'))
        if reasoning_model:
            effort = request.thinking_level or 'low'
            payload['reasoning'] = {'effort': 'low' if effort == 'minimal' else effort}
            payload['include'] = ['reasoning.encrypted_content']
        else:
            payload['temperature'] = request.temperature
        if request.response_schema is not None:
            # RouteBuilder's open-ended operation dictionaries cannot use a closed strict schema.
            # JSON mode plus SynthEx/Pydantic validation preserves the original operation schema.
            system += '\nReturn only a JSON object conforming to this schema:\n'
            system += json.dumps(request.response_schema)
            # Responses JSON mode checks input messages, not just `instructions`.
            items.insert(0, {'role': 'developer', 'content': 'Return only a valid JSON object.'})
            payload['text'] = {'format': {'type': 'json_object'}}
        payload['instructions'] = system
        if request.tools:
            payload['tools'] = [
                {'type': 'function', 'name': t.name, 'description': t.description,
                 'parameters': t.parameters, 'strict': False} for t in request.tools
            ]
            payload['parallel_tool_calls'] = False
        return payload

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if self.stop_reason:
            raise RuntimeError(self.stop_reason)
        if self.calls >= self.max_calls:
            self.error_category = 'budget_limit'
            self.stop_reason = f'OpenAI call limit reached ({self.max_calls})'
            raise RuntimeError(self.stop_reason)
        self.calls += 1
        payload = self.payload(request)
        prefix = self.output / 'api' / f'call-{self.calls:03d}'
        write_json(prefix.with_suffix('.request.json'), payload)
        started = time.monotonic()
        try:
            raw = await self.sdk.responses.create(**payload)
        except Exception as exc:
            self.error_category = 'api_or_connection_error'
            self.stop_reason = clean(f'{type(exc).__name__}: {exc}')
            write_json(prefix.with_suffix('.error.json'), {
                'category': self.error_category, 'message': self.stop_reason,
                'elapsed_seconds': time.monotonic() - started})
            raise RuntimeError(self.stop_reason) from None
        data = raw.model_dump(mode='json')
        write_json(prefix.with_suffix('.response.json'), data)
        if data.get('status') != 'completed':
            self.error_category = 'incomplete_api_response'
            self.stop_reason = f'OpenAI response {data.get("status")}: {data.get("incomplete_details")}'
            raise RuntimeError(self.stop_reason)
        texts, calls = [], []
        allowed = {tool.name for tool in request.tools}
        for item in data.get('output', []):
            if item['type'] == 'message':
                for part in item.get('content', []):
                    if part['type'] == 'refusal':
                        self.error_category = 'api_refusal'
                        self.stop_reason = clean('OpenAI refusal: ' + part.get('refusal', ''))
                        raise RuntimeError(self.stop_reason)
                    if part['type'] == 'output_text':
                        texts.append(part['text'])
            elif item['type'] == 'function_call':
                if item['name'] not in allowed:
                    raise ValueError('Model returned an undeclared tool: ' + item['name'])
                arguments = json.loads(item['arguments'])
                if not isinstance(arguments, dict):
                    raise ValueError('Function arguments must be a JSON object')
                calls.append(ToolCall(id=item['call_id'], name=item['name'], arguments=arguments))
        usage = data.get('usage') or {}
        response = LLMResponse(
            text=''.join(texts), tool_calls=tuple(calls), model=data.get('model', self.model),
            usage=LLMUsage(input_tokens=usage.get('input_tokens'),
                           output_tokens=usage.get('output_tokens'),
                           total_tokens=usage.get('total_tokens'),
                           cached_input_tokens=(usage.get('input_tokens_details') or {}).get('cached_tokens'),
                           thought_tokens=(usage.get('output_tokens_details') or {}).get('reasoning_tokens')))
        if not response.text and not calls:
            raise ValueError('OpenAI returned neither text nor function calls')
        from synthex.llm import Message
        assistant = Message(role='assistant', content=response.text, tool_calls=response.tool_calls)
        self.outputs[assistant.model_dump_json()] = data.get('output', [])
        return response

    async def close(self):
        await self.sdk.close()
