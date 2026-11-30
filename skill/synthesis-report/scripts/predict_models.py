"""Run a selected model on identified forward reactions; preserve per-input provenance."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
from pathlib import Path


def hash_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def drfp_encode(smiles):
    import numpy as np
    from drfp import DrfpEncoder

    return np.asarray(DrfpEncoder.encode(list(smiles), n_folded_length=2048,
                      radius=3, rings=True, include_hydrogens=True), dtype=np.uint8)


def drfp_dataset(cache):
    import pickle
    import pandas as pd

    csv = cache / "az_no_rdkit.csv"
    idx = cache / "train_test_idxs.pickle"
    expected = "0252f5d8abc1eeceb86293bcc790ee4592eca5491c3c1977be51b72244196319"
    if hash_file(idx) != expected:
        raise ValueError("DRFP split file differs from the pinned upstream version.")
    data = pd.read_csv(csv)
    with idx.open("rb") as stream:
        folds = pickle.load(stream)
    train, test = folds["train_idx"][1], folds["test_idx"][1]
    smiles = (
        data.reactant_smiles
        + "."
        + data.solvent_smiles
        + "."
        + data.base_smiles
        + ">>"
        + data.product_smiles
    )
    return smiles, data["yield"].to_numpy(), train, test


def fit_drfp_regressor(fingerprints, yields):
    from sklearn.ensemble import RandomForestRegressor

    regressor = RandomForestRegressor(n_estimators=1000, random_state=42, n_jobs=4)
    return regressor.fit(fingerprints, yields)


def drfp_predictions(rows, cache):
    import numpy as np
    from sklearn.metrics import mean_absolute_error, r2_score

    smiles, y, train, test = drfp_dataset(cache)
    x = drfp_encode(smiles)
    regressor = fit_drfp_regressor(x[train], y[train])
    yhat = regressor.predict(x[test])
    targets = drfp_encode(row["reaction_smiles"] for row in rows)
    predictions = regressor.predict(targets)
    spreads = np.std([tree.predict(targets) for tree in regressor.estimators_], axis=0)
    info = {
        "repository": "https://github.com/reymond-group/drfp",
        "revision": "f3b713446a3c869d56d1f40ae4884e5ade796c83",
        "data_sha256": hash_file(cache / "az_no_rdkit.csv"),
        "split_sha256": hash_file(cache / "train_test_idxs.pickle"),
        "training": "AstraZeneca ELN C–N coupling",
        "training_input": "reactants, solvent, base >> product",
        "split": 1,
        "training_rows": len(train),
        "test_rows": len(test),
        "test_mae_percentage_points": float(mean_absolute_error(y[test], yhat)),
        "test_r2": float(r2_score(y[test], yhat)),
        "constant_mean_baseline_mae": float(
            np.mean(np.abs(y[test] - np.mean(y[train])))
        ),
        "regressor": "RandomForestRegressor(n_estimators=1000,random_state=42), unique train indices",
        "encoder": "DRFP, 2048 bits, radius 3, rings and explicit hydrogens enabled",
    }
    return info, [
        yield_record(row, "drfp", pred, tree_sd_percentage_points=float(sd))
        for row, pred, sd in zip(rows, predictions, spreads)
    ]


def yield_record(row, model, value, **diagnostics):
    checks = row.get("yield_checks", {}).get(model, {})
    class_match = checks.get("class_match", row.get("matches_buchwald_hartwig"))
    input_match = checks.get("input_match", row.get("contains_training_conditions"))
    applicable = class_match is True and input_match is True
    return dict(
        id=row["id"],
        raw_output_percent=float(value),
        applicable=applicable,
        reportable_yield_percent=float(value) if applicable else None,
        **diagnostics,
    )


def predict_bert(rows, cache):
    import pandas as pd
    import torch
    from transformers import BertForSequenceClassification
    from predict_torch import tokens_to_ids

    path = cache / "yieldbert"
    sheet = pd.read_excel(
        path / "Dreher_and_Doyle_input_data.xlsx", sheet_name="FullCV_01"
    )
    train = sheet["Output"].iloc[:2767]
    mean, std = float(train.mean()), float(train.std())
    model, diagnostic = BertForSequenceClassification.from_pretrained(
        path, num_labels=1, output_loading_info=True
    )
    if diagnostic["missing_keys"] or diagnostic["mismatched_keys"]:
        raise ValueError(f"Incomplete checkpoint load: {diagnostic}")
    model.eval()
    with torch.inference_mode():

        def infer(smiles):
            ids = tokens_to_ids(path, smiles, max_length=300)
            logits = model(input_ids=ids).logits.item()
            return logits, logits * std + mean

        result = []
        for row in rows:
            logits, pred = infer(row["reaction_smiles"])
            result.append(
                yield_record(row, "yieldbert", pred, normalized_output=logits)
            )
        control = json.loads(
            Path(__file__)
            .with_name("predict_yield_controls.json")
            .read_text(encoding="utf-8")
        )
        for record in control:
            _, value = infer(record["reaction_smiles"])
            record.update(
                predicted_percent=value,
                error_percentage_points=value - record["observed_percent"],
            )
    info = {
        "repository": "https://github.com/rxn4chemistry/rxn_yields",
        "revision": "d9e6b87ce1b881978490d68bfc00021e3b48127a",
        "checkpoint": "FullCV_01_split_2768/checkpoint-1730-epoch-10",
        "weight_sha256": hash_file(path / "pytorch_model.bin"),
        "training": "Buchwald–Hartwig coupling, substrates + ligand, base, additive, catalyst >> product",
        "training_mean_percent": mean,
        "training_std_percent": std,
        "holdout_controls": control,
        "scale": "Raw de-standardized model output; no clipping.",
    }
    return info, result


def askcos_predictions(rows, cache):
    checkout = cache / "askcos"
    sys.path.insert(0, str(checkout))
    root = checkout / "app/resources/models/context/v2"
    os.environ["app_V2_DIR"] = str(root)
    from app.v2.services.config.config import DEFAULT_FP_SMALL_CONFIG
    from predict_askcos import load_recommender

    model = load_recommender(DEFAULT_FP_SMALL_CONFIG)
    example = "ClCC1CO1.Oc1cccc2ccccc12>>c1ccc2c(OCC3CO3)cccc2c1"
    control = model.recommend(example, [], 3)
    expected_components = [
        ["CN(C)C=O", "O", "[NaH]"],
        ["CN(C)C=O", "[NaH]"],
        ["O", "O[Na]"],
    ]
    expected_temperatures = [290.5477882325649, 291.2844713151455, 312.0747007727623]
    expected_scores = [0.012031731579068, 0.011616664982095886, 0.009301150211866477]
    found = [sorted(r["reagents"]) for r in control]
    delta_t = max(
        abs(r["temperature"] - ref) for r, ref in zip(control, expected_temperatures)
    )
    delta_score = max(
        abs(r["reagents_score"] - ref) for r, ref in zip(control, expected_scores)
    )
    if (
        found != [sorted(r) for r in expected_components]
        or delta_t > 0.1
        or delta_score > 0.0001
    ):
        raise ValueError(f"ASKCOS source reference mismatch: {control}")
    records = []
    for row in rows:
        raw = model.recommend(row["reaction_smiles"], [], 3)
        ranked = [
            {
                "rank": i,
                "components": list(candidate["reagents"]),
                "temperature_K": candidate["temperature"],
                "temperature_C": float(candidate["temperature"]) - 273.15,
                "score": candidate["reagents_score"],
            }
            for i, candidate in enumerate(raw, 1)
        ]
        records.append({"id": row["id"], "raw": raw, "top3": ranked})
    return {
        "repository": "https://gitlab.com/mlpds_mit/askcosv2/context_recommender",
        "revision": "d3422bf7681d6dd62abec214ac2ddbb319d6031f",
        "configuration": "ASKCOS v2 FP 2048-bit, radius 3, native recommend(), empty supplied reagents; top 3",
        "data_revision": "30c4bf7de1deb81b942dd06fc3ed12fbfb6f8dcc",
        "reference_reaction": example,
        "reference_control": control,
        "reference_max_error_K": delta_t,
        "reference_max_score_difference": delta_score,
    }, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model", choices=["askcos", "parrot", "yieldbert", "drfp"], required=True
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument(
        "--out", type=Path, required=True, help="output JSON file for this model"
    )
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    inputs = json.loads(args.input.read_text(encoding="utf-8-sig"))["reactions"]
    if not inputs or len({r["id"] for r in inputs}) != len(inputs):
        parser.error("Reactions must have distinct identifiers.")
    # Unbalanced, product-conditioned transformations are condition probes, not yield inputs.
    rows = [
        r
        for r in inputs
        if r["kind"] != "structure_probe" or args.model in {"askcos", "parrot"}
    ]
    result = {"model": args.model, "inputs": rows, "python": platform.python_version()}
    packages = {
        "askcos": ["tensorflow", "rdkit", "numpy"],
        "parrot": ["torch", "transformers", "rdkit"],
        "drfp": ["drfp", "scikit-learn", "rdkit", "numpy"],
        "yieldbert": ["torch", "transformers", "pandas"],
    }
    try:
        result["versions"] = {
            p: importlib.metadata.version(p) for p in packages[args.model]
        }
        if args.model == "parrot":
            from predict_torch import parrot_predictions

            runner = parrot_predictions
        else:
            runner = {
                "askcos": askcos_predictions,
                "yieldbert": predict_bert,
                "drfp": drfp_predictions,
            }[args.model]
        result["settings"], result["results"] = runner(rows, args.cache.resolve())
        result["status"] = "completed"
    except Exception as exc:
        result.update(status="failed", error_type=type(exc).__name__, error=str(exc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".writing")
    tmp.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=lambda x: x.item())
        + "\n",
        encoding="utf-8",
    )
    tmp.replace(args.out)
    if result["status"] != "completed":
        sys.exit(f"{args.model}: {result['error_type']}: {result['error']}")


if __name__ == "__main__":
    main()
