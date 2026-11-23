"""Reproducible course commands: demo, aspirin graph exercise, Codex planning."""
from __future__ import annotations

import argparse
import asyncio
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import sys
from datetime import datetime
from pathlib import Path

from runtime import (OpenAIClient, OpenAIConfig, PortableArtifactStore, clean,
                     enable_windows_checkpoints, write_json)

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / 'synthex'
ASPIRIN = 'CC(=O)Oc1ccccc1C(=O)O'


def new_output(kind, value):
    path = Path(value).resolve() if value else ROOT / 'runs' / (kind + '-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    if path.exists():
        raise ValueError(f'Output already exists; choose a new directory: {path}')
    path.mkdir(parents=True)
    return path


def provenance(kind):
    from synthex.artifacts import code_revision
    return {'execution_type': kind, 'source_commit': code_revision(),
            'python': sys.version, 'platform': platform.platform(),
            'local_adapter_sha256': __import__('hashlib').sha256((ROOT / 'course/runtime.py').read_bytes()).hexdigest(),
            'codex_adapter_sha256': __import__('hashlib').sha256((ROOT / 'course/codex_runtime.py').read_bytes()).hexdigest(),
            'dependencies': {n: importlib.metadata.version(n) for n in
                             ('synthex', 'rdkit', 'numpy', 'openai', 'openai-codex', 'pydantic')},
            'checkpoint_compatibility': 'Exact UTF-8 LF bytes; upstream source unchanged',
            'completion_enabled': False}


def clone_checkpoints(source, output):
    """Fork validated checkpoints; leave all original logs and manifests intact."""
    from synthex.artifacts import digest_file
    source, output = Path(source).resolve(), Path(output).resolve()
    if not (source / 'manifest.json').is_file():
        raise ValueError('Resume source has no manifest.json')
    store = PortableArtifactStore(source)
    manifest = store.validate()
    if manifest.status == 'complete':
        raise ValueError('Resume source is already complete')
    for ref in manifest.artifacts.values():
        path = (source / ref.path).resolve()
        if path.parent != source:
            raise ValueError('Checkpoint must be directly inside its run directory')
        shutil.copy2(path, output / path.name)
    shutil.copy2(store.manifest_path, output / 'manifest.json')
    shutil.copy2(store.manifest_path, output / 'source-manifest.json')
    previous = {}
    if (source / 'execution.json').exists():
        previous = json.loads((source / 'execution.json').read_text(encoding='utf-8'))
        shutil.copy2(source / 'execution.json', output / 'source-execution.json')
    PortableArtifactStore(output).validate()
    return {'source_run': str(source), 'source_manifest_sha256': digest_file(store.manifest_path),
            'source_status': manifest.status, 'source_failure': clean(manifest.failure.model_dump())
            if manifest.failure else None, 'reused_stages': manifest.completed_stages,
            'inherited_llm_usage': manifest.llm_usage,
            'previous_llm_attempts': previous.get('total_llm_attempts', previous.get('llm_attempts', 0))}


def demo(args):
    output = new_output('offline-demo', args.output)
    enable_windows_checkpoints()
    spec = importlib.util.spec_from_file_location('official_demo', REPO / 'demo/run_demo.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    inputs = module._read_json('input.json')
    pipeline, client = module._pipeline(module._read_json('replay-responses.json'))
    asyncio.run(pipeline.run(inputs['smiles'], output, target_id=inputs['target_id']))
    summary = module._summarize(PortableArtifactStore(output), client)
    assert summary == module._read_json('expected-summary.json'), summary
    write_json(output / 'demo-summary.json', summary)
    write_json(output / 'execution.json', provenance('offline_replay') | {'api_calls': 0})
    print('SynthEx offline demo: PASS (5 simulated responses; 0 API calls)')
    print(output)
    return 0


def aspirin(args):
    from rdkit import Chem
    from rdkit.Chem import Draw, Descriptors, rdMolDescriptors
    from synthex.reactionjson import get_mapped_smiles, execute_ops
    output = new_output('aspirin-graph', args.output)
    mapped = get_mapped_smiles(ASPIRIN)
    operations = [{'op': 'break_bond', 'map_a': 2, 'map_b': 4},
                  {'op': 'set_explicit_h', 'map_idx': 4, 'n': 1},
                  {'op': 'add_group', 'map_idx': 2, 'fragment_smiles': '*OC(C)=O', 'order': 1}]
    def execute(ops):
        result, error = execute_ops(ops, mapped)
        if error:
            raise ValueError(error)
        mol = Chem.MolFromSmiles(result)
        for atom in mol.GetAtoms():
            atom.SetAtomMapNum(0)
        return {'mapped_result': result, 'products': sorted(Chem.MolToSmiles(mol).split('.')),
                'error': None}
    full, partial = execute(operations), execute(operations[:1])
    expected = sorted(Chem.MolToSmiles(Chem.MolFromSmiles(s)) for s in
                      ['CC(=O)OC(C)=O', 'O=C(O)c1ccccc1O'])
    assert full['products'] == expected, full
    mol = Chem.MolFromSmiles(ASPIRIN)
    result = provenance('manual_graph_exercise') | {
        'target': ASPIRIN, 'target_name': 'aspirin', 'mapped_target': mapped,
        'source': 'User-supplied lecture pages 46-47; manually supplied graph edits',
        'formula': rdMolDescriptors.CalcMolFormula(mol), 'molecular_weight': Descriptors.MolWt(mol),
        'operations': operations, 'full_operations': full, 'break_only': partial,
        'expected_precursors_match': True, 'api_calls': 0,
        'autonomous_route_generated': False, 'experimental_validation': False}
    write_json(output / 'graph-check.json', result)
    write_json(output / 'reaction.json', {'format_version': 'reactionjson-1.0',
               'product': mapped, 'operations': operations, 'description': 'Lecture manual aspirin graph exercise'})
    Draw.MolToFile(mol, str(output / 'aspirin.png'), size=(900, 450))
    image = Draw.MolsToGridImage([mol] + [Chem.MolFromSmiles(s) for s in full['products']],
                                legends=['Aspirin (target)', 'Acetic anhydride', 'Salicylic acid'],
                                molsPerRow=3, subImgSize=(440, 340))
    image.save(str(output / 'manual-precursors.png'))
    print('Aspirin manual graph exercise: PASS (not an autonomous prediction)')
    print(output)
    return 0


async def plan_async(args, output):
    from rdkit import Chem
    from synthex.agents import StrategyGenerator, RouteBuilder, Critic, Editor, Analyst
    from synthex.pipeline import PipelineComponents, SynthexPipeline
    use_codex = args.backend == 'codex'
    if not use_codex and not os.environ.get('OPENAI_API_KEY'):
        raise RuntimeError('OPENAI_API_KEY is not configured. Run configure-openai.ps1.')
    if Chem.MolFromSmiles(args.smiles) is None:
        raise ValueError('Invalid target SMILES')
    if use_codex:
        from codex_runtime import CodexClient, CodexConfig
    config_class = CodexConfig if use_codex else OpenAIConfig
    config = config_class(llm={'model': args.model, 'timeout_seconds': args.request_timeout, 'max_attempts': 1},
                         agents={'strategy_count': 1, 'route_step_limit': 3,
                                 'route_proposal_attempts': 3, 'edit_iteration_limit': 1,
                                 'editor_turn_limit': 6}, completion={'enabled': False})
    if args.resume_from:
        config = config_class.model_validate(PortableArtifactStore(output).validate().config)
        config.llm.timeout_seconds = args.request_timeout
    client = (CodexClient if use_codex else OpenAIClient)(
        args.model, output, max_calls=args.max_calls, timeout=args.request_timeout)
    if use_codex:
        await client.start()
    pipeline = SynthexPipeline(config, PipelineComponents(
        llm=client, strategy_generator=StrategyGenerator(), route_builder=RouteBuilder(),
        critic=Critic(), editor=Editor(), analyst=Analyst()))
    record = provenance('codex_chatgpt_live' if use_codex else 'openai_live') | {
               'authentication': 'chatgpt' if use_codex else 'api_key',
               'backend': args.backend, 'requested_model': args.model, 'status': 'running',
               'target': args.smiles, 'target_id': args.target_id, 'max_calls': args.max_calls,
               'max_run_seconds': args.run_timeout, 'request_timeout_seconds': args.request_timeout,
               'max_output_tokens_per_call': None if use_codex else 8192,
               'response_format': ('Codex structured envelope + SynthEx validation' if use_codex
                                   else 'JSON mode + SynthEx Pydantic validation'),
               'temperature': 'Omitted for reasoning models; per-agent effort retained'}
    if args.resume_from:
        record['resume'] = args.resume_record
    write_json(output / 'execution.json', record)
    try:
        manifest = await asyncio.wait_for(pipeline.run(args.smiles, output,
                             target_id=args.target_id, constraint=args.constraint,
                             resume=bool(args.resume_from)), timeout=args.run_timeout)
        PortableArtifactStore(output).validate()
        record.update(status=manifest.status, pipeline_status=manifest.status)
        return 0
    except BaseException as exc:
        record.update(status='failed', error=clean(f'{type(exc).__name__}: {exc}'),
                      failure_category=client.error_category or ('timeout' if isinstance(exc, TimeoutError)
                      else 'pipeline_error'))
        store = PortableArtifactStore(output)
        if store.manifest_path.exists():
            manifest = store.load_manifest()
            if manifest.status == 'running':
                from synthex.artifacts import Failure
                manifest.status = 'failed'
                manifest.failure = Failure(stage=manifest.current_stage,
                    category=type(exc).__name__, message=record['error'])
                store.save_manifest(manifest)
        print(record['error'])
        return 1
    finally:
        record['llm_attempts'] = client.calls
        record['total_llm_attempts'] = client.calls + (args.resume_record['previous_llm_attempts']
                                                     if args.resume_from else 0)
        record['codex_attempts' if use_codex else 'api_attempts'] = client.calls
        write_json(output / 'execution.json', record)
        await client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('demo', 'aspirin', 'plan'):
        command = sub.add_parser(name)
        command.add_argument('--output')
        if name == 'plan':
            command.add_argument('--backend', choices=['codex', 'api'], default='codex')
            command.add_argument('--smiles')
            command.add_argument('--target-id')
            command.add_argument('--model')
            command.add_argument('--resume-from', type=Path)
            command.add_argument('--request-timeout', type=float, default=120)
            command.add_argument('--run-timeout', type=float, default=600)
            command.add_argument('--max-calls', type=int, default=20)
    check = sub.add_parser('validate')
    check.add_argument('run')
    args = parser.parse_args()
    if args.command == 'demo': return demo(args)
    if args.command == 'aspirin': return aspirin(args)
    if args.command == 'validate':
        manifest = PortableArtifactStore(args.run).validate()
        print(f'Valid checkpoints; status={manifest.status}; model={manifest.model}')
        return 0
    if not (0 < args.request_timeout <= args.run_timeout) or args.max_calls < 1:
        parser.error('Require 0 < request-timeout <= run-timeout and max-calls >= 1')
    args.constraint = None
    if args.resume_from:
        if not (args.resume_from / 'manifest.json').is_file():
            parser.error('Resume source has no manifest.json')
        source_manifest = PortableArtifactStore(args.resume_from).validate()
        if args.backend != 'codex' or source_manifest.provider != 'codex_chatgpt':
            parser.error('Resume is supported only for Codex account runs')
        if source_manifest.status == 'complete':
            parser.error('Resume source is already complete')
        for name, value in [('smiles', source_manifest.target), ('target_id', source_manifest.target_id),
                            ('model', source_manifest.model)]:
            if getattr(args, name) is not None and getattr(args, name) != value:
                parser.error(f'Resume cannot change {name}')
            setattr(args, name, value)
        args.constraint = source_manifest.constraint
    else:
        args.smiles = args.smiles or ASPIRIN
        args.target_id = args.target_id or 'aspirin'
        args.model = args.model or os.environ.get('OPENAI_MODEL', 'gpt-6.1-sol')
    kind = ('codex-' if args.backend == 'codex' else 'openai-') + (args.target_id or 'target')
    output = new_output(kind + ('-resume' if args.resume_from else ''), args.output)
    enable_windows_checkpoints()
    try:
        if args.resume_from:
            args.resume_record = clone_checkpoints(args.resume_from, output)
        result = asyncio.run(plan_async(args, output))
    except Exception as exc:
        write_json(output / 'execution.json', provenance('not_started') | {
            'status': 'setup_error', 'target': args.smiles, 'requested_model': args.model,
            'backend': args.backend, 'llm_attempts': 0,
            'error': clean(f'{type(exc).__name__}: {exc}')})
        print(clean(str(exc)))
        result = 2
    print(output)
    return result


if __name__ == '__main__':
    raise SystemExit(main())
