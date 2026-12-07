"""Let Solar select and order its own sentences for the printable edition."""
import json
import re


def sentences(paragraphs):
    result = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        for value in re.split(r"(?<=[.!?])\s+", paragraph.strip()):
            if re.fullmatch(r"(?:\s*\[(?:표|그림):[^\]]+\][.,]?)+", value) and result:
                source, preceding = result[-1]
                result[-1] = (source, preceding + " " + value)
            elif value:
                result.append((paragraph_index, value))
    return result


def edit_request(draft, bundle, skill_text, model):
    # Preserve evidence that would change the scientific interpretation if omitted.
    coverage = {
        "impurity-timing": [r"Pouli|완충 수용액|가열한 수용액", r"Nemala|공정 시료",
                           r"순수 표준에서.*(?:증가|생기)|표준.*(?:생성 후|생성 뒤)", r"검출.*(?:특정|구분|가리|판단)|생성 시점.*(?:구분|특정)", r"추천.*용매"],
        "literature-yields": [r"글리시돌|중간체.*수율", r"분석 수율.*Yield-BERT.*DRFP|Yield-BERT.*DRFP.*분석 수율", r"51\.5|퍼센트포인트", r"분리 수율|결정화"],
        "forward-blind": [r"글리시딜 에터",r"메토카르바몰.*(?:없|들지|빠|밖)|목표물.*(?:없|들지|밖)",
                          r"옥사졸리디논|첫 후보.*고리형", r"메토카르바몰.*3위|3위.*메토카르바몰|목표물.*3위",
                          r"(?:문헌|양성) 대조.*구아이페네신", r"선택비|생성 비율|혼합물.*(?:분율|조성)|실험.*비율"],
        "identity": [r"NMR", r"카바모일기이고|카바모일기이며", r"표적을 선택"],
        "route-questions": [r"1순위.*출발물질", r"5순위.*수산기",r"어느 탄소"],
        "tie-baseline": [r"삼각형 고리", r"가상 구조", r"템플릿"],
        "comparison-route": [r"벤질기", r"반응 속도.*측정"],
        "retrotargets": [r"시드만|세 시드", r"전역 난수|회차 변동"],
        "ranked-parrot": [r"수소 결합", r"°C.*Parrot"],
        "donor-overlap": [r"P1은.*P2",r"공급체.*\d+/\d+", r"카바모일기를",r"P1′.*P2′",r"공통 3/3|3/3으로",r"겹침.*비율"],
        "yields": [r"(?:단계별|전체).*수율.*미확정"],
        "condition-yields": [r"미확정|미채택", r"ASKCOS.*%|Parrot.*%", r"온도.*(?:입력|제외)",r"QUARC.*최고|최고.*QUARC",r"C[–−-]N"],
        "condition-main": [r"ASKCOS.*Parrot|Parrot.*ASKCOS", r"수소 결합"],
        "base-evidence": [r"짝산|수용액.*pKa",r"용매|에탄올"],
        "harness-writing": [r"스킬.*모델.*(?:고정|동일)|OpenCode와 Pi가 각각",r"항목|원고.*충족",r"분자식|Pi 첫",r"두 표적|두 모델",r"시스템 지침",r"회차.*(?:구분|분리|돌릴|가를|귀속)|우열"],
        "drfp-domain": [r"SynthEx.*검토", r"지문은.*구조", r"유사도는.*시험군"],
        "drfp-test-mae": [r"실측 수율.*계산|실제 오차.*실측", r"(?:시험 전체|전체 시험).*%p",r"MAE는 실측", r"pyarrow|설치 문서만|재현을 시험"],
        "stage-decisions": [r"벤질.*보호",r"16개|16/23",r"(?:산성도|PM6).*(?:설명|가운데)",r"초기.*속도|시간별.*시료"],
        "temperatures": [r"상압 끓는점", r"녹는점.*용해도",r"결합 쌍극자"],
        "pka-solvent": [r"차이가 작.*경고", r"유전율은 구조 최적화",r"가운데.*(?:더 낮|낮았|낮다)",r"0\.226|0\.052",r"절대 pKa"],
        "approach": [r"중앙값.*Å",r"거리 비교는.*반응 속도"],
        "hydroxyl": [r"배치 수는.*확률"],
        "ds-guaifenesin-comparison": [r"가상점 거리.*배치 10",r"핵 사이 거리",r"파랑 O"],
        "harness": [r"응답 내용이 동일", r"JSON 필드명.*\d+/\d+", r"개정 전 스킬"]
    }
    if "regio-control" in bundle["tables"]:
        coverage.update({
            "r5-bases":[r"강염기",r"친핵성|중성 알코올",r"속도|양성자"],
            "evidence-independence":[r"22404",r"포스겐",r"특허.*건|건.*특허",r"양성 대조",r"특허 ID|2016년",r"암기"],
            "regio-control":[r"글리세롤",r"분리 수율",r"정답 구조|성공 기준",r"다이벤조",r"0/2|2위.*5위",r"후보 순위.*비율"],
            "number-audit":[r"사전 지정",r"하나만",r"10/20|10개",r"원본 한 편|경고 0건",r"59개",r"전사 오류|저자"],
            "pka-solvent":[r"말단.*가운데.*뺀",r"0\.43",r"상관|불확실|통계적|오차 한계",r"0\.052|0\.226",r"정지 경고|종료 경고",r"78\.4"],
            "drfp-neighbours":[r"0\.381",r"0\.781|0\.947",r"오차 막대|구간.*추정|관측 범위"],
            "stage-decisions":[r"벤질기로 보호",r"16개.*말단",r"독립",r"열역학적",r"초기 생성 속도|시간별 HPLC"],
            "harness-writing":[r"동일한 Solar|스킬.*고정",r"분자식",r"두 표적.*교차",r"Pi 두 편|Pi.*두 모델",r"시스템 지침.*달라|우열"],
            "r5-degradation":[r"Pouli|완충 수용액",r"이미 있어야|카바모일화 단계와 그 이후",r"수성.*0개|수산화물.*0개",r"70 °C|40 °C",r"속도.*측정하지|후처리.*들어 있지"],
        })
    manuscript = {}
    for section_id, slot in bundle["section_layout"].items():
        candidates = sentences(draft["paragraphs_by_section"][section_id])
        assets = slot["figures"] + slot["tables"]
        boilerplate = r"그림·표 ID|설명해야 하며|그림 캡션에 밝혔다|두 지표의 거리 크기를 서로 순위|ASCOS|^첫째, 하네스를|^둘째, 모델이 요청한 출력 형식|형식 판정 표에는 무엇을|이 비교의 결론은 두 가지|관찰과 제안은 다음과 같다[.]"
        available = {i:s for i,(_,s) in enumerate(candidates,1) if not re.search(boilerplate,s)}
        if not available:
            available = {i:s for i,(_,s) in enumerate(candidates,1)}
        required = []
        for asset in assets:
            for pattern in coverage.get(asset,[]):
                choice = next((i for i,s in available.items() if re.search(pattern,s)),None)
                if choice is not None and choice not in required:
                    required.append(choice)
        if slot["heading"] == "요약":
            for pattern in [r"대표 경로", r"용매", r"실측 수율|수율.*미확정",
                            r"0/2|10/20|20/20|분포 밖|오차 막대|같은 템플릿"]:
                match = next((i for i,s in available.items() if re.search(pattern,s)),None)
                if match and match not in required:
                    required.append(match)
        if slot["heading"] == "지금 자료로 말할 수 있는 것":
            for pattern in [r"정해지는 단계|이 보고서의 답", r"받치는 근거|좁혀진다",
                            r"뺀 근거|적중", r"초기 속도를 측정한 것은 아니|받치는 범위"]:
                match = next((i for i,s in available.items() if re.search(pattern,s)),None)
                if match and match not in required:
                    required.append(match)
        if slot["heading"].startswith("부록") and available:
            first = min(available)
            if first not in required:
                required.append(first)
        refs = ["[그림:"+a+"]" for a in slot["figures"]]+["[표:"+a+"]" for a in slot["tables"]]
        opening = next((i for i in required if "미확정" in available[i]),None) if "condition-yields" in assets or "yields" in assets else None
        limit = 6 if set(assets) & {"drfp-test-mae","condition-yields","harness-writing"} else (5 if "pka-solvent" in assets else
                (4 if set(assets) & {"identity","stage-decisions","donor-overlap","tie-baseline"} else 3))
        if slot["heading"] == "요약":
            limit = 4
        if slot["heading"] == "지금 자료로 말할 수 있는 것":
            limit = 7
        if "drfp-test-mae" in assets:
            limit = 8
        if set(assets) & {"impurity-timing", "forward-blind"}:
            limit = 7
        if set(assets) & {"r5-bases","evidence-independence","regio-control","number-audit","r5-degradation"}:
            limit = 6
        if "retrotargets" in assets:
            limit = 6
        cross = {"stage-decisions":["그림:hydroxyl-approach","표:pka-solvent"],
                 "drfp-domain":["표:condition-yields","표:tie-baseline","표:model-settings"]}
        linked = [ref for asset in assets for ref in cross.get(asset,[]) if ref.split(":")[1] in
                  bundle["tables" if ref.startswith("표:") else "figures"]]
        manuscript[section_id] = {"주제":slot["heading"],"원문 문단 수":len(draft["paragraphs_by_section"][section_id]),"문장":available,"필수":required,"첫문장":opening,
                                  "근거":refs,"다른 절의 근거":["["+x+"]" for x in linked],"도표 대조":True,"한도":limit}
    purpose = (
        "당신이 방금 쓴 보고서의 최종 편집자입니다. 유기화학 수강생이 각 절의 답을 처음 한 번만 읽어도 이해하도록 "
        "부록을 포함해 모든 절의 select에는 원문의 문장 번호를 하나 이상 넣으세요. 각 절에 실을 문장 번호를 게재 순서로 고르세요. 보통 절마다 2~3문장, 결론과 성능 절만 필요한 만큼 4~6문장을 고릅니다. "
        "독자에게 말을 거는 완성된 결과 문장만 선택합니다. 편집 지시, 자료를 표에 정리했다는 소개, 반복 설명, 오탈자, "
        "명시한 모델 수와 나열한 이름이 어긋난 문장은 제외합니다. 분리된 문장도 주어와 비교 대상이 분명해야 합니다. "
        "수율 절은 채택 여부로 시작합니다. 경로 절과 한계 절에는 동점 경로를 제외한 원인, 성능 절에는 시험 집단별 건수·오차와 "
        "표적 실측값의 필요성, 결론에는 보호기·3D·문헌·산성도와 이를 검증할 방법을 보존하세요. "
        "그림은 본문에 모두 설명할 필요가 없습니다. 온도와 끓는점, 두 산소의 번호처럼 혼동하기 쉬운 비교는 남기세요. "
        "필수에 있는 문장은 실험 해석에 필요한 근거여서 자동으로 포함됩니다. 그 밖의 문장은 중요도 순으로 고르세요. "
        "한도를 넘기면 필수와 우선순위가 높은 문장만 조판합니다. "
        "근거 표·그림이 있으면 그 자료를 직접 해석하는 문장 번호와 주어진 근거 기호 하나를 cite에 짝지으세요. "
        '각 절을 {"select":[문장 번호들],"cite":[번호,"근거 기호"]}로 반환하세요. 인용할 도표가 없으면 cite는 빈 배열입니다. '
        "각 절 ID를 키로 하는 JSON 객체 하나만 반환하세요.\n"
    )
    return {"model":model,"temperature":0,"messages":[{"role":"system","content":skill_text},
            {"role":"user","content":purpose + json.dumps(manuscript,ensure_ascii=False)}]}


def apply_selection(draft, choices, plan=None):
    paragraphs = draft["paragraphs_by_section"]
    critical = any("[표:regio-control]" in item.get("근거",[]) for item in (plan or {}).values())
    if not isinstance(choices,dict) or choices.keys() != paragraphs.keys():
        raise ValueError("Solar editorial selection does not cover each draft section.")
    final = {}
    for key, entry in choices.items():
        source = sentences(paragraphs[key])
        ids = entry.get("select") if isinstance(entry,dict) else entry
        spec = (plan or {}).get(key,{})
        if (not isinstance(ids,list) or not ids or not all(type(i) is int and 1 <= i <= len(source) for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError(f"Invalid selected sentences for {key}.")
        ids = list(ids)
        if "필수" in spec:
            if any(str(i) not in spec["문장"] for i in ids):
                raise ValueError(f"Editorial selection used an ineligible sentence in {key}.")
            required = set(spec["필수"])
            if "한도" in spec:
                extra = [i for i in ids if i not in required][:max(0,spec["한도"]-len(required))]
                ids = [i for i in ids if i in required or i in extra]
            for i in sorted(required):
                if i not in ids:
                    pos = next((n for n,j in enumerate(ids) if j>i),len(ids))
                    ids.insert(pos,i)
            if "한도" in spec:
                ids.sort()  # Preserve each paragraph's argument after the editor prioritises its contents.
            opening = spec.get("첫문장")
            if opening is not None and opening in ids:
                ids.remove(opening)
                ids.insert(0,opening)
        cite = entry.get("cite",[]) if isinstance(entry,dict) else []
        if not isinstance(cite,list):
            raise ValueError(f"Invalid editorial references in {key}.")
        citations = {}
        index = None
        for ref in cite:
            if type(ref) is int and 1<=ref<=len(source):
                index = ref
                continue
            if index is None and isinstance(ref,str) and spec.get("도표 대조"):
                continue  # Unnumbered suggestions receive a verified sentence anchor below.
            if not isinstance(ref,str) or index is None:
                raise ValueError(f"Invalid editorial figure or table reference in {key}.")
            # A manuscript can cite several assets after a sentence number.
            # Only attach editorial suggestions vetted for this section's evidence.
            if ref in spec.get("근거",[]) and index in ids and ref not in citations.setdefault(index,[]):
                citations[index].append(ref)
        # Keep numerical claims next to the original measurement, rather than an adjacent summary table.
        reading_sources = {
            "[그림:literature-yields]":r"93\.8|분석 수율.*모델|모델.*분석 수율",
            "[표:impurity-timing]":r"순수.*표준|표준.*시간",
            "[그림:forward-products]":r"A2.*(?:위|후보)|R5.*부가체",
            "[표:forward-blind]":r"문헌 대조|양성 대조|상위.*(?:순위|부가체)",
            "[그림:structures]":r"같은 기가 가운데|가운데 산소에.*이성질체",
            "[표:route-questions]":r"5순위.*수산기",
            "[표:tie-baseline]":r"템플릿 \d+.*아세톤",
            "[그림:comparison-route]":r"벤질기.*보호",
            "[표:ranked-askcos]":r"°C.*Parrot","[표:ranked-askcos_quarc]":r"°C.*Parrot","[표:ranked-parrot]":r"°C.*Parrot",
            "[표:donor-overlap]":r"공급체.*\d+/\d+",
            "[표:yields]":r"Yield-BERT.*%",
            "[표:condition-yields]":r"ASKCOS.*%|Parrot.*%","[그림:condition-yield-outputs]":r"원시 출력|DRFP.*%",
            "[표:condition-main]":r"ASKCOS.*Parrot|Parrot.*ASKCOS","[표:base-evidence]":r"짝산|수용액.*pKa",
            "[표:harness-writing]":r"구아이페네신.*분자식|분자식.*구아이페네신|6/6",
            "[표:stage-decisions]":r"용매 추천.*일치",
            "[그림:drfp-neighbours]":r"유사도.*시험군","[표:drfp-test-mae]":r"시험 전체.*%p",
            "[그림:temperature-boiling]":r"끓는점.*NIST",
            "[표:pka-solvent]":r"기체.*유전율.*차이가","[그림:pka-guaifenesin]":r"세 분자 배치.*유전율",
            "[그림:approach]":r"중앙값.*Å","[그림:hydroxyl-approach]":r"개 배치 중",
            "[그림:ds-guaifenesin-comparison]":r"가상점 거리.*배치 10","[표:harness]":r"JSON.*\d+/\d+"
        }
        anchored = {}
        for ref in spec.get("근거",[]):
            if ref in reading_sources:
                at = next((i for i in ids if re.search(reading_sources[ref],source[i-1][1])),None)
                if at:
                    anchored.setdefault(at,[]).append(ref)
        if anchored and "한도" in spec:
            citations = anchored
        if not citations and len(spec.get("근거",[]))==1 and not any(spec["근거"][0] in source[i-1][1] for i in ids):
            citations[ids[-1]] = [spec["근거"][0]]
        if spec.get("도표 대조"):
            reading_sources.update({
                "[표:identity]":r"질량.*Da|분자식 C", "[그림:structures]":r"카바모일기.*가운데|가운데.*카바모일기",
                "[표:route-questions]":r"5순위.*수산기", "[표:tie-baseline]":r"템플릿.*(?:아세톤|재고)",
                "[표:retrotargets]":r"완결 경로.*쌍", "[그림:comparison-route]":r"벤질.*보호",
                "[그림:alternatives]":r"가상 구조","[그림:step-2]":r"구아이아콜의 산소.*탄소",
                "[표:donor-overlap]":r"공통.*\d+/\d+", "[표:stage-decisions]":r"A1.*용매.*일치",
                "[표:condition-yields]":r"ASKCOS.*%.*Parrot|성분을 넣은.*시험 최솟값",
                "[그림:condition-yield-outputs]":r"최고.*QUARC|원래 반응식.*DRFP.*%",
                "[표:drfp-test-mae]":r"(시험 전체|전체 시험).*%p", "[그림:drfp-neighbours]":r"유사도.*시험군",
                "[표:model-settings]":r"SynthEx.*최종 검토|AiZynthFinder.*USPTO",
                "[표:pka-solvent]":r"기체 구조.*차이가 작|PM6.*가운데.*낮",
                "[표:base-evidence]":r"수용액.*10\.7|물에서.*짝산|트리에틸암모늄.*수용액",
                "[그림:hydroxyl-approach]":r"개 배치 중.*말단|개 중.*말단",
                "[표:harness-writing]":r"사후.*분자식","[표:harness]":r"0/4",
            })
            if critical:
                reading_sources.update({
                    "[표:r5-bases]":r"강염기.*(?:0개|없)",
                    "[표:evidence-independence]":r"22404", "[표:regio-control]":r"0/2",
                    "[그림:regio-products]":r"2위.*5위", "[표:number-audit]":r"10/20",
                    "[표:pka-solvent]":r"0\.226|말단.*가운데.*뺀", "[그림:pka-guaifenesin]":r"0\.052",
                    "[그림:drfp-neighbours]":r"0\.381", "[표:drfp-domain]":r"0\.0526",
                    "[표:stage-decisions]":r"아직 실측|용매.*갈렸", "[표:harness-writing]":r"두 표적.*교차|Pi 두 편",
                })
            citations = {}
            for ref in spec["근거"]+spec.get("다른 절의 근거",[]):
                pattern = reading_sources.get(ref)
                index = next((i for i in ids if pattern and re.search(pattern,source[i-1][1])),None)
                if index is not None:
                    citations.setdefault(index,[]).append(ref)
        groups = []
        previous = None
        for i in ids:
            index, text = source[i-1]
            if spec.get("도표 대조"):
                text = re.sub(r"\[(?:그림|표):[^\]]+\](?![가-힣])", "", text)
                text = re.sub(r"\(\s*\)|[ \t]+(?=[.,])","",text)
                text = re.sub(r"[ \t]+"," ",text).strip()
            for ref in citations.get(i,[]):
                if ref not in text:
                    text += " "+ref
            if previous != index:
                groups.append([])
            groups[-1].append(text)
            previous = index
        final[key] = [" ".join(group) for group in groups]
    return {**draft,"paragraphs_by_section":final}
