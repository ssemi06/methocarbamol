"""Verify a literature yield comparison and a product-blind forward run for a report."""
import math

from forward_check import FILES, MODEL, REVISION, digest, graph, model_input, score


def literature_yields(study, spec, use):
    folder = study / spec["yield_directory"]
    baseline = study / spec["comparator_directory"]
    manifest = use(folder / "inputs.json")
    route = study / spec["route_source"]
    routes = use(route)["routes"]
    selected = next(item for item in routes if item["rank"] == manifest["route_rank"])
    step = selected["forward_steps"][manifest["forward_step_index_one_based"] - 1]
    if digest(route) != manifest["route_sha256"] or step["reaction_smiles"] != manifest["raw_reaction"]:
        raise ValueError("Literature comparator does not match the original route step.")
    yields = {}
    cases = manifest["reactions"]
    for model in ("yieldbert", "drfp"):
        run = use(folder / (model + ".json"))
        previous = use(baseline / (model + ".json"))
        if run["model"] != model or run["status"] != "completed" or run["inputs"] != cases:
            raise ValueError("Literature assay and model inputs differ.")
        settings = run["settings"]
        keys = ("weight_sha256", "checkpoint") if model == "yieldbert" else ("data_sha256", "split_sha256", "regressor")
        if any(settings[k] != previous["settings"][k] for k in keys):
            raise ValueError("Literature comparison did not use the same model.")
        if model == "drfp" and not math.isclose(settings["test_mae_percentage_points"],
                                                previous["settings"]["test_mae_percentage_points"], abs_tol=1e-8):
            raise ValueError("The DRFP holdout result changed.")
        if model == "yieldbert":
            for x, y in zip(settings["holdout_controls"], previous["settings"]["holdout_controls"], strict=True):
                if not math.isclose(x["predicted_percent"], y["predicted_percent"], abs_tol=1e-4):
                    raise ValueError("The Yield-BERT controls changed.")
        if [r["id"] for r in run["results"]] != [r["id"] for r in cases]:
            raise ValueError("Unexpected set of literature runs.")
        yields[model] = {r["id"]: r["raw_output_percent"] for r in run["results"]}
    rows, differences, facts = [], [], []
    for case in cases:
        rid = case["id"]
        left, _, product = case["reaction_smiles"].split(">")
        if (not left.startswith(".".join(step["reactants"]) + ".") or graph(product) != graph(step["product"])
                or case["source_url"] != spec["source_url"]):
            raise ValueError("The measured and predicted reaction do not describe the same intermediate.")
        measured = case["measured_yield_percent"]
        bert, drfp = (yields[m][rid] for m in ("yieldbert", "drfp"))
        rows.append([spec["labels"][rid], bert, drfp, measured])
        differences.extend((measured - bert, measured - drfp))
        facts.append(f"{spec['labels'][rid]}: 반응 온도 {case['experimental_temperature_C']} °C, "
                     f"분석 수율 {measured:.1f}%, Yield-BERT {bert:.2f}%, DRFP 회귀 {drfp:.2f}%.")
    lo, hi = min(differences), max(differences)
    facts.insert(0, f"{manifest['route_rank']}순위 경로의 {manifest['forward_step_index_one_based']}단계, "
                    f"{spec['substrate_names']}에서 {spec['product_name']} 형성. 메토카르바몰의 마지막 합성 단계는 별도.")
    facts.extend([f"실측 분석 수율에서 모델 출력을 뺀 차이 범위 {lo:.1f}–{hi:.1f} %p.",
                  "회귀기에 입력한 것은 반응물·촉매·생성물이며 온도·당량·시간은 제외.",
                  f"{spec['isolation']['example']}의 {spec['isolation']['endpoint']} {spec['isolation']['percent']}%. 분석 수율과 측정 시점이 다르다."])
    return rows, facts


def forward_results(study, spec, use):
    folder = study / spec["directory"]
    protocol, predictions, assessment = (folder / n for n in ("protocol.json", "predictions.json", "assessment.json"))
    entries = use(folder / "inputs.json")["cases"]
    plan, run, checked = use(protocol), use(predictions), use(assessment)
    if (run["model"] != MODEL or run["revision"] != REVISION or run["files_sha256"] != FILES
            or [model_input(c) for c in entries] != [r["model_input"] for r in run["results"]]):
        raise ValueError("Forward model or inference prompts differ from the declared run.")
    if run["inputs_sha256"] != digest(folder / "inputs.json") or score(protocol, predictions) != checked:
        raise ValueError("Forward assessment and registered outputs differ.")
    if [e["id"] for e in entries] != list(plan["predefined_targets"]):
        raise ValueError("Forward inputs and expected cases differ.")
    rows, facts = [], []
    for rec in checked["results"]:
        label = spec["cases"][rec["id"]]
        ranks = rec["target_ranks"]
        def display(key):
            found = ranks[key]
            return "·".join(str(i) for i in found) + "위" if found else "상위 5개에 없음"
        name = spec["product_names"].get(rec["top1"], rec["top1"] or "해석 불가")
        tested = [f"{label['targets'][key]} {display(key)}" for key in ranks]
        rows.append([label["label"], name, "\n".join(tested)])
        stage = plan["predefined_targets"][rec["id"]]["stage"]
        subject = f"{stage}에서 " if label["label"].startswith(stage + " ") else ""
        facts.append(f"{label['label']}. {subject}첫 후보 {name}. 구조별 순위: {', '.join(tested)}.")
    verdicts = {r["id"]: r["target_ranks"] for r in checked["results"]}
    first_products = {r["id"]: r["top1"] for r in checked["results"]}
    panels = []
    for panel in spec.get("panels", []):
        if "first_in" in panel:
            case = panel["first_in"]
            panels.append({"smiles": first_products[case], "title": panel["title"],
                           "rank": plan["predefined_targets"][case]["stage"] + " 1위"})
            continue
        cells = panel["cases"]
        structures = {graph(plan["predefined_targets"][case]["targets"][panel["target"]]) for case in cells}
        if len(structures) != 1:
            raise ValueError("A panel cannot combine different product structures.")
        labels = []
        for case in cells:
            found = verdicts[case][panel["target"]]
            stage = plan["predefined_targets"][case]["stage"]
            labels.append(stage + " " + (f"{found[0]}위" if found else "상위 5개 밖"))
        panels.append({"smiles": structures.pop(), "title": panel["title"], "rank": "  /  ".join(labels)})
    return rows, facts, run, panels
