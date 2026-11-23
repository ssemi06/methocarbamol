"""Generate a reproducible low-energy ensemble without changing the fitted coordinates."""
from rdkit.Chem import AllChem, rdMolAlign


def low_energy_ensemble(mol):
    settings = AllChem.ETKDGv3()
    settings.randomSeed = 20261123
    settings.numThreads = 1
    conformers = list(AllChem.EmbedMultipleConfs(mol, numConfs=80, params=settings))
    optimized = AllChem.MMFFOptimizeMoleculeConfs(mol, numThreads=1, maxIters=1000, mmffVariant='MMFF94s')
    candidates = sorted((energy, conf) for conf, (flag, energy) in zip(conformers, optimized) if flag == 0)
    if not candidates:
        raise RuntimeError('No converged MMFF94s conformers')
    atom_map = [(a.GetIdx(), a.GetIdx()) for a in mol.GetAtoms() if a.GetAtomicNum() > 1]
    retained = []
    for energy, conf in candidates:
        if energy - candidates[0][0] > 5.0:
            break
        if all(rdMolAlign.GetAlignmentTransform(mol, mol, prbCid=conf, refCid=prev, atomMap=atom_map)[0] >= 0.35
               for _, prev in retained):
            retained.append((energy, conf))
    metadata = {'embedding': 'ETKDGv3', 'seed': settings.randomSeed, 'embedded': len(conformers),
                'converged': len(candidates), 'retained': len(retained), 'energy_window_kcal_mol': 5.0,
                'heavy_atom_RMSD_threshold_A': 0.35, 'force_field': 'MMFF94s'}
    return retained, metadata
