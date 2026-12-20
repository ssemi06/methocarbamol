"""Call an ASKCOS QUARC call-sync endpoint (set ASKCOS_URL), preserving service output per reaction."""

import argparse
import datetime
import json
import os
from pathlib import Path

import requests

# The public MIT endpoint used for the archived runs (2026-11-23) now returns 404.
# Kept only so --reuse can still match archived results recorded against it.
LEGACY_ENDPOINT = "https://askcos.mit.edu/api/context/quarc/call-sync"
# Full call-sync URL of a reachable ASKCOS deployment, e.g. a local askcos2_core
# (https://gitlab.com/mlpds_mit/askcosv2/askcos2_core). No default: the public API is gone.
ENDPOINT = os.environ.get("ASKCOS_URL", "").strip() or None
MISSING_ENDPOINT = (
    "ASKCOS_URL is not set. The public endpoint " + LEGACY_ENDPOINT + " has returned 404 "
    "since 2026-11-23. Deploy ASKCOS locally (https://gitlab.com/mlpds_mit/askcosv2/askcos2_core) "
    "and set ASKCOS_URL to its QUARC call-sync URL, or rerun with --reuse on an archived output."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="Reuse archived successful requests with identical payloads",
    )
    args = parser.parse_args()
    rows = json.loads(args.input.read_text(encoding="utf-8-sig"))["reactions"]
    endpoint = ENDPOINT or LEGACY_ENDPOINT
    out = {
        "model": "ASKCOS hosted QUARC",
        "endpoint": endpoint,
        # Source code reference. The original https://askcos.mit.edu/openapi.json was the
        # public API as called on 2026-11-23 (2026-11-23 호출 당시 공개 API); it now returns 404.
        "openapi": "https://gitlab.com/mlpds_mit/askcosv2/context_recommender",
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "parameters": {"top_k": 3},
        "interpretation": "Hosted version, distinct from the local FP checkpoint. Temperature bins are in °C; agent roles unspecified.",
        "inputs": rows,
        "results": [],
    }
    previous = {}
    if args.reuse and args.out.is_file():
        archive = json.loads(args.out.read_text(encoding="utf-8"))
        if archive.get("endpoint") == endpoint:
            for entry in archive["results"]:
                if entry.get("status") == "completed":
                    copy = dict(entry)
                    copy.setdefault("request_time_utc", archive["timestamp_utc"])
                    previous[json.dumps(entry["request"], sort_keys=True)] = copy
    for row in rows:
        query = row.get("mapped_reaction_smiles", row["reaction_smiles"])
        request = {"smiles": [query], "top_k": 3}
        signature = json.dumps(request, sort_keys=True)
        if signature in previous:
            record = dict(previous[signature], id=row["id"])
            out["results"].append(record)
            continue
        if ENDPOINT is None:
            raise SystemExit(MISSING_ENDPOINT)
        record = {
            "id": row["id"],
            "request": request,
            "request_time_utc": datetime.datetime.now(
                datetime.timezone.utc
            ).isoformat(),
        }
        try:
            r = requests.post(endpoint, json=request, timeout=(20, 150))
            record["http_status"] = r.status_code
            record["raw"] = r.json()
            r.raise_for_status()
            payload = record["raw"]
            if payload["status_code"] != 200:
                raise ValueError(str(payload.get("message", "API rejected input")))
            result = payload["result"][0]
            if not result.get("predictions"):
                raise ValueError(str(result.get("message", "No condition returned")))
            record["top3"] = [
                {
                    "rank": p["rank"],
                    "components": p["agents"],
                    "temperature_bin_C": p["temperature"],
                    "score": p["score"],
                }
                for p in result["predictions"][:3]
            ]
            record["status"] = "completed"
            previous[signature] = record
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
        ) as exc:
            record.update(status="failed", error=str(exc))
        out["results"].append(record)
    out["status"] = (
        "completed"
        if all(r["status"] == "completed" for r in out["results"])
        else "partial"
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".writing")
    tmp.write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tmp.replace(args.out)


if __name__ == "__main__":
    main()
