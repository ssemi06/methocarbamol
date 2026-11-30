"""Compare stored AiZynthFinder routes for two targets under matched search settings."""
import argparse
import hashlib
import json
from pathlib import Path

from rdkit import Chem


def canonical(smiles):
    return Chem.MolToSmiles(Chem.MolFromSmiles(smiles))


def describe(route, *, require_templates=True):
    steps, leaves = [], []

    def visit(node):
        precursors = node.get("children", [])
        if not precursors:
            leaves.append(canonical(node["smiles"]))
        for edge in precursors:
            for child in edge["children"]:
                visit(child)
            meta = edge.get("metadata", {})
            template_hash = meta["template_hash"] if require_templates else meta.get("template_hash")
            template_code = meta["template_code"] if require_templates else meta.get("template_code")
            reactants = sorted(canonical(c["smiles"]) for c in edge["children"])
            steps.append({"product":canonical(node["smiles"]), "precursors":reactants,
                          "template_hash":template_hash, "template_code":int(template_code) if template_code is not None else None})
    visit(route["tree"])
    return {"rank":route["rank"], "solved":route["is_solved"], "score":route["scores"],
            "steps":steps, "starting_materials":sorted(leaves)}


def summarize(record):
    stats = record["statistics"]
    return {"target":canonical(record["input_smiles"]), "in_original_stock":record["target_in_original_stock"],
            "found":stats["number_of_routes"], "solved":stats["number_of_solved_routes"],
            "iterations":record["search_stats"]["iterations"], "seconds":record["search_stats"]["time"],
            "routes":[describe(r) for r in record["routes"]]}


def compare(baseline, comparator):
    records = [json.loads(p.read_text(encoding="utf-8-sig")) for p in (baseline, comparator)]
    for key in ("search_settings", "versions", "public_data", "original_stock_queries"):
        if records[0][key] != records[1][key]:
            raise ValueError(f"Target comparison requires matching {key}.")
    a, b = [summarize(r) for r in records]
    if a["target"] == b["target"]:
        raise ValueError("The two target structures are identical.")
    solved_a, solved_b = [[r for r in run["routes"] if r["solved"]] for run in (a, b)]
    pairs = []
    for x in solved_a:
        for y in solved_b:
            end_x, end_y = x["steps"][-1], y["steps"][-1]
            hashes = {step["template_hash"] for step in y["steps"]}
            shared = sorted({step["template_code"] for step in x["steps"] if step["template_hash"] in hashes})
            common_steps = [s for s in x["steps"] if s in y["steps"]]
            pairs.append({"ranks":[x["rank"],y["rank"]],
                          "same_root_template":end_x["template_hash"] == end_y["template_hash"],
                          "same_root_precursors":end_x["precursors"] == end_y["precursors"],
                          "shared_root_precursors":sorted(set(end_x["precursors"]) & set(end_y["precursors"])),
                          "shared_starting_materials":sorted(set(x["starting_materials"]) & set(y["starting_materials"])),
                          "shared_template_codes":shared, "identical_steps":common_steps})
    return {"source_sha256":[hashlib.sha256(p.read_bytes()).hexdigest() for p in (baseline, comparator)],
            "search_settings":records[0]["search_settings"], "versions":records[0]["versions"],
            "comparison":"All stored routes listed; pairwise comparison restricted to stored stock-solved trees. "
                         "Precursor identity uses canonical isomeric SMILES and template identity uses full hashes.",
            "baseline":a, "comparator":b, "solved_pairs":pairs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--comparator", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.baseline, args.comparator)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
