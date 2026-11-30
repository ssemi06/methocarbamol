"""Run PM6 PKA on several independently embedded conformers; retain input and stdout."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from rdkit import Chem, rdBase
from rdkit.Chem import AllChem


def run_input(input_file, executable):
    output_file = input_file.with_suffix(".out")
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(input_file, Path(work) / "input.mop")
        proc = subprocess.run([executable, "input.mop"], cwd=work, capture_output=True, timeout=180,
                              env=dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"))
        raw = Path(work) / "input.out"
        if not raw.exists():
            raise RuntimeError(f"MOPAC exited {proc.returncode}: {proc.stderr.decode(errors='replace')}")
        shutil.copyfile(raw, output_file)
    output = output_file.read_text(errors="replace")
    if proc.returncode or "JOB ENDED NORMALLY" not in output:
        raise RuntimeError(f"See {output_file}")
    return output


def read_sites(output, sites):
    values = []
    label = "Atom      pKa       Atom      pKa"
    for line in output.partition(label)[2].strip().splitlines():
        row = re.fullmatch(r"\s*\d+\s+[-\d.]+\s+(\d+)\s+([-\d.]+)\s*", line)
        if not row:
            break
        hydrogen = int(row[1])
        values.append({"oxygen":sites[hydrogen], "hydrogen":hydrogen, "pKa":float(row[2])})
    if {s["hydrogen"] for s in values} != set(sites) or len(values) != len(sites):
        raise ValueError("Could not match all O-H sites in the retained MOPAC output.")
    return values


def run(smiles, out, executable, count):
    parsed=Chem.MolFromSmiles(smiles)
    if parsed is None:
        raise ValueError("Invalid SMILES.")
    if Chem.GetFormalCharge(parsed)!=0:
        raise ValueError("This PM6 PKA protocol assumes a neutral molecule.")
    mol = Chem.AddHs(parsed)
    oxygens = [a for a in mol.GetAtoms() if a.GetAtomicNum() == 8]
    sites = {h.GetIdx()+1: o.GetIdx()+1 for o in oxygens for h in o.GetNeighbors() if h.GetAtomicNum() == 1}
    if not sites:
        raise ValueError("PM6 PKA requires an O–H site.")
    settings = AllChem.ETKDGv3()
    settings.randomSeed = 3261
    settings.numThreads = 1
    ids = list(AllChem.EmbedMultipleConfs(mol, numConfs=count, params=settings))
    if len(ids) != count:
        raise ValueError("Embedding did not produce the requested number of conformers.")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "summary.json").exists():
        raise FileExistsError(f"Use a fresh directory: {out}")
    results = []
    for cid in ids:
        conf = mol.GetConformer(cid)
        lines = ["PM6 PKA PRECISE CHARGE=0", f"Conformer {cid}, ETKDGv3", ""]
        for atom in mol.GetAtoms():
            x, y, z = conf.GetAtomPosition(atom.GetIdx())
            lines.append(f"{atom.GetSymbol():2s} {x: .8f} 1 {y: .8f} 1 {z: .8f} 1")
        name = f"conf-{cid+1}"
        input_file = out / f"{name}.mop"
        input_file.write_text("\n".join(lines) + "\n", encoding="ascii")
        output = run_input(input_file, executable)
        header = re.search(r"(?im)^.*?MOPAC v\S+.*$", output)
        values = read_sites(output, sites)
        results.append({"input":input_file.name, "output":f"{name}.out", "sites":values})
    record = {"smiles":smiles, "method":"PM6 PKA PRECISE CHARGE=0, no COSMO in geometry optimization",
              "rdkit":rdBase.rdkitVersion, "seed":3261, "version":header.group().strip() if header else None,
              "origin":"MOPAC local predictions; starting conformers are sensitivity checks, not a statistical sample",
              "atom_numbers":"one-based RDKit input order after adding H", "conformers":results,
              "source":"https://openmopac.net/Manual/pka.html"}
    (out / "summary.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smiles", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--exe", default="mopac")
    p.add_argument("--count", type=int, default=3)
    args = p.parse_args()
    run(args.smiles, args.out, args.exe, args.count)
