"""Call the publicly documented MIT ASKCOS QUARC service, preserving service output per reaction."""

import argparse
import datetime
import json
from pathlib import Path

import requests

ENDPOINT = "https://askcos.mit.edu/api/context/quarc/call-sync"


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
    out = {
        "model": "ASKCOS hosted QUARC",
        "endpoint": ENDPOINT,
        "openapi": "https://askcos.mit.edu/openapi.json",
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "parameters": {"top_k": 3},
        "interpretation": "Hosted version, distinct from the local FP checkpoint. Temperature bins are in °C; agent roles unspecified.",
        "inputs": rows,
        "results": [],
    }
    previous = {}
    if args.reuse and args.out.is_file():
        archive = json.loads(args.out.read_text(encoding="utf-8"))
        if archive.get("endpoint") == ENDPOINT:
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
        record = {
            "id": row["id"],
            "request": request,
            "request_time_utc": datetime.datetime.now(
                datetime.timezone.utc
            ).isoformat(),
        }
        try:
            r = requests.post(ENDPOINT, json=request, timeout=(20, 150))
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
