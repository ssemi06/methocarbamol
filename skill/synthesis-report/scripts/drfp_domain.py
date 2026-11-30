"""Compare DRFP fingerprints with training rows and replay held-out yield errors."""
import argparse
import json
from importlib.metadata import version
from pathlib import Path

import numpy as np
from rdkit import DataStructs

from predict_models import drfp_dataset, drfp_encode, fit_drfp_regressor, hash_file


def bit_vectors(fingerprints):
    packed = np.packbits(fingerprints, axis=1, bitorder="little")
    return [DataStructs.CreateFromBinaryText(row.tobytes()) for row in packed]


def summarize_errors(errors):
    count = len(errors)
    return {"count": count, "mae_percentage_points": float(np.mean(errors)) if count else None}


def compare(run_file, cache):
    run = json.loads(run_file.read_text(encoding="utf-8-sig"))
    settings = run["settings"]
    if run["model"] != "drfp" or run["status"] != "completed" or settings["split"] != 1:
        raise ValueError("Expected a completed DRFP regression run using AZ split 1.")
    for name, key in [("az_no_rdkit.csv", "data_sha256"), ("train_test_idxs.pickle", "split_sha256")]:
        if hash_file(cache / name) != settings[key]:
            raise ValueError(f"{name} differs from the regression run.")
    for name in ("drfp", "rdkit", "numpy", "scikit-learn"):
        if version(name) != run["versions"][name]:
            raise ValueError(f"{name} version differs from the regression run.")
    smiles, yields, train, test = drfp_dataset(cache)
    train, test = [int(i) for i in train], [int(i) for i in test]
    if (len(train) != len(set(train)) or len(test) != len(set(test)) or set(train) & set(test)
            or (len(train), len(test)) != (settings["training_rows"], settings["test_rows"])):
        raise ValueError("Unexpected training/test index overlap or sample counts.")
    fingerprints = drfp_encode(smiles)
    regressor = fit_drfp_regressor(fingerprints[train], yields[train])
    # Sum the fitted trees in a fixed order when saving row-level predictions.
    regressor.set_params(n_jobs=1)
    predictions = regressor.predict(fingerprints[test])
    dataset = bit_vectors(fingerprints)
    bank = [dataset[i] for i in train]

    def nearest(query):
        similarities = DataStructs.BulkTanimotoSimilarity(query, bank)
        best = max(similarities)
        ties = sorted(i for i, score in zip(train, similarities) if score == best)
        match = dataset[ties[0]]
        return {"max_tanimoto":best, "nearest_train_rows":ties,
                "intersection_bits":(query & match).GetNumOnBits(), "union_bits":(query | match).GetNumOnBits()}

    held_out = []
    for i, predicted in zip(test, predictions, strict=True):
        observed = float(yields[i])
        held_out.append({
            "test_row": i,
            **nearest(dataset[i]),
            "observed_yield_percent": observed,
            "predicted_yield_percent": float(predicted),
            "absolute_error_percentage_points": abs(float(predicted) - observed),
        })
    reference = np.array([r["max_tanimoto"] for r in held_out])
    errors = np.array([r["absolute_error_percentage_points"] for r in held_out])
    exact = reference == 1.0
    grouped_errors = {
        "identical_fingerprint": summarize_errors(errors[exact]),
        "different_fingerprint": summarize_errors(errors[~exact]),
        "all": summarize_errors(errors),
    }
    if not np.isclose(grouped_errors["all"]["mae_percentage_points"], settings["test_mae_percentage_points"],
                      atol=1e-8, rtol=0):
        raise ValueError("The replayed test MAE differs from the original DRFP regression run.")
    inputs = run["inputs"]
    targets = []
    target_bits = drfp_encode(r["reaction_smiles"] for r in inputs)
    for row, query in zip(inputs, bit_vectors(target_bits), strict=True):
        result = nearest(query)
        result.update(id=row["id"], reaction_smiles=row["reaction_smiles"],
                      first_nearest_train_reaction=smiles.iloc[result["nearest_train_rows"][0]],
                      test_rows_at_or_below=int(np.count_nonzero(reference <= result["max_tanimoto"])))
        targets.append(result)
    quantiles = np.quantile(reference, [0, .25, .5, .75, 1], method="linear").tolist()
    return {"regression_run_sha256":hash_file(run_file), "data_sha256":settings["data_sha256"],
            "split_sha256":settings["split_sha256"], "repository":settings["repository"],
            "revision":settings["revision"], "versions":run["versions"], "encoder":settings["encoder"],
            "training_input":settings["training_input"], "split":1, "training_rows":len(train), "test_rows":len(test),
            "metric":"binary Tanimoto, intersection / union; maximum over training rows only",
            "row_numbers":"zero-based positions in az_no_rdkit.csv; all tied nearest training rows retained",
            "quantile_method":"linear", "test_distribution":dict(zip(["min","q1","median","q3","max"],quantiles)),
            "test_exact_fingerprint_matches":int(np.count_nonzero(exact)),
            "test_yield_mae_by_fingerprint":grouped_errors,
            "targets":targets, "test_neighbours":held_out}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = compare(args.run, args.cache)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Test quantiles:", result["test_distribution"])
    for group_name, group in result["test_yield_mae_by_fingerprint"].items():
        mae = group["mae_percentage_points"]
        display = f"{mae:.2f} %p" if mae is not None else "n/a"
        print(f"{group_name}: n={group['count']}, yield MAE={display}")
    for target in result["targets"]:
        print(target["id"], target["max_tanimoto"], target["test_rows_at_or_below"])
