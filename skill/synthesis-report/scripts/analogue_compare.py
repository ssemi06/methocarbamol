"""Compare one target with a near analogue across the route, condition, acidity and geometry runs.

Every printed value is read from a saved run; nothing in this file is typed by hand except the
row labels and the literature pKa entries, which carry their own source in the spec.
"""

import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def templates(run, rank):
    """Template codes and policy probabilities of one saved route, root reaction first."""
    route = next(r for r in run["routes"] if r["rank"] == rank)
    codes = []

    def walk(node):
        meta = node.get("metadata") or {}
        if "template_code" in meta:
            codes.append((meta["template_code"], meta.get("policy_probability")))
        for child in node.get("children", []) or []:
            walk(child)

    walk(route["tree"])
    return codes


def final_step_template(run, rank):
    # The root reaction is visited first: it is the step that makes the target.
    return templates(run, rank)[0]


def route_steps(run, rank):
    route = next(r for r in run["routes"] if r["rank"] == rank)
    return route["forward_steps"]


def tied_ranks(run):
    best = max(r["scores"]["state score"] for r in run["routes"])
    return [r["rank"] for r in run["routes"] if r["scores"]["state score"] == best]


def names(spec, smiles):
    return spec["names"].get(smiles, smiles)


def condition_text(spec, run, step_id, kind):
    entry = next(r for r in run["results"] if r["id"] == step_id)
    top = entry["top3"][0]
    parts = " + ".join(names(spec, s) for s in top["components"]) or "성분 없음"
    if kind == "askcos":
        return f'{parts} · {top["temperature_C"]:.1f} °C'
    if kind == "quarc":
        low, high = top["temperature_bin_C"].strip("[)").split(", ")
        return f'{parts} · {float(low):g} 이상 {float(high):g} 미만 °C'
    return parts


def pka_range(summary, oxygen):
    values = [site["pKa"] for conf in summary["conformers"] for site in conf["sites"] if site["oxygen"] == oxygen]
    low, high = min(values), max(values)
    return (f"{low:.3f}" if low == high else f"{low:.3f}–{high:.3f}"), values


def diol_ranking(summary, terminal, middle):
    """How often the middle O-H carries the lower PM6 index, conformer by conformer."""
    lower_middle = 0
    total = 0
    for conf in summary["conformers"]:
        sites = {site["oxygen"]: site["pKa"] for site in conf["sites"]}
        if terminal in sites and middle in sites:
            total += 1
            lower_middle += sites[middle] < sites[terminal]
    return lower_middle, total


def forward_rank(assessment, case_id, name):
    entry = next(r for r in assessment["results"] if r["id"] == case_id)
    ranks = entry["target_ranks"].get(name) or []
    return f"{ranks[0]}위" if ranks else "상위 5위 밖"


def build(study, spec):
    paths = set()

    def load(rel):
        path = study / rel
        paths.add(path)
        return read(path)

    sides = {}
    for key in ("reference", "analogue"):
        side = spec[key]
        runs = {name: load(rel) for name, rel in side["runs"].items()}
        sides[key] = {"spec": side, "runs": runs}

    rows = []

    def row(label, make):
        rows.append([label, make("reference"), make("analogue")])

    def route(key):
        return sides[key]["runs"]["aizynth"]

    def take(key, name):
        return sides[key]["runs"][name]

    row("대표 경로의 마지막 단계 템플릿 · 정책 확률", lambda k: "%d · %.4f" % final_step_template(
        route(k), sides[k]["spec"]["main_rank"]))
    row("1순위와 같은 점수로 묶인 경로", lambda k: "%d개" % len(tied_ranks(route(k))))
    row("동점 경로의 전구체 생성 템플릿 · 정책 확률", lambda k: "%d · %.4f" % templates(
        route(k), sides[k]["spec"]["unrealistic_rank"])[1])
    row("ZINC 재고 · 페놀 / 다이올", lambda k: " / ".join(
        "있음" if load(spec["stock"])["queries"][s] else "없음" for s in
        (sides[k]["spec"]["phenol"], sides[k]["spec"]["diol"])))
    row("ASKCOS v2 FP 1순위 · 개환 단계", lambda k: condition_text(
        spec, take(k, "askcos"), sides[k]["spec"]["opening_id"], "askcos"))
    row("ASKCOS QUARC 1순위 · 개환 단계", lambda k: condition_text(
        spec, take(k, "quarc"), sides[k]["spec"]["opening_id"], "quarc"))
    row("Parrot 1순위 · 개환 단계", lambda k: condition_text(
        spec, take(k, "parrot"), sides[k]["spec"]["opening_id"], "parrot"))
    row("PM6 페놀 O–H 지표 · 형태 3개", lambda k: pka_range(
        take(k, "phenol_pka"), sides[k]["spec"]["phenol_oxygen"])[0])
    row("같은 자리의 수용액 문헌 pKa", lambda k: sides[k]["spec"]["phenol_literature"])
    row("다이올 PM6 · 가운데 자리가 더 산성인 형태", lambda k: "%d / %d" % diol_ranking(
        take(k, "diol_pka"), sides[k]["spec"]["diol_terminal"], sides[k]["spec"]["diol_middle"]))
    row("3D 접근 거리 중앙값 · 말단 / 가운데", lambda k: " / ".join(
        "%.2f Å" % take(k, "diol_3d")["sites"][str(o)]["median_A"]
        for o in (sides[k]["spec"]["diol_terminal"], sides[k]["spec"]["diol_middle"])))
    row("말단이 더 넓은 형태", lambda k: "%d / %d" % (
        take(k, "diol_3d")["sites"][str(sides[k]["spec"]["diol_terminal"])]["larger_in_paired_conformers"],
        take(k, "diol_3d")["retained"]))
    row("정방향 모델에서 약물이 나온 순위 · 개환 / 카바모일화", lambda k: " / ".join(
        forward_rank(take(k, "forward"), case, "drug") for case in sides[k]["spec"]["forward_cases"]))

    return {"sources_sha256": {p.relative_to(study).as_posix(): sha(p) for p in sorted(paths)},
            "columns": ["비교 항목", spec["reference"]["label"], spec["analogue"]["label"]],
            "rows": rows,
            "targets": {k: {"name": sides[k]["spec"]["label"], "smiles": sides[k]["spec"]["smiles"]}
                        for k in sides}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = build(args.study, read(args.spec))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result["rows"], ensure_ascii=False, indent=1))
