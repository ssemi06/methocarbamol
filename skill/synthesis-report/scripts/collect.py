"""Collect molecular route, condition, yield and physical-property runs from a study directory."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from rdkit import Chem
from rdkit.Chem import rdMolDescriptors
from aizynth_compare import describe
from report_tables import model_inventory, stage_decisions
from condition_yields import report_rows


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def canonical(smiles):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return smiles
    for atom in mol.GetAtoms():
        atom.SetAtomMapNum(0)
    return Chem.MolToSmiles(mol)


def temperature_interval(value):
    match = re.fullmatch(r"\[(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)\)", str(value))
    if match:
        lower, upper = map(float, match.groups())
        return f"{lower:g} 이상 {upper:g} 미만"
    return str(value)


def reaction_key(rxn):
    return tuple(canonical(part) if part else "" for part in rxn.split(">"))


def tied_forward_routes(run):
    routes = run.get("routes", [])
    if not routes or not routes[0].get("scores"):
        return []
    tied = [route for route in routes if route.get("scores") == routes[0]["scores"]]
    if len(tied) < 2:
        return []
    checks = []
    for route in tied:
        record = describe(route, require_templates=False)
        for step in record["steps"]:
            reactants = Chem.MolFromSmiles(".".join(step["precursors"]))
            product = Chem.MolFromSmiles(step["product"])
            left, right = (Counter(a.GetSymbol() for a in mol.GetAtoms() if a.GetAtomicNum() > 1)
                           for mol in (reactants, product))
            step["reactant_formula"] = rdMolDescriptors.CalcMolFormula(reactants)
            step["product_formula"] = rdMolDescriptors.CalcMolFormula(product)
            step["heavy_atom_excess_reactants"] = dict(left - right)
            step["heavy_atom_excess_product"] = dict(right - left)
        checks.append(record)
    return checks


# A reader point is evidence handed to the writing model, and the writer reuses the breath
# it is given: a 200-character note with six values comes back as a 200-character sentence.
# Splitting is done here, where no word is rewritten — only the separators a reader already
# reads as a full stop become one (SKILL 3.0 호흡).
FACT_SPLIT = re.compile(r"(?<=[가-힣A-Za-z)\]%])\.\s+(?=[가-힣A-Z(\[])")
FACT_CHARS = 140


def split_fact(text):
    """One evidence note as single sentences; every word and digit is preserved."""
    parts = []
    for piece in FACT_SPLIT.split(str(text).strip()):
        piece = piece.strip()
        if not piece:
            continue
        if not piece.endswith("."):
            piece += "."
        if len(piece) > FACT_CHARS and " · " in piece:
            parts.extend(item.strip().rstrip(".")+"." for item in piece.split(" · ") if item.strip())
        else:
            parts.append(piece)
    return parts or [str(text)]


def shorten_reader_points(points):
    """Apply the split to every reader point; the rows each point selects stay as they are."""
    shortened = {}
    for heading, item in (points or {}).items():
        if isinstance(item, dict) and isinstance(item.get("facts"), list):
            item = dict(item, facts=[sentence for fact in item["facts"] for sentence in split_fact(fact)])
        shortened[heading] = item
    return shortened


def corrected_formula_label(review):
    """An error the same manuscript fixed later is labelled as corrected, not as a bare error.

    The raw audit records the finding and, when the writer repaired it, a note naming the
    section where the correction appears. Printing only the finding told the reader the
    manuscript was wrong about the substance throughout.
    """
    label = review["formula"]
    note = review.get("additional_note", "")
    fixed = re.search(r"(\d+절)에서[^.]*(?:바로잡|정정|고쳤)", note)
    if fixed and "오기" in label:
        return f"첫 설명 오기, {fixed[1]} 정정"
    return label


# A Korean particle agrees with the final sound of the word before it, so replacing a bare
# symbol with a full name has to carry the particle over with it.
PARTICLES = {"가": "이", "는": "은", "를": "을", "와": "과", "로": "로"}


def name_impurity(text, name="β-불순물"):
    """Print the impurity's full name where a cell would otherwise show a bare Greek letter."""
    last = name[-1]
    closed = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28
    liquid = closed and (ord(last) - 0xAC00) % 28 == 8  # a final ㄹ keeps 로 and 와's open forms

    def replace(match):
        particle = match["particle"]
        if particle and closed and not (liquid and particle in ("로", "와")):
            particle = PARTICLES[particle]
        return name + (particle or "")

    return re.sub(r"β(?![-‑–‒—0-9A-Za-z])(?P<particle>[가는를와로])?", replace, str(text))


def ds_redraw(asset, study):
    """A plate exported from a viewer is redrawn at typesetting time when its raw measurements are kept.

    The caption already tells the reader which scene label belongs to which report number
    ("말단 O14(DS 번호 O4)"), so the same pairing drives the redrawn table header. The
    native exports keep their hashes; only the printed plate is drawn again.
    """
    folder = (study/asset["path"]).parent
    needed = ["ds-monitor-distances.csv", "rays.csv"]
    pairs = re.findall(r"(말단|가운데)\s*O(\d+)\s*\(DS 번호 (O\d+)\)", asset.get("caption", ""))
    if len(pairs) != 2 or not all((folder/name).is_file() for name in needed):
        return None
    sites = {role: int(number) for role, number, _ in pairs}
    return {"script": "ds_comparison",
            "folder": folder.relative_to(study).as_posix(),
            "alias": [f"{scene}=O{number}" for _, number, scene in pairs],
            "sites": [sites["가운데"], sites["말단"]],
            "inputs": [(folder/name).relative_to(study).as_posix() for name in needed]}


# case_notes.json is hashed evidence, so its older wording is replaced on reading, not in the file.
RETIRED_WORDING = ((r"빔\s*순위", "제안 순위"),
                   (r"개별 수율 오차\s막대나", "개별 수율의 예측 오차 범위나"),
                   (r"오차\s막대를 줄 수 없다", "예측 오차 범위를 제시할 수 없다"),
                   (r"오차\s막대", "예측 오차 범위"),
                   (r"이 값은 Δ의 오차 한계가 아니며", "MOPAC 개발 자료의 단일 자리 예측 오차는 Δ의 오차 한계가 아니며"))


def read_notes(path):
    text = path.read_text(encoding="utf-8-sig")
    for old, new in RETIRED_WORDING:
        text = re.sub(old, new, text)
    return json.loads(text)


def collect(study):
    raw = study/"raw"
    target = read(study/"input.json")
    notes = read_notes(study/"case_notes.json") if (study/"case_notes.json").is_file() else {}
    names = {canonical(smiles):label for smiles,label in notes.get("structure_names",{}).items()}
    sources = ["input.json"] + (["case_notes.json"] if notes else [])
    for rel,expected in notes.get("evidence_sha256",{}).items():
        path=(study/rel).resolve()
        if not path.is_relative_to(study.resolve()) or not path.is_file():
            raise ValueError(f"Missing source for case interpretation: {rel}")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Recheck case_notes.json against the changed source: {rel}")
        sources.append(rel)
    observations, steps, tables, plots, trees = [], [], {}, {}, {}
    runs, first_conditions, reported_yields = {}, {}, {}

    def use(path):
        sources.append(path.relative_to(study).as_posix())
        return read(path)

    name_path = study / "names.json"
    if name_path.is_file():
        names.update({canonical(smiles): entry["ko"] for smiles, entry in use(name_path)["compounds"].items()
                      if entry.get("ko")})
    tied_checks = {}
    route_tables = []

    def section(title, facts, keys=(), *, chapter, tool=None):
        if facts or keys:
            observations.append({"chapter":chapter,"heading":title,"findings":facts,"tables":list(keys)})
            if tool:
                observations[-1]["tool"] = tool

    def table(key,title,cols,rows):
        tables[key] = {"title":title,"columns":cols,"rows":rows}

    def label(smiles):
        key=canonical(smiles)
        return names.get(key, f"모델 SMILES {smiles}")

    def add_step(rxn, title, mapped=None):
        lhs, _, rhs = rxn.split(">")
        signature=(canonical(lhs),canonical(rhs))
        if mapped:
            ml,_,mr=mapped.split(">")
            if (canonical(ml),canonical(mr)) != signature:
                mapped=None
            else:
                lhs,rhs=ml,mr
        for recorded in steps:
            left,_,right=recorded["reaction_smiles"].split(">")
            if (canonical(left),canonical(right))==signature:
                recorded["label"]+=" / "+title
                if mapped:
                    recorded["mapped_reaction_smiles"]=mapped
                    recorded["reactants"]=[label(s) for s in lhs.split(".")]
                    recorded["products"]=[label(s) for s in rhs.split(".")]
                return
        steps.append({"reaction_smiles":rxn,"mapped_reaction_smiles":mapped,"label":title,
                      "reactants":[label(s) for s in lhs.split(".")],
                      "products":[label(s) for s in rhs.split(".")]})

    def route_tree(node, model):
        if model == "SynthEx":
            smi=node["molecule"]
            children=node.get("children",[])
        else:
            smi=node["smiles"]
            children=[child for reaction in node.get("children",[]) for child in reaction["children"]]
        return {"smiles":smi,"label":names.get(canonical(smi),""),
                "stock":node.get("in_stock",False),
                "children":[route_tree(child,model) for child in children]}

    def mapped_steps(node):
        mappings={}
        for edge in node.get("children",[]):
            backward=edge["metadata"].get("mapped_reaction_smiles")
            if backward:
                product,_,reactants=backward.split(">")
                mappings[(canonical(reactants),canonical(product))]=reactants+">>"+product
            for child in edge["children"]:
                mappings.update(mapped_steps(child))
        return mappings

    if "route_questions" in notes:
        question_table = notes["route_questions"]
        table("route-questions",question_table["title"],question_table["columns"],question_table["rows"])
        tables["route-questions"]["widths"]=[0.16,0.30,0.25,0.29]
        section("두 경로의 선택성이 정해지는 단계",[],["route-questions"],chapter=2)
    identity_keys=[]
    if target.get("comparison"):
        rows=[]
        for item in target["comparison"]:
            mol=Chem.MolFromSmiles(item["smiles"])
            rows.append([item["name"],rdMolDescriptors.CalcMolFormula(mol),
                         f"{rdMolDescriptors.CalcExactMolWt(mol):.5f}"])
        table("identity","입력 구조에서 RDKit로 계산한 분자식과 단일동위원소 질량",
              ["물질","분자식","중성 분자의 질량 (Da)"],rows)
        identity_keys.append("identity")
    section("표적과 문헌 근거",[target.get("question",target["name"]), *notes.get("selection",[])],identity_keys,chapter=1)
    facts = []
    for path in sorted((raw/"aizynth").glob("*.json")):
        if path.stem.endswith("_replay"):
            baseline=path.with_name(path.name.replace("_replay.json",".json"))
            replay=use(path)
            if baseline.is_file():
                first=read(baseline)
                if "routes" in first and first["routes"]==replay.get("routes"):
                    facts.append(f"독립 재실행에서 저장한 {len(first['routes'])}개 경로의 구조·순서·점수가 모두 일치했다.")
            continue
        run = use(path)
        if not isinstance(run,dict) or run.get("model") != "AiZynthFinder" or "input_smiles" not in run:
            continue
        if canonical(run["input_smiles"]) != canonical(target["smiles"]):
            raise ValueError("AiZynthFinder target mismatch")
        if path.stem == "baseline" or "aizynth" not in runs:
            runs["aizynth"] = run
        tag = "기본 재고" if not run["search_settings"]["additional_stock_exclusions"] else "재고 변경"
        routes = run.get("routes",[])
        if routes:
            chosen = routes[0]
            trees["tree-"+path.stem]={"root":route_tree(chosen["tree"],"AiZynthFinder"),
                                      "caption":f"AiZynthFinder {tag}의 1순위 경로. 정방향은 왼쪽에서 오른쪽이다."}
            stats=run["statistics"]
            state="말단 출발물질이 모두 재고에 포함됐다" if chosen["is_solved"] else "재고에 없는 말단 물질이 남았다"
            facts.append(f"AiZynthFinder({tag})는 경로 {stats['number_of_routes']}개를 찾았고 이 중 {stats['number_of_solved_routes']}개가 재고 기준을 충족했다. 저장된 상위 {len(routes)}개 중 1순위는 {len(chosen['forward_steps'])}단계이며 {state}.")
            tied = tied_forward_routes(run)
            if tied:
                tied_checks[path.stem] = tied
                facts.append(f"공동 최고점으로 저장된 경로는 {len(tied)}개다. 경로 점수는 수율을 뜻하지 않는다.")
                first_steps = [(route, route["steps"][0]) for route in tied if route["steps"]]
                if len({(tuple(s["precursors"]), s["product"]) for _, s in first_steps}) > 1:
                    key = f"tie-{path.stem}"
                    rows = [[str(route["rank"]), str(step["template_code"]) if step["template_code"] is not None else "미기록",
                             " + ".join(label(s) for s in step["precursors"]) + " → " + label(step["product"]),
                             step["reactant_formula"] + " → " + step["product_formula"]]
                            for route, step in first_steps]
                    table(key, f"AiZynthFinder {tag} 공동 최고점 경로의 첫 단계 · 기재된 성분의 분자식 합",
                          ["경로 순위", "템플릿", "반응물 → 생성물", "반응물 합 → 생성물"], rows)
                    tables[key]["widths"] = [.12, .12, .47, .29]
                    tables[key]["keep_together"] = True
                    route_tables.append(key)
            maps=mapped_steps(chosen["tree"])
            for i,step in enumerate(chosen["forward_steps"],1):
                add_step(step["reaction_smiles"],f"A{i} · AiZynthFinder {tag} 1순위",
                         maps.get((canonical(".".join(step["reactants"])),canonical(step["product"]))))
            rank=notes.get("comparison_rank")
            comparator=next((r for r in routes if r["rank"]==rank),None) if path.name=="baseline.json" else None
            if comparator:
                comparisons=comparator["forward_steps"]
                trees[f"tree-{path.stem}-rank-{rank}"]={"root":route_tree(comparator["tree"],"AiZynthFinder"),
                    "caption":f"AiZynthFinder {tag}의 {rank}순위 비교 경로. 전체 {len(comparisons)}단계 중 맨 오른쪽 화살표가 R{rank}다."}
                facts.append(f"비교 경로 {rank}순위는 총 {len(comparisons)}단계다. 전체 경로를 트리에 표시하고 마지막 단계 R{rank}의 조건과 선택성을 대조했다.")
                final=comparisons[-1]
                add_step(final["reaction_smiles"],f"R{rank} · AiZynthFinder {rank}순위 경로의 마지막 단계",
                         mapped_steps(comparator["tree"]).get((canonical(".".join(final["reactants"])),canonical(final["product"]))))
        else:
            facts.append(f"AiZynthFinder({tag}) 실행 상태 {run['status']}. {run.get('error',{}).get('message','반환된 경로 없음')}")
    manifest = raw/"synthex"/"manifest.json"
    if manifest.exists():
        log = use(manifest)
        runs["synthex"] = log
        if canonical(log["target"]) != canonical(target["smiles"]):
            raise ValueError("SynthEx target mismatch")
        stage_names={"strategies":"전략","routes":"경로 구성","reviewed_routes":"경로 검토","analysis":"분석"}
        stages=" · ".join(stage_names.get(s,s) for s in log["completed_stages"])
        facts.append(f"SynthEx가 완료한 단계는 {stages}이다.")
        if log.get("failure"):
            failed=log["failure"]
            facts.append(f"실행은 {stage_names.get(failed['stage'],failed['stage'])} 단계에서 종료됐다. 오류 원문은 SynthEx manifest.json에 보존했다.")
        reviewed = "reviewed_routes" in log["completed_stages"] and (raw/"synthex"/"reviewed_routes.tree.json").exists()
        tree = raw/"synthex"/("reviewed_routes.tree.json" if reviewed else "routes.tree.json")
        if tree.exists():
            disposition="검토 경로" if reviewed else "후보 경로"
            def walk(node):
                for child in node.get("children",[]):
                    walk(child)
                if node.get("reaction_smiles"):
                    add_step(node["reaction_smiles"],f"SynthEx {disposition} · "+label(node["molecule"]),
                             node.get("mapped_reaction_smiles"))
            for root in use(tree)[:1]:
                walk(root)
                trees["tree-synthex"]={"root":route_tree(root,"SynthEx"),
                                        "caption":f"SynthEx {disposition}. 말단 상자의 표시는 해당 체크포인트의 재고 기록을 따른다."}
    section("어느 결합이 생기는가",facts+notes.get("route",[]),route_tables,chapter=2)

    if "target_comparison" in notes:
        cfg=notes["target_comparison"]
        matched=use(study/cfg["comparison"])
        reference,other=matched["baseline"],matched["comparator"]
        paths=[raw/"aizynth"/"baseline.json",study/cfg["run"]]
        if [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths] != matched["source_sha256"]:
            raise ValueError("Recompute the AiZynthFinder target comparison for these route files.")
        if reference["target"] != canonical(target["smiles"]) or other["target"] != canonical(cfg["smiles"]):
            raise ValueError("Target comparison structures do not match the study.")
        other_raw=use(paths[1])
        if other_ties := tied_forward_routes(other_raw):
            tied_checks[cfg["run"]] = other_ties
        rows=[]
        for label_run,data in [(target["name"],reference),(cfg["name"],other)]:
            solved=[r for r in data["routes"] if r["solved"]]
            top=data["routes"][0] if data["routes"] else None
            codes=dict.fromkeys(str(r["steps"][-1]["template_code"]) for r in solved if top and r["score"]==top["score"])
            rows.append([label_run,f'{data["solved"]} / {data["found"]}',f'{len(solved)} / {len(data["routes"])}',
                         str(len(top["steps"])) if top else "—",
                         " · ".join(codes) or "—"])
        table("retrotargets",f'USPTO 정책·ZINC 재고 · 표적별 MCTS 반복 횟수 {reference["iterations"]}회 / {other["iterations"]}회',
              ["표적","완결 / 탐색 경로","완결 / 저장 경로","첫 경로 단계 수","공동 최고점의 마지막 템플릿"],rows)
        if "seed_control" in cfg:
            control=use(study/cfg["seed_control"])
            if control["target"] != canonical(target["smiles"]):
                raise ValueError("The seed control searched another target.")
            if control["settings_held_fixed"] != {k:v for k,v in matched["search_settings"].items() if k!="seed"}:
                raise ValueError("The seed control did not hold the comparison settings fixed.")
            for name,digest in control["source_sha256"].items():
                path=raw/"aizynth"/name if name=="baseline.json" else raw/"aizynth"/"comparisons"/name
                if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise ValueError(f"Recompute the AiZynthFinder seed control: {name} changed.")
                use(path)
        section(cfg["heading"],cfg["findings"],["retrotargets"],chapter=2)
        if other_raw.get("routes"):
            key="comparison-route"
            trees[key]={"root":route_tree(other_raw["routes"][0]["tree"],"AiZynthFinder"),
                        "caption":cfg["caption"]}
            observations[-1]["figure_keys"]=[key]

    condition_keys, condition_facts, model_ranks, probe_counts = [], [], {}, []
    thermal_inputs=[]
    yields, checks, yield_facts = [], [], []
    cond_names={"askcos":"ASKCOS v2 FP","askcos_quarc":"ASKCOS 공개 QUARC","parrot":"Parrot"}
    planned_path=raw/"predictions"/"inputs.json"
    planned={}
    predictor_inputs=[]
    if planned_path.exists():
        inputs=use(planned_path)
        if inputs.get("target_smiles") and canonical(inputs["target_smiles"])!=canonical(target["smiles"]):
            raise ValueError("The condition-model inputs refer to a different target.")
        predictor_inputs=inputs["reactions"]
        planned={r["id"]:r["reaction_smiles"] for r in predictor_inputs}
        if len(planned)!=len(predictor_inputs):
            raise ValueError("Duplicate reaction identifiers in inputs.json.")
    for model in [*cond_names,"yieldbert","drfp"]:
        path = raw/"predictions"/(model+".json")
        if not path.exists():
            continue
        run = use(path)
        runs[model] = run
        actual={r["id"]:r["reaction_smiles"] for r in run.get("inputs",[])}
        for rid,rxn in actual.items():
            if rid not in planned or reaction_key(rxn) != reaction_key(planned[rid]):
                raise ValueError(f"{model} {rid} does not match the current study's predictor inputs.")
        if any(r["id"] not in actual for r in run.get("results",[])):
            raise ValueError(f"{model} contains results without matching input reactions.")
        facts_list = condition_facts if model in cond_names else yield_facts
        if run["status"] not in ("completed","partial"):
            facts_list.append(f"{model} 실행 실패 · {run.get('error_type','')} · {run.get('error','')}")
            continue
        if model in cond_names:
            ranks = {}
            candidate_groups={}
            for reaction in run["results"]:
                rid = reaction["id"]
                ranked = reaction.get("top3",[])
                if not ranked:
                    facts_list.append(f"{cond_names[model]} · {rid} 조건 미생성. 원본에 기록된 상태 {reaction.get('status','알 수 없음')}.")
                    continue
                first = next((c for c in ranked if c["rank"] == 1), None)
                if first is not None:
                    description = " + ".join(label(s) for s in first["components"]) or "성분 공란"
                    if first.get("temperature_C") is not None:
                        description += f" · {first['temperature_C']:.1f} °C"
                    elif first.get("temperature_bin_C"):
                        description += " · "+temperature_interval(first["temperature_bin_C"])+" °C"
                    else:
                        description += " · 온도 미제공"
                    first_conditions[model, rid] = description
                if rid in notes.get("phase_step_ids",[]):
                    top=ranked[0]
                    temperature=temperature_interval(top.get("temperature_bin_C","미제공"))
                    if top.get("temperature_C") is not None:
                        temperature=f"{top['temperature_C']:.1f}"
                    solvents={canonical(s) for s in notes.get("solvent_smiles",[])}
                    for component in top["components"]:
                        if canonical(component) in solvents:
                            thermal_inputs.append([rid,cond_names[model],canonical(component),temperature])
                ranks[rid] = [tuple(sorted(canonical(s) for s in c["components"])) for c in ranked]
                group_key = (reaction_key(planned[rid]), json.dumps(ranked, sort_keys=True))
                group = candidate_groups.setdefault(group_key, {"ids": [], "candidates": ranked})
                group["ids"].append(rid)
            if candidate_groups:
                order = [step["label"].split(" · ",1)[0] for step in steps]
                priority = {rid: i for i,rid in enumerate(order)}
                groups = sorted(candidate_groups.values(),
                                key=lambda g: min(priority.get(rid,len(order)) for rid in g["ids"]))
                has_temps = any(c.get("temperature_C") is not None or c.get("temperature_bin_C")
                                for group in groups for c in group["candidates"])
                rows = []
                for group in groups:
                    ids = sorted(group["ids"],key=lambda rid: priority.get(rid,len(order)))
                    heading = " / ".join(ids)
                    detail = next((notes["stage_labels"][rid] for rid in ids if rid in notes.get("stage_labels",{})), "")
                    cells = ["후보 없음"] * 3
                    for c in group["candidates"]:
                        rank = c["rank"]
                        if rank not in (1,2,3):
                            raise ValueError(f"Unexpected rank in {model} top three: {rank}")
                        value = " + ".join(label(s) for s in c["components"]) or "성분 공란"
                        if has_temps:
                            temp = ("온도 미제공" if not c.get("temperature_bin_C") else
                                    temperature_interval(c["temperature_bin_C"])+" °C")
                            if c.get("temperature_C") is not None:
                                temp = f"{c['temperature_C']:.1f} °C"
                            value += "\n"+temp
                        cells[rank-1] = value
                    rows.append([heading+("\n"+detail if detail else ""),*cells])
                key=f"ranked-{model}"
                units = "추천 온도는 °C" if has_temps else "온도 미제공"
                table(key,f"{cond_names[model]}의 단계별 조건 후보 · {units}",["반응","1순위","2순위","3순위"],rows)
                tables[key]["widths"]=[0.16,0.28,0.28,0.28]
                condition_keys.append(key)
            probes = [r["id"] for r in run["inputs"] if r["kind"]=="structure_probe"]
            model_ranks[model]=ranks
            if len(probes)==2 and all(p in ranks for p in probes):
                a,b=(ranks[p] for p in probes)
                total=len(set(a)|set(b))
                intersect=len(set(a)&set(b))
                probe_counts.append([cond_names[model],f"{len(set(a))} / {len(set(b))}",
                                     f"{intersect} / {total}",sum(x==y for x,y in zip(a,b))])
        else:
            for row in run["results"]:
                number = row.get("reportable_yield_percent")
                name = "Yield-BERT" if model == "yieldbert" else "DRFP"
                reported_yields.setdefault(row["id"], {})[name] = number
                yields.append([row["id"],name,f"{row['raw_output_percent']:.2f}%",
                               f"{number:.2f}%" if number is not None else "적용 범위 밖"])
            cfg = run["settings"]
            shown = {"yieldbert":"Yield-BERT","drfp":"DRFP 회귀"}[model]
            if "test_mae_percentage_points" in cfg:
                checks.append([shown,f"{cfg['test_rows']}개 시험",f"MAE {cfg['test_mae_percentage_points']:.2f} %p",
                               f"평균 기준 {cfg['constant_mean_baseline_mae']:.2f} %p",
                               f"{cfg['constant_mean_baseline_mae']-cfg['test_mae_percentage_points']:.2f} %p 개선"])
            for ix,c in enumerate(cfg.get("holdout_controls",[]),1):
                checks.append([shown,c.get("id",f"대조 반응 {ix}"),f"예측 {c['predicted_percent']:.2f}%",
                               f"실측 {c['observed_percent']:.2f}%",f"절대 오차 {abs(c['predicted_percent']-c['observed_percent']):.2f} %p"])
    for other in ("askcos","askcos_quarc"):
        if other not in model_ranks or "parrot" not in model_ranks:
            continue
        rows=[]
        for rid in model_ranks[other]:
            if rid in model_ranks["parrot"]:
                a,b=(model_ranks[m][rid] for m in (other,"parrot"))
                common=set(a)&set(b)
                rows.append([rid,len(common),"같음" if a and b and a[0]==b[0] else "다름",
                            " / ".join(" + ".join(label(s) for s in combo) for combo in sorted(common)) or "—"])
        if rows:
            key="agreement-"+other
            table(key,f"같은 입력에서 {cond_names[other]}와 Parrot의 상위 세 조건 비교",
                  ["반응","공통 조합 수","1위 성분 조합","공통 조합"],rows)
            condition_keys.append(key)
    donor_file=raw/"predictions"/"donor"/"comparison.json"
    if donor_file.is_file():
        donor=use(donor_file)
        prediction_dir=raw/"predictions"
        for filename,expected in donor["input_sha256"].items():
            origin,name=filename.split("/")
            path=(prediction_dir if origin=="original" else donor_file.parent)/name
            if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
                raise ValueError(f"Regenerate the donor comparison after changing {path.name}")
            sources.append(path.relative_to(study).as_posix())
        pairs=donor["pair_order"]
        rows,top_rows=[],[]
        for model,data in donor["models"].items():
            rows.append([cond_names[model],*[f"{s['intersection_count']}/{s['union_count']}" for s in data["comparisons"]]])
            entries=[]
            for rid in pairs[1]:
                top=data["top1"][rid]
                temp=f"{top['temperature_C']:.1f} °C" if "temperature_C" in top else (
                    temperature_interval(top["temperature_bin_C"])+" °C" if "temperature_bin_C" in top else "온도 미제공")
                entries.append(" + ".join(label(s) for s in top["components"])+" · "+temp)
            top_rows.append([cond_names[model],*entries])
        pair_labels = notes.get("donor_pair_labels", {})
        pair_headers = [" ↔ ".join(pair) for pair in pairs]
        table("donor-overlap","상위 세 추천 중 공통 성분 조합 수 / 전체 고유 조합 수",
              ["모델", *[pair_labels.get(h,h) for h in pair_headers]],rows)
        tables["donor-overlap"]["widths"] = [0.20] + [0.80/len(pairs)]*len(pairs)
        table("donor-top","공급체를 넣었을 때 각 모델의 1순위",["모델",*pairs[1]],top_rows)
    elif probe_counts:
        table("probes","두 생성물 입력 비교 · 성분만 비교하고 온도·투입량은 제외",
              ["모델","각 입력의 고유 조합 수","공통 / 전체 고유 조합","같은 순위의 일치 수"],probe_counts)
        condition_keys.insert(0,"probes")
    appendix = []
    paired_file = raw/"predictions"/"condition-yields"/"inputs.json"
    if paired_file.is_file():
        paired_manifest = read(paired_file)
        providers = paired_manifest["models"]
        rows = [[stage + (" · "+notes["stage_labels"][stage] if stage in notes.get("stage_labels",{}) else ""),
                 *[first_conditions.get((m,stage),"미제공") for m in providers]] for stage in paired_manifest["stages"]]
        table("condition-main","실제 경로 단계에 대한 모델별 1순위 추천",["단계",*[cond_names[m] for m in providers]],rows)
        appendix.extend(condition_keys)
        condition_keys = ["condition-main"]
    section("같은 단계에서 추천 조건은 얼마나 일치하는가",condition_facts+notes.get("conditions",[]),condition_keys,chapter=3)
    if donor_file.is_file():
        main_donor = ["donor-overlap","donor-top"]
        if paired_file.is_file():
            appendix.append(main_donor.pop())
        section("공급체와 생성물을 바꾸면 조건 추천이 달라지는가",notes.get("donor",[]),main_donor,chapter=3)
    yield_keys=[]
    performance_keys=[]
    if yields:
        # An input id that names the same reaction as a numbered step is printed with that
        # step beside it, so a lone "S1" row is not read as a separate stage (SKILL 3.3).
        step_ids = {step["label"].split(" · ",1)[0] for step in steps}
        twins = {}
        for rid, rxn in planned.items():
            twins.setdefault(reaction_key(rxn),[]).append(rid)
        for row in yields:
            named = [x for x in twins.get(reaction_key(planned[row[0]]),[]) if x in step_ids] \
                    if row[0] in planned else []
            if row[0] not in step_ids and len(named) == 1:
                row[0] = f"{row[0]} (= {named[0]})"
        table("yields","조건 성분을 추가하기 전의 수율 회귀 출력과 적용 판정",["단계","모델","원시 출력","보고 가능 수율"],yields)
        (appendix if paired_file.is_file() else yield_keys).append("yields")
    if paired_file.is_file():
        columns, rows, outcomes = report_rows(raw/"predictions", use, label)
        focus = notes.get("yield_focus_stage")
        if focus and not any(r[0] == focus for r in rows):
            raise ValueError("Unknown focus stage in the condition-specific yield comparison.")
        for extra, group in ((False,[r for r in rows if not focus or r[0]==focus]),
                             (True,[r for r in rows if focus and r[0]!=focus])):
            if group:
                key = "condition-yields-other" if extra else "condition-yields"
                caption = " · ".join(dict.fromkeys(r[0] for r in group))
                table(key,caption+"의 조건별 수율 모델 원시 출력 · 온도는 모델 입력에서 제외",columns,group)
                tables[key]["widths"] = ([.07,.19,.27,.15,.16,.16] if len(columns)==6 else [.09,.20,.31,.20,.20])
                (appendix if extra else yield_keys).append(key)
        for rid, result in outcomes.items():
            reported_yields.setdefault(rid,{}).update(result)
        if focus:
            focused = [r for r in rows if r[0] == focus and "미제공" not in r[3:5]]
            if focused:
                plots["condition-yield-outputs"] = {
                    "axis":"수율 모델의 원시 출력 (%)", "labels":["Yield-BERT","DRFP 회귀"],
                    "rows":[[r[1],float(r[3]),float(r[4])] for r in focused],
                    "percent_axis":True, "markers":["o","D"], "colors":["#176A8B","#A55515"],
                    "caption":f"{focus}의 같은 반응식에 각 모델의 1순위 성분을 넣었다. 원은 Yield-BERT, 마름모는 DRFP 회귀의 출력이다. 각 행의 성분과 학습 반응과의 유사도는 표에서 읽을 수 있다. 온도는 수율 회귀에 입력하지 않았다."}
    if checks:
        table("controls","학습 반응군에서의 홀드아웃 오차 · 차이는 반올림 전 계산",
              ["모델","시험 대상","예측 또는 MAE","실측 또는 기준선","차이"],checks)
        performance_keys.append("controls")
    domain_path=raw/"predictions"/"drfp-domain.json"
    if domain_path.is_file():
        domain=use(domain_path)
        if domain["regression_run_sha256"]!=hashlib.sha256((domain_path.parent/"drfp.json").read_bytes()).hexdigest():
            raise ValueError("DRFP similarities and regression results are from different runs.")
        groups = domain.get("test_yield_mae_by_fingerprint")
        if groups:
            rows = []
            for key, label_text in (("identical_fingerprint", "같은 지문이 학습 세트에 있음"),
                                    ("different_fingerprint", "같은 지문이 학습 세트에 없음"),
                                    ("all", "시험 전체")):
                group = groups[key]
                mae = group["mae_percentage_points"]
                rows.append([label_text, str(group["count"]), f"{mae:.2f}" if mae is not None else "—"])
            table("drfp-test-mae", "학습 지문 일치 여부에 따른 DRFP 시험 수율 오차",
                  ["시험 반응 구분", "반응 수 (건)", "평균 절대 오차 (%p)"], rows)
            tables["drfp-test-mae"]["widths"] = [.49, .20, .31]
            tables["drfp-test-mae"]["keep_together"] = True
            performance_keys.append("drfp-test-mae")
        by_reaction={}
        for entry in domain["targets"]:
            by_reaction.setdefault(entry["reaction_smiles"],[]).append(entry)
        stage_order = {step["label"].split(" · ",1)[0]:i for i,step in enumerate(steps)}
        groups = [sorted(group,key=lambda r: stage_order.get(r["id"],len(steps))) for group in by_reaction.values()]
        groups.sort(key=lambda group: stage_order.get(group[0]["id"],len(steps)))
        rows=[]
        for group in groups:
            item=group[0]
            rows.append([" / ".join(x["id"] for x in group),f'{item["max_tanimoto"]:.4f}',
                         f'{item["intersection_bits"]} / {item["union_bits"]}',
                         f'{item["test_rows_at_or_below"]} / {domain["test_rows"]}'])
        table("drfp-domain","조건 성분을 추가하기 전 대상 반응과 학습 반응 사이의 최대 DRFP Tanimoto 유사도",
              ["경로 단계","최대 유사도","공통 / 합집합 비트","이 값 이하인 시험 반응"],rows)
        performance_keys.append("drfp-domain")
        plots["drfp-neighbours"]={"type":"neighbour_distances","reference":[r["max_tanimoto"] for r in domain["test_neighbours"]],
                                  "targets":[[row[0],g[0]["max_tanimoto"]] for row,g in zip(rows,groups,strict=True)],
                                  "median":domain["test_distribution"]["median"],
                                  "caption":"각 반응에서 학습 사례와 가장 많이 겹친 구조 특징을 비교했다. 유사도 0은 공통 특징이 없음을, 1은 지문이 같음을 뜻한다. 윗줄의 짧은 선 하나가 시험 반응 하나이며, 아래 점은 합성 단계별 값이다."}
    section("이 경로의 수율을 보고할 수 있는가",yield_facts+notes.get("yield",[]),yield_keys,chapter=4)
    if "condition-yield-outputs" in plots:
        observations[-1]["figure_keys"]=["condition-yield-outputs"]
    section("모델의 성능과 한계",notes.get("performance",[]),performance_keys,chapter=6)
    if "drfp-neighbours" in plots:
        observations[-1]["figure_keys"]=["drfp-neighbours"]

    physical = raw/"physical"/"summary.json"
    if physical.exists():
        normal_bp={canonical(key):ref for key,ref in notes.get("normal_boiling_points",{}).items()}
        rows,matched,gaps=[],{},[]
        for item in use(physical)["compounds"]:
            get = lambda key: item[key]["estimate_C"]
            db=[]
            for key in ("melting","boiling"):
                values=item[key]["database_evidence"]
                selected=item[key].get("selected_value") or {}
                value=(selected.get("value") if selected.get("valueType")=="EVIDENCE" else
                       values[0]["value"] if values else None)
                db.append(f"{value:g}" if value is not None else "—")
            key=canonical(item["smiles"])
            matched[key]=db
            recorded=" / ".join(db)
            ref=normal_bp.get(key)
            # An external atmospheric measurement that disagrees with the built-in database
            # belongs in the cell itself, not only in the temperature table (SKILL 4.1).
            if ref and db[1] not in ("—", f"{ref['celsius']:g}"):
                recorded+=f" ({ref['source']} 상압 {ref['celsius']:g})"
            rows.append([label(item["smiles"]),f"{get('melting'):.1f}",f"{get('boiling'):.1f}",recorded])
            if db[1]!="—":
                gaps.append((abs(get("boiling")-float(db[1])),label(item["smiles"]),
                             f"{get('melting'):.1f} / {get('boiling'):.1f}"," / ".join(db)))
        table("states","순물질 물성",["물질","EPI 녹는점 (°C)","EPI 끓는점 (°C)","DB 녹는점 / 끓는점 (°C)"],rows)
        if gaps:
            _,name,estimate,stored=max(gaps)
            tables["states"]["note"]=("주: EPI 추정 모듈값은 DB 수록값과 크게 어긋날 수 있다"
                                     f" (예: {name} {estimate} °C, DB {stored} °C).")
        keys=["states"]
        compared,thermal_points=[],[]
        for rid,model,smi,temperature in thermal_inputs:
            if smi in matched:
                bp=matched[smi][1]
                if smi in normal_bp:
                    ref=normal_bp[smi]
                    bp+=f" (DB) / {ref['celsius']:g} ({ref['source']}, 상압)"
                compared.append([rid+" · "+model,label(smi),temperature,bp])
                if re.fullmatch(r"-?\d+(?:\.\d+)?",temperature):
                    ref = normal_bp.get(smi)
                    boiling = ref["celsius"] if ref else matched[smi][1]
                    if boiling != "—":
                        thermal_points.append({"stage":rid,"model":model,"solvent":label(smi),
                                               "temperature":float(temperature),"boiling":float(boiling),
                                               "source":ref["source"]+" 상압" if ref else "EPI DB"})
        if compared:
            table("temperatures","각 단계 1순위 조합의 용매 후보와 추천 온도 (°C)",
                  ["단계 · 모델","용매 후보","추천 온도","끓는점 (기본값은 DB)"],compared)
            keys.insert(0,"temperatures")
        section("반응 온도에서의 물질 상태",notes.get("phase",[]),keys,chapter=8,tool="EPI Web Suite")
        if thermal_points:
            plots["temperature-boiling"]={"type":"temperature_boiling","rows":thermal_points,
                "caption":"점은 조건 모델이 추천한 온도, 세로 막대는 같은 용매의 참고 끓는점이다. 온도가 단일 값으로 주어진 조합을 그렸다. 온도 구간과 온도 미제공 후보는 표에 함께 실었다. 순물질의 끓는점과 실제 반응액의 끓는점은 달라질 수 있다."}
            observations[-1]["figure_keys"]=["temperature-boiling"]
    pka_rows=[]
    for path in sorted((raw/"mopac").glob("*/summary.json")):
        item=use(path)
        for i,conf in enumerate(item["conformers"],1):
            pka_rows.append([label(item["smiles"]),str(i),"  ·  ".join(
                f"O{s['oxygen']}  {s['pKa']:.3f}" for s in conf["sites"])])
        options=notes.get("pka_plot",{}).get(path.parent.name)
        if options:
            order=options["oxygen_order"]
            data=[]
            for i,conf in enumerate(item["conformers"],1):
                vals={s["oxygen"]:s["pKa"] for s in conf["sites"]}
                data.append([f"형태 {i}", *[vals[k] for k in order]])
            plots["pka-"+path.parent.name]={"axis":"PM6 pKa","labels":options["labels"],
                                            "caption":options["caption"],"rows":data}
    if pka_rows:
        table("pka","MOPAC PM6 · 최적화 형태별 O–H 산성도",["물질","시작 형태","산소 번호와 pKa"],pka_rows)
        pka_keys=["pka"]
        if "pka_solvent" in notes:
            cfg=notes["pka_solvent"]
            path=study/cfg["comparison"]
            data=use(path)
            reference=path.parent.parent/"summary.json"
            if data["baseline_sha256"]!=hashlib.sha256(reference.read_bytes()).hexdigest():
                raise ValueError("MOPAC geometry comparison has a different baseline.")
            middle,terminal=cfg["sites"]
            rows,gaps=[],[]
            jobs=[data["native_keyword_test"]["job"]]
            for pair in data["conformers"]:
                jobs.append(pair["gas_control"]["job"])
                sources.extend((reference.parent/pair[k]).relative_to(study).as_posix()
                               for k in ("baseline_input","baseline_output"))
                for trial in pair["solvent_geometries"]:
                    jobs.extend([trial["job"],trial["pka"]["job"]])
                gas={s["oxygen"]:s["pKa"] for s in pair["baseline_sites"]}
                solvent={r["protocol"]:{s["oxygen"]:s["pKa"] for s in r["pka"]["sites"]}
                         for r in pair["solvent_geometries"]}
                regular=solvent["standard"]
                gas_gap=gas[terminal]-gas[middle]
                regular_gap=regular[terminal]-regular[middle]
                extra=solvent["extended"]
                gaps.append([f'형태 {pair["conformer"]}',gas_gap,regular_gap])
                rows.append([str(pair["conformer"]),f"{gas[middle]:.3f}",f"{regular[middle]:.3f}",
                             f"{gas[terminal]:.3f}",f"{regular[terminal]:.3f}",
                             f"{gas_gap:+.3f} → {regular_gap:+.3f}",f'{extra[terminal]-extra[middle]:+.3f}'])
            sources.extend((path.parent/(job+suffix)).relative_to(study).as_posix()
                           for job in jobs for suffix in (".mop",".out"))
            table("pka-solvent",f'기체와 COSMO(ε={data["epsilon"]:g}) 구조의 PKA 지표 · Δ는 말단 값에서 가운데 값을 뺀 차이',
                  ["형태(conformer)",f"기체 O{middle}",f"COSMO O{middle}",f"기체 O{terminal}",f"COSMO O{terminal}",
                   "Δ 기체 → COSMO","Δ 추가 최적화"],rows)
            tables["pka-solvent"]["widths"]=[.07,.13,.14,.13,.14,.23,.16]
            pka_keys.append("pka-solvent")
            plots["pka-"+reference.parent.name]={
                "axis":f"산성도 지표 차이 (말단 O{terminal} 값에서 가운데 O{middle} 값을 뺌)",
                "labels":["기체에서 최적화한 구조",f'용매 유전율 {data["epsilon"]:g}에서 최적화한 구조'],
                "rows":gaps,"zero":True,"colors":["#465A67","#765192"],"markers":["s","D"],
                "caption":f"같은 분자 형태에서 두 O–H의 계산 지표를 뺐다. 0의 오른쪽이면 가운데 O{middle}의 지표가 더 낮아 수소를 더 쉽게 내놓는 방향이다. 지정한 용매 유전율은 구조 최적화에만 적용했다. 각 자리의 값은 표에 실었다."}
        section("어느 O–H에서 수소가 더 쉽게 떨어지는가",notes.get("pka",[]),pka_keys,chapter=8,tool="MOPAC PM6")
    if acid_base := notes.get("acid_base_evidence"):
        sources_by_url = {ref["url"] for ref in target.get("references",[])}
        if any(r["source"] not in sources_by_url for r in acid_base["measurements"]):
            raise ValueError("Missing acid-base comparison reference.")
        table("base-evidence","추천 염기와 기질의 수용액 문헌 pKa",["산","염기와의 관계","수용액 pKa","문헌"],
              [[r["acid"],r["role"],r["value"],r["citation"]] for r in acid_base["measurements"]])
        tables["base-evidence"]["row_source_urls"]=[r["source"] for r in acid_base["measurements"]]
        section(acid_base["heading"],acid_base["findings"],["base-evidence"],chapter=8,tool="산·염기 평형")
    attachments={}
    for item in notes.get("supplements",[]):
        for rel in item["sources"]:
            if not (study/rel).is_file():
                raise FileNotFoundError(rel)
            sources.append(rel)
        keys=[]
        if "hydroxyl_summary" in item:
            geo=use(study/item["hydroxyl_summary"])
            rows=[[f"O{site}",f"{data['median_A']:.2f}",f"{data['min_A']:.2f}–{data['max_A']:.2f}",
                   f"{data['larger_in_paired_conformers']} / {geo['retained']}"] for site,data in geo["sites"].items()]
            table("hydroxyl","각 형태(conformer)에서 두 접근 방향 중 더 넓은 쪽을 선택",["산소","중앙값 (Å)","범위 (Å)","상대 자리보다 넓은 형태"],rows)
            keys.append("hydroxyl")
        if "analogue_run" in item:
            data=use(study/item["analogue_run"])
            for rel,recorded in data["sources_sha256"].items():
                if hashlib.sha256((study/rel).read_bytes()).hexdigest()!=recorded:
                    raise ValueError(f"Recompute the analogue comparison for the changed run: {rel}")
            table("analogue",item.get("analogue_title","같은 골격의 근연 물질과 지표별 대조"),
                  data["columns"],data["rows"])
            tables["analogue"].update(widths=[.34,.33,.33],keep_together=True)
            keys.append("analogue")
        if "harness_run" in item:
            run=use(study/item["harness_run"])
            headers=list(run["results"])
            rows=[]
            for key,expected in run["expected"].items():
                row=[item["field_labels"][key],str(expected) if expected is not None else "미확정"]
                for name in headers:
                    field=run["results"][name]["fields"][key]
                    value="지정 필드 없음" if not field["present"] else "미확정" if field["value"] is None else str(field["value"])
                    row.append(value)
                rows.append(row)
            table("harness",item.get("harness_title",f"출력 형식 준수 여부 · 요청한 JSON 필드 {len(run['expected'])}개"),
                  ["지정 항목","근거값",*headers],rows)
            keys.append("harness")
        if "writing_run" in item:
            run_path=study/item["writing_run"]
            writing=use(run_path)
            audit=use(study/item["writing_review"])
            if audit["comparison_sha256"]!=hashlib.sha256(run_path.read_bytes()).hexdigest():
                raise ValueError("The manuscript assessment belongs to another harness run.")
            rows=[]
            for record in writing["runs"]:
                path=run_path.parent/record["manuscript"]
                manuscript=path.read_text("utf-8").strip()
                if (hashlib.sha256(manuscript.encode()).hexdigest()!=record["answer_sha256"]
                        or record["user_sha256"]!=writing["shared_input_sha256"]):
                    raise ValueError(f"Different manuscript or prompt for {path.name}")
                sources.append(path.relative_to(study).as_posix())
                review=audit["manuscripts"][path.name]
                # The printed table stays readable at seven columns. Full model and response
                # identifiers and the input/answer hashes remain in the raw run records.
                rows.append([record["harness"],str(record["repeat"]),record["system_sha256"][:8],
                             str(record["characters"]),
                             f"{sum(record['tests'].values())}/{len(writing['criteria'])}",
                             str(record.get("tool_count",0)),corrected_formula_label(review),review["pair_comparison"]])
            distinct=len({record["system_sha256"] for record in writing["runs"]})
            spread="모두 서로 달랐다" if distinct==len(rows) else f"{distinct}가지였다"
            table("harness-writing",f"Solar Pro 4 요약 원고 {len(rows)}편 · 사전 채점과 구조 대조 · 시스템 지침은 {len(rows)}개 실행에서 {spread}",["하네스","회차","시스템 지침 해시 앞 8자","글자 수 (공백 제외)","항목 충족","도구 정의 수","분자식 비교 대상","경로 쌍의 비교 대상"],rows)
            tables["harness-writing"]["widths"]=[.10,.06,.14,.12,.09,.09,.20,.20]
            keys.insert(0,"harness-writing")
        section(item["heading"],item["findings"],keys,chapter=item.get("chapter",8),tool=item.get("tool"))
        if "figure" in item:
            asset=dict(item["figure"])
            if recipe := ds_redraw(asset, study):
                asset["redraw"] = recipe
                sources.extend(recipe["inputs"])
            attachments[asset["id"]]=asset
            observations[-1]["figure_keys"]=[asset["id"]]
            sources.append(asset["path"])
    if steps:
        tables["stage-decisions"] = stage_decisions(steps, predictor_inputs, reaction_key, first_conditions, reported_yields)
        conclusion = next((obs for obs in observations if obs["chapter"] == 5), None)
        if conclusion:
            conclusion["tables"].append("stage-decisions")
        else:
            section("합성 실험에 대한 결론", [], ["stage-decisions"], chapter=5)
    if notes.get("literature_crosscheck"):
        from external_evidence import literature_yields
        spec = use(study / notes["literature_crosscheck"])
        refs = {item["url"] for item in target.get("references", [])}
        if not {spec["source_url"], *(e["source"] for e in spec["impurity_evidence"])} <= refs:
            raise ValueError("The primary literature citations must be included in the report.")
        rows, facts = literature_yields(study, spec, use)
        design = spec["proposed_controls"]
        table("impurity-timing", name_impurity(design["title"]), ["비교 시료", "채취·처리", "판별할 관찰값"],
              [[name_impurity(cell) for cell in row] for row in design["rows"]])
        tables["impurity-timing"].update(widths=[.24, .37, .39], keep_together=True)
        for record in spec["impurity_evidence"]:
            facts.append(" · ".join(str(record[k]) for k in ("authors","starting_sample","conditions","observation") if k in record))
        facts.extend(["최종 시료의 β-불순물 검출만으로 합성 중 생성과 생성 후 변화를 구분할 수 없다.",
                      "아직 수행하지 않은 비교 설계. " + " / ".join(row[0] for row in design["rows"])
                      + ". 순수 표준에서 시간이 지나 β-불순물이 증가하면 생성 후 변화가 가능하다는 관측 근거.",
                      "제안한 HPLC 관측 대상: " + design["analytes"] + ". " + design["readout"],
                      "실제 최종 약물 단계의 수율·자리별 속도·β-불순물 생성 시점은 미확정. 후처리에서 β-불순물이 증가하면 분리·농축과 화학적 변화를 구별해야 한다."])
        # Name only the examples drawn in the figure; the source title also covers isolated yields.
        plotted = ", ".join(row[0].split(" · ")[0] for row in rows)
        plots["literature-yields"] = {"type":"literature_yields","rows":rows,
              "caption":f"{spec['source_title'].split(',')[0]}, {plotted}. {spec['substrate_names']}에서 {spec['product_name']}을 만드는 단계의 분석 수율과 모델 출력을 비교했다. 촉매를 바꾼 두 실시예에서 모델에는 온도와 시간을 입력하지 않았다."}
        section(spec["heading"],facts,["impurity-timing"],chapter=5)
        observations[-1].update(figure_keys=["literature-yields"])
    if spec := notes.get("forward_check"):
        from external_evidence import forward_results
        rows, facts, run, panels = forward_results(study, spec, use)
        table("forward-blind","생성물을 가린 정방향 예측 · 원래 순서의 상위 다섯 후보에서 구조 대조",
              ["제공한 반응물·시약", "첫 생성물 후보", "사전에 등록한 구조의 순위"],rows)
        tables["forward-blind"].update(widths=[.30,.27,.43],keep_together=True)
        facts.extend(spec["scope"])
        section("생성물을 가렸을 때 어느 구조가 나오는가",facts,["forward-blind"],chapter=2)
        if panels:
            plots["forward-products"] = {"type":"structure_ranks","panels":panels,"caption":spec["caption"]}
            observations[-1]["figure_keys"] = ["forward-products"]
        runs["forward"] = {**run,"status":"completed"}
    if critical := notes.get("critical_analysis"):
        from critical_sections import attach
        attach(study,critical,use,section,table,tables,plots,observations)
    tables["model-settings"] = model_inventory(runs, notes.get("unrun_reasons", {}))
    section("사용한 모델과 설정", [], ["model-settings"], chapter=7)
    if appendix:
        scope = "실제 경로 단계와 생성물 비교용 입력" if any(r["kind"]=="structure_probe" for r in predictor_inputs) else "실제 경로 단계"
        section("부록 · 조건 후보와 수율 원본 대조",[scope+"의 상위 세 후보, 조건 성분별 수율 출력 및 원래 반응식의 대조값."],appendix,chapter=9)
    missing_sections = {
        2: ("합성 경로", "이 물질에 대해 기록된 합성 경로가 없다."),
        3: ("합성 조건", "정방향 단계에 연결되는 조건 후보가 기록되지 않았다."),
        4: ("예측 수율 및 실측 수율 비교", "이 자료에서 채택할 수 있는 단계별 수율이 기록되지 않았다."),
        5: ("합성 실험에 대한 결론", "반응 단계를 특정할 근거가 부족해 실험 조건과 수율은 미확정이다."),
        6: ("모델의 성능과 한계", "이 실행에는 성능을 정량 비교할 대조 반응이나 시험 오차가 기록되지 않았다."),
    }
    present = {obs["chapter"] for obs in observations}
    for chapter, (heading, reason) in missing_sections.items():
        if chapter not in present:
            section(heading, [reason], chapter=chapter)
    summary = notes.get("summary")
    if not summary:
        summary = [facts[0] if facts else "이 물질의 경로 탐색 결과가 기록되지 않았다."]
        decisions = tables.get("stage-decisions", {}).get("rows", [])
        if decisions and any(x != "미제공" for x in decisions[0][2:4]):
            rid, _, askcos, parrot, _ = decisions[0]
            summary.append(f"{rid}의 1순위 후보는 ASKCOS v2에서 {askcos}, Parrot에서 {parrot}이다.")
        else:
            summary.append("첫 단계의 조건 후보를 비교할 실행 기록이 부족하다.")
        if any(row[-1] not in ("미확정", "실행 기록 없음") for row in decisions):
            summary.append("학습 범위 안에서 채택한 단계별 수율은 [표:stage-decisions]에 표시했다.")
        else:
            summary.append("이 실행에서 보고할 수 있는 단계별 수율은 미확정이다.")
    section("요약", summary, chapter=0)
    observations.sort(key=lambda item: item["chapter"])
    return {"sources":list(dict.fromkeys(sources)),"observations":observations,"steps":steps,"tables":tables,"plots":plots,
            **({"print_archive_tables":notes["print_archive_tables"]} if notes.get("print_archive_tables") else {}),
            **({"reader_points":shorten_reader_points(notes["reader_points"])} if notes.get("reader_points") else {}),
            "trees":trees,"attachments":attachments,"tied_forward_routes":tied_checks,"alternatives":notes.get("alternatives",[]),
            "alternative_legend":notes.get("alternative_legend",{})}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study",required=True,type=Path)
    args=parser.parse_args()
    (args.study/"evidence.json").write_text(json.dumps(collect(args.study),ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
