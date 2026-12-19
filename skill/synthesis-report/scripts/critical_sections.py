"""Attach source-verified robustness checks to the evidence and the report's scientific figures."""
from critical_analysis import calculate
from check_numbers import quantity_cell


def attach(study, config, use, section, table, tables, plots, observations):
    spec = use(study/config["spec"])
    analysis = use(study/config["result"])
    if analysis != calculate(study, study/config["spec"]):
        raise ValueError("Rebuild critical/analysis.json from the retained scientific records.")
    for rel in analysis["sources_sha256"]:
        # Original MOPAC text is already in the collector's list of sources.
        if rel.endswith(".json"):
            use(study/rel)

    counts = analysis["bases"]["counts"]
    candidates = analysis["bases"]["candidates"]
    condition_rows = []
    for name in spec["condition_sources"]:
        picks = [r for r in candidates if r["model"]==name]
        condition_rows.append([name, *[" + ".join(r["names"]) for r in picks]])
    table("r5-bases","R5에서 모델이 추천한 성분 · 각 열이 하나의 조건 후보",
          ["조건 모델","1순위","2순위","3순위"],condition_rows)
    tables["r5-bases"].update(widths=[.20,.23,.285,.285], keep_together=True)
    n = len(candidates)
    top1 = [r for r in candidates if r["rank"]==1]
    unbased = sum(r["category"]=="solvent_only" for r in top1)
    section("R5에서 산성도로 반응 속도를 판단할 수 있는가",[
        f'R5는 구아이페네신과 트리클로로아세틸 이소시아네이트의 반응이다. 모델별 상위 세 후보 {n}개 중 자유 알코올을 미리 알콕사이드로 바꿀 강염기가 든 조건은 {counts["alkoxide_base"]}개, 트리에틸아민·피리딘이 든 조건은 {counts["amine"]}개, 용매만 든 조건은 {counts["solvent_only"]}개. 1순위 {len(top1)}개 중 {unbased}개는 모두 용매만 포함.',
        'Kočovský가 기술한 알코올의 친핵성 부가에서는 중성 산소가 이소시아네이트 탄소를 공격할 수 있다. 트리에틸아민·피리딘의 촉매 작용과 양성자 이동은 가능하다. R5의 부가와 후속 탈보호는 구분한다.',
        'pKa는 O–H에서 양성자를 떼는 평형의 척도다. 중성 알코올이 어느 자리에서 더 빨리 부가하는지는 별개의 속도론적 질문이다. A2의 수산화나트륨은 이 R5 집계에 포함하지 않았다. 조건 후보 수는 독립 실험 수가 아니다.'
    ],["r5-bases"],chapter=5)
    provenance = use(study/spec["patent_search"])
    library = {int(t["template_code"]):t for t in provenance["library"]["selected_templates"]}
    codes = {k:v["template_code"] for k,v in provenance["steps"].items()}
    donor = codes["R5"]
    if donor != codes["beta_install"]:
        raise ValueError("The two archived carbamoylation templates are different.")
    hits = analysis["patents"]
    counts_by_product = hits["overlap"]
    table("evidence-independence","보호 전략·공정 문헌·3차원 구조에서 직접 관찰한 것",
          ["근거","대상과 관찰","공유하는 정보와 한계"],[
              ["AiZynthFinder",f"R5는 자유 다이올, β는 말단 벤질 보호 기질. 두 도입 단계의 템플릿 {donor}.","같은 정책·변환 규칙을 사용. 두 산소의 반응 속도는 미측정."],
              ["Nemala 등, 그림 2","구아이페네신·포스겐·암모니아 공정에서 약물과 β를 확인.","R5와 기질이 겹친다. 카바메이트 공급 시약과 공정이 다르다."],
              ["RDKit·Discovery Studio","같은 구아이페네신의 고립 분자 형태 23개 중 16개에서 말단 쪽 공간이 더 큼.","공통 분자 구조에 대한 기하학적 설명. 활성화 장벽과 초기 속도는 미측정."]])
    tables["evidence-independence"].update(widths=[.20,.42,.38],keep_together=True)
    products = {k:v["product_mentions"] for k,v in counts_by_product.items()}
    exact = {k:v["complete_precursor_mentions"] for k,v in counts_by_product.items()}
    corpus_rows = [c["rows"] for c in provenance["corpora"]]
    tables["evidence-independence"]["rows"].append([
        "Lowe 특허 구조 검색",
        f'등록·출원 {hits["rows"]:,}건. 구아이페네신 생성물 구조 {products["R5_guaifenesin"]}건, 모델 전구체 둘 동반 {exact["R5_guaifenesin"]}건.',
        f'약물·β·보호 중간체의 생성물 구조 일치 각각 {products["R5"]}·{products["beta_deprotect"]}·{products["beta_install"]}건. 특정 학습 행 미확인.'])

    matching = counts_by_product["R5_guaifenesin"]["complete_precursor_patents"]
    facts = [
        f'R5와 β 카바메이트 도입은 템플릿 {donor} 전체 해시가 같다. 공개 템플릿 라이브러리의 수록 빈도 {library[donor]["library_occurence"]}회. β의 마지막 단계는 탈벤질화 {codes["beta_deprotect"]}, 약물 대표 경로 A2의 마지막 개환은 {codes["A2"]}. A2의 전구체는 구아이아콜·글리시딜 카바메이트로 Nemala 그림 2와 다르다.',
        'Nemala의 2020년 그림 2는 자유 구아이페네신을 포스겐·암모니아 공정으로 처리했다. R5는 같은 다이올을 다른 공급체와 결합하고 β 경로에는 보호 기질이 쓰인다. 서로 다른 시약·기질에서의 관찰과 동일 골격의 접근 공간을 독립적인 속도 증거로 합산할 수 없다.',
        f'Lowe 공개 미국 특허 원자료의 등록 {corpus_rows[0]}건, 출원 {corpus_rows[1]}건, 총 {hits["rows"]}건을 검색했다. 생성물과 경로 전구체가 한 기록에 함께 있는 건수는 A2 {exact["A2"]}건, R5 최종 {exact["R5"]}건, β의 보호 기질에 도입 {exact["beta_install"]}건, 마지막 탈보호 {exact["beta_deprotect"]}건, 글리시돌·구아이아콜로 구아이페네신을 만드는 중간 단계 {exact["R5_guaifenesin"]}건이다.',
        f'약물 생성물 구조를 찾은 기록 {products["R5"]}건, β 생성물만을 질의한 구조 일치 기록 {products["beta_deprotect"]}건. 원자 지도와 입체표지를 지우고 생성물 그래프를 대조했다. 전구체 전체가 반응물·시약 칸에 있으면 해당 단계 일치로 셌다. 공보 간 중복 가능.',
        f'구아이페네신 생성물 구조는 {products["R5_guaifenesin"]}건에서 회수했다. 글리시돌과 구아이아콜 두 전구체를 함께 기록한 행은 {exact["R5_guaifenesin"]}건이다. 구조 검색 결과와 학습 이력은 구별한다.',
        'Lowe의 수집 범위는 2016년 9월까지라 2020년 논문 자체의 수록은 불가능하다. 같은 선행 화학은 포함될 수 있다. 추론용 템플릿 표에는 원 특허 ID가 없고 상위 원자료와 특정 학습 분할은 구별된다. 특정 특허를 학습하거나 암기한 여부는 미확인.'
    ]
    if matching:
        facts.append('중간 단계 일치 공보 번호는 '+', '.join(matching)+'이다.')
    screened = [c["positive_control"]["matched_records"] for c in provenance["corpora"]]
    known = sum(c["us4390732_rows"] for c in provenance["corpora"])
    facts.append(f'등록·출원에서 알려진 양성 대조는 각각 {screened[0]}건·{screened[1]}건 회수했다. 구아이페네신 제조 특허 US4390732의 공보 번호는 원자료에서 {known}건이었다. 분자식 후보 중 해석 불가 {hits["invalid_formula_candidates"]}건을 별도로 기록했다. 원문에 있는 반응도 추출 자료에서는 누락될 수 있다.')
    section("보호 전략과 문헌은 독립된 근거인가",facts,["evidence-independence"],chapter=5)

    window = analysis["condition_overlap"]
    decay = window["degradation"]
    aprotic = window["candidates_total"]-window["aqueous_candidates"]-window["protic_candidates"]
    bound = "미만" if window["highest_is_exclusive_bound"] else "이하"
    table("r5-degradation","보고된 분해 조건과 R5 조건 후보의 대조",
          ["비교 축","Pouli의 분해 조건","R5 조건 후보 "+str(window["candidates_total"])+"개"],[
              ["매질","완충 수용액",
               f'수성 {window["aqueous_candidates"]}개, 양성자성 유기 {window["protic_candidates"]}개, 비양성자성 {aprotic}개'],
              ["염기",f'pH {decay["pH_min"]}–{decay["pH_max"]}의 염기 촉매',
               f'수산화물 {window["hydroxide_candidates"]}개, 3차 아민 {counts["amine"]}개, 용매만 {counts["solvent_only"]}개'],
              ["온도",f'{decay["temperature_min_C"]}–{decay["temperature_max_C"]} °C',
               f'온도를 출력한 {window["candidates_with_temperature"]}개 모두 {window["highest_recommended_C"]:.0f} °C {bound}']])
    tables["r5-degradation"].update(widths=[.14,.36,.50],keep_together=True)
    section("최종 시료의 β는 합성 중에 생길 수밖에 없는가",[
        f'Pouli 등은 이미 합성된 메토카르바몰을 완충 수용액(pH {decay["pH_min"]}–{decay["pH_max"]}, {decay["temperature_min_C"]}–{decay["temperature_max_C"]} °C, 이온강도 {decay["ionic_strength_M"]} M)에 두고 시간별로 추적했다. 염기 촉매 가수분해는 주로 가운데 카바메이트 이성질체를 거쳤다. 그 경로가 열리려면 메토카르바몰이 이미 있어야 하므로, 이 경로는 카바모일화 단계와 그 이후에만 해당한다.',
        f'저장한 R5 조건 후보 {window["candidates_total"]}개를 같은 세 축으로 대조했다. 수성 매질 {window["aqueous_candidates"]}개, 수산화물 {window["hydroxide_candidates"]}개이며, 온도를 출력한 {window["candidates_with_temperature"]}개는 모두 {window["highest_recommended_C"]:.0f} °C {bound}로 분해 관찰의 하한 {window["degradation_floor_C"]} °C보다 {window["temperature_gap_C"]:.0f} °C 이상 낮다. 세 축을 함께 만족하는 후보는 {window["overlapping_candidates"]}개다. (표 13)',
        '즉 모델이 추천한 카바모일화 조건에서는 보고된 분해 경로가 열리지 않는다. 이 대조는 적어 둔 조건끼리의 비교이며 어느 쪽의 속도도 측정하지 않았다. 포스겐·암모니아 공정과 결합 이후의 수성 후처리는 이 비교에 들어 있지 않아, 공정 시료에서 분리한 β의 생성 시점은 여전히 이 자료로 가릴 수 없다.'
    ],["r5-degradation"],chapter=5)

    control = analysis["positive_control"]
    rows=[]
    def describe_rank(slots):
        return ", ".join(f"{x}위" for x in slots) if slots else "상위 5개 밖"
    for result in control["scores"]:
        substrate, lit, first = spec["regio_table"][result["id"]]
        ranks = result["target_ranks"]
        rows.append([substrate,lit,first,describe_rank(ranks["terminal_major"]),describe_rank(ranks["central"])])
    table("regio-control","문헌 주생성물을 가린 정방향 예측 · 모노벤조에이트의 결합 위치별 순위",
          ["기질","문헌의 주생성물","모델 1위","말단","가운데"],rows)
    tables["regio-control"].update(widths=[.25,.22,.25,.13,.15],keep_together=True)
    section("위치선택성이 알려진 기질을 맞히는가",[
        'Zhang 등의 벤조일화에서 글리세롤은 동등한 말단 두 자리가 있는 트리올. 표 3의 주생성물은 말단 모노벤조에이트이며 가운데 이성질체도 관찰했다. 표 2의 3-알릴옥시프로판-1,2-다이올은 말단 모노벤조에이트 분리 수율 81%. 이 값은 위치선택비와 구별한다.',
        '정답 구조와 성공 기준을 고정한 뒤 ReactionT5v2에 기질과 실제 시약·용매만 주었다. 온도·당량·시간은 이 모델 입력에 없었다. 첫 후보는 글리세롤에서 투입 시약인 벤조산 무수물, 다이올에서 두 자리가 벤조일화된 다이벤조에이트였다.',
        f'사전 기준인 문헌 주생성물 1위 적중은 {control["rank1_hits"]}/{control["n"]}, 상위 다섯 후보에 포함은 {control["top5_hits"]}/{control["n"]}. 말단 주생성물은 각각 2위와 5위. 다이올에서는 가운데 모노에스터가 3위로 말단보다 앞섰다. 후보 순위로 생성 비율을 정할 수 없고, 이 벤조일화 대조로 카바모일화의 선택성을 입증할 수 없다.'
    ],["regio-control"],chapter=6)
    registered=use(study/spec["regio_dir"]/"protocol.json")["predefined_targets"]
    inputs=use(study/spec["regio_dir"]/"inputs.json")["cases"]
    substrates={r["id"]:r["reactants"][0] for r in inputs}
    panels=[]
    for result in control["scores"]:
        label="글리세롤" if result["id"]=="G01" else "다이올"
        for site, position in (("terminal_major","말단"),("central","가운데")):
            rank=describe_rank(result["target_ranks"][site])
            panels.append({"title":label+" · "+position, "smiles":registered[result["id"]]["targets"][site],
                           "align_to":substrates[result["id"]],"site_smarts":"[O;X2]-C(=O)-c",
                           "position":"terminal" if site=="terminal_major" else "central",
                           "rank":("문헌 주생성물 · " if site=="terminal_major" else "비교 구조 · ")+rank})
    plots["regio-products"]={"type":"structure_ranks","panels":panels,
                            "caption":"같은 줄의 두 모노벤조에이트는 벤조일기가 붙은 산소의 위치가 다르다. 파랑은 문헌 주생성물의 말단 산소, 주황은 비교 구조의 가운데 산소다. 순위는 생성물을 가린 모델의 제안 순서다."}
    observations[-1]["figure_keys"]=["regio-products"]
    if bench := analysis.get("regio_benchmark"):
        table("regio-benchmark","특허에 기록된 위치선택적 반응 50건으로 넓힌 정방향 시험",
              bench["columns"],bench["rows"])
        tables["regio-benchmark"].update(widths=[.40,.15,.23,.22],keep_together=True)
        rule, paired, moved = bench["rule"], bench["paired"], bench["perturbed"]
        phosphorus = bench["phosphorylation"]
        section("기록이 있는 반응 50건으로 넓히면 어떻게 되는가",[
            f'같은 모델에 USPTO 등록특허 추출 반응 {bench["corpus_rows"]:,}건에서 사전 규칙으로 고른 {bench["total"]}건을 가렸다. '
            f'자유 수산기가 둘 이상인 기질이 그중 하나만 치환된 기록 {bench["candidates"]:,}건을 모은 뒤, 골격과 반응 유형이 겹치지 않도록 {len(bench["class_counts"])}가지 유형에 걸쳐 뽑았다.',
            f'등록 이성질체가 한 번이라도 돌아온 {bench["site_informative"]}건에서는 모두 기록된 자리가 1순위였지만, 완전 생성물 기준 1순위 적중은 {bench["top1"]}/{bench["total"]}이었다. '
            f'빗나간 {bench["total"]-bench["top1"]}건은 자리를 바꾼 것이 아니라 보호기를 떼거나 투입 시약을 그대로 되돌린 출력이었고, 인산화가 {phosphorus["top1"]}/{phosphorus["total"]}으로 가장 약했다. '
            f'메토카르바몰 R5에서 약물이 3위였고 1순위가 고리형 카바메이트였던 것과 같은 실패 방식이다.',
            f'자리만 보면 단순 규칙도 {rule["correct"]}/{rule["scored"]}을 맞히고 무작위로 고를 때의 기댓값은 {rule["uniform_choice_expectation"]:.1%}다. '
            f'짝지은 McNemar 정확검정에서 모델만 맞힌 {paired["model_only"]}건, 규칙만 맞힌 {paired["rule_only"]}건으로 p = {paired["mcnemar_exact_two_sided"]:.3f}, 자리 선택에서는 모델이 규칙을 앞선다. '
            f'다만 기록된 자리가 {" · ".join(f"{k} {v}건" for k, v in bench["site_counts"].items())}으로 쏠려 있어, 규칙이 쉬운 쪽에 유리한 세트다.',
            f'두 자리에서 네 결합 이상 떨어진 탄소에 플루오린 하나를 붙여 기록에 없는 기질로 바꾸어도 판정은 {moved["kept"]}/{moved["comparable"]}건 그대로였다. '
            f'이는 문자열을 통째로 외워 되돌린 것이 아니라 먼 치환기 변화에 흔들리지 않는 국소 불변성을 확인한 결과이고, 분포 밖 일반화와는 구별된다. '
            f'코퍼스 밖 문헌 반응 2건에서는 한 건의 자리까지 틀렸으므로, 이 결과를 분포 밖 반응으로 일반화할 수 없다.',
        ],["regio-benchmark"],chapter=6)
    test = analysis["mutations"]
    c = test["caught"]
    states=tables["states"]
    cells=[(v,h) for row in states["rows"] for h,v in zip(states["columns"][1:], row[1:],strict=True)]
    temperature_count=sum(sum(u=="°C" for _,u in quantity_cell(v,h)) for v,h in cells)
    table("number-audit","같은 Word 원고에 오류를 하나씩 넣어 수행한 짝지은 검증",
          ["대조 방법","탐지 / 주입","검출 범위"],[
              ["기존 원자료 검사",f'{c["original_evidence"]}/{test["total"]}',"단위·값과 표 원본"],
              ["개선한 원자료 검사",f'{c["revised_evidence"]}/{test["total"]}',"추가로 모델·시험 집단과 수치 연결"],
              ["개선 검사 + Solar 원문",f'{c["revised_with_solar"]}/{test["total"]}',"작성 이후 숫자·단위·분모·순위의 변화"]])
    tables["number-audit"].update(widths=[.36,.20,.44],keep_together=True)
    audit_keys = ["number-audit"]
    audit_facts = []
    if attribution := analysis.get("attribution"):
        by = attribution["by_category"]
        rows = [[spec_label, f'{data["total"]}건', str(data["evidence_only"]), str(data["evidence_with_solar"])]
                for spec_label, data in (("시약·물질·원자·모델 이름만 바꾼 오류", by.get("귀속")),
                                         ("비율의 분모만 바꾼 오류", by.get("분모"))) if data]
        table("attribution-audit","이름이나 분모만 바꾼 귀속 오류를 같은 검증기로 다시 시험",
              ["주입한 오류 유형","주입","원자료 검사","원자료 + Solar 원문"],rows)
        tables["attribution-audit"].update(widths=[.46,.14,.20,.20],keep_together=True)
        audit_keys.append("attribution-audit")
        caught = attribution["caught"]
        audit_facts = [
            f'같은 검증기에 귀속 오류 {attribution["total"]}건(이름만 바꾼 {by["귀속"]["total"]}건과 분모만 바꾼 {by["분모"]["total"]}건)을 따로 주입했다. 시약·물질·원자·모델 이름만 바꾼 {by["귀속"]["total"]}개 중 원자료 검사는 {by["귀속"]["evidence_only"]}개, Solar 원문까지 대조해도 {by["귀속"]["evidence_with_solar"]}개를 찾았고, 분모를 바꾼 1개는 두 방식 모두 찾았다.',
            f'잡힌 한 건은 원자 번호를 C7에서 C6으로 바꾼 오류로, 이름이 아니라 함께 인쇄된 정수가 달라져 걸렸다. 탄산칼륨을 수산화칼륨으로, 구아이페네신을 구아이아콜로, 추천 모델을 바꾼 오류는 숫자가 그대로여서 {caught["evidence_with_solar"]}/{attribution["total"]}이라는 결과에 들어오지 못했다.',
            '수치 검증기는 값·단위·분모를 지키는 장치이고 화학적 귀속은 그 범위 밖이다. 두 시험을 함께 보면 자동 검증과 사람·모델의 화학 검토가 서로 다른 오류를 맡는다는 뜻이다.',
        ]
    section("숫자가 틀린 원고를 검증기가 얼마나 찾아내는가",[
        f'기존 제출 Word 본문에서 서로 다른 오류 {test["total"]}개를 사전 지정했다. 각 문서에 오류 하나만 넣어 재저장한 뒤 세 방식으로 검사했다. 원자료만으로 기존 {c["original_evidence"]}/{test["total"]}, 개선 후 {c["revised_evidence"]}/{test["total"]}, 저장한 Solar 원문까지 대조하면 {c["revised_with_solar"]}/{test["total"]}를 찾았다. 원본 한 편은 세 방식 모두 경고 0건.',
        f'물성표의 온도 자료 {len(cells)}셀을 다시 읽자 슬래시로 구분한 값과 결측 기호를 처리해 실제 온도 수치 {temperature_count}개를 단위와 함께 확인했다. 시험에서 원자료 검사만으로 놓친 {test["total"]-c["revised_evidence"]}개도 기록했다.',
        'Solar 원문 대조는 집필 후 들어간 전사 오류를 잡는다. 저자가 처음부터 잘못 쓴 화학 해석이나 새 문서의 모든 오류에 대한 민감도는 이 시험으로 알 수 없다.',
        *audit_facts
    ],audit_keys,chapter=6)

    drfp=analysis["drfp"]
    domain=use(study/spec["drfp_domain"])
    plot=plots["drfp-neighbours"]
    plot.clear()
    plot.update(type="yield_error_distance", **drfp,
                points=[[1-r["max_tanimoto"],r["absolute_error_percentage_points"]] for r in domain["test_neighbours"]],
                caption=f'점은 시험 반응 {drfp["n"]}건의 실측 수율과 예측값 사이의 절대오차다. 마름모와 세로선은 거리 구간의 오차 중앙값과 중간 50%다. 가장 먼 시험 구간은 {drfp["bins"][-1]["n"]}건. 아래 삼각형은 조건 성분 추가 전 기준으로 실측 오차가 없는 표적의 가로 위치만 표시했다.')

    space = next(r for r in tables["hydroxyl"]["rows"] if r[0] == "O14")[3]
    wider, retained = (x.strip() for x in space.split("/"))
    section("지금 자료로 말할 수 있는 것",[
        '이 보고서의 답은 선택성이 정해지는 단계가 두 경로에서 다르다는 것으로, A1 → A2는 알릴 카바메이트를 고르는 순간 카바메이트 자리가 함께 정해지고 R5는 마지막 카바모일화에서 정해진다.',
        f'R5가 말단 O14로 간다는 판단을 지금 받치는 근거는, 8절 추가 분석에서 확인한 고립 분자 형태 {retained}개 중 {wider}개에서 말단 쪽 공간이 더 넓다는 구조 사실과 문헌 공정이 메토카르바몰을 주생성물로 내고 β를 분리 가능한 부생성물로 낸다는 관찰 둘뿐이다.',
        f'검토에서 뺀 근거는 셋으로, 역합성의 보호기 전략은 β 도입과 템플릿 {donor}를 공유해 독립이 아니고, pKa는 O–H 해리 평형이라 중성 알코올의 부가 자리를 판정하지 못하며, 정방향 모델은 사전 기준 1위 적중 {control["rank1_hits"]}/{control["n"]}로 자리 판정에 쓰지 않는다.',
        '남은 두 근거도 자리별 초기 속도를 측정한 것은 아니므로, 이 결론은 구조와 공정 관찰이 받치는 범위까지다.'
    ],chapter=5)
