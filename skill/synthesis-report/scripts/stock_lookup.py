"""Query the public ZINC stock for a list of molecules without running a search."""

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

ZINC = ("zinc_stock.hdf5", "https://ndownloader.figshare.com/files/23086469", "00de71724ec1d4a8463c1b0d8a5d0941")


def lookup(data, smiles):
    import onnxruntime  # noqa: F401  (load before pandas pulls in pyarrow on Windows)
    from aizynthfinder.chem import Molecule
    from aizynthfinder.context.stock import Stock

    name, url, published_md5 = ZINC
    path = (data / name).resolve()
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            md5.update(chunk)
            sha256.update(chunk)
    if md5.hexdigest() != published_md5:
        raise ValueError("zinc_stock.hdf5 differs from its published checksum")
    stock = Stock()
    stock.load_from_config(zinc=str(path))
    stock.select("zinc")
    return {
        "stock": "zinc",
        "source": {"file": name, "url": url, "sha256": sha256.hexdigest(), "md5": md5.hexdigest()},
        "versions": {n: version(n) for n in ("aizynthfinder", "rdkit")},
        "queries": {s: Molecule(smiles=s) in stock for s in dict.fromkeys(smiles)},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--smiles", action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = lookup(args.data, args.smiles)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result["queries"], ensure_ascii=False))
