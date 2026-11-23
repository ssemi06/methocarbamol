"""Fetch official model inputs into an external cache. Uses Python stdlib and requests."""

import argparse
import concurrent.futures
import hashlib
from pathlib import Path
import shutil
import subprocess
import time
import zipfile
import requests

YIELD_REV = "d9e6b87ce1b881978490d68bfc00021e3b48127a"
DRFP_REV = "f3b713446a3c869d56d1f40ae4884e5ade796c83"
ASKCOS_REV = "d3422bf7681d6dd62abec214ac2ddbb319d6031f"
ASKCOS_DATA_REV = "30c4bf7de1deb81b942dd06fc3ed12fbfb6f8dcc"
# Last byte used by trainable tensors in the four pinned TensorFlow bundle indices.
# Training counters and optimizer slots follow these prefixes in the original shards.
INFERENCE_BYTES = {
    "model-densegraph-04-4.27.hdf5.final-tf.20191118": 222597168,
    "model-densegraph-40-0.02.hdf5.final-tf.20191118": 176353296,
    "model-densegraph-48-0.00.hdf5.final-tf.20191118": 222597168,
    "model-densegraph-04-0.05.hdf5.final-tf.20191118": 14690308,
}
INFERENCE_SHA256 = {
    "model-densegraph-04-4.27.hdf5.final-tf.20191118": "2fb8a825c1755f314dfc00b04bdee2fbf7614ce2979022a05711e6fd63ef9eaf",
    "model-densegraph-40-0.02.hdf5.final-tf.20191118": "3822a139808da1ceec24a6f8345b735e17fc5c21f69811db763af6189f90c1fe",
    "model-densegraph-48-0.00.hdf5.final-tf.20191118": "aca4b284a9963684e68e0648c8ab417ab230d85164eb864eded42f687f8f3f3d",
    "model-densegraph-04-0.05.hdf5.final-tf.20191118": "084af4607fbf0af3ded92754f23d86fd55f2fe1ba58bc86f86540fe99c23ed1d",
}
DRIVE = "https://drive.usercontent.google.com/download?export=download&confirm=t&id="


def download(url, destination):
    if destination.is_file() and destination.stat().st_size:
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(destination.suffix + ".part")
    for attempt in range(3):
        try:
            with requests.get(url, stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                with temp.open("wb") as stream:
                    for block in response.iter_content(1024 * 1024):
                        stream.write(block)
            temp.replace(destination)
            return destination
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2)


def download_ranges(url, target, size, checksum=None):
    """Download independent chunks and verify the completed archive/blob before publishing it."""
    if target.exists() and target.stat().st_size == size:
        with target.open("rb") as stream:
            if (
                not checksum
                or hashlib.file_digest(stream, "sha256").hexdigest() == checksum
            ):
                return target
    folder = target.parent / (target.name + ".chunks")
    folder.mkdir(parents=True, exist_ok=True)
    step = 4 * 1024 * 1024

    def fetch(start):
        end = min(size, start + step) - 1
        part = folder / str(start)
        if part.exists() and part.stat().st_size == end - start + 1:
            return part
        for attempt in range(4):
            try:
                resp = requests.get(
                    url, headers={"Range": f"bytes={start}-{end}"}, timeout=(20, 150)
                )
                resp.raise_for_status()
                if (
                    resp.headers.get("Content-Range", "").split("/")[0]
                    != f"bytes {start}-{end}"
                    or len(resp.content) != end - start + 1
                ):
                    raise IOError("Server did not return the requested range")
                part.write_bytes(resp.content)
                return part
            except (requests.RequestException, IOError):
                if attempt == 3:
                    raise

    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        parts = list(pool.map(fetch, range(0, size, step)))
    temp = target.with_suffix(target.suffix + ".assembling")
    with temp.open("wb") as dest:
        for part in parts:
            with part.open("rb") as source:
                shutil.copyfileobj(source, dest)
    if checksum:
        with temp.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                raise ValueError("Checkpoint SHA-256 mismatch")
    temp.replace(target)
    for part in parts:
        part.unlink()
    folder.rmdir()
    return target


def fetch_parrot(cache):
    path = cache / "parrot-parameters"
    path.mkdir(parents=True, exist_ok=True)
    weights = download_ranges(
        DRIVE + "1gFV2KdVKaLCTeb3nrzopyYHXbM0G_cr_",
        cache / "parrot-weights.zip",
        100979102,
        "ecd8d06cf76a66f8d59cc0259d90f9a8083f0851ff693fda4d09554b8b35610c",
    )
    with zipfile.ZipFile(weights) as archive:
        for name in ("config.json", "pytorch_model.bin", "vocab.txt"):
            entries = [
                m
                for m in archive.namelist()
                if m.endswith("/" + name) and "__MACOSX" not in m
            ]
            if len(entries) != 1:
                raise ValueError(
                    f"Unexpected checkpoint archive entries for {name}: {entries}"
                )
            with archive.open(entries[0]) as src, (path / name).open("wb") as dest:
                shutil.copyfileobj(src, dest)


def fetch_askcos(cache):
    repo = cache / "askcos"
    if not (repo / ".git").is_dir():
        subprocess.run(
            [
                "git",
                "clone",
                "https://gitlab.com/mlpds_mit/askcosv2/context_recommender.git",
                str(repo),
            ],
            check=True,
        )
    subprocess.run(["git", "-C", str(repo), "checkout", ASKCOS_REV], check=True)
    destination = repo / "app/resources/models/context/v2"
    upstream = "ASKCOS/askcos-data-legacy-v1/" + ASKCOS_DATA_REV + "/models/context/v2/"
    raw_url = "https://raw.githubusercontent.com/" + upstream
    media_url = "https://media.githubusercontent.com/media/" + upstream
    folders = [
        "stage1/fp_multicategorical_50_input_reagents_fplength2048_fpradius3/model-densegraph-04-4.27.hdf5.final-tf.20191118",
        "stage2/50_temperature_regression_fp_baseline_fp2048/model-densegraph-40-0.02.hdf5.final-tf.20191118",
        "stage3/50_amount_regression_fp_baseline_fp2048/model-densegraph-48-0.00.hdf5.final-tf.20191118",
        "stage3/50_amount_reactant_regression_fp_baseline_fp2048_dense512/model-densegraph-04-0.05.hdf5.final-tf.20191118",
    ]
    download(
        raw_url + "stage0/reagents_list_minocc100.json",
        destination / "stage0/reagents_list_minocc100.json",
    )

    def fetch_model(folder):
        for name in [
            "saved_model.pb",
            "variables/variables.index",
            "variables/variables.data-00000-of-00001",
        ]:
            key = folder + "/" + name
            if name.endswith("00001"):
                r = requests.get(raw_url + key, timeout=90)
                r.raise_for_status()
                oid, size = r.text.strip().splitlines()[1:3]
                total = int(size.split()[1])
                target = destination / key
                if target.exists() and target.stat().st_size == total:
                    with target.open("rb") as stream:
                        if (
                            hashlib.file_digest(stream, "sha256").hexdigest()
                            == oid.split(":")[1]
                        ):
                            continue
                # TensorFlow's BundleReader verifies each trainable tensor's CRC from the original index.
                download_ranges(
                    media_url + key,
                    target,
                    INFERENCE_BYTES[Path(folder).name],
                    INFERENCE_SHA256[Path(folder).name],
                )
            else:
                download(raw_url + key, destination / key)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch_model, folders))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--model", choices=["askcos", "parrot", "yieldbert", "drfp"], required=True
    )
    p.add_argument("--cache", type=Path, required=True)
    a = p.parse_args()
    cache = a.cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    if a.model == "askcos":
        fetch_askcos(cache)
    elif a.model == "parrot":
        fetch_parrot(cache)
    else:
        if a.model == "yieldbert":
            base = f"https://raw.githubusercontent.com/rxn4chemistry/rxn_yields/{YIELD_REV}/"
            prefix = "trained_models/buchwald_hartwig/FullCV_01_split_2768/checkpoint-1730-epoch-10/"
            weight_name = "pytorch_model.bin"
            download_ranges(
                base + prefix + weight_name,
                cache / "yieldbert" / weight_name,
                26748635,
                "3e03bdaaff4b50c38bcdba966447562ebc6db71e747391afaeaa1f58320b4210",
            )
            names = ["config.json", "vocab.txt"]
            jobs = [(base + prefix + n, cache / "yieldbert" / n) for n in names]
            sheet = "Dreher_and_Doyle_input_data.xlsx"
            jobs.append(
                (base + "data/Buchwald-Hartwig/" + sheet, cache / "yieldbert" / sheet)
            )
        else:
            base = f"https://raw.githubusercontent.com/reymond-group/drfp/{DRFP_REV}/data/az/"
            jobs = [
                (base + n, cache / n)
                for n in ("az_no_rdkit.csv", "train_test_idxs.pickle")
            ]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            for path in pool.map(lambda pair: download(*pair), jobs):
                print(path.name)


if __name__ == "__main__":
    main()
