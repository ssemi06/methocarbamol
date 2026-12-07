"""Run AiZynthFinder with public USPTO expansion/filter models and ZINC stock."""

import argparse
import hashlib
import json
import random
import tempfile
from importlib.metadata import version
from pathlib import Path


PUBLIC_FILES = {
    "uspto_model.onnx": (
        "https://zenodo.org/records/7797465/files/uspto_model.onnx", "b466a436b6a8eceaba8c14ef5e2a88c8"
    ),
    "uspto_templates.csv.gz": (
        "https://zenodo.org/records/7341155/files/uspto_unique_templates.csv.gz", "e8fb29d4dcd54073658000e212b7845a"
    ),
    "uspto_filter_model.onnx": (
        "https://zenodo.org/records/7797465/files/uspto_filter_model.onnx", "ab0df54b62a0aeceecd68051f8dc3f2e"
    ),
    "zinc_stock.hdf5": ("https://ndownloader.figshare.com/files/23086469", "00de71724ec1d4a8463c1b0d8a5d0941"),
}


def forward_steps(molecule):
    """Visit precursors before their consumers, retaining every route branch."""
    steps = []
    for reaction in molecule.get("children", []):
        reactants = reaction["children"]
        for reactant in reactants:
            steps.extend(forward_steps(reactant))
        parents = [item["smiles"] for item in reactants]
        steps.append({
            "reactants": parents,
            "product": molecule["smiles"],
            "reaction_smiles": ".".join(parents) + ">>" + molecule["smiles"],
        })
    return steps


def json_number(value):
    # Some AiZynthFinder or pandas versions return NumPy scalar scores.
    if type(value).__module__.split(".")[0] == "numpy":
        return value.tolist()
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def search(args, record):
    import numpy as np
    # Load onnxruntime before pandas pulls in pyarrow: on Windows the pyarrow
    # runtime DLLs break onnxruntime's own, and the order decides which wins.
    import onnxruntime  # noqa: F401
    from aizynthfinder.aizynthfinder import AiZynthFinder
    from aizynthfinder.chem import Molecule

    random.seed(args.seed)
    np.random.seed(args.seed)
    record["versions"] = {
        name: version(name) for name in ("aizynthfinder", "rdkit", "onnxruntime", "numpy", "tables")
    }
    files = {}
    for name, (url, published_md5) in PUBLIC_FILES.items():
        path = (args.data / name).resolve()
        sha256 = hashlib.sha256()
        md5 = hashlib.md5()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                sha256.update(chunk)
                md5.update(chunk)
        record["public_data"][name] = {"url": url, "sha256": sha256.hexdigest(), "md5": md5.hexdigest()}
        if md5.hexdigest() != published_md5:
            raise ValueError(f"{name} differs from its published checksum")
        files[name] = str(path)
    finder = AiZynthFinder(configdict={
        "expansion": {"uspto": [files["uspto_model.onnx"], files["uspto_templates.csv.gz"]]},
        "filter": {"uspto": files["uspto_filter_model.onnx"]},
        "stock": {"zinc": files["zinc_stock.hdf5"]},
        "search": {
            "iteration_limit": args.iterations,
            "time_limit": args.time_limit,
            "exclude_target_from_stock": True,
            "return_first": False,
        },
    })
    finder.expansion_policy.select("uspto")
    finder.filter_policy.select("uspto")
    finder.stock.select("zinc")
    finder.target_smiles = args.smiles
    record["target_in_original_stock"] = finder.target_mol in finder.stock
    probes = {s: Molecule(smiles=s) for s in dict.fromkeys(args.check_stock + args.exclude_stock)}
    record["original_stock_queries"] = {s: mol in finder.stock for s, mol in probes.items()}
    finder.prepare_tree()
    for s in args.exclude_stock:
        finder.stock.exclude(probes[s])
    # MCTS draws from the global RNGs only to break ties. Recording whether the
    # streams moved tells a later reader if the seed could have changed anything.
    before = (random.getstate(), np.random.get_state()[1].tobytes(), np.random.get_state()[2])
    finder.tree_search()
    finder.build_routes()
    after = (random.getstate(), np.random.get_state()[1].tobytes(), np.random.get_state()[2])
    record["rng_consumed"] = {"python_random": before[0] != after[0],
                              "numpy_random": before[1:] != after[1:]}
    record["search_stats"] = finder.search_stats
    record["statistics"] = finder.extract_statistics()
    routes = []
    for rank, tree in enumerate(finder.routes.reaction_trees, 1):
        raw_tree = tree.to_dict(include_metadata=True)
        routes.append({
            "rank": rank,
            "is_solved": tree.is_solved,
            "scores": finder.routes.all_scores[rank - 1],
            "forward_steps": forward_steps(raw_tree),
            "tree": raw_tree,
        })
    record["routes"] = routes
    record["status"] = "solved" if any(route["is_solved"] for route in routes) else "no_solved_route"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smiles", required=True)
    parser.add_argument("--data", type=Path, required=True, help="Directory with public model and stock files")
    parser.add_argument("--output", type=Path, required=True, help="Destination JSON file")
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--time-limit", type=int, default=120, help="Search wall time limit in seconds")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--check-stock", action="append", default=[], metavar="SMILES")
    parser.add_argument("--exclude-stock", action="append", default=[], metavar="SMILES")
    args = parser.parse_args()
    if min(args.iterations, args.time_limit) < 1:
        parser.error("iterations and time limit must be positive")
    record = {
        "model": "AiZynthFinder",
        "repository": "https://github.com/MolecularAI/aizynthfinder",
        "input_smiles": args.smiles,
        "search_settings": {
            "algorithm": "mcts", "expansion": "uspto", "filter": "uspto", "stock": "zinc",
            "exclude_target_from_stock": True, "return_first": False,
            "iterations": args.iterations, "time_limit_seconds": args.time_limit, "seed": args.seed,
            "additional_stock_exclusions": args.exclude_stock,
        },
        "public_data": {},
    }
    try:
        search(args, record)
    except Exception as exc:
        record.update(status="execution_error", error={"type": type(exc).__name__, "message": str(exc)})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, encoding="utf-8", delete=False) as temp:
        json.dump(record, temp, ensure_ascii=False, indent=2, default=json_number)
        temp.write("\n")
    Path(temp.name).replace(args.output)
    print(record["status"], args.output)
    if record["status"] == "execution_error":
        print(record["error"])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
