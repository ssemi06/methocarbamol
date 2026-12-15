"""Recalculate acidity, base counts, external controls and distance/error statistics from saved inputs."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from statistics import correlation, mean, median

import numpy as np

from forward_check import score
from mopac_pka import read_sites


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def midranks(values):
    ordered = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0]*len(values)
    i = 0
    while i < len(ordered):
        end = i+1
        while end < len(ordered) and values[ordered[end]] == values[ordered[i]]:
            end += 1
        for idx in ordered[i:end]:
            ranks[idx] = (i+1+end)/2
        i = end
    return ranks


def error_distribution(domain, target_groups):
    rows = domain["test_neighbours"]
    distances = [1-row["max_tanimoto"] for row in rows]
    errors = [abs(row["observed_yield_percent"]-row["predicted_yield_percent"]) for row in rows]
    if not all(abs(error-row["absolute_error_percentage_points"]) < 1e-9
               for error, row in zip(errors, rows, strict=True)):
        raise ValueError("Test errors differ from stored predictions.")
    # Round tolerance only at named bin boundaries (e.g. 1 - 0.8).
    bins = []
    for lower, upper in [(0,0),(0,.2),(.2,.4),(.4,.6),(.6,.8),(.8,1)]:
        indices = [i for i,d in enumerate(distances) if (d == 0 if upper == 0 else lower < round(d,12) <= upper)]
        group = [errors[i] for i in indices]
        if not group:
            continue
        q1, middle, q3 = np.quantile(group, [.25,.5,.75], method="linear")
        bins.append({"lower_exclusive":lower,"upper_inclusive":upper,"n":len(group),
                     "median_distance":median(distances[i] for i in indices),"q25":float(q1),
                     "median":float(middle),"q75":float(q3),"mae":mean(group)})
    if sum(b["n"] for b in bins) != len(rows):
        raise ValueError("A test row was lost during binning.")
    targets = {row["id"]:row for row in domain["targets"]}
    unique = []
    for label, ids in target_groups.items():
        reps = [targets[key] for key in ids]
        if len({(r["reaction_smiles"],r["max_tanimoto"]) for r in reps}) != 1:
            raise ValueError("Combined stages are different reactions.")
        d = 1-reps[0]["max_tanimoto"]
        unique.append({"stage":label, "distance":d, "inside_test_range":min(distances)<=d<=max(distances),
                       "measured_absolute_error":None, "target_prediction_interval":None})
    return {"n":len(errors),"max_test_distance":max(distances),"spearman_rho":correlation(midranks(distances),midranks(errors)),
            "bins":bins,"targets":unique,"interval":"Observed test interquartile ranges are descriptive, not target prediction intervals."}


def temperature_bounds(candidate):
    """Read the highest temperature a saved condition candidate still allows."""
    if "temperature_C" in candidate:
        value = round(float(candidate["temperature_C"]), 2)
        return {"temperature_text": f"{value:.1f} °C", "temperature_upper_C": value,
                "temperature_upper_is_exclusive": False}
    text = candidate.get("temperature_bin_C")
    if text is None:
        return {"temperature_text": None, "temperature_upper_C": None,
                "temperature_upper_is_exclusive": None}
    match = re.fullmatch(r"[\[(]\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*([\])])", text)
    if not match:
        raise ValueError(f"Unreadable temperature bin: {text}")
    return {"temperature_text": f"{float(match[1]):.0f} °C 이상 {float(match[2]):.0f} °C 미만"
                                if match[3] == ")" else text,
            "temperature_upper_C": float(match[2]), "temperature_upper_is_exclusive": match[3] == ")"}


def condition_overlap(spec, recs):
    """Compare the saved R5 candidates with the published degradation window."""
    window = spec["degradation_reference"]
    rated = [r for r in recs if r["temperature_upper_C"] is not None]
    hottest = max(rated, key=lambda r: r["temperature_upper_C"])
    return {"degradation": window, "candidates_total": len(recs),
            "aqueous_candidates": sum(r["medium"] == "aqueous" for r in recs),
            "protic_candidates": sum(r["medium"] == "protic_nonaqueous" for r in recs),
            "hydroxide_candidates": sum(r["category"] == "alkoxide_base" for r in recs),
            "candidates_with_temperature": len(rated),
            "highest_recommended_C": hottest["temperature_upper_C"],
            "highest_is_exclusive_bound": hottest["temperature_upper_is_exclusive"],
            "degradation_floor_C": window["temperature_min_C"],
            "temperature_gap_C": round(window["temperature_min_C"] - hottest["temperature_upper_C"], 2),
            "overlapping_candidates": sum(
                r["medium"] == "aqueous" and r["temperature_upper_C"] is not None
                and r["temperature_upper_C"] >= window["temperature_min_C"] for r in recs)}


def calculate(study, spec_path):
    study, spec_path = study.resolve(), spec_path.resolve()
    spec = read(spec_path)
    paths = {spec_path}
    def load(rel):
        path = study/rel
        paths.add(path)
        return read(path)

    comparison = load(spec["mopac_comparison"])
    base = (study/spec["mopac_comparison"]).parent
    sites = {int(h):o for h,o in spec["hydrogen_oxygens"].items()}
    center, terminal = (spec["oxygen_sites"][s] for s in ("center","terminal"))
    pka = []
    for run in comparison["conformers"]:
        runs = [("gas",base.parent/run["baseline_output"],run["baseline_sites"])]
        for state in run["solvent_geometries"]:
            runs.append((state["protocol"], base/(state["pka"]["job"]+".out"),state["pka"]["sites"]))
        for geometry,path,stored in runs:
            paths.add(path)
            parsed = read_sites(path.read_text(errors="replace"), sites)
            if parsed != stored:
                raise ValueError(f"Published numbers differ from original O–H output: {path.name}")
            values = {v["oxygen"]:v["pKa"] for v in parsed}
            gap = round(values[terminal]-values[center], 3)
            pka.append({"geometry":geometry,"conformer":run["conformer"],"middle":values[center],
                        "terminal":values[terminal],"delta":gap,"abs_delta_above_single_site_rmse":abs(gap)>spec["benchmark"]["rmse"]})
    recs = []
    counts = Counter()
    for model, filename in spec["condition_sources"].items():
        source = load(filename)
        matched = [r for r in source["results"] if r["id"]==spec["condition_id"]]
        if len(matched)!=1 or [r["rank"] for r in matched[0]["top3"]] != [1,2,3]:
            raise ValueError("Incomplete or duplicated set of condition ranks.")
        for candidate in matched[0]["top3"]:
            selected = [spec["component_roles"][s] for s in candidate["components"]]
            roles = {s[1] for s in selected}
            if not roles or not roles <= {"solvent","amine","alkoxide_base"}:
                raise ValueError("Incomplete base classification.")
            category = "alkoxide_base" if "alkoxide_base" in roles else "amine" if "amine" in roles else "solvent_only"
            counts[category] += 1
            media = {spec["component_media"][s] for s in candidate["components"]}
            if not media or not media <= {"aqueous","protic_nonaqueous","aprotic_nonaqueous"}:
                raise ValueError("Incomplete medium classification.")
            recs.append({"model":model,"rank":candidate["rank"],"components":candidate["components"],
                         "names":[s[0] for s in selected],"category":category,
                         "medium":"aqueous" if "aqueous" in media
                                  else "protic_nonaqueous" if "protic_nonaqueous" in media
                                  else "aprotic_nonaqueous",
                         **temperature_bounds(candidate)})
    domain = load(spec["drfp_domain"])
    regio = study/spec["regio_dir"]
    for name in ("inputs","protocol","predictions","assessment"):
        paths.add(regio/(name+".json"))
    protocol, predictions = (read(regio/(n+".json")) for n in ("protocol","predictions"))
    if not sha(regio/"inputs.json")==protocol["blinded_input_sha256"]==predictions["inputs_sha256"]:
        raise ValueError("Positive-control inference used different inputs.")
    scored = score(regio/"protocol.json",regio/"predictions.json")
    if scored != read(regio/"assessment.json"):
        raise ValueError("Positive-control ranks differ from the registered graph scoring.")
    positives = [v["target_ranks"]["terminal_major"] for v in scored["results"]]
    audit = load(spec["audit_dir"]+"/assessment.json")
    attribution = None
    if spec.get("attribution_audit"):
        attribution = load(spec["attribution_audit"]["assessment"])
        registered = study/spec["attribution_audit"]["protocol"]
        paths.add(registered)
        recorded = hashlib.sha256(json.dumps(read(registered),ensure_ascii=False,sort_keys=True)
                                  .encode("utf-8")).hexdigest()
        if recorded != attribution["protocol_sha256"] or any(attribution["clean_flagged"].values()):
            raise ValueError("Wrong attribution protocol or flagged clean report.")
    benchmark = None
    if spec.get("regio_benchmark"):
        files = {key: study/path for key, path in spec["regio_benchmark"].items()}
        for path in files.values():
            paths.add(path)
        brief = read(files["summary"])
        for key in ("assessment", "consistency"):
            if hashlib.sha256(files[key].read_bytes()).hexdigest() not in brief["sources_sha256"].values():
                raise ValueError(f"Benchmark summary does not match {key}.")
        scores, moved = read(files["assessment"]), read(files["consistency"])
        registered = read(files["protocol"])
        sites = Counter(row["recorded_site"] for row in scores["rule_baseline"]["cases"])
        benchmark = {"columns": brief["columns"], "rows": brief["rows"], "model": brief["model"],
                     "total": scores["total"], "top1": scores["top1"]["count"],
                     "site_informative": scores["site_choice"]["informative"],
                     "site_correct": scores["site_choice"]["correct"],
                     "phosphorylation": scores["by_class"].get("인산화"),
                     "rule": {k: v for k, v in scores["rule_baseline"].items() if k != "cases"},
                     "paired": scores["model_vs_rule"],
                     "perturbed": {"comparable": moved["comparable"],
                                   "kept": moved["recorded_site_first"]["after"]},
                     "corpus_rows": registered["corpus"]["rows"],
                     "candidates": registered["selection"]["candidates"],
                     "class_counts": registered["selection"]["class_counts"],
                     "site_counts": dict(sites.most_common()),
                     "statistics": brief.get("statistics", {})}
    registration = study/spec["audit_dir"]/"protocol.json"
    paths.add(registration)
    if sha(registration)!=audit["protocol_sha256"] or any(audit["clean_flagged"].values()):
        raise ValueError("Wrong mutation protocol or flagged clean report.")
    patents = load(spec["patent_search"])
    count_rows = sum(c["rows"] for c in patents["corpora"])
    hits = [item for corpus in patents["corpora"] for item in corpus["hits"]]
    overlap = {}
    for key in patents["steps"]:
        h = [row for row in hits if row["product_query"]==key]
        same = [row for row in h if row["all_model_precursors_present"]]
        overlap[key] = {"product_mentions":len(h), "distinct_patents":sorted({r["patent"] for r in h}),
                        "complete_precursor_mentions":len(same),"complete_precursor_patents":sorted({r["patent"] for r in same})}
    return {"sources_sha256":{p.relative_to(study).as_posix():sha(p) for p in sorted(paths)},
            "pka":{"benchmark":spec["benchmark"],"records":pka},
            "bases":{"counts":{k:counts[k] for k in ("alkoxide_base","amine","solvent_only")},"candidates":recs},
            "drfp":error_distribution(domain,spec["target_groups"]),
            "positive_control":{"n":len(positives),"rank1_hits":sum(1 in r for r in positives),
                                "top5_hits":sum(bool(r) for r in positives),"scores":scored["results"]},
            "condition_overlap":condition_overlap(spec,recs),
            "mutations":{k:audit[k] for k in ("total","caught","clean_flagged")},
            **({"regio_benchmark": benchmark} if benchmark else {}),
            **({"attribution":{k:attribution[k] for k in ("report_dir","total","caught","by_category")}}
               if attribution else {}),
            "patents":{"rows":count_rows,"invalid_formula_candidates":sum(c["unparsed_candidate_components"] for c in patents["corpora"]),
                       "malformed_rows":sum(c["missing_or_malformed_product"] for c in patents["corpora"]),
                       "overlap":overlap}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("study","spec","out"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    result=calculate(args.study,args.spec)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
