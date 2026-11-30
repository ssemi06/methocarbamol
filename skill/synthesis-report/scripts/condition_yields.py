"""Prepare paired yield inputs from the actual first-ranked condition predictions."""
import argparse
import hashlib
import json
from pathlib import Path


PROVIDERS = {"askcos": "ASKCOS v2 FP", "askcos_quarc": "ASKCOS QUARC", "parrot": "Parrot"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def prepare(directory, stages, providers):
    source = directory / "inputs.json"
    inputs = {s["id"]: s for s in read(source)["reactions"] if s["kind"] != "structure_probe"}
    paths = [source]
    candidates = {}
    for provider in providers:
        path = directory / (provider + ".json")
        run = read(path)
        name = "ASKCOS hosted QUARC" if provider == "askcos_quarc" else provider
        if run["model"] != name or run["status"] not in ("completed", "partial"):
            raise ValueError(f"No completed predictions in {path}")
        paths.append(path)
        original = {s["id"]: s["reaction_smiles"] for s in run["inputs"]}
        for result in run["results"]:
            stage = result["id"]
            if stage not in inputs:
                continue
            if original[stage] != inputs[stage]["reaction_smiles"]:
                raise ValueError(f"{provider}: mismatched source reaction for {stage}")
            first = [c for c in result.get("top3", []) if c["rank"] == 1]
            if len(first) > 1:
                raise ValueError(f"{provider}: duplicate first rank for {stage}")
            if first:
                candidates[stage, provider] = first[0]
    rows = []
    for stage in stages or inputs:
        entry = inputs[stage]
        left, middle, product = entry["reaction_smiles"].split(">")
        for provider in ["baseline", *providers]:
            candidate = candidates.get((stage, provider))
            if provider != "baseline" and candidate is None:
                continue
            added = candidate["components"] if candidate else []
            full = ".".join(part for part in [left, middle, *added] if part) + ">>" + product
            checks = (entry.get("yield_checks", {}) if provider == "baseline"
                      else entry.get("condition_yield_checks", {}).get(provider, {}))
            rows.append({
                "id": f"{stage}/{provider}", "kind": "route_condition_comparison",
                "stage": stage, "condition_source": provider, "rank": 1 if candidate else None,
                "original_reaction_smiles": entry["reaction_smiles"], "components": added,
                "reaction_smiles": full, "reaction_class": entry.get("reaction_class"),
                "matches_buchwald_hartwig": entry.get("matches_buchwald_hartwig"),
                "contains_training_conditions": entry.get("contains_training_conditions") if candidate is None else None,
                "yield_checks": checks,
                "recommended_temperature_C": candidate.get("temperature_C", candidate.get("temperature_bin_C")) if candidate else None,
            })
    return {"source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "models": list(providers), "stages": list(stages or inputs),
            "representation": "Original precursors, original agents and intact recommended component strings on the left; temperature is metadata only.",
            "reactions": rows}


def report_rows(directory, use, label):
    pair_dir = directory / "condition-yields"
    manifest = use(pair_dir / "inputs.json")
    expected = prepare(directory, manifest["stages"], manifest["models"])
    if expected != manifest:
        raise ValueError("Regenerate the condition-specific yield inputs from the recorded recommendations.")
    by_model = {}
    for name in ("yieldbert", "drfp"):
        path = pair_dir / (name + ".json")
        if not path.is_file():
            continue
        run = use(path)
        if run["inputs"] != manifest["reactions"] or run["model"] != name:
            raise ValueError(f"Unexpected condition-specific inputs for {name}")
        if run["status"] == "completed":
            by_model[name] = {v["id"]:v for v in run["results"]}
            if set(by_model[name]) != {v["id"] for v in manifest["reactions"]}:
                raise ValueError(f"Incomplete condition-specific results for {name}")
    neighbours = {}
    if (pair_dir/"drfp-domain.json").is_file():
        domain = use(pair_dir/"drfp-domain.json")
        if domain["regression_run_sha256"] != hashlib.sha256((pair_dir/"drfp.json").read_bytes()).hexdigest():
            raise ValueError("Condition-specific similarities and regression use different runs.")
        neighbours = {v["id"]:v["max_tanimoto"] for v in domain["targets"]}
    columns = ["단계", "조건 출처", "추가한 성분", "Yield-BERT (%)", "DRFP 회귀 (%)"]
    if neighbours:
        columns.append("최대 유사도")
    rows, outcomes = [], {}
    for entry in manifest["reactions"]:
        rid, stage, provider = (entry[k] for k in ("id","stage","condition_source"))
        values = [by_model.get(m, {}).get(rid) for m in ("yieldbert","drfp")]
        row = [stage, PROVIDERS.get(provider, "원래 반응식"), " + ".join(label(c) for c in entry["components"]) or "추가 없음"]
        row.extend(f"{v['raw_output_percent']:.2f}" if v else "미제공" for v in values)
        if neighbours:
            row.append(f"{neighbours[rid]:.4f}")
        rows.append(row)
        for name, result in zip(("Yield-BERT", "DRFP"), values):
            if provider != "baseline" and result and result["applicable"] and result["reportable_yield_percent"] is not None:
                outcomes.setdefault(stage,{})[f"{PROVIDERS[provider]} · {name}"] = result["reportable_yield_percent"]
    return columns, rows, outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--models", nargs="+", choices=PROVIDERS, default=["askcos", "parrot"])
    parser.add_argument("--stages", nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    paired = prepare(args.predictions, args.stages, args.models)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(paired, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
