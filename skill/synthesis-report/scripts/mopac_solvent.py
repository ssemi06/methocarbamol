"""Pair stored PM6 PKA results with PKA single points on COSMO-relaxed OH geometries."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from mopac_pka import read_sites, run_input


def coordinates(output):
    block = output.rsplit("CARTESIAN COORDINATES", 1)[1].strip().split("\n\n", 1)[0]
    atoms = []
    for line in block.splitlines():
        fields = line.split()
        if len(fields) != 5 or fields[0] != str(len(atoms) + 1):
            raise ValueError("Unrecognized final Cartesian coordinates in MOPAC output.")
        atoms.append((fields[1], *fields[2:]))
    return atoms


def effective_eps(output):
    return float(re.search(r"(?m)^\s*\*?\s*EPS=([\d.]+)\s+- USE ANDREAS", output)[1])


def job(folder, name, keywords, body, exe, version):
    path = folder / (name + ".mop")
    path.write_text(keywords + "\n" + body, encoding="ascii")
    output = run_input(path, exe)
    if version not in output or "SCF FIELD WAS ACHIEVED" not in output:
        raise ValueError(f"Check MOPAC version or SCF convergence in {name}.out")
    return output


def single_point(folder, name, geom, sites, symbols, exe, version):
    atoms = coordinates(geom)
    if [a[0] for a in atoms] != symbols:
        raise ValueError("Atom identities changed in the paired geometry.")
    body = name + "\n\n" + "".join(f"{el} {x} 0 {y} 0 {z} 0\n" for el,x,y,z in atoms)
    result = job(folder, name, "PM6 1SCF PKA PRECISE CHARGE=0", body, exe, version)
    for before, after in zip(atoms, coordinates(result), strict=True):
        if before[0] != after[0] or any(abs(float(a)-float(b)) > 1e-6 for a,b in zip(before[1:], after[1:])):
            raise ValueError("Coordinates changed during the fixed-geometry PKA evaluation.")
    return {"job":name, "pka_epsilon":effective_eps(result), "sites":read_sites(result, sites)}


def compare(baseline, out, epsilon, exe):
    saved = baseline / "summary.json"
    base = json.loads(saved.read_text(encoding="utf-8"))
    version = re.search(r"MOPAC v[\d.]+", base["version"])[0]
    if not math.isfinite(epsilon) or epsilon <= 1:
        raise ValueError("Supply a finite solvent dielectric constant greater than one.")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise FileExistsError(f"Use an empty output directory: {out}")
    cases = []
    for n, original in enumerate(base["conformers"], 1):
        gas_output = (baseline / original["output"]).read_text(errors="replace")
        if "JOB ENDED NORMALLY" not in gas_output or "DIELECTRIC ENERGY " in gas_output:
            raise ValueError("Expected a completed gas-geometry reference.")
        gas_input = (baseline / original["input"]).read_text(encoding="ascii")
        keywords, body = gas_input.split("\n", 1)
        if keywords.split() != ["PM6", "PKA", "PRECISE", "CHARGE=0"]:
            raise ValueError("Expected the original neutral PM6 PKA protocol.")
        symbols = [a[0] for a in coordinates(gas_output)]
        sites = {s["hydrogen"]:s["oxygen"] for s in original["sites"]}
        gas = read_sites(gas_output, sites)
        if gas != original["sites"]:
            raise ValueError("Saved pKa values disagree with the baseline output.")
        control = single_point(out, f"conf-{n}-gas-check", gas_output, sites, symbols, exe, version)
        if any(abs(a["pKa"] - b["pKa"]) > 0.002 for a,b in zip(control["sites"],gas,strict=True)):
            raise ValueError("Single-point control did not reproduce the baseline within 0.002 pKa units.")
        if n == 1:
            direct = job(out, "direct-keyword-check", keywords + f" EPS={epsilon:g}", body, exe, version)
            diagnostic = {"job":"direct-keyword-check", "requested_epsilon":epsilon,
                          "printed_epsilon":effective_eps(direct), "sites":read_sites(direct, sites)}
        cases.append({"conformer":n, "baseline_input":original["input"], "baseline_output":original["output"],
                      "baseline_sites":gas, "gas_control":control, "solvent_geometries":[]})
        # Both optimizations start from the exact baseline .mop coordinates. The second
        # changes only the trust-radius floor, as suggested in MOPAC's early-stop message.
        for label, extra in [("standard",""), ("extended"," LET DDMIN=0.0")]:
            name = f"conf-{n}-{label}"
            optim = job(out, name, f"PM6 PRECISE CHARGE=0 EPS={epsilon:g}" + extra, body, exe, version)
            if abs(effective_eps(optim)-epsilon) > 1e-6 or "DIELECTRIC ENERGY " not in optim:
                raise ValueError("Solvent dielectric not confirmed in geometry output.")
            score = single_point(out, name+"-pka", optim, sites, symbols, exe, version)
            norm = float(re.search(r"GRADIENT NORM\s*=\s*([\d.]+)", optim)[1])
            if "THE GEOMETRY MAY NOT BE COMPLETELY OPTIMIZED" in optim:
                stop = "trust radius below minimum"
            elif "HEAT OF FORMATION IS ESSENTIALLY STATIONARY" in optim:
                stop = "heat of formation essentially stationary"
            else:
                stop = next((s.strip() for s in optim.splitlines() if "TEST WAS SATISFIED" in s), "see output")
            cases[-1]["solvent_geometries"].append({"job":name, "protocol":label, "epsilon":effective_eps(optim),
                                                    "gradient_norm":norm, "stop":stop, "pka":score})
    return {"smiles":base["smiles"], "version":version, "baseline_sha256":hashlib.sha256(saved.read_bytes()).hexdigest(),
            "epsilon":epsilon, "native_keyword_test":diagnostic, "conformers":cases,
            "interpretation":"Geometry sensitivity only. Gas and solvent geometries use the same fixed-coordinate "
                             "PM6 PKA scoring protocol. MOPAC 23.2.5 uses 78.4 for this score. "
                             "There is no ethanol-calibrated solution pKa or selectivity ratio.",
            "manual":"https://openmopac.net/Manual/pka.html",
            "implementation":"https://github.com/openmopac/mopac/blob/v23.2.5/src/input/wrtkey.F90#L1417-L1432"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--epsilon", required=True, type=float)
    parser.add_argument("--exe", default="mopac")
    args = parser.parse_args()
    record = compare(args.baseline, args.out, args.epsilon, args.exe)
    (args.out / "comparison.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
