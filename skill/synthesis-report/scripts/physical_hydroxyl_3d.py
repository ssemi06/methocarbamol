"""Measure the available space on two idealized approach rays at each neutral alcohol oxygen."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from rdkit import Chem, rdBase

from physical_conformers import low_energy_ensemble


def unit(vector):
    return vector / np.linalg.norm(vector)


def measure(mol, coords, oxygen, distance):
    neighbours = mol.GetAtomWithIdx(oxygen).GetNeighbors()
    carbon, = [a.GetIdx() for a in neighbours if a.GetAtomicNum() == 6]
    hydrogen, = [a.GetIdx() for a in neighbours if a.GetAtomicNum() == 1]
    u, v = (unit(coords[i] - coords[oxygen]) for i in (carbon, hydrogen))
    outward, normal = -unit(u + v), unit(np.cross(u, v))
    others = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() > 1 and a.GetIdx() not in (carbon, oxygen)]
    rows = []
    # Ideal tetrahedral directions separated by arccos(-1/3); neither is an electronic-structure result.
    for sign in (-1, 1):
        ray = outward / np.sqrt(3) + sign * np.sqrt(2 / 3) * normal
        point = coords[oxygen] + distance * ray
        nearest = min(others, key=lambda i: np.linalg.norm(coords[i] - point))
        rows.append({'oxygen': oxygen + 1, 'bonded_carbon': carbon + 1, 'direction': sign,
                     'nearest_atom': nearest + 1, 'nearest_element': mol.GetAtomWithIdx(nearest).GetSymbol(),
                     'clearance_A': round(float(np.linalg.norm(coords[nearest] - point)), 5),
                     **{key: round(float(value), 6) for key, value in zip(('x_A', 'y_A', 'z_A'), point)}})
    best = max(rows, key=lambda row: row['clearance_A'])
    for row in rows:
        row['more_open_ray'] = row is best
    return rows, best['clearance_A']


def draw(pairs, sites, path):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    from structure_figures import font as korean_font
    from matplotlib.font_manager import FontProperties

    font = FontProperties(fname=korean_font(14).path)
    colors = ['#c66624', '#2175ad']
    fig, ax = plt.subplots(figsize=(8.4, 3.3), layout='constrained')
    x = np.arange(1, len(pairs) + 1)
    values = np.array(pairs)
    ax.vlines(x, values.min(axis=1), values.max(axis=1), color='#b6bdc4', linewidth=1.3)
    for j, site in enumerate(sites):
        ax.scatter(x, values[:, j], color=colors[j], marker=('o', 'D')[j], label=f'O{site}', s=30, zorder=3)
    ax.set_xlabel('형태 번호 (상대 에너지가 낮은 순)', fontproperties=font)
    ax.set_ylabel('주변 중원자까지의 거리 (Å)', fontproperties=font)
    ax.grid(axis='y', alpha=.22)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=12))
    ax.set_xlim(0, len(x) + 1)
    ax.spines[['top', 'right']].set_visible(False)
    ax.legend(frameon=False, loc='best', ncol=2)
    fig.savefig(path, dpi=200, facecolor='white')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smiles', required=True)
    parser.add_argument('--oxygens', required=True, nargs=2, type=int, help='Distinct 1-based neutral alcohol O atoms')
    parser.add_argument('--probe-distance', type=float, default=2.8)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--figure', action='store_true')
    args = parser.parse_args()
    scaffold = Chem.MolFromSmiles(args.smiles)
    if scaffold is None or len(set(args.oxygens)) != 2 or not np.isfinite(args.probe_distance) or args.probe_distance <= 0:
        parser.error('Supply a valid structure, two distinct sites and a positive finite probe distance.')
    alcohols = {match[0] + 1 for match in scaffold.GetSubstructMatches(Chem.MolFromSmarts('[O;H1;+0;X2]-[C;X4]'))}
    if not set(args.oxygens) <= alcohols:
        parser.error(f'Expected neutral sp3-carbon alcohol O atoms from {sorted(alcohols)}.')
    mol = Chem.AddHs(scaffold)
    retained, settings = low_energy_ensemble(mol)
    args.output.mkdir(parents=True, exist_ok=True)
    rows, pairs = [], []
    with Chem.SDWriter(str(args.output / 'conformers.sdf')) as writer:
        for rank, (energy, conf) in enumerate(retained, 1):
            coords = mol.GetConformer(conf).GetPositions()
            relative = round(energy - retained[0][0], 6)
            mol.SetProp('_Name', f'Alcohol conformer {rank}')
            mol.SetProp('MMFF94s_relative_kcal_mol', str(relative))
            pair = []
            for site in args.oxygens:
                rays, best = measure(mol, coords, site - 1, args.probe_distance)
                pair.append(best)
                for ray in rays:
                    rows.append({'conformer': rank, 'relative_kcal_mol': relative, **ray})
                    mol.SetProp(f'O{site}_ray_{ray["direction"]}_xyz_A', ' '.join(str(ray[k]) for k in ('x_A', 'y_A', 'z_A')))
            pairs.append(pair)
            writer.write(mol, confId=conf)
    with (args.output / 'rays.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    values = np.array(pairs)
    summary = {'program': 'RDKit', 'version': rdBase.rdkitVersion, 'smiles': args.smiles,
               'chiral_centers_1_based': [[i + 1, label] for i, label in Chem.FindMolChiralCenters(scaffold)],
               **settings, 'oxygens_1_based': args.oxygens, 'probe_distance_A': args.probe_distance,
               'geometry': 'Two rays on the open side of the C-O-H angle. The site score is the larger distance from a probe to the nearest other heavy nucleus (excluding O and its bonded C).',
               'sites': {str(site): {'min_A': min(values[:, j]), 'median_A': np.median(values[:, j]),
                                     'max_A': max(values[:, j]), 'larger_in_paired_conformers': int(sum(values[:, j] > values[:, 1-j]))}
                         for j, site in enumerate(args.oxygens)},
               'paired_ties': int(sum(values[:, 0] == values[:, 1]))}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8', newline='\n')
    if args.figure:
        draw(pairs, args.oxygens, args.output / 'clearance.png')


if __name__ == '__main__':
    main()
