"""Let Solar select and order its own sentences for the printable edition."""
import json
import re


# A sentence that opens with its own plate number only restates the caption.
CAPTION_COPY = r"^\[(?:그림|표):[^\]]+\](?:은|는)\s"
# The base comparison ends on the one base whose conjugate acid is weaker than the substrate.
PYRIDINE_CONCLUSION = r"피리딘.*(?:낮|불리|약)|피리디늄"


# "모두" in a base/pKa sentence claims every base is stronger than the substrate, which pyridine
# (conjugate-acid pKa 5.17) contradicts; SKILL 4.2 checkpoint 2 forbids it.
BASE_ALL = r"^(?=.*(?:짝산|pKa|염기))(?=.*(?:구아이아콜|피리딘|기질)).*(?:모두|전부)"


# Section anchors: what a rewrite may not lose, because the rest of the section reads from it.
# ATTRIBUTION_HIT is also the sentence the editor must keep.
ATTRIBUTION_HIT = r"Solar[^.]*(?<![\d/])1(?:개|건)"
ANCHORS = (
    ("분해 경로의 선행 설명(가수분해)", r"가수분해"),
    ("분해 관찰 온도(70 °C)", r"(?<![\d.])70(?:\s*[–~-]\s*80)?\s*°\s*C"),
    ("검증기 탐지율 10/20", r"(?<![\d/])10/20(?!\d)"),
    ("검증기 탐지율 12/20", r"(?<![\d/])12/20(?!\d)"),
    ("검증기 탐지율 20/20", r"(?<![\d/])20/20(?!\d)"),
    ("귀속 시험군(이름만 바꾼 오류)", r"이름(?:만)?[^.]{0,20}바꾼"),
    ("귀속 탐지 결과(Solar 대조 1개)", ATTRIBUTION_HIT),
    ("기준 지표(PM6 페놀 지표)", r"PM6 페놀 지표"),
    ("피리디늄 pKa 5.17", r"(?<![\d.])5\.17(?!\d)"),
    ("공유 템플릿 22404", r"(?<!\d)22404(?!\d)"),
)


def lost_anchors(before, after, duplicates=()):
    """Names of the anchors `before` states and `after` no longer does.

    A value the gate asks to print only once (`duplicates`) may leave its second place.
    """
    lost = []
    for name, pattern in ANCHORS:
        found = re.search(pattern, before)
        if found and not re.search(pattern, after) and not any(value in found[0] for value in duplicates):
            lost.append(name)
    return lost


def dense_numbers(sentence):
    """Numbers a sentence reports, counted as the style gate counts them."""
    from check_style import count_numbers
    return count_numbers(re.sub(r"\[(?:그림|표):[^\]]+\]", "", sentence))


def barred_reason(sentence):
    """Why the editor was not offered this sentence."""
    if re.search(BASE_ALL, sentence):
        return "염기 pKa 비교에 '모두'를 쓴 문장"
    if dense_numbers(sentence) > 2:
        return "수치가 3개 이상인 문장"
    return "편집 지시·도표 소개처럼 결과를 말하지 않는 문장"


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


def edit_request(draft, bundle, skill_text, model, reasoning_effort=None):
    # Preserve evidence that would change the scientific interpretation if omitted.
    # A pattern names the conclusion, never a measured value: the tables print the values, and
    # a pattern that asks for one forces a sentence listing numbers past the style gate.
    coverage = {
        "impurity-timing": [r"Pouli|완충 수용액|가열한 수용액", r"Nemala|공정 시료",
                           r"순수 표준에서.*(?:증가|생기)|표준.*(?:생성 후|생성 뒤)", r"검출.*(?:특정|구분|가리|판단)|생성 시점.*(?:구분|특정)", r"추천.*용매"],
        "literature-yields": [r"글리시돌|중간체.*수율", r"분석 수율.*(?:모델|회귀|Yield-BERT|DRFP)|(?:모델|회귀|Yield-BERT|DRFP).*분석 수율", r"실측.*(?:낮|높|못 미|절반|차이)|퍼센트포인트", r"분리 수율|결정화"],
        "forward-blind": [r"글리시딜 에터",r"메토카르바몰.*(?:없|들지|빠|밖)|목표물.*(?:없|들지|밖)",
                          r"옥사졸리디논|첫 후보.*고리형", r"(?:메토카르바몰|목표물|약물).*(?:\d위|1순위가 아니|후보에 (?:들|포함))",
                          r"(?:문헌|양성) 대조.*구아이페네신", r"선택비|생성 비율|혼합물.*(?:분율|조성)|실험.*비율"],
        "identity": [r"분자식", r"사슬 끝 O14|어느 산소에", r"NMR",
                     r"규격|한도", r"(?:β|불순물)[^.]*(?:경쟁|전환)|경로는 (?:둘|두)", r"포스겐",
                     r"평가하지 않|독성"],
        "route-questions": [r"1순위.*출발물질", r"5순위.*수산기|R5(?:에서|는|의|가)",r"어느 탄소",
                            r"재고 기준 완결은|등재된 상태"],
        # The R5 sentence carries the two plates of that step, so the section must keep it.
        "tie-baseline": [r"삼각형 고리", r"구아이아콜의 산소|고리 사슬 끝 탄소", r"가상 구조", r"템플릿",
                         r"R5(?:에서|는)|트리클로로아세틸 이소시아네이트가 반응"],
        "comparison-route": [r"벤질기", r"반응 속도.*측정"],
        "retrotargets": [r"완결 경로.*(?:쌍|겹치|다르|달라)|마지막 (?:반응 규칙|템플릿)", r"시드만|세 시드", r"전역 난수|회차 변동"],
        "ranked-parrot": [r"수소 결합", r"온도.*Parrot|Parrot.*온도"],
        "donor-overlap": [r"P1은.*P2",r"공급체.*(?:공통|겹|같|달라)", r"카바모일기를",r"P1′.*P2′",r"공통|모두 같",r"겹침.*비율"],
        "yields": [r"(?:단계별|전체).*수율.*미확정"],
        # Prefer the sentence that compares the highest outputs with the component-free control
        # over one that re-reads every cell of the condition table.
        "condition-yields": [r"미확정|미채택", r"성분 없는|추가하기 전|원래 반응식", r"온도.*(?:입력|제외)",r"QUARC.*최고|최고.*QUARC",r"C[–−-]N"],
        "condition-main": [r"ASKCOS.*Parrot|Parrot.*ASKCOS", r"수소 결합"],
        "base-evidence": [r"짝산|수용액.*pKa",r"용매|에탄올",
                          # The unfavourable base (pyridine, conjugate-acid pKa below the substrate's) is the
                          # conclusion of SKILL 4.2 checkpoint 2; it must not lose its place to the favourable three.
                          r"피리딘.*(?:낮|불리|약)|피리디늄"],
        "harness-writing": [r"스킬.*모델.*(?:고정|동일)|OpenCode와 Pi가 각각",r"항목|원고.*충족",r"분자식|Pi 첫",r"두 표적|두 모델",r"시스템 지침",r"회차.*(?:구분|분리|돌릴|가를|귀속)|우열",r"미실행|실행하지 않"],
        "drfp-domain": [r"SynthEx.*(?:검토|반려)|편집기.*턴", r"지문은.*구조", r"유사도는.*시험군"],
        "drfp-test-mae": [r"실측 수율.*계산|실제 오차.*실측", r"지문.*(?:오차|MAE)|(?:오차|MAE).*지문",r"MAE는 실측", r"pyarrow|설치 문서만|재현을 시험"],
        "stage-decisions": [r"벤질.*보호",r"(?:산성도|PM6).*(?:설명|가운데)",r"초기.*속도|시간별.*시료",r"독립|셀 수 없"],
        # The limit of the group-contribution estimate must survive; its table prints the rows behind it.
        "states": [r"그룹 기여법|EPI.*(?:어긋|빗나|벗어)", r"고체인 시약|녹는 것을 전제"],
        "temperatures": [r"상압 끓는점", r"구아이아콜.*녹는점",
                         r"QUARC", r"그룹 기여법|EPI 추정치는",
                         r"고체인 시약|녹는 것을 전제", r"결합 쌍극자"],
        "pka-solvent": [r"차이가 작.*경고", r"유전율은 구조 최적화",r"가운데.*(?:더 낮|낮았|낮다)",r"(?:Δ|차이).*(?:줄|작|커|달라)",r"절대 pKa"],
        "approach": [r"중앙값|더 (?:넓|가깝|열려)",r"거리 비교는.*반응 속도"],
        # The measured split between the two oxygens is the result of this section.
        # Keeping only the caveat leaves the figure without the observation it illustrates.
        "hydroxyl-approach": [r"(?:배치|형태).*(?:넓|열려)", r"말단.*가운데|가운데.*말단"],
        "hydroxyl": [r"(?:배치|형태) 수는.*확률"],
        "ds-guaifenesin-comparison": [r"가상점 거리",r"핵 사이 거리",r"파랑 O"],
        "harness": [r"응답 내용이 동일", r"JSON 필드명", r"개정 전 스킬"],
        # The appendix must say where the candidates it no longer prints can still be read.
        "yields": [r"수율 회귀|적용 판정", r"evidence\.json|저장소"],
        # A near analogue is reported so the reader sees which model moved and which did not.
        "analogue": [r"PM6 페놀 지표", r"근연|치환기(?:만|를) (?:바꾸|하나)", r"같은 템플릿|정책 확률",
                     r"동점|비현실|재등장|다시 나왔", r"조건 모델|QUARC",
                     r"PM6|산성도|문헌 pKa", r"기하|접근 거리|거의 (?:같|움직)", r"정방향"],
        "regio-benchmark": [r"사전 규칙|가렸|가려 뽑|골랐", r"자유 수산기가 둘|겹치지 않도록",
                            r"기록된 자리가 1순위|완전 생성물", r"보호기를 떼|인산화가",
                            r"R5에서 약물|고리형 카바메이트", r"단순 규칙도|무작위",
                            r"McNemar|모델이 (?:단순 )?규칙을 앞", r"쏠려|유리한 세트", r"플루오린",
                            r"국소 불변성|문자열을 통째로", r"코퍼스 밖"],
        "attribution-audit": [ATTRIBUTION_HIT, r"숫자를 (?:그대로|건드리지)|귀속 오류", r"이름이 아니라|정수가 달라",
                              r"화학적 귀속은 그 범위 밖|화학 검토가 서로 다른"],
    }
    if "regio-control" in bundle["tables"]:
        coverage.update({
            "r5-bases":[r"강염기",r"친핵성|중성 알코올",r"속도|양성자"],
            "evidence-independence":[r"같은 템플릿|템플릿.*(?:공유|독립)",r"포스겐",r"특허.*건|건.*특허",r"양성 대조",r"특허 ID|학습 여부|학습.*(?:확인|구분)",r"암기"],
            "regio-control":[r"글리세롤",r"분리 수율",r"정답 구조|성공 기준",r"다이벤조",r"사전.*(?:기준|1위)|1위.*(?:못|않|아니|적중)",r"후보 순위.*비율"],
            "number-audit":[r"20/20",r"사전 지정",r"하나만",r"놓쳤|놓친|찾아|찾았|검출|잡",r"원본.*경고|깨끗한 원본|원본 한 편",r"전사 오류|저자"],
            "pka-solvent":[r"말단.*가운데.*뺀|(?:Δ|차이).*(?:줄|작|커|달라)",r"적합 오차|단일 자리",r"상관|불확실|통계적|오차 한계",r"정지 경고|종료 경고",r"유전율"],
            "drfp-neighbours":[r"상관|(?:멀|낮)(?:수록|어질수록).*오차",r"유사도|거리.*범위",r"오차 범위|구간.*추정|관측 범위|외삽"],
            "stage-decisions":[r"벤질기로 보호",r"독립|셀 수 없",r"열역학적",r"초기 생성 속도|시간별 HPLC"],
            # Three facts must survive as separate sentences: that the system prompts
            # differed, why they differed (or that the raw records do not say), and what a
            # harness adds to the model's input before the question reaches it.
            "harness-writing":[r"동일한 Solar|스킬.*고정",r"분자식",r"두 표적.*교차",r"Pi 두 편|Pi.*두 모델",
                               r"지침.*해시.*(?:달라|다르|모두 다)|해시가 모두 다",
                               r"도구 정의|끌 수 없|입력 토큰|입력 자체가",
                               r"분리할 수 없|가를 수 없|구분할 수 없|우열",
                               r"미확인|확인되지 않|자동으로 넣는|타임스탬프|세션",
                               r"미실행|실행하지 않"],
            "r5-degradation":[r"가수분해",r"Pouli|완충 수용액",r"이미 있어야|카바모일화 단계와 그 이후",r"수성 매질|수산화물",r"(?:온도|분해).*(?:낮|하한|뜨겁)",r"속도.*측정하지|후처리.*들어 있지"],
        })
    manuscript = {}
    for section_id, slot in bundle["section_layout"].items():
        candidates = sentences(draft["paragraphs_by_section"][section_id])
        assets = slot["figures"] + slot["tables"]
        # Sentences that report the act of writing, or repeat an instruction from this skill,
        # tell the reader nothing about the chemistry and take the place of the section's answer.
        boilerplate = (CAPTION_COPY+r"|그림·표 ID|설명해야 하며|그림 캡션에 밝혔다|두 지표의 거리 크기를 서로 순위|ASCOS"
                       r"|^첫째, 하네스를|^둘째, 모델이 요청한 출력 형식|형식 판정 표에는 무엇을"
                       r"|이 비교의 결론은 두 가지|관찰과 제안은 다음과 같다[.]"
                       r"|구분했고|구별했고|적용 범위를 밝혔다|유리한지와 .*밝혔다"
                       r"|앞 단계의 검증된 구조|후보로 보고할 수 있다|각각의 근거를 적는다"
                       r"|요청 모델 <|체크포인트를 확인했다고|저장소 링크는 모델 표에"
                       r"|^(?:그림|표) \d+[^.]*?(?:보여준다|정리한다|나타낸다|실린다)[.]$"
                       r"|^(?:그림|표) \d+(?:은|는)\s"
                       r"|(?:그림|표) \d+에 (?:함께 )?(?:실린다|실었다|정리했다)[.]$")
        available = {i:s for i,(_,s) in enumerate(candidates,1) if not re.search(boilerplate,s)}
        # Never offer the editor a sentence the style gate would fail (over two numbers, or the
        # base/pKa "모두" claim) while another sentence is left to carry the section.
        clean = {i:s for i,s in available.items() if not re.search(BASE_ALL,s) and dense_numbers(s) <= 2}
        if len(clean) >= 2:
            available = clean
        if not available:
            available = {i:s for i,(_,s) in enumerate(candidates,1)}
        required = []
        for asset in assets:
            for pattern in coverage.get(asset,[]):
                choice = next((i for i,s in available.items() if re.search(pattern,s)),None)
                if choice is not None and choice not in required:
                    required.append(choice)
        if slot["heading"] == "요약":
            # The draft may write "대표 합성 경로"; the summary must keep that sentence either way.
            for pattern in [r"대표 (?:합성 )?경로", r"용매", r"실측 수율|수율.*미확정",
                            r"분포 밖|오차 범위|같은 템플릿|사전.*기준|1위.*(?:못|않|아니|적중)|기대와",
                            # The report's own first question is answered in the summary itself.
                            r"정해지는 단계|필요한 근거도 달라|지지된다"]:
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
        if slot["heading"] == "모델의 성능과 한계":
            # The route model's own failure opens this section; the yield models follow it.
            route_failure = r"SynthEx|편집기|경로 모델|템플릿"
            opening = next((i for i in required if re.search(route_failure, available[i])),
                           next((i for i,s in available.items() if re.search(route_failure,s)),None))
            if opening is not None and opening not in required:
                required.insert(0, opening)
        limit = 7 if "harness-writing" in set(assets) else 6 if set(assets) & {"drfp-test-mae","condition-yields"} else (7 if "identity" in assets else 5) if set(assets) & {"pka-solvent","states","identity"} else (
                (4 if set(assets) & {"identity","stage-decisions","donor-overlap","tie-baseline"} else 3))
        if slot["heading"] == "요약":
            # Four findings plus, when it is not already inside them, the one-line answer to
            # the question in the report title (SKILL 2.1).
            limit = 5
        if slot["heading"] == "지금 자료로 말할 수 있는 것":
            limit = 7
        if "drfp-test-mae" in assets:
            limit = 8
        if set(assets) & {"impurity-timing", "forward-blind"}:
            limit = 7
        if "base-evidence" in assets:
            limit = max(limit, 4)  # the favourable bases and the pyridine conclusion each keep a sentence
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
        "요약은 네 문장으로 고르되, 보고서 제목의 첫 질문에 답하는 문장이 그 넷에 없으면 그 문장까지 다섯 문장을 고릅니다. "
        "독자에게 말을 거는 완성된 결과 문장만 선택합니다. 편집 지시, 자료를 표에 정리했다는 소개, 반복 설명, 오탈자, "
        "명시한 모델 수와 나열한 이름이 어긋난 문장은 제외합니다. 분리된 문장도 주어와 비교 대상이 분명해야 합니다. "
        "수율 절은 채택 여부로 시작합니다. 경로 절과 한계 절에는 동점 경로를 제외한 원인, 성능 절에는 학습 지문 일치 여부에 따라 오차가 달라진다는 결론과 "
        "표적 실측값의 필요성, 결론에는 보호기·3D·문헌·산성도와 이를 검증할 방법을 보존하세요. "
        "그림은 본문에 모두 설명할 필요가 없습니다. 온도와 끓는점, 두 산소의 번호처럼 혼동하기 쉬운 비교는 남기세요. "
        "행별 수치는 표가 인쇄하므로 같은 결론을 말하는 문장이 둘 이상이면 숫자가 적은 문장을 고르세요. "
        "필수에 있는 문장은 실험 해석에 필요한 근거여서 자동으로 포함됩니다. 그 밖의 문장은 중요도 순으로 고르세요. "
        "한도를 넘기면 필수와 우선순위가 높은 문장만 조판합니다. "
        "근거 표·그림이 있으면 그 자료를 직접 해석하는 문장 번호와 주어진 근거 기호 하나를 cite에 짝지으세요. "
        '각 절을 {"select":[문장 번호들],"cite":[번호,"근거 기호"]}로 반환하세요. 인용할 도표가 없으면 cite는 빈 배열입니다. '
        "각 절 ID를 키로 하는 JSON 객체 하나만 반환하세요.\n"
        "고르기 전에 다음을 점검하고, 어기는 문장 대신 같은 결론을 짧게 말하는 문장을 고르세요.\n"
        "(a) 한 문장은 140자 이하(목표 50–90자)이고, 그림·표 번호를 뺀 문장당 수치는 2개 이하다.\n"
        "(b) 한 문단은 3~5문장이 되도록 절마다 고르는 수를 맞춘다.\n"
        "(c) 절 제목이 질문이면 그 질문 전부에 답하는 문장을 고르고, 요약은 보고서 제목의 모든 질문에 답한다.\n"
        "(d) 사용한 모델과 설정 절에는 경로·조건·수율·정방향 네 역할군이 각각 한 번 이상 언급된다.\n"
        "(e) 모델의 성능과 한계 절에서 SynthEx 최종 검토의 반려 사유가 원자료에 있으면 그 원문을 전하는 문장을 남긴다.\n"
        "(f) 추가 분석 절에는 하네스가 바뀌면 사후 수치 검증이 필요하다는 결론, 그리고 근연 물질 대조에서 "
        "표적과 무관한 결함과 치환기 민감도의 구분·단회 실행·실험 미확인 단서를 담은 문장을 남긴다.\n"
        "(g) 완충 수용액 조건(pH·온도·이온강도) 괄호는 보고서 전체에서 한 번만 나열한다. 두 소절에 겹치면 뒤쪽은 조건 없이 결론만 말하는 문장을 고른다.\n"
        "(h) 문장을 빼면 남은 문장의 '이 값', '두 단계', '그 비교' 같은 말이 가리킬 명사가 사라진다. 그런 문장은 함께 남기거나 둘 다 뺀다.\n"
        "(i) 고른 문장이 가리키는 그림·표가 실제 설명 대상과 같은지, 처음 인용하는 번호가 작은 쪽에서 큰 쪽으로 가는지 확인한다.\n"
    )
    request = {"model": model, "temperature": 0, "messages": [{"role": "system", "content": skill_text},
               {"role": "user", "content": purpose + json.dumps(manuscript, ensure_ascii=False)}]}
    if reasoning_effort and reasoning_effort != "off":
        request["reasoning_effort"] = reasoning_effort
    return request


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
            if barred := [i for i in ids if str(i) not in spec["문장"]]:
                why = "; ".join(f"{i}번은 {barred_reason(source[i-1][1])}" for i in barred)
                allowed = ", ".join(sorted(spec["문장"], key=int))
                raise ValueError(f"Editorial selection used an ineligible sentence in {key}. "
                                 f"{why}. {key}에서 고를 수 있는 번호: {allowed}")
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
            # A subheading left with a single sentence states a measurement without interpreting it.
            # Restore the next eligible sentence so every section carries at least two.
            if len(ids) < 2:
                for i in sorted(int(number) for number in spec["문장"]):
                    if i not in ids:
                        ids.append(i)
                        ids.sort()
                        break
            opening = spec.get("첫문장")
            if opening is not None and opening in ids:
                ids.remove(opening)
                ids.insert(0,opening)
        # Requests saved before this rule can still mark a caption copy as required.
        kept = [i for i in ids if not re.search(CAPTION_COPY, source[i-1][1])]
        if len(kept) >= 2:
            ids = kept
        # SKILL 4.2 checkpoint 2: the base comparison names the unfavourable base (pyridine) as well.
        # `source` is numbered like the plan (1-based, tag-only sentences merged), so compare by index.
        if "[표:base-evidence]" in spec.get("근거",[]):
            pyridine = [i for i in range(1,len(source)+1) if re.search(PYRIDINE_CONCLUSION, source[i-1][1])]
            if pyridine and not any(i in ids for i in pyridine):
                ids = sorted(ids+pyridine[:1])
        cite = entry.get("cite",[]) if isinstance(entry,dict) else []
        if not isinstance(cite,list):
            raise ValueError(f"Invalid editorial references in {key}.")
        # The editor sometimes groups each citation as [sentence, asset] instead of one flat
        # list. Flatten those pairs; the order inside a pair already matches the flat form.
        if any(isinstance(ref,list) for ref in cite):
            if not all(isinstance(ref,list) for ref in cite):
                raise ValueError(f"Invalid editorial references in {key}.")
            cite = [value for pair in cite for value in pair]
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
            "[표:pka-solvent]":r"기체.*유전율.*차이가","[그림:pka-guaifenesin]":r"세 분자 (?:배치|형태).*유전율",
            "[그림:approach]":r"중앙값.*Å","[그림:hydroxyl-approach]":r"개 (?:배치|형태) 중",
            "[그림:ds-guaifenesin-comparison]":r"가상점 거리.*(?:배치|형태) 10","[표:harness]":r"JSON.*\d+/\d+"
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
                # Each step drawing belongs beside the sentence that names its reaction.
                "[그림:step-1]":r"A1(?:에서|은|의|\()","[그림:step-3]":r"R5(?:에서|는|의|\()",
                "[그림:tree-baseline]":r"1순위|대표 경로","[그림:tree-baseline-rank-5]":r"5순위|R5",
                "[그림:tree-synthex]":r"SynthEx",
                # A reference belongs to the sentence that discusses the same object, so each
                # pattern names what that asset is about rather than one exact phrasing.
                "[표:donor-overlap]":r"공통.*\d+/\d+|공급체|P1|P2",
                "[표:stage-decisions]":r"A1.*용매.*일치|제안했다|초기 생성 속도|보호한 기질",
                "[표:tie-baseline]":r"템플릿.*(?:아세톤|재고)|동점|26596",
                "[표:r5-degradation]":r"Pouli|가수분해|수성 매질|70 °C",
                "[표:controls]":r"홀드아웃|대조 반응 \d|평균 기준|(?:시험 전체|전체 시험).*%p",
                "[표:temperatures]":r"추천(?:한)? (?:온도|구간)|끓는점|녹는점",
                "[표:states]":r"146\.3|439\.9|105\.5|고체인 시약|녹는 것을 전제|그룹 기여법",
                "[표:hydroxyl]":r"중앙값.*Å|형태 수는|\d+개 중 \d+개",
                "[표:condition-yields]":r"ASKCOS.*%.*Parrot|성분을 넣은.*시험 최솟값",
                "[그림:condition-yield-outputs]":r"최고.*QUARC|원래 반응식.*DRFP.*%",
                "[표:drfp-test-mae]":r"(시험 전체|전체 시험).*%p", "[그림:drfp-neighbours]":r"유사도.*시험군",
                "[표:model-settings]":r"SynthEx.*최종 검토|AiZynthFinder.*USPTO",
                "[표:pka-solvent]":r"기체 구조.*차이가 작|PM6.*가운데.*낮",
                "[표:base-evidence]":r"수용액.*10\.7|물에서.*짝산|트리에틸암모늄.*수용액",
                "[그림:hydroxyl-approach]":r"개 (?:배치|형태) 중.*말단|개 중.*말단",
                "[표:harness-writing]":r"사후.*분자식","[표:harness]":r"0/4",
            })
            if critical:
                reading_sources.update({
                    "[표:r5-bases]":r"강염기.*(?:0개|없)",
                    "[표:evidence-independence]":r"22404", "[표:regio-control]":r"0/2",
                    "[그림:regio-products]":r"2위.*5위|첫 후보|벤조산 무수물", "[표:number-audit]":r"10/20",
                    "[표:pka-solvent]":r"0\.226|말단.*가운데.*뺀", "[그림:pka-guaifenesin]":r"0\.052",
                    "[그림:drfp-neighbours]":r"0\.381", "[표:drfp-domain]":r"0\.0526",
                    "[표:stage-decisions]":r"아직 실측|용매.*갈렸|초기 생성 속도",
                    "[표:regio-benchmark]":r"기록된 자리|McNemar|플루오린",
                    "[표:attribution-audit]":r"귀속 오류|숫자를 (?:그대로|건드리지)",
                    "[표:analogue]":r"31849|클로르페네신|근연",
                    "[표:harness-writing]":r"두 표적.*교차|Pi 두 편",
                })
            # Prose that leaves the values to the tables no longer holds the numbers some patterns
            # above look for; these find the sentence that states the same asset's conclusion.
            by_meaning = {
                "[표:evidence-independence]":r"같은 템플릿|템플릿.*(?:공유|독립)",
                "[표:regio-control]":r"사전.*(?:기준|1위)|1위.*(?:못|않|아니|적중)",
                "[표:number-audit]":r"놓쳤|놓친|찾아|찾았|검출",
                "[표:pka-solvent]":r"(?:Δ|차이).*(?:줄|작|커|달라)", "[그림:pka-guaifenesin]":r"유전율|용매",
                "[그림:drfp-neighbours]":r"상관|(?:멀|낮)(?:수록|어질수록).*오차", "[표:drfp-domain]":r"유사도",
                "[표:drfp-test-mae]":r"지문.*(?:오차|MAE)|(?:오차|MAE).*지문", "[표:hydroxyl]":r"(?:배치|형태).*(?:넓|열려)",
            }
            citations = {}
            for ref in spec["근거"]+spec.get("다른 절의 근거",[]):
                pattern = reading_sources.get(ref)
                index = next((i for i in ids if pattern and re.search(pattern,source[i-1][1])),None)
                if index is None and ref in by_meaning:
                    index = next((i for i in ids if re.search(by_meaning[ref],source[i-1][1])),None)
                if index is not None:
                    citations.setdefault(index,[]).append(ref)
            # Every figure and table printed in a section must be referred to at least once.
            # An asset whose reading sentence was not selected is cited after the last
            # sentence of the section, so the reader is never left with an unmentioned plate.
            # Only a sentence that reads an asset may carry its number: a reference added to
            # make up a count sends the reader to a table the sentence never interprets.
            # An appendix prints the listings themselves, so announce them once at its start.
            if ids:
                cited = {ref for refs in citations.values() for ref in refs}
                pending = [ref for ref in spec["근거"] if ref not in cited]
                if pending:
                    # An appendix prints the listings themselves, so announce them at its start;
                    # elsewhere a plate whose reading sentence was dropped is still named once at
                    # the end of its section, because an unmentioned plate leaves the reader with
                    # no way back into the argument it belongs to.
                    anchor = ids[0] if spec.get("주제","").startswith("부록") else ids[-1]
                    citations.setdefault(anchor,[]).extend(pending)
        groups = []
        previous = None
        for i in ids:
            index, text = source[i-1]
            if spec.get("도표 대조"):
                text = re.sub(r"\[(?:그림|표):[^\]]+\](?![가-힣])", "", text)
                text = re.sub(r"\(\s*(?:[,;·]\s*)*\)|[ \t]+(?=[.,])","",text)
                # Separators that only joined removed references must not survive on their own.
                text = re.sub(r"([.!?])\s*(?:[,;·]\s*)+", r"\1 ", text)
                text = re.sub(r"\s*(?:[,;·]\s*)+(?=[.!?]|$)", "", text)
                text = re.sub(r"\s*,(?:\s*,)+", ",", text)
                text = re.sub(r"^\s*[,;·]+\s*", "", text)
                text = re.sub(r"[ \t]+"," ",text).strip()
            for ref in citations.get(i,[]):
                if ref not in text:
                    text += " "+ref
            if previous != index:
                groups.append([])
            groups[-1].append(text)
            previous = index
        # The line break keeps a closing citation apart from one that opens the next sentence.
        final[key] = ["\n".join(group) for group in regroup(groups)]
    return {**draft,"paragraphs_by_section":final}


def regroup(groups, low=3, high=5):
    """Hold a paragraph to 3-5 sentences.

    Short sentences are the goal, short paragraphs are not: a draft that answers the
    breath rule by putting every sentence on its own line would break the paragraph
    gate instead. Paragraph boundaries are typesetting, so they are set here rather
    than left to the writing model.
    """
    flat = [sentence for group in groups for sentence in group]
    if len(flat) <= high:
        return [flat] if flat else []
    count = max(1, round(len(flat)/((low+high)/2)))
    while count > 1 and len(flat)/count < low:
        count -= 1
    while len(flat)/count > high:
        count += 1
    sizes = [len(flat)//count + (1 if i < len(flat) % count else 0) for i in range(count)]
    chunks, start = [], 0
    for size in sizes:
        chunks.append(flat[start:start+size])
        start += size
    return chunks
