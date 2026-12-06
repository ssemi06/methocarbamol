"""Generate product-blind top-five predictions, then score preregistered structures separately."""
import argparse
import hashlib
import json
from pathlib import Path

from rdkit import Chem


MODEL = "sagawa/ReactionT5v2-forward-USPTO_MIT"
REVISION = "260cf4aa7e6f55b1a9db1e328f48701cd3fd7cfc"
WEIGHTS = "b5fdde934cb203742547527154c3af33560a143e606118dcea81076f0e4ab458"
REPOSITORY = "https://github.com/sagawatatsuya/ReactionT5v2"
FILES = {"config.json": "c637cdad4f34d56a638ac6031e742a407b2ed6b9d2d674f1e8bc8cb02034ae90",
         "generation_config.json": "aed028489d41ae6a673920da9d103f2f58a650c3fbc50bd880b35e30a481dba6",
         "model.safetensors": WEIGHTS,
         "special_tokens_map.json": "a19f21a50f05b46cbbad085149d520ab1bc843a43976a08693df39f6ccc796d4",
         "tokenizer.json": "0ef5dc3e20dbfd2a3cafafbbbb61c3de27bc88372e0d96771d2b5fffe9cc0ed0",
         "tokenizer_config.json": "28ddd7e807d75d1b217963c1d15e8e5d57d3e5404999a25ef4e352de78daff5a"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def graph(smiles, stereo=True):
    mol = Chem.MolFromSmiles(smiles) if smiles else None
    return Chem.MolToSmiles(mol, isomericSmiles=stereo) if mol else None


def model_input(case):
    if set(case) != {"id", "reactants", "reagents"} or not case["reactants"]:
        raise ValueError("Provide only identifiers, reactants and reagents.")
    if any(">" in part or graph(part) is None for part in case["reactants"] + case["reagents"]):
        raise ValueError("Invalid left-side SMILES.")
    reagents = graph(".".join(case["reagents"])) if case["reagents"] else " "
    return "REACTANT:" + ".".join(case["reactants"]) + "REAGENT:" + reagents


def predict(inputs, model_dir):
    import torch
    import transformers
    from rdkit import rdBase
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    if model_dir is None:
        from huggingface_hub import snapshot_download
        model_dir = Path(snapshot_download(MODEL, revision=REVISION, allow_patterns=list(FILES)))
    hashes = {name: digest(model_dir / name) for name in FILES}
    if hashes != FILES:
        raise ValueError("Checkpoint differs from the registered release.")
    model = AutoModelForSeq2SeqLM.from_pretrained(model_dir, local_files_only=True).to("cpu").eval()
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    torch.manual_seed(42)
    torch.set_num_threads(4)
    settings = dict(num_beams=5, num_return_sequences=5, min_length=1, max_length=300, do_sample=False)
    cases = read(inputs)["cases"]
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Case IDs must be unique.")
    outputs = []
    with torch.inference_mode():
        for case in cases:
            prompt = model_input(case)
            if len(tokenizer(prompt)["input_ids"]) > 400:
                raise ValueError("Input would be truncated.")
            tokens = tokenizer(prompt, max_length=400, padding="max_length", return_tensors="pt")
            output = model.generate(**tokens, **settings, return_dict_in_generate=True, output_scores=True)
            beams = []
            for rank, (seq, score) in enumerate(zip(output.sequences, output.sequences_scores, strict=True), 1):
                raw = tokenizer.decode(seq, skip_special_tokens=True).replace(" ", "").rstrip(".")
                beams.append({"rank": rank, "smiles": raw, "score": float(score)})
            outputs.append({"id": case["id"], "model_input": prompt, "beams": beams})
    return {"model": MODEL, "revision": REVISION, "source": REPOSITORY,
            "settings": settings, "files_sha256": hashes, "device": "cpu",
            "versions": {"torch": str(torch.__version__), "transformers": transformers.__version__, "rdkit": rdBase.rdkitVersion},
            "inputs_sha256": digest(inputs), "results": outputs}


def score(protocol_path, run_path):
    protocol, run = read(protocol_path), read(run_path)
    cases = protocol["predefined_targets"]
    if (protocol["blinded_input_sha256"] != run["inputs_sha256"]
            or [r["id"] for r in run["results"]] != list(cases)):
        raise ValueError("Registered cases and predictions differ.")
    results = []
    for rec in run["results"]:
        expected = cases[rec["id"]]
        ranks = [b["rank"] for b in rec["beams"]]
        if ranks != list(range(1, 6)):
            raise ValueError("Exactly five raw beam slots are required.")
        structures = [graph(b["smiles"], stereo=False) for b in rec["beams"]]
        targets = {name: graph(smi, stereo=False) for name, smi in expected["targets"].items()}
        if any(smi is None for smi in targets.values()) or len(set(targets.values())) != len(targets):
            raise ValueError("Invalid or indistinguishable registered products.")
        matches = {name: [r for r, s in zip(ranks, structures, strict=True) if s == smi]
                   for name, smi in targets.items()}
        results.append({"id": rec["id"], "stage": expected["stage"], "top1": structures[0],
                        "target_ranks": matches, "valid_slots": sum(s is not None for s in structures),
                        "distinct_valid_graphs": len(set(structures) - {None})})
    return {"protocol_sha256": digest(protocol_path), "predictions_sha256": digest(run_path), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="mode", required=True)
    p = subs.add_parser("predict")
    p.add_argument("--inputs", required=True, type=Path)
    p.add_argument("--model-dir", type=Path)
    s = subs.add_parser("score")
    s.add_argument("--protocol", required=True, type=Path)
    s.add_argument("--predictions", required=True, type=Path)
    for sub in (p, s):
        sub.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = predict(args.inputs, args.model_dir) if args.mode == "predict" else score(args.protocol, args.predictions)
    save(args.out, result)
