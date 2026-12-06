"""Compare stored AiZynthFinder runs for one target under matched settings but different random seeds."""
import argparse
import hashlib
import json
from pathlib import Path

from aizynth_compare import summarize


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def top_solved(run):
    """The best-ranked route the search could close against the stock."""
    solved = [r for r in run["routes"] if r["solved"]]
    return min(solved, key=lambda r: r["rank"]) if solved else None


def route_key(route):
    """Identify a route by what it makes from what, independent of branch ordering."""
    return (tuple(route["starting_materials"]),
            tuple(sorted((s["product"], tuple(s["precursors"]), s["template_hash"]) for s in route["steps"])))


def compare(paths):
    records = [load(p) for p in paths]
    reference = records[0]
    for key in ("versions", "public_data", "original_stock_queries", "input_smiles"):
        for other in records[1:]:
            if reference[key] != other[key]:
                raise ValueError(f"A seed control requires matching {key}.")
    seeds = []
    for record in records:
        settings = dict(record["search_settings"])
        seeds.append(settings.pop("seed"))
        if settings != {k: v for k, v in reference["search_settings"].items() if k != "seed"}:
            raise ValueError("Only the seed may differ between the runs of a seed control.")
    if len(set(seeds)) != len(seeds):
        raise ValueError("The runs repeat a seed.")

    runs = [summarize(r) for r in records]
    tops = [top_solved(run) for run in runs]
    if any(t is None for t in tops):
        raise ValueError("A run closed no route against the stock.")
    base_top, base_key = tops[0], route_key(tops[0])
    rows = []
    for path, seed, run, top in zip(paths, seeds, runs, tops, strict=True):
        end, base_end = top["steps"][-1], base_top["steps"][-1]
        solved_keys = {route_key(r) for r in run["routes"] if r["solved"]}
        rows.append({
            "file": path.name, "seed": seed,
            "found": run["found"], "solved": run["solved"],
            "iterations": run["iterations"], "seconds": round(run["seconds"], 2),
            "top_solved_rank": top["rank"], "top_steps": len(top["steps"]),
            "top_starting_materials": top["starting_materials"],
            "top_root_template": end["template_hash"],
            "same_top_route_as_first_seed": route_key(top) == base_key,
            "same_root_template_as_first_seed": end["template_hash"] == base_end["template_hash"],
            "same_root_precursors_as_first_seed": end["precursors"] == base_end["precursors"],
            "same_starting_materials_as_first_seed": top["starting_materials"] == base_top["starting_materials"],
            "solved_route_count": len(solved_keys),
            "solved_routes_shared_with_first_seed": len(solved_keys & {route_key(r) for r in runs[0]["routes"] if r["solved"]}),
        })
    shared = set.intersection(*({route_key(r) for r in run["routes"] if r["solved"]} for run in runs))
    return {
        "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "target": runs[0]["target"],
        "settings_held_fixed": {k: v for k, v in reference["search_settings"].items() if k != "seed"},
        "versions": reference["versions"],
        "seeds": seeds,
        "runs": rows,
        "identical_top_route_across_all_seeds": all(r["same_top_route_as_first_seed"] for r in rows),
        "identical_root_template_across_all_seeds": all(r["same_root_template_as_first_seed"] for r in rows),
        "solved_routes_common_to_all_seeds": len(shared),
        "scope": "Routes are matched by canonical precursor sets and full template hashes, not by rank. "
                 "This measures run-to-run stability of the stored search under the same stock and models. "
                 "It does not measure yield, selectivity, or whether a route would work in a flask.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, nargs="+", required=True,
                        help="Stored run files; the first is the reference seed")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.runs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
