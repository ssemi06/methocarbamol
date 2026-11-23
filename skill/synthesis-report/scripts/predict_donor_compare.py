"""Cross two positional products with absence/presence of a donor using actual condition-model files."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from rdkit import Chem

from predict_compare import overlap, signature


def parts(reaction):
    left, middle, right = reaction.split('>')
    if middle:
        raise ValueError('List the same reactant representation on both sides of the comparison.')
    return [Chem.MolToSmiles(Chem.MolFromSmiles(side)) for side in (left, right)]


def counts(side):
    return Counter(a.GetSymbol() for a in Chem.MolFromSmiles(side).GetAtoms() if a.GetAtomicNum() > 1)


def compare(original, added, pairs, replay):
    inputs, hashes = {}, {}
    def read(folder, name):
        path = folder / (name + '.json')
        hashes[('original/' if folder == original else 'added/') + path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        return json.loads(path.read_text(encoding='utf-8-sig'))

    for folder in (original, added):
        entries = read(folder, 'inputs')['reactions']
        inputs[folder] = {r['id']: parts(r['reaction_smiles']) for r in entries}
        if len(entries) != len(inputs[folder]):
            raise ValueError('Duplicate input ID')
    old, new = pairs
    sides = {k: inputs[f][k] for f, group in ((original, old), (added, new)) for k in group}
    if len(sides) != 4 or any(sides[a][0] != sides[b][0] or sides[a][1] == sides[b][1] for a, b in pairs):
        raise ValueError('Within each pair only the product may differ.')
    for first, second in zip(old, new):
        if sides[first][1] != sides[second][1]:
            raise ValueError('The product must stay fixed when the donor is added.')
    old_components, new_components = (Counter(sides[p[0]][0].split('.')) for p in pairs)
    if old_components - new_components or sum((new_components - old_components).values()) != 1:
        raise ValueError('Expected exactly one added reactant.')
    if replay and inputs[original][replay] != sides[new[0]]:
        raise ValueError('Reference step differs from the first donor-added reaction.')
    inventory = {}
    for key, (left, right) in sides.items():
        reactants, products = counts(left), counts(right)
        inventory[key] = {'product_only_excess': dict(products - reactants), 'reactant_only_excess': dict(reactants - products)}

    comparisons = [old, new, [old[0], new[0]], [old[1], new[1]]]
    models = {}
    for name in ('askcos', 'askcos_quarc', 'parrot'):
        ranks, top, candidates = {}, {}, {}
        first_setup = None
        for folder, ids in ((original, old + ([replay] if replay else [])), (added, new)):
            data = read(folder, name)
            if data['status'] not in ('completed', 'partial'):
                raise ValueError(f'{name} has no completed output in {folder}')
            settings = data.get('settings', {})
            setup = [data['model'], data.get('endpoint'), data.get('parameters'),
                     *[settings.get(k) for k in ('revision','data_revision','configuration','checkpoint',
                                                 'weights_sha256','config_sha256','inference','use_temperature')]]
            if first_setup is not None and setup != first_setup:
                raise ValueError(f'{name} used different model settings across the two runs.')
            first_setup = setup
            declared = {r['id']: parts(r['reaction_smiles']) for r in data['inputs']}
            by_id = {r['id']: r for r in data['results']}
            for rid in ids:
                if declared[rid] != inputs[folder][rid]:
                    raise ValueError(f'{name} used a different reaction for {rid}')
                ranked = by_id[rid]['top3']
                if [v['rank'] for v in ranked] != [1, 2, 3]:
                    raise ValueError(f'{name} has incomplete ranks for {rid}')
                ranks[rid] = [signature(c) for c in ranked]
                candidates[rid] = ranked
                top[rid] = {k: v for k, v in ranked[0].items() if k in ('components', 'temperature_C', 'temperature_bin_C')}
        models[name] = {'comparisons': [overlap(ranks[a], ranks[b]) for a, b in comparisons],
                        'signatures_by_rank': ranks, 'top1': top}
        if replay:
            models[name]['repeat_same_ranked_components_and_temperature'] = all(
                (signature(a), a.get('temperature_C'), a.get('temperature_bin_C')) ==
                (signature(b), b.get('temperature_C'), b.get('temperature_bin_C'))
                for a, b in zip(candidates[replay], candidates[new[0]], strict=True))
    return {'pair_order': comparisons, 'heavy_atom_inventory': inventory, 'replay_reference': replay, 'models': models,
            'definition': 'Intersection/union of unique whole component sets in the first three ranks. Roles, temperature and scores excluded. Atom inventory excludes H.',
            'input_sha256': hashes}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--original', type=Path, required=True)
    cli.add_argument('--added', type=Path, required=True)
    cli.add_argument('--old-ids', nargs=2, required=True)
    cli.add_argument('--new-ids', nargs=2, required=True)
    cli.add_argument('--replay')
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    report = compare(args.original, args.added, [args.old_ids, args.new_ids], args.replay)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
