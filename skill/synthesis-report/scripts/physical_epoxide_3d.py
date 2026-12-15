"""Compare two backside approach directions of an epoxide in isolated-molecule conformers."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from rdkit import Chem, rdBase
from physical_conformers import low_energy_ensemble


def draw_figure(mol, conf, rows, carbons, output, korean_font=None):
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    face = FontProperties(fname=korean_font) if korean_font else None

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
    axes_colors = ['#AA6128', '#176A82']
    for row, color in zip(first, axes_colors):
        i = row['carbon'] - 1
        probe = np.array([row['probe_x'], row['probe_y'], row['probe_z']]) @ basis
        points = np.stack((xy[i], probe))
        ax.plot(*points.T, linestyle='--', linewidth=1.5, color=color)
        ax.scatter(*probe, marker='x', color=color, s=70, linewidth=2)
        label = f"C{i+1} 가상점" if korean_font else f"C{i+1} probe"
        ax.annotate(label, probe, xytext=(0, 9), textcoords='offset points', ha='center', color=color, fontproperties=face, fontsize=11)
    ax.set_aspect('equal')
    ax.margins(0.2, 0.25)
    ax.set_axis_off()
    ax.set_title('고리 산소의 반대 방향에 둔 가상점' if korean_font else 'Backside probes in the epoxide ring plane',
                 fontproperties=face,fontsize=13,loc='left')

    for c, color, marker in zip(carbons, axes_colors, ['s','o'], strict=True):
        values = [row['nearest_distance_A'] for row in rows if row['carbon'] == c + 1]
        ranks = list(range(1, len(values) + 1))
        label = f'C{c+1}'
        if korean_font:
            position = '말단' if mol.GetAtomWithIdx(int(c)).GetTotalNumHs(includeNeighbors=True)==2 else '치환'
            label = f'{position} {label}'
        chart.plot(ranks, values, marker=marker, markersize=7, linewidth=0, color=color, label=label)
    chart.set_xlabel('분자 형태 (에너지가 낮은 순)' if korean_font else 'Conformer (ascending energy)',fontproperties=face)
    chart.set_ylabel('가까운 중원자까지의 거리 (Å)' if korean_font else 'Distance to nearest heavy atom (Å)',fontproperties=face)
    chart.set_xticks(range(1, len(values) + 1))
    chart.set_ylim(0, max(row['nearest_distance_A'] for row in rows) + 0.65)
    chart.grid(axis='y', alpha=0.22)
    chart.spines[['right', 'top']].set_visible(False)
    chart.legend(frameon=False, ncol=2, loc='lower right', prop=face)
    chart.set_title('어느 탄소 쪽에 공간이 더 넓은가' if korean_font else 'Clearance around each approach point',
                    fontproperties=face,fontsize=13,loc='left')
    fig.tight_layout(w_pad=2)
    fig.savefig(output, dpi=200, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def draw_saved_figure(coordinates, distances, output, korean_font):
    """Replot the measured coordinates and distances without generating new conformers."""
    mol = next(iter(Chem.SDMolSupplier(str(coordinates), removeHs=False)))
    with distances.open(encoding="utf-8-sig",newline="") as stream:
        rows = [{k: int(r[k]) for k in ("carbon","leaving_oxygen","conformer")} |
                {k: float(r[k]) for k in ("probe_x","probe_y","probe_z","nearest_distance_A")}
                for r in csv.DictReader(stream)]
    carbons = sorted({r["carbon"]-1 for r in rows})
    draw_figure(mol,0,rows,carbons,output,korean_font)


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
    retained, metadata = low_energy_ensemble(mol)
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    with Chem.SDWriter(str(args.output / 'epoxide-conformers.sdf')) as writer:
        for rank, (energy, conf) in enumerate(retained, start=1):
            coords = mol.GetConformer(conf).GetPositions()
            mol.SetProp('_Name', f'Epoxide conformer {rank}')
            mol.SetProp('MMFF94s_relative_kcal_mol', f'{energy - retained[0][0]:.4f}')
            for carbon in carbons:
                axis = coords[carbon] - coords[oxygen]
                probe = coords[carbon] + args.probe_distance * axis / np.linalg.norm(axis)
                others = [i for i in heavy if i not in (carbon, oxygen)]
                closest = min(others, key=lambda i: np.linalg.norm(coords[i] - probe))
                separation = np.linalg.norm(coords[closest] - probe)
                row = {'conformer': rank, 'relative_kcal_mol': round(energy - retained[0][0], 6),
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
    summary = {'program': 'RDKit', 'version': rdBase.rdkitVersion, 'smiles': args.smiles, **metadata,
               'probe_distance_A': args.probe_distance, 'departing_O': oxygen + 1,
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
