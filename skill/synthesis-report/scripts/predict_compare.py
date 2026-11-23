"""Summarize exact top-three component-set overlap across two product-conditioned inputs."""

import argparse
import json
from pathlib import Path

from rdkit import Chem


def signature(candidate):
    # Combine components before canonicalization so ionic salt notations and component order compare consistently.
    pieces = candidate.get("components", [])
    if not pieces:
        return ""
    molecule = Chem.MolFromSmiles(".".join(pieces))
    if molecule is None:
        return ".".join(sorted(pieces))
    return Chem.MolToSmiles(molecule)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inputs",
        type=Path,
        nargs="+",
        required=True,
        help="completed condition-model JSON files",
    )
    parser.add_argument("--pair", nargs=2, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "pair": args.pair,
        "comparison": "Exact normalized component sets; temperature, role and scores excluded; unique candidates in top three.",
        "models": [],
    }
    for path in args.inputs:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("status") != "completed":
            report["models"].append(
                {
                    "model": data["model"],
                    "status": "unavailable",
                    "error": data.get("error"),
                }
            )
            continue
        by_id = {r["id"]: r for r in data["results"]}
        ordered = [[signature(c) for c in by_id[r]["top3"][:3]] for r in args.pair]
        left, right = map(set, ordered)
        shared = left & right
        report["models"].append(
            {
                "model": data["model"],
                "signature_by_rank": dict(zip(args.pair, ordered)),
                "unique_counts": [len(left), len(right)],
                "intersection_count": len(shared),
                "union_count": len(left | right),
                "jaccard": len(shared) / len(left | right) if left | right else None,
                "identical_top1": ordered[0][:1] == ordered[1][:1],
                "matching_rank_count": sum(x == y for x, y in zip(*ordered)),
            }
        )
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
