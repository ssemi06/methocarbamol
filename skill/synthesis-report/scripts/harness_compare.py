"""Send one identical evidence-reading task through OpenCode and Pi to a local GGUF model."""
import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time

import requests


SKILL = Path(__file__).resolve().parents[1] / 'SKILL.md'
MODEL = 'qwen-local'
SAMPLING = {'temperature': 0, 'top_k': 1, 'top_p': 1, 'seed': 42, 'max_tokens': 384}


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def digest(content):
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@contextmanager
def local_models(executable, weights, capture, work):
    # Restrict the server, the observation proxy, and the model traffic to loopback.
    with socket.socket() as free:
        free.bind(('127.0.0.1', 0))
        port = free.getsockname()[1]
    backend = f'http://127.0.0.1:{port}'
    class Relay(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != '/v1/chat/completions':
                self.send_error(404)
                return
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            messages = payload['messages']
            user_parts = []
            for message in messages:
                if message['role'] == 'user':
                    content = message['content']
                    user_parts.extend([content] if isinstance(content, str) else [p['text'] for p in content if p.get('type') == 'text'])
            joined = '\n'.join(user_parts).strip().replace('\r\n', '\n')
            matches = joined == capture['prompt']
            capture['requests'].append({'harness': capture['harness'], 'model': payload['model'],
                                        'user_text_sha256': digest(joined), 'exact_shared_input': matches,
                                        'tool_count': len(payload.get('tools', [])),
                                        'system_sha256': digest(json.dumps([m for m in messages if m['role'] in ('developer','system')], ensure_ascii=False))})
            if payload['model'] != MODEL:
                self.send_error(400, 'Unexpected model')
                return
            # The clients own their system messages. Pin generation options on their common backend.
            payload.pop('max_completion_tokens', None)
            payload.update(SAMPLING)
            with requests.post(backend + self.path, json=payload, stream=True, timeout=(10, 600)) as response:
                self.send_response(response.status_code)
                self.send_header('Content-Type', response.headers.get('Content-Type','application/json'))
                self.end_headers()
                for chunk in response.iter_content(chunk_size=128):
                    if chunk:
                        self.wfile.write(chunk)
                        self.wfile.flush()

    command = [str(executable), '-m', str(weights), '--host', '127.0.0.1', '--port', str(port),
               '--alias', MODEL, '--threads', '6', '--threads-batch', '6', '--ctx-size', '16384', '--parallel', '1',
               '--n-gpu-layers', '0', '--seed', '42', '--temp', '0', '--top-k', '1', '--jinja']
    with (work/'server.log').open('w', encoding='utf-8') as log:
        proc = subprocess.Popen(command, stdout=log, stderr=log)
        try:
            limit = time.monotonic() + 120
            while time.monotonic() < limit:
                if proc.poll() is not None:
                    raise RuntimeError((work/'server.log').read_text('utf-8', errors='replace')[-1800:])
                try:
                    if requests.get(backend + '/health', timeout=2).ok:
                        break
                except requests.ConnectionError:
                    pass
                time.sleep(.5)
            else:
                raise TimeoutError('llama-server did not become ready')
            with ThreadingHTTPServer(('127.0.0.1', 0), Relay) as relay:
                thread = threading.Thread(target=relay.serve_forever, daemon=True)
                thread.start()
                try:
                    yield f'http://127.0.0.1:{relay.server_port}/v1'
                finally:
                    relay.shutdown()
                    thread.join()
        finally:
            proc.terminate()
            proc.wait(timeout=30)


def run_client(command, env, work, shared):
    # Supply UTF-8 through stdin. This also avoids Windows command-line length limits.
    done = subprocess.run(command, input=shared.encode('utf-8'), cwd=work, env=env,
                          capture_output=True, timeout=850)
    output = done.stdout.decode('utf-8', errors='replace').strip()
    if done.returncode or not output:
        raise RuntimeError(f'{Path(command[0]).name} exit {done.returncode}: {(output + done.stderr.decode("utf-8", errors="replace"))[-1800:]}')
    return output


def result_text(output, harness):
    # Pi and Feynman (which runs Pi) print the visible answer as plain text.
    if harness in ('Pi', 'Feynman'):
        return output
    events = [json.loads(line) for line in output.splitlines() if line.startswith('{')]
    text = '\n'.join(e['part']['text'] for e in events if e.get('type') == 'text')
    if not text:
        raise RuntimeError(f'OpenCode returned no assistant text: {output[-1000:]}')
    return text


def evaluate(text, expected):
    try:
        # Allow a Markdown fence, but do not repair incorrect JSON or infer missing answers.
        obj = json.loads(text.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip())
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        obj = {}
    return {'fields': {k: {'present': k in obj, 'value': obj.get(k), 'correct': k in obj and obj[k] == v}
                       for k, v in expected.items()}, 'interpretation': obj.get('interpretation')}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ('opencode', 'pi-cli', 'llama-server', 'gguf', 'task', 'out'):
        cli.add_argument('--'+key, required=True, type=Path)
    args = cli.parse_args()
    task = json.loads(args.task.read_text('utf-8-sig'))
    for relative, expected in task['source_sha256'].items():
        if file_hash(args.task.parent/relative) != expected:
            raise ValueError(f'Recheck the evidence card against {relative}')
    if file_hash(args.gguf) != task['weights_sha256']:
        raise ValueError('Weights differ from the comparison protocol')
    shared = SKILL.read_text(encoding='utf-8') + '\n' + task['instruction'] + '\n' + json.dumps(task['evidence'], ensure_ascii=False, indent=2)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/'shared-input.txt').write_text(shared, encoding='utf-8', newline='\n')
    capture = {'prompt': shared, 'requests': [], 'harness': ''}
    node = shutil.which('node')
    clients = {'OpenCode': [str(args.opencode.resolve())], 'Pi': [node, str(args.pi_cli.resolve())]}
    versions = {k: subprocess.check_output(v + ['--version'], stderr=subprocess.STDOUT, text=True).strip()
                for k,v in clients.items()}
    results = {}
    with tempfile.TemporaryDirectory(prefix='synth-harness-') as folder:
        work = Path(folder)
        cwd = work/'study'
        cwd.mkdir()
        pi = work/'pi'
        pi.mkdir()
        with local_models(args.llama_server, args.gguf, capture, work) as url:
            local = {'npm': '@ai-sdk/openai-compatible', 'name':'Local', 'options':{'baseURL':url, 'apiKey':'local-only'},
                     'models':{MODEL:{'name':'Local Qwen', 'limit':{'context':16384, 'output':384}}}}
            config = {'provider':{'course':local}, 'enabled_providers':['course'], 'model':'course/'+MODEL,
                      'small_model':'course/'+MODEL, 'share':'disabled', 'autoupdate':False, 'permission':{'*':'deny'},
                      'tools':{'*':False}, 'agent':{'title':{'disable':True}, 'summary':{'disable':True}}}
            write(work/'opencode.json', config)
            write(pi/'models.json', {'providers':{'course':{'baseUrl':url, 'api':'openai-completions', 'apiKey':'local-only',
                  'compat':{'supportsDeveloperRole':False,'supportsReasoningEffort':False},
                  'models':[{'id':MODEL,'name':'Local Qwen','contextWindow':16384,'maxTokens':384,'reasoning':False}]}}})
            env = {**os.environ, 'PI_CODING_AGENT_DIR':str(pi), 'PI_OFFLINE':'1', 'PI_TELEMETRY':'0',
                   'OPENCODE_CONFIG':str(work/'opencode.json'), 'OPENCODE_DISABLE_AUTOUPDATE':'1',
                   'OPENCODE_DISABLE_DEFAULT_PLUGINS':'1', 'OPENCODE_DISABLE_EXTERNAL_SKILLS':'1',
                   'XDG_DATA_HOME':str(work/'data'), 'XDG_CACHE_HOME':str(work/'cache'), 'XDG_CONFIG_HOME':str(work/'config'),
                   'XDG_STATE_HOME':str(work/'state'), 'NO_COLOR':'1'}
            options = {'OpenCode':['run','--format','json','--model','course/'+MODEL,'--title','Evidence reading'],
                       'Pi':['--print','--mode','text','--model','course/'+MODEL,'--thinking','off','--no-tools','--no-extensions',
                             '--no-skills','--no-prompt-templates','--no-session']}
            for harness, command in clients.items():
                capture['harness'] = harness
                answer = result_text(run_client(command + options[harness], env, cwd, shared), harness)
                log = [r for r in capture['requests'] if r['harness'] == harness]
                if not any(r['exact_shared_input'] and r['tool_count'] == 0 for r in log):
                    raise RuntimeError(f'{harness} failed the shared-input/no-tools check: {log}')
                (args.out/(harness.lower()+'.txt')).write_text(answer, encoding='utf-8', newline='\n')
                results[harness] = evaluate(answer, task['expected'])
                results[harness]['answer_sha256'] = file_hash(args.out/(harness.lower()+'.txt'))
                print(harness, 'completed', flush=True)
    write(args.out/'comparison.json', {'model':task['model'], 'weights_sha256':task['weights_sha256'],
          'server_version':subprocess.check_output([str(args.llama_server), '--version'], stderr=subprocess.STDOUT, text=True).split('version:')[-1].splitlines()[0].strip(),
          'versions':versions, 'sampling':SAMPLING,'skill_sha256':file_hash(SKILL),'task_sha256':file_hash(args.task),
          'shared_input_sha256':digest(shared), 'requests':capture['requests'], 'expected':task['expected'], 'results':results})


if __name__ == '__main__':
    main()
