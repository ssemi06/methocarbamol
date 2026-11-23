"""Compare two backside approach directions of an epoxide in isolated-molecule conformers."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from rdkit import Chem, rdBase
from rdkit.Chem import AllChem, rdMolAlign


def draw_figure(mol, conf, rows, carbons, output):
    import matplotlib.pyplot as plt

    fig, (ax, chart) = plt.subplots(1, 2, figsize=(9.5, 4.2), gridspec_kw={'width_ratios': [1.2, 1]})
    coords = mol.GetConformer(conf).GetPositions()
    first = [row for row in rows if row['conformer'] == 1]
    # Orient the ring plane in the page so both competing O–C axes stay visible.
    c1, c2 = carbons
    o = first[0]['leaving_oxygen'] - 1
    x_axis = coords[c2] - coords[c1]
    x_axis /= np.linalg.norm(x_axis)
    y_axis = (coords[c2] + coords[c1]) / 2 - coords[o]
    y_axis -= x_axis * np.dot(y_axis, x_axis)
    y_axis /= np.linalg.norm(y_axis)
    basis = np.stack((x_axis, y_axis), axis=1)
    xy = coords @ basis
    for bond in mol.GetBonds():
        if 1 in (bond.GetBeginAtom().GetAtomicNum(), bond.GetEndAtom().GetAtomicNum()):
            continue
        points = xy[[bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()]]
        ax.plot(*points.T, color='#94a3b8', linewidth=2.2, zorder=1)
    colors = {6: '#475569', 7: '#32649e', 8: '#b64742'}
    for atom in mol.GetAtoms():
        if atom.GetAtomicNum() == 1:
            continue
        i = atom.GetIdx()
        ax.scatter(*xy[i], s=205, color=colors[atom.GetAtomicNum()], edgecolor='white', linewidth=0.7, zorder=3)
        ax.text(*xy[i], str(i + 1), color='white', ha='center', va='center', fontsize=8, weight='bold', zorder=4)
    axes_colors = ['#ab4b49', '#18756b']
    for row, color in zip(first, axes_colors):
        i = row['carbon'] - 1
        probe = np.array([row['probe_x'], row['probe_y'], row['probe_z']]) @ basis
        points = np.stack((xy[i], probe))
        ax.plot(*points.T, linestyle='--', linewidth=1.5, color=color)
        ax.scatter(*probe, marker='x', color=color, s=70, linewidth=2)
        ax.annotate(f"C{i+1} probe", probe, xytext=(0, 8), textcoords='offset points', ha='center', color=color, fontsize=9)
    ax.set_aspect('equal')
    ax.margins(0.2, 0.25)
    ax.set_axis_off()
    ax.set_title('Backside probes in the epoxide ring plane', fontsize=11, loc='left')

    for c, color in zip(carbons, axes_colors):
        values = [row['nearest_distance_A'] for row in rows if row['carbon'] == c + 1]
        ranks = list(range(1, len(values) + 1))
        chart.plot(ranks, values, marker='o', linewidth=0, color=color, label=f'C{c+1}')
    chart.set_xlabel('Conformer (ascending energy)')
    chart.set_ylabel('Distance to nearest heavy atom (Å)')
    chart.set_xticks(range(1, len(values) + 1))
    chart.set_ylim(0, max(row['nearest_distance_A'] for row in rows) + 0.65)
    chart.grid(axis='y', alpha=0.22)
    chart.spines[['right', 'top']].set_visible(False)
    chart.legend(frameon=False, ncol=2, loc='lower right')
    chart.set_title('Clearance around each approach point', fontsize=11, loc='left')
    fig.tight_layout(w_pad=2)
    fig.savefig(output, dpi=200, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smiles', required=True, help='One stereoisomer with a single three-membered C–O–C ring')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--figure', action='store_true', help='Render the approach geometry and conformer distances with Matplotlib')
    parser.add_argument('--probe-distance', type=float, default=2.8, help='Carbon-to-probe distance in angstrom')
    args = parser.parse_args()
    if args.probe_distance <= 0:
        parser.error('Probe distance must be positive')
    mol = Chem.MolFromSmiles(args.smiles)
    rings = [ring for ring in mol.GetRingInfo().AtomRings() if len(ring) == 3
             and sorted(mol.GetAtomWithIdx(i).GetAtomicNum() for i in ring) == [6, 6, 8]]
    if len(rings) != 1:
        parser.error('Expected exactly one epoxide ring')
    oxygen, = (i for i in rings[0] if mol.GetAtomWithIdx(i).GetAtomicNum() == 8)
    carbons = sorted(i for i in rings[0] if i != oxygen)
    heavy = list(range(mol.GetNumAtoms()))
    mol = Chem.AddHs(mol)
    settings = AllChem.ETKDGv3()
    settings.randomSeed = 20261123
    settings.numThreads = 1
    conformers = list(AllChem.EmbedMultipleConfs(mol, numConfs=80, params=settings))
    optimized = AllChem.MMFFOptimizeMoleculeConfs(mol, numThreads=1, maxIters=1000, mmffVariant='MMFF94s')
    candidates = sorted((energy, conf) for conf, (flag, energy) in zip(conformers, optimized) if flag == 0)
    if not candidates:
        raise RuntimeError('No converged MMFF94s conformers')
    # Deduplicate by fitted heavy-atom RMSD, retaining the lower-energy member.
    # GetAlignmentTransform computes a transform without changing the saved coordinates.
    retained = []
    for energy, conf in candidates:
        if energy - candidates[0][0] > 5.0:
            continue
        rmsd = [rdMolAlign.GetAlignmentTransform(mol, mol, prbCid=conf, refCid=prev, atomMap=[(i, i) for i in heavy])[0]
                for _, prev in retained]
        if not rmsd or min(rmsd) >= 0.35:
            retained.append((energy, conf))
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    with Chem.SDWriter(str(args.output / 'epoxide-conformers.sdf')) as writer:
        for rank, (energy, conf) in enumerate(retained, start=1):
            coords = mol.GetConformer(conf).GetPositions()
            mol.SetProp('_Name', f'Epoxide conformer {rank}')
            mol.SetProp('MMFF94s_relative_kcal_mol', f'{energy - candidates[0][0]:.4f}')
            for carbon in carbons:
                axis = coords[carbon] - coords[oxygen]
                probe = coords[carbon] + args.probe_distance * axis / np.linalg.norm(axis)
                others = [i for i in heavy if i not in (carbon, oxygen)]
                closest = min(others, key=lambda i: np.linalg.norm(coords[i] - probe))
                separation = np.linalg.norm(coords[closest] - probe)
                row = {'conformer': rank, 'relative_kcal_mol': round(energy - candidates[0][0], 6),
                       'carbon': carbon + 1, 'leaving_oxygen': oxygen + 1, 'probe_distance_A': args.probe_distance,
                       'nearest_other_heavy_atom': closest + 1, 'nearest_element': mol.GetAtomWithIdx(closest).GetSymbol(),
                       'nearest_distance_A': round(float(separation), 4),
                       'probe_x': round(float(probe[0]), 5), 'probe_y': round(float(probe[1]), 5), 'probe_z': round(float(probe[2]), 5)}
                rows.append(row)
                mol.SetProp(f'C{carbon + 1}_probe_xyz_A', ' '.join(str(row[key]) for key in ('probe_x', 'probe_y', 'probe_z')))
            writer.write(mol, confId=conf)
    with (args.output / 'epoxide-approach.csv').open('w', encoding='utf-8', newline='') as stream:
        csv_writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        csv_writer.writeheader()
        csv_writer.writerows(rows)
    summary = {'program': 'RDKit', 'version': rdBase.rdkitVersion, 'smiles': args.smiles, 'embedding': 'ETKDGv3',
               'seed': settings.randomSeed, 'embedded': len(conformers), 'converged': len(candidates),
               'retained': len(retained), 'energy_window_kcal_mol': 5.0, 'heavy_atom_RMSD_threshold_A': 0.35,
               'force_field': 'MMFF94s', 'probe_distance_A': args.probe_distance, 'departing_O': oxygen + 1,
               'geometry': 'Probe opposite the epoxide ring oxygen along the O-C bond; nearest heavy-atom nucleus excluding C and ring O.',
               'distance_by_carbon': {}}
    for carbon in carbons:
        values = [r['nearest_distance_A'] for r in rows if r['carbon'] == carbon + 1]
        summary['distance_by_carbon'][str(carbon + 1)] = {'min_A': min(values), 'median_A': float(np.median(values)), 'max_A': max(values)}
    (args.output / 'epoxide-3d.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    if args.figure:
        draw_figure(mol, retained[0][1], rows, carbons, args.output / 'epoxide-approach.png')


if __name__ == '__main__':
    main()
