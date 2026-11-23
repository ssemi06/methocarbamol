"""SynthEx language-model contract through the official Codex Python SDK."""
from __future__ import annotations

import asyncio
import json
import os
import time
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import Field
from synthex.config import LLMConfig, ManuscriptConfig
from synthex.llm import LLMRequest, LLMResponse, LLMUsage, ToolCall
from runtime import clean, write_json


class CodexLLMConfig(LLMConfig):
    provider: Literal['codex_chatgpt'] = 'codex_chatgpt'
    model: str = 'gpt-6.1-sol'


class CodexConfig(ManuscriptConfig):
    llm: CodexLLMConfig = Field(default_factory=CodexLLMConfig)


def sdk_settings(workspace):
    from openai_codex import CodexConfig as SDKConfig
    overrides = [
        'forced_login_method="chatgpt"', 'web_search="disabled"',
        'features.shell_tool=false', 'features.unified_exec=false',
        'features.apply_patch_freeform=false', 'features.apps=false',
        'features.multi_agent=false', 'features.memory_tool=false',
        'features.skip_host_skill_discovery=true', 'project_doc_max_bytes=0',
    ]
    # Disable configured connectors for this private inference process only.
    codex_dir = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    user_config = codex_dir / 'config.toml'
    if user_config.exists():
        settings = tomllib.loads(user_config.read_text(encoding='utf-8'))
        for name in settings.get('mcp_servers', {}):
            overrides.append(f'mcp_servers.{json.dumps(name)}.enabled=false')
    return SDKConfig(cwd=str(workspace), config_overrides=tuple(overrides),
                     env={name: '' for name in ('OPENAI_API_KEY', 'CODEX_API_KEY',
                                               'CODEX_ACCESS_TOKEN', 'OPENAI_BASE_URL')},
                     client_name='synthex_course', client_title='SynthEx course')


class CodexClient:
    def __init__(self, model, output, *, max_calls=20, timeout=120, sdk=None):
        self.model, self.output = model, Path(output)
        self.max_calls, self.timeout = max_calls, timeout
        self.calls = 0
        self.stop_reason = self.error_category = None
        self.sdk = sdk
        self.initialized = False

    async def start(self):
        if self.initialized:
            return
        if self.sdk is None:
            from openai_codex import AsyncCodex
            self.sdk = AsyncCodex(sdk_settings(self.output))
        await self.sdk.__aenter__()
        try:
            account = (await self.sdk.account()).account
            kind = account.model_dump().get('type') if account else None
            if kind != 'chatgpt':
                raise RuntimeError('Codex ChatGPT login required. Run: codex login')
            models = await self.sdk.models()
            if self.model not in {m.model for m in models.data}:
                raise RuntimeError(f'Model {self.model} is not listed for this Codex account')
            self.initialized = True
        except BaseException:
            await self.sdk.close()
            raise

    @staticmethod
    def schema(request):
        props = {'text': {'type': 'string'}}
        if request.tools:
            props['tool_calls'] = {
                'type': 'array', 'maxItems': 1,
                'items': {'type': 'object', 'additionalProperties': False,
                          'properties': {'name': {'type': 'string', 'enum': [t.name for t in request.tools]},
                                         'arguments_json': {'type': 'string'}},
                          'required': ['name', 'arguments_json']}}
        return {'type': 'object', 'properties': props, 'required': list(props),
                'additionalProperties': False}

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if self.stop_reason:
            raise RuntimeError(self.stop_reason)
        if self.calls >= self.max_calls:
            self.error_category = 'budget_limit'
            self.stop_reason = f'Codex call limit reached ({self.max_calls})'
            raise RuntimeError(self.stop_reason)
        await self.start()
        from openai_codex import ApprovalMode, ExternalMessage, Sandbox
        self.calls += 1
        prefix = self.output / 'codex' / f'call-{self.calls:03d}'
        write_json(prefix.with_suffix('.request.json'), {
            'authentication': 'chatgpt', 'model': self.model,
            'request': request.model_dump(mode='json'), 'transport': 'codex_sdk'})
        instructions = (
            'Act only as the language-model backend for SynthEx. Respond to the supplied request. '
            'Do not inspect files, run shell commands, browse, or call Codex built-in tools. '
            'The Python application owns all graph editing and tool execution. '
            'Return only the output-schema envelope. Put your exact response to the SynthEx '
            'system instructions in the text string, retaining required JSON or tagged formats. '
            'If a response_schema is supplied, text must contain JSON matching that schema. '
            'For supplied SynthEx tools, choose at most one tool by returning tool_calls with its '
            'name and a valid JSON object encoded in arguments_json; Python will execute it and '
            'return its result in a later request. Never simulate a tool result. '
            'For a tool choice, text may be empty. If no tool is chosen, tool_calls is empty. '
            'Use no external services or data beyond the supplied request.'
        )
        payload = {'messages': [m.model_dump(mode='json') for m in request.messages],
                   'response_schema': request.response_schema,
                   'tools': [t.model_dump(mode='json') for t in request.tools]}
        handle = None
        started = time.monotonic()
        try:
            thread = await self.sdk.thread_start(
                model=self.model, model_provider='openai', cwd=str(self.output), ephemeral=True,
                sandbox=Sandbox.read_only, approval_mode=ApprovalMode.deny_all,
                base_instructions=request.system, developer_instructions=instructions)
            effort = request.thinking_level or 'low'
            handle = await thread.turn(
                ExternalMessage(tool_name='synthex', content=json.dumps(payload)),
                effort='low' if effort == 'minimal' else effort,
                output_schema=self.schema(request), turn_service_tier='default')
            result = await asyncio.wait_for(handle.run(), timeout=self.timeout)
            usage = result.usage.last.model_dump(mode='json') if result.usage else {}
            status = getattr(result.status, 'value', result.status)
            # Retain final output and observable metadata, not internal reasoning text.
            record = {'authentication': 'chatgpt', 'model_requested': self.model,
                      'model_response_identifier': None, 'thread_id': thread.id,
                      'turn_id': result.id, 'status': status,
                      'final_response': result.final_response, 'usage': usage,
                      'duration_seconds': time.monotonic() - started,
                      'error': result.error.model_dump(mode='json') if result.error else None,
                      'item_types': [getattr(getattr(i, 'root', i), 'type', None) for i in result.items]}
            write_json(prefix.with_suffix('.response.json'), record)
            if status != 'completed' or not result.final_response:
                raise RuntimeError(f'Codex turn {status}: {record["error"]}')
            if any(t in ('commandExecution', 'fileChange', 'mcpToolCall', 'webSearch')
                   for t in record['item_types']):
                raise RuntimeError('Unexpected built-in tool use during model-only inference')
            envelope = json.loads(result.final_response)
            text = envelope.get('text')
            if not isinstance(text, str):
                raise ValueError('Codex reply text must be a string')
            tool_calls = []
            allowed = {t.name for t in request.tools}
            for index, call in enumerate(envelope.get('tool_calls', [])):
                if call['name'] not in allowed:
                    raise ValueError('Undeclared SynthEx tool: ' + call['name'])
                arguments = json.loads(call['arguments_json'])
                if not isinstance(arguments, dict):
                    raise ValueError('SynthEx tool arguments must be an object')
                tool_calls.append(ToolCall(id=f'codex-{self.calls}-{index}',
                                           name=call['name'], arguments=arguments))
            if not text and not tool_calls:
                raise ValueError('Empty Codex response')
            return LLMResponse(text=text, tool_calls=tuple(tool_calls), model=self.model,
                usage=LLMUsage(input_tokens=usage.get('input_tokens'),
                               output_tokens=usage.get('output_tokens'),
                               total_tokens=usage.get('total_tokens'),
                               cached_input_tokens=usage.get('cached_input_tokens'),
                               thought_tokens=usage.get('reasoning_output_tokens')))
        except BaseException as exc:
            if isinstance(exc, (asyncio.CancelledError, TimeoutError)) and handle is not None:
                try:
                    await asyncio.wait_for(asyncio.shield(handle.interrupt()), timeout=10)
                except Exception:
                    pass
            self.error_category = 'codex_runtime_error'
            self.stop_reason = clean(f'{type(exc).__name__}: {exc}')
            write_json(prefix.with_suffix('.error.json'), {'message': self.stop_reason,
                       'category': self.error_category, 'elapsed_seconds': time.monotonic() - started})
            if isinstance(exc, asyncio.CancelledError):
                raise
            raise RuntimeError(self.stop_reason) from None

    async def close(self):
        if self.sdk is not None:
            await self.sdk.close()
