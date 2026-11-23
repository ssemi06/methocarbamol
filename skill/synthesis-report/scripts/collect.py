"""Collect molecular route, condition, yield and physical-property runs from a study directory."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from rdkit import Chem
from rdkit.Chem import rdMolDescriptors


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


def collect(study):
    raw = study/"raw"
    target = read(study/"input.json")
    notes = read(study/"case_notes.json") if (study/"case_notes.json").is_file() else {}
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

    def use(path):
        sources.append(path.relative_to(study).as_posix())
        return read(path)

    def section(title, facts, keys=()):
        if facts or keys:
            observations.append({"heading":title,"findings":facts,"tables":list(keys)})

    def table(key,title,cols,rows):
        tables[key] = {"title":title,"columns":cols,"rows":rows}

    def label(smiles):
        key=canonical(smiles)
        return names.get(key,key)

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
        section("두 경로의 선택성이 정해지는 단계",[],["route-questions"])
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
    section("표적과 문헌 근거",[target.get("question",target["name"]), *notes.get("selection",[])],identity_keys)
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
        tag = "기본 재고" if not run["search_settings"]["additional_stock_exclusions"] else "재고 변경"
        routes = run.get("routes",[])
        if routes:
            chosen = routes[0]
            trees["tree-"+path.stem]={"root":route_tree(chosen["tree"],"AiZynthFinder"),
                                      "caption":f"AiZynthFinder {tag}의 1순위 경로. 정방향은 왼쪽에서 오른쪽이다."}
            stats=run["statistics"]
            state="말단 출발물질이 모두 재고에 포함됐다" if chosen["is_solved"] else "재고에 없는 말단 물질이 남았다"
            facts.append(f"AiZynthFinder({tag})는 경로 {stats['number_of_routes']}개를 찾았고 이 중 {stats['number_of_solved_routes']}개가 재고 기준을 충족했다. 저장된 상위 {len(routes)}개 중 1순위는 {len(chosen['forward_steps'])}단계이며 {state}.")
            if len(routes)>1 and chosen.get("scores")==routes[1].get("scores"):
                facts.append("저장 순서 1·2위의 경로 점수는 같다. 이 점수는 수율을 뜻하지 않는다.")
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
    section("어느 결합이 생기는가",facts+notes.get("route",[]))

    condition_keys, condition_facts, model_ranks, probe_counts = [], [], {}, []
    thermal_inputs=[]
    yields, checks, yield_facts = [], [], []
    cond_names={"askcos":"ASKCOS v2 FP","askcos_quarc":"ASKCOS 공개 QUARC","parrot":"Parrot"}
    planned_path=raw/"predictions"/"inputs.json"
    planned={}
    if planned_path.exists():
        inputs=use(planned_path)
        if inputs.get("target_smiles") and canonical(inputs["target_smiles"])!=canonical(target["smiles"]):
            raise ValueError("The condition-model inputs refer to a different target.")
        entries=inputs["reactions"]
        planned={r["id"]:r["reaction_smiles"] for r in entries}
        if len(planned)!=len(entries):
            raise ValueError("Duplicate reaction identifiers in inputs.json.")
    for model in [*cond_names,"yieldbert","drfp"]:
        path = raw/"predictions"/(model+".json")
        if not path.exists():
            continue
        run = use(path)
        actual={r["id"]:r["reaction_smiles"] for r in run.get("inputs",[])}
        for rid,rxn in actual.items():
            if rid not in planned or [canonical(s) if s else "" for s in rxn.split(">")]!=[
                canonical(s) if s else "" for s in planned[rid].split(">")]:
                raise ValueError(f"{model} {rid} does not match the current study's predictor inputs.")
        if any(r["id"] not in actual for r in run.get("results",[])):
            raise ValueError(f"{model} contains results without matching input reactions.")
        facts_list = condition_facts if model in cond_names else yield_facts
        if run["status"] not in ("completed","partial"):
            facts_list.append(f"{model} 실행 실패 · {run.get('error_type','')} · {run.get('error','')}")
            continue
        if model in cond_names:
            ranks = {}
            all_candidates=[]
            identities={}
            for entry in run["inputs"]:
                identities.setdefault(entry["reaction_smiles"],[]).append(entry["id"])
            alias={rid:" = ".join(group) for group in identities.values() for rid in group}
            seen={}
            for reaction in run["results"]:
                rid = reaction["id"]
                ranked = reaction.get("top3",[])
                if not ranked:
                    facts_list.append(f"{cond_names[model]} · {rid} 조건 미생성. 원본에 기록된 상태 {reaction.get('status','알 수 없음')}.")
                    continue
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
                displayed_id=alias.get(rid,rid)
                if seen.get(displayed_id)==ranked:
                    continue
                seen[displayed_id]=ranked
                rows = [[displayed_id,c["rank"]," + ".join(label(s) for s in c["components"]) or "공란",
                         (f"{c['temperature_K']:.1f} K / {c['temperature_C']:.1f} °C"
                          if c.get('temperature_K') is not None else
                          temperature_interval(c['temperature_bin_C'])+" °C" if c.get('temperature_bin_C') else "미제공")] for c in ranked]
                all_candidates.extend(rows)
            if all_candidates:
                key=f"ranked-{model}"
                table(key,f"{cond_names[model]} · 단계별 상위 세 조건",["입력","순위","추천 성분 조합","예측 온도"],all_candidates)
                tables[key]["widths"]=[0.14,0.09,0.46,0.31]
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
                yields.append([row["id"],model,f"{row['raw_output_percent']:.2f}%",
                               f"{number:.2f}%" if number is not None else "적용 범위 밖"])
            cfg = run["settings"]
            if "test_mae_percentage_points" in cfg:
                checks.append([model,f"{cfg['test_rows']}개 시험",f"MAE {cfg['test_mae_percentage_points']:.2f} %p",
                               f"평균 기준 {cfg['constant_mean_baseline_mae']:.2f} %p",
                               f"{cfg['constant_mean_baseline_mae']-cfg['test_mae_percentage_points']:.2f} %p 개선"])
            for ix,c in enumerate(cfg.get("holdout_controls",[]),1):
                checks.append([model,c.get("id",f"대조 반응 {ix}"),f"예측 {c['predicted_percent']:.2f}%",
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
            condition_keys.insert(0,key)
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
        table("donor-overlap","상위 세 추천 중 공통 성분 조합 수 / 전체 고유 조합 수",
              ["모델", *[" ↔ ".join(pair) for pair in pairs]],rows)
        table("donor-top","공급체를 넣었을 때 각 모델의 1순위",["모델",*pairs[1]],top_rows)
        section("공급체와 생성물을 바꾸면 조건 추천이 달라지는가",notes.get("donor",[]),["donor-overlap","donor-top"])
    elif probe_counts:
        table("probes","두 생성물 입력 비교 · 성분만 비교하고 온도·투입량은 제외",
              ["모델","각 입력의 고유 조합 수","공통 / 전체 고유 조합","같은 순위의 일치 수"],probe_counts)
        condition_keys.insert(0,"probes")
    section("같은 단계에서 추천 조건은 얼마나 일치하는가",condition_facts+notes.get("conditions",[]),condition_keys)
    yield_keys=[]
    if yields:
        table("yields","수율 회귀의 원시 출력과 적용 판정",["단계","모델","원시 출력","보고 가능 수율"],yields)
        yield_keys.append("yields")
    if checks:
        table("controls","학습 반응군에서의 홀드아웃 오차 · 차이는 반올림 전 계산",
              ["모델","시험 대상","예측 또는 MAE","실측 또는 기준선","차이"],checks)
        yield_keys.append("controls")
    section("이 경로의 수율을 보고할 수 있는가",yield_facts+notes.get("yield",[]),yield_keys)

    physical = raw/"physical"/"summary.json"
    if physical.exists():
        rows,matched=[],{}
        for item in use(physical)["compounds"]:
            get = lambda key: item[key]["estimate_C"]
            db=[]
            for key in ("melting","boiling"):
                values=item[key]["database_evidence"]
                selected=item[key].get("selected_value") or {}
                value=(selected.get("value") if selected.get("valueType")=="EVIDENCE" else
                       values[0]["value"] if values else None)
                db.append(f"{value:g}" if value is not None else "—")
            matched[canonical(item["smiles"])]=db
            rows.append([label(item["smiles"]),f"{get('melting'):.1f}",f"{get('boiling'):.1f}"," / ".join(db)])
        table("states","순물질 물성 · 모든 온도는 °C",["물질","EPI 녹는점","EPI 끓는점","DB 녹는점 / 끓는점"],rows)
        keys=["states"]
        normal_bp={canonical(key):ref for key,ref in notes.get("normal_boiling_points",{}).items()}
        compared=[]
        for rid,model,smi,temperature in thermal_inputs:
            if smi in matched:
                bp=matched[smi][1]
                if smi in normal_bp:
                    ref=normal_bp[smi]
                    bp+=f" (DB) / {ref['celsius']:g} ({ref['source']}, 상압)"
                compared.append([rid+" · "+model,label(smi),temperature,bp])
        if compared:
            table("temperatures","각 단계 1순위 조합의 용매 후보와 추천 온도 (°C)",
                  ["단계 · 모델","용매 후보","추천 온도","끓는점 (기본값은 DB)"],compared)
            keys.insert(0,"temperatures")
        section("반응 온도에서의 물질 상태",notes.get("phase",[]),keys)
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
                data.append([f"배치 {i}", *[vals[k] for k in order]])
            plots["pka-"+path.parent.name]={"axis":"PM6 pKa","labels":options["labels"],
                                            "caption":options["caption"],"rows":data}
    if pka_rows:
        table("pka","MOPAC PM6 · 최적화 배치별 O–H 산성도",["물질","시작 배치","산소 번호와 pKa"],pka_rows)
        section("어느 O–H에서 수소가 더 쉽게 떨어지는가",notes.get("pka",[]),["pka"])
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
            table("hydroxyl","각 배치에서 두 접근 방향 중 더 넓은 쪽을 선택",["산소","중앙값 (Å)","범위 (Å)","상대 자리보다 넓은 배치"],rows)
            keys.append("hydroxyl")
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
            table("harness","요청한 JSON 필드에 반환된 값 · 각 하네스 1회",["지정 항목","근거값",*headers],rows)
            keys.append("harness")
        section(item["heading"],item["findings"],keys)
        if "figure" in item:
            asset=item["figure"]
            attachments[asset["id"]]=asset
            observations[-1]["figure_keys"]=[asset["id"]]
            sources.append(asset["path"])
    return {"sources":list(dict.fromkeys(sources)),"observations":observations,"steps":steps,"tables":tables,"plots":plots,
            "trees":trees,"attachments":attachments,"alternatives":notes.get("alternatives",[]),
            "alternative_legend":notes.get("alternative_legend",{})}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study",required=True,type=Path)
    args=parser.parse_args()
    (args.study/"evidence.json").write_text(json.dumps(collect(args.study),ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
