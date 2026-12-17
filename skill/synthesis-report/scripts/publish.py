"""Prepare evidence, export a review sheet, or explicitly ask Solar Pro 4 to author a report."""
import argparse
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
from shutil import copyfile
from urllib.request import Request, urlopen
from zipfile import ZipFile
from xml.etree import ElementTree

from report_layout import render
from solar_edit import apply_selection, edit_request
from structure_figures import figures, font

SKILL = Path(__file__).resolve().parents[1] / "SKILL.md"
SOLAR_PROVIDERS = {
    "aimy": ("https://factchat-cloud.mindlogic.ai/v1/gateway/chat/completions/", "AIMY_API_KEY"),
    "upstage": ("https://api.upstage.ai/v1/chat/completions", "UPSTAGE_API_KEY"),
}
MODEL = "solar-pro4"
REASONING_EFFORT = "max"
REASONING_EFFORT_CHOICES = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "off")
CHAPTER_TITLES = ("요약", "1. 선택한 물질과 이유", "2. 합성 경로", "3. 합성 조건", "4. 예측 수율 및 실측 수율 비교",
                  "5. 합성 실험에 대한 결론", "6. 모델의 성능과 한계", "7. 사용한 모델과 설정", "8. 추가 분석",
                  "부록 · 조건 후보와 수율 원본 대조")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(study, out):
    target = load(study / "input.json")
    index = load(study / "evidence.json")
    sources = {}
    for rel in index["sources"]:
        source = (study / rel).resolve()
        if not source.is_relative_to(study.resolve()) or not source.is_file():
            raise ValueError(f"Invalid evidence path: {rel}")
        sources[rel] = digest(source)
    out.mkdir(parents=True,exist_ok=True)
    bundle = {"report_schema_version":4,"target":target,"observations":index["observations"],"steps":index["steps"],
              "tables":index["tables"],"figures":figures(target,index,out/"figures"),
              "source_sha256":sources, "skill_sha256":digest(SKILL)}
    if archive := index.get("print_archive_tables"):
        if missing := set(archive)-bundle["tables"].keys():
            raise ValueError(f"Unknown archive table: {missing}")
        bundle["report_schema_version"] = 5
        bundle["tables"] = {k:t for k,t in bundle["tables"].items() if k not in archive}
        bundle["observations"] = [dict(item, tables=[k for k in item["tables"] if k not in archive])
                                  for item in bundle["observations"]
                                  if not (item["tables"] and set(item["tables"]) <= set(archive)
                                          and not item.get("figure_keys"))]
    for key,asset in index.get("attachments",{}).items():
        if asset["path"] not in sources or not key.replace("-","").isalnum():
            raise ValueError("Invalid attachment reference")
        rel="figures/"+key+".png"
        if geometry := asset.get("epoxide_geometry"):
            from physical_epoxide_3d import draw_saved_figure
            coords, distances = geometry["coordinates"], geometry["distances"]
            if coords not in sources or distances not in sources:
                raise ValueError("Missing source geometry for the epoxide figure.")
            draw_saved_figure(study/coords, study/distances, out/rel, font(14).path)
        else:
            copyfile(study/asset["path"],out/rel)
        bundle["figures"][key]={"file":rel,"caption":asset["caption"]}
    for asset in bundle["figures"].values():
        asset["sha256"]=digest(out/asset["file"])
    if index.get("tied_forward_routes"):
        bundle["tied_forward_routes"] = index["tied_forward_routes"]
    if index.get("reader_points"):
        bundle["reader_points"] = index["reader_points"]
    bundle["section_layout"] = section_layout(bundle)
    check_assets(bundle["section_layout"].values(), bundle)
    save(out/"evidence-bundle.json",bundle)
    return bundle


def section_layout(bundle):
    sections = []
    first_sections = {}
    for obs in bundle["observations"]:
        heading=obs["heading"]
        if heading=="표적과 문헌 근거":
            assets=["structures"]
        elif heading=="두 경로의 선택성이 정해지는 단계":
            # The plates of the last step belong with the sentences that name that step.
            assets=[k for k in ("tree-baseline-rank-5","step-3") if k in bundle["figures"]]
        elif heading in ("어느 결합이 생기는가", "합성 경로"):
            assets=[k for k in bundle["figures"]
                    if k.startswith(("step-","tree-")) and k not in ("tree-baseline-rank-5","step-3")]
            if "alternatives" in bundle["figures"]:
                assets.append("alternatives")
        elif heading=="어느 O–H에서 수소가 더 쉽게 떨어지는가":
            assets=[k for k in bundle["figures"] if k.startswith("pka-")]
        else:
            assets=obs.get("figure_keys",[])
        chapter = obs.get("chapter")
        level = 1
        chapter_heading = None
        if chapter == 8:
            if chapter not in first_sections:
                chapter_heading = CHAPTER_TITLES[chapter]
            level = 2
            if obs.get("tool"):
                heading = obs["tool"] + " · " + heading
        elif chapter in first_sections:
            level = 2
        elif chapter is not None:
            heading = CHAPTER_TITLES[chapter]
        sections.append({"heading":heading, "level":level, "figures":list(assets),
                         "tables":obs.get("tables",[])})
        if obs.get("start_page"):
            sections[-1]["start_page"] = True
        if chapter_heading:
            sections[-1]["chapter_heading"] = chapter_heading
        if chapter is not None:
            first_sections.setdefault(chapter, sections[-1])
    if 2 in first_sections:
        intro = first_sections[2]
        primary = "tree-baseline" if "tree-baseline" in bundle["figures"] else next(
            (key for key in bundle["figures"] if key.startswith("tree-")), None)
        origin = next((part for part in sections if primary in part["figures"]), None)
        if origin is not None:
            origin["figures"].remove(primary)
            intro["figures"].insert(0, primary)
            intro["evidence_first"] = len(intro["figures"]) == 1
    if 5 in first_sections:
        first_sections[5]["evidence_first"] = True
    if 1 in first_sections and "structures" in first_sections[1]["figures"]:
        first_sections[1]["figure_first"] = True
    return {f"s{number:02d}": section for number, section in enumerate(sections, 1)}


def review(bundle,out):
    layout = bundle.get("section_layout") or section_layout(bundle)
    highlights = bundle.get("reader_points", {})
    sections = [dict(slot, paragraphs=highlights.get(obs["heading"], {}).get("facts", obs["findings"]))
                for slot, obs in zip(layout.values(), bundle["observations"], strict=True)]
    target = bundle["target"]
    lead = "Word 메모용 검토본"
    if not any(obs.get("chapter") == 0 for obs in bundle["observations"]):
        lead += " · " + target.get("review_lead", "원본 출력에서 정리한 구조와 수치.")
    content = {"title":target.get("review_title", target["name"]+" 합성 예측 실행자료"),
               "lead":lead, "sections":sections}
    return render(content,bundle,out,"실행자료 자동 조판","review")


def check_assets(sections, bundle):
    for key in ("figures", "tables"):
        placed = Counter(item for section in sections for item in section[key])
        expected = Counter(bundle[key].keys())
        if placed != expected:
            raise ValueError(f"{key}: missing {list((expected - placed).elements())}, "
                             f"extra or repeated {list((placed - expected).elements())}")


def check_report(content,bundle):
    if not all(isinstance(content.get(k),str) and content[k].strip() for k in ["title","lead"]):
        raise ValueError("Missing report title or lead.")
    sections = content["sections"]
    if not isinstance(sections,list) or not sections:
        raise ValueError("Report has no sections.")
    for part in sections:
        if not isinstance(part["heading"],str) or not part["heading"].strip():
            raise ValueError("Missing section heading.")
        for k in ["paragraphs","figures","tables"]:
            if not isinstance(part[k],list) or not all(isinstance(v,str) for v in part[k]):
                raise ValueError(f"Invalid section {k}.")
    check_assets(sections, bundle)


def solar_request(bundle, provider="upstage", reasoning_effort=REASONING_EFFORT):
    layout = bundle["section_layout"]
    target = bundle["target"]
    highlights = bundle.get("reader_points", {})
    evidence = {}
    for (section_id, slot), obs in zip(layout.items(), bundle["observations"], strict=True):
        reading = highlights.get(obs["heading"])
        section = {"제목":slot["heading"], "관찰":reading["facts"] if reading else obs["findings"]}
        if slot["figures"]:
            section["그림"] = {"[그림:"+key+"]":bundle["figures"][key]["caption"] for key in slot["figures"]}
        if slot["tables"]:
            tables = {}
            for key in slot["tables"]:
                data = bundle["tables"][key]
                rows = reading.get("rows", {}).get(key, []) if reading else "all"
                selected = data["rows"] if rows == "all" else [data["rows"][i-1] for i in rows]
                item = {"제목":data["title"]}
                if selected:
                    item.update({"열":data["columns"], "행":selected})
                tables["[표:"+key+"]"] = item
            section["표"] = tables
        evidence[section_id] = section
    material = {"표적":target["name"], "SMILES":target.get("smiles"), "연구 질문":target.get("question"),
                "절별 자료":evidence}
    if target.get("structural_reading"):
        material["도입에서 풀어 쓸 결합 관계"] = target["structural_reading"]
    shape = {"title":"...", "lead":"...", "paragraphs_by_section":{key:["..."] for key in layout}}
    prompt = (
        "대학 유기화학 수업의 독자를 위한 한국어 보고서를 집필하세요. 독자는 모델이나 원자 번호를 처음 봅니다. "
        "제목은 물질명을 포함한 질문 하나, 도입은 구조에서 관찰되는 차이 한 문장입니다. "
        "다음은 원자료에서 발췌한 구조·측정값과 조판되는 도표 목록입니다.\n"
        + json.dumps(material, ensure_ascii=False) +
        "\n각 절에서 독자가 가져갈 답을 먼저 쓰고, 가장 잘 보여 주는 수치나 구조에 그림·표 ID를 붙이세요. "
        "표와 그림의 데이터는 본문에 함께 인쇄됩니다. 자료 항목마다 새 문단을 만들지 마세요. "
        "각 절의 JSON 배열에는 결과와 해석을 묶은 짧은 문단을 한 개 또는 두 개의 문자열로 담으세요. "
        "각 물질의 실행 자료에 있는 사실만 씁니다. 조건별 수율 표는 원래 입력과 성분을 더한 입력을 구별하고, 본문에 값을 쓸 때는 그 값을 낸 모델의 이름을 붙이세요. "
        "행별 값은 표와 그림에 맡기고, 본문은 비교마다 결론과 그것을 받치는 대표값 하나 이하만 쓰세요. "
        "요약은 네 문장으로 쓰고, 보고서 제목의 첫 질문에 대한 답이 그 안에서 한 문장으로 맺히지 않으면 다섯째 문장으로 그 결론만 덧붙이세요. "
        "같은 반응을 두 이름으로 부르는 단계는 A2(S1)처럼 두 이름을 함께 쓰고, 조건 성분 추가 전후로 값이 달라지는 거리·유사도에는 계산 시점을 밝히세요. "
        "완결 경로를 교차한 쌍의 수를 쓸 때는 어느 쪽을 곱한 수인지 밝히고, 숫자가 셋이 되면 문장을 끊으세요. "
        "템플릿을 평가할 때는 비현실 같은 평가어 대신 반응물과 생성물 사이의 어떤 차이를 설명하지 못하는지 근거로 쓰세요. "
        "pKa 비교 자료가 있으면 추천 염기·기질을 지목하고 용매에 따른 해석 범위를 밝히세요. "
        "이때 '무엇을 구분했다·밝혔다'로 쓰지 말고, 어느 평형 방향이 유리한지를 결론 문장으로 직접 쓰세요. "
        "스킬에 적힌 작성 규칙 문장(예: 검토가 실패해도 앞 단계 구조는 후보로 보고할 수 있다)을 본문에 옮기지 마세요. "
        "보고서 제목과 도입을 포함해 작용기 전체와 결합 조각의 이름을 구별하세요. "
        "조건 수율 표가 있으면 추천 성분을 더했을 때 두 모델의 출력이 움직였는지를 결론으로 쓰고 조건별 출력은 표로 넘기세요. "
        "학습 지문별 오차 자료가 있으면 같은 지문이 학습 자료에 없을 때 오차가 어떻게 달라지는지를 결론으로 쓰세요. 집단별 건수와 MAE는 표로 넘기세요. "
        "근거 표시는 반드시 [표:개별ID] [그림:개별ID] 형식입니다. 하네스별 집필 비교와 모델 실패는 자료가 있을 때만 쓰세요. "
        "출판된 보고서 본문만 담은 아래 형식의 JSON 객체를 반환하세요. 절 ID를 그대로 쓰고 한 절의 두 문단은 같은 배열 안에 넣으세요.\n" + json.dumps(shape, ensure_ascii=False)
    )
    request = {"model":MODEL, "temperature":0,
               "messages":[{"role":"system", "content":SKILL.read_text(encoding="utf-8")},
                           {"role":"user", "content":prompt}]}
    is_methocarbamol = (
        target.get("name") == "메토카르바몰"
        or target.get("smiles") == "COc1ccccc1OCC(O)COC(N)=O"
    )
    if is_methocarbamol and "impurity-timing" in bundle["tables"]:
        request["messages"][1]["content"] += (
            "\n문헌 실험 절에는 두 개의 문단 문자열을 반환하세요. 첫 문단은 구아이페네신을 만드는 중간 단계의 "
            "수율 비교, 둘째는 β가 언제 생기는지에 관한 문헌 관찰과 제안입니다. 저자 이름이면 충분하며 학술지·쪽수는 참고자료에 둡니다. 특허의 단계와 분석·분리 수율의 차이, "
            "두 모델이 실측값보다 높은지 낮은지를 결론으로 짚습니다. 제조 공정에서 불순물을 분리한 연구와 완성 약물을 가열한 연구를 "
            "각각 출발 시료와 함께 설명하세요. β를 한 번 검출해서는 생성 시점을 특정할 수 없는 이유, 순수 표준·후처리 전후의 HPLC에서 무엇이 바뀌면 어느 설명을 지지할지 쓰세요. 인용한 완충 수용액 조건은 실험한 범위에서 설명하세요. "
            "저자마다 시료와 관찰을 짧은 한 문장으로 연결하고 장소나 같은 명사를 되풀이하지 마세요. "
            "세 시료가 실린 표는 다시 나열하지 말고, 순수 표준에서 새로 생긴 β와 후처리 전후 β 양의 변화가 각각 어떤 해석을 지지하는지 짧게 풀어 쓰세요.")
    if "forward-blind" in bundle["tables"]:
        request["messages"][1]["content"] += (
            "\n정방향 검증에서는 단계마다 문장을 나누어 첫 후보가 무엇이고 목표물이 후보에 들었는지를 쓰세요. 후보별 순위는 표로 넘기고 문헌 대조 결과를 함께 쓰세요. "
            "순위는 수율이나 혼합물 분율을 주지 않는다는 점을 마지막에 한 문장으로 정리하세요. 같은 뜻을 두 번 반복하는 '첫 후보였고 1위'는 '1위'로 쓰세요.")
    if is_methocarbamol and "regio-control" in bundle["tables"]:
        request["messages"][1]["content"] += (
            "\n재검증 결과를 생략하지 마세요. pKa에서 개발자가 보고한 단일 자리 적합 오차와 두 자리 차이(Δ)의 불확실성을 구분하고 오차값은 나열하지 마세요. "
            "R5 절에서는 조건 후보에 강염기가 들어 있는지와 중성 알코올의 친핵성 부가를 쓰고 분류별 개수는 표로 넘기세요. 결론에서 세 관찰은 독립적인 속도 측정이 아니라는 이유를 쓰세요. "
            "공개 특허 원자료에서 구조가 일치했는지와 특정 정책이 그것을 학습했는지를 구분하세요. 검색 건수는 표로 넘기고, 본문에 쓰는 값은 원자료 그대로 씁니다. "
            "위치선택성 대조에서는 글리세롤과 다이올이 사전에 정한 1위 기준을 충족했는지를 결론으로 쓰고 순위는 표로 넘기세요. "
            "결론 절에서 뒤 절(추가 분석)의 그림이나 수치를 끌어올 때는 '8절 추가 분석에서 확인한'처럼 어느 절의 근거인지 밝히세요. "
            "물성표의 DB 열은 추정 모듈 출력이 아니므로 '유추값'이라고만 쓰지 말고, 근거에 적힌 수록 출처를 그대로 전하세요. "
            "물성 절은 네 문장으로 쓰고, 추천 온도와 용매 끓는점 비교 외에 (1) 표의 EPI 추정치가 DB 수록값과 크게 어긋난 물질의 이름과 그 추정 한계(두 열의 값은 표로 넘김), "
            "(2) 추천 온도에서 순물질로는 고체인 시약·기질이 있어 용매 용해가 전제된다는 점을 각각 한 문장으로 쓰세요. "
            "검증기 절에서는 대조 범위를 넓힐수록 무엇을 더 잡고 무엇을 여전히 놓치는지를 쓰고 대조 방법별 검출 수는 표로 넘기세요. "
            "DRFP 그림에서는 학습 반응과 멀어질수록 오차가 어떻게 달라지는지를 설명하고 "
            "관측 범위 밖의 표적에 임의의 오차 구간을 붙이지 마세요. 여러 절에 같은 숫자를 반복하지 마세요. "
            "실험이 제안 단계면 그 점을 명시하고 표 제목만으로 충분한 개별 숫자를 본문에서 모두 열거하지 마세요. "
            "반응 좌우가 같아도 원자료 수록과 학습 분할은 별개입니다. 독자가 처음 읽을 때 기호의 뜻을 알 수 있도록 한국어로 씁니다. "
            "한 절은 보통 2~4문장, 본문 전체는 한글 공백 포함 8,000자 안으로 씁니다. 표의 각 행을 본문에서 되풀이하지 마세요. "
            "합성 경로 절의 첫 문장은 '탐색에 쓴 구입 가능 출발물질 목록(stock, 이하 재고)'처럼 한 번만 풀어 쓰고 "
            "('stock'을 같은 문장에서 두 번 쓰지 마세요) 이어서 '재고 기준 완결'은 경로의 모든 출발물질이 그 목록에 "
            "등재되었다는 뜻이며 실제 조달이나 실험 성공을 보장하지 않는다고 쓰고 경로 설명으로 넘어가세요. "
            "두 용어의 정의를 서로 바꾸어 쓰지 마세요. "
            "수율 절 본문에 쓰는 모델 출력 수치는 대표값 하나까지입니다. 조건별 두 회귀기 출력을 차례로 옮겨 적지 말고 "
            "추천 성분을 더한 출력이 성분 없는 대조와 얼마나 달라졌는지, 그 비교가 조건 선택에 쓸 수 있는 근거인지 판단하세요. "
            "조합별 값은 표로 넘깁니다. 한 문장에 비교를 둘 이상 담지 말고 문장을 끊어 쓰세요. "
            "인용한 논문·특허 안의 표·그림 번호에는 반드시 저자나 문헌 이름을 앞에 붙입니다. "
            "위치선택성 대조처럼 문헌의 표를 가리키는 문장에서 '표 3의 주생성물', '표 2의 기질'처럼 쓰면 "
            "이 보고서의 표 3·표 2로 읽혀 독자가 엉뚱한 표를 찾습니다. 'Zhang 등의 표 3', 'US4390732A의 실시예 1'처럼 쓰세요. "
            "모든 절 ID를 포함하고 마지막 JSON의 괄호까지 닫으세요. 원고 제목과 도입은 겹치지 않게 쓰세요.")
    if is_methocarbamol and highlights:
        request["messages"][1]["content"] += (
            "\n다음 필수 문장을 반드시 포함하세요. 5절이 8절 추가 분석의 그림이나 수치를 인용하면 그 문장 끝에 "
            "'8절 추가 분석에서 확인한'을 붙이세요. 8절 하네스 비교는 실험별 소제목과 표 앞 문장·표 제목에 "
            "모델·과제·반복 횟수를 밝히고, 시스템 지침 해시가 실행마다 달랐다면 같은 하네스 회차 사이에서도 "
            "달랐는지와 하네스·회차 효과를 분리할 수 없음을 쓰세요. 원자료에 원인이 기록되지 않았으면 "
            "'시스템 지침 변동의 구체적 원인은 원자료에서 확인되지 않았다'를 그대로 쓰세요. 8절 물성표에서 "
            "EPI 추정치가 DB·NIST와 크게 어긋나는 행(물, 디클로로메탄 등)을 값 없이 물질 이름으로 지목하고, "
            "물성 절의 마지막 문장으로 '본문 판단은 DB·NIST 상압 실측값을 기준으로 삼았다.'를 그대로 쓰세요. "
            "5절 마지막 문단은 '남아 있는 근거는 ...까지 선택성을 지지한다'처럼 긍정문으로 맺으세요. "
            "최종 확인: 요약은 4문장 이내이고 검증기·작성 절차를 언급하지 않는다. 5절 마지막은 "
            "'남아 있는 근거는 ...까지 선택성을 지지한다'로 끝낸다. 8절 EPI 절 마지막은 "
            "'본문 판단은 DB·NIST 상압 실측값을 기준으로 삼았다.'로 끝낸다. 하네스 절에 "
            "'시스템 지침 변동의 구체적 원인은 원자료에서 확인되지 않았다'를 넣는다. 5절이 8절 그림을 "
            "인용하면 '8절 추가 분석에서 확인한'을 붙인다.")
    if not highlights:
        request["messages"][1]["content"] += ("\n절 제목은 조판기가 붙입니다. 문단은 화학적 관찰로 시작하세요. "
            "스킬에 든 다른 분자와 작용기 예시는 이 표적의 본문에 옮기지 마세요.")
    if reasoning_effort and reasoning_effort != "off":
        request["reasoning_effort"] = reasoning_effort
    return request


def complete_request(out, provider, prefix, request, draft_digest=None):
    endpoint, key_name = SOLAR_PROVIDERS[provider]
    token = os.environ.get(key_name)
    if not token:
        raise SystemExit(f"Set {key_name} to use Solar Pro 4 through {provider}.")
    request.pop("max_tokens", None)
    request_path = out / (prefix+"-request.json")
    save(request_path, request)
    http = Request(endpoint, data=json.dumps(request).encode(),
                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urlopen(http, timeout=300) as stream:
        response = json.load(stream)
    choice = response["choices"][0]
    # Store visible answer and provenance. Authentication and internal reasoning stay outside artifacts.
    receipt = {
        "provider": provider, "endpoint": endpoint, "model": response["model"], "requested_model": MODEL,
        "id": response["id"], "finish_reason": choice["finish_reason"], "usage": response.get("usage", {}),
        "request_parameters": {
            "model": request["model"],
            "provider": provider,
            "reasoning_effort": request.get("reasoning_effort"),
            "max_tokens": request.get("max_tokens"),
            **({"temperature": request["temperature"]} if "temperature" in request else {}),
        },
        "content": choice["message"]["content"], "request_sha256": digest(request_path),
        "evidence_sha256": digest(out / "evidence-bundle.json"),
    }
    if draft_digest:
        receipt["draft_sha256"] = draft_digest
    save(out / (prefix+"-response.json"), receipt)


def submit(study, out, provider="upstage", reasoning_effort=REASONING_EFFORT):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Use a new output directory for each final report.")
    if not os.getenv(SOLAR_PROVIDERS[provider][1]):
        raise SystemExit(f"Set {SOLAR_PROVIDERS[provider][1]} to use Solar Pro 4 through {provider}.")
    bundle = prepare(study, out)
    complete_request(out, provider, "solar", solar_request(bundle, provider, reasoning_effort=reasoning_effort))
    if bundle.get("reader_points"):
        return edit_saved(out, reasoning_effort=reasoning_effort)
    return render_saved(out)


def parse_solar_content(raw, section_ids=()):
    def combine_paragraph_arrays(pairs):
        # Some replies repeat an adjacent section ID instead of placing both paragraphs in one array.
        fields = {}
        previous = None
        for key, value in pairs:
            if key in fields:
                arrays = (fields[key], value)
                if key != previous or key not in section_ids or not all(
                    isinstance(a, list) and all(isinstance(p, str) for p in a) for a in arrays
                ):
                    raise ValueError(f"Ambiguous repeated key in Solar draft: {key}.")
                fields[key].extend(value)
            else:
                fields[key] = value
            previous = key
        return fields

    hook = combine_paragraph_arrays if section_ids else None
    body = raw.strip()
    if body.startswith("```") and body.endswith("```"):
        body = body.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        return json.loads(body, object_pairs_hook=hook)
    except json.JSONDecodeError as error:
        # Some complete replies close the last paragraph array with an object brace.
        # Only a final delimiter can change. JSON strings and the stored reply stay intact.
        suffix = body[error.pos:]
        if (error.msg != "Expecting ',' delimiter" or not suffix.startswith("}")
                or not re.fullmatch(r"[\s}\]]+", suffix)):
            raise
        content = json.loads(body[:error.pos] + "]" + suffix[1:], object_pairs_hook=hook)
        print("Solar 응답 조판 중 마지막 배열의 닫힘 기호 1개를 복원했습니다.")
        return content


def verified_receipt(out, prefix):
    receipt = load(out/(prefix+"-response.json"))
    if not re.fullmatch(r"solar-pro-?4(?:-[0-9]{6}(?:[0-9]{2})?)?", receipt["model"]) or receipt["finish_reason"]!="stop":
        raise ValueError("Response is incomplete or was produced by a different model.")
    if receipt["request_sha256"] != digest(out/(prefix+"-request.json")):
        raise ValueError("Request digest mismatch.")
    if receipt["evidence_sha256"] != digest(out/"evidence-bundle.json"):
        raise ValueError("Evidence bundle digest mismatch.")
    return receipt


def read_draft(receipt, bundle, join_repeated=True):
    expected = bundle.get("section_layout")
    content = parse_solar_content(receipt["content"], expected if join_repeated else ())
    if not expected:
        return content
    original = content["paragraphs_by_section"]
    grouped = {}
    previous = None
    next_letter = "b"
    for key, paragraphs in original.items():
        if not isinstance(paragraphs, list) or not all(isinstance(p, str) and p.strip() for p in paragraphs):
            raise ValueError(f"Invalid Solar paragraphs in {key}.")
        if key in expected:
            grouped[key] = list(paragraphs)
            previous, next_letter = key, "b"
        elif previous and key == previous + next_letter:
            # An adjacent continuation is still the same planned section. Preserve every authored paragraph.
            grouped[previous].extend(paragraphs)
            next_letter = chr(ord(next_letter) + 1)
        else:
            raise ValueError(f"Unexpected Solar section {key}.")
    if grouped.keys() != expected.keys() or not all(grouped.values()):
        raise ValueError("Solar draft does not cover all planned sections.")
    return {**content, "paragraphs_by_section": grouped}


def edit_saved(out, reasoning_effort=REASONING_EFFORT):
    if not (out/"solar-edit-response.json").exists():
        receipt = verified_receipt(out, "solar")
        bundle = load(out/"evidence-bundle.json")
        if bundle["skill_sha256"] != digest(SKILL):
            raise ValueError("The saved draft was written with a different SKILL.md.")
        draft = read_draft(receipt,bundle)
        request = edit_request(draft, bundle, SKILL.read_text(encoding="utf-8"), MODEL,
                               reasoning_effort=reasoning_effort)
        complete_request(out,receipt["provider"],"solar-edit",request,digest(out/"solar-response.json"))
    return render_saved(out)


def apply_corrections(out, content, bundle):
    """Apply the recorded label fixes; the stored Solar replies and evidence stay as received."""
    path = out/"corrections.json"
    if not path.is_file():
        return
    fixes = load(path)
    for fix in fixes.get("text", []):
        slots = [(content, "lead")] + [(part["paragraphs"], i) for part in content["sections"]
                                       for i in range(len(part["paragraphs"]))]
        places = [(holder, key) for holder, key in slots if fix["from"] in holder[key]]
        if len(places) != 1 or places[0][0][places[0][1]].count(fix["from"]) != 1:
            raise ValueError("A text correction must match exactly once: "+fix["from"])
        holder, key = places[0]
        holder[key] = holder[key].replace(fix["from"], fix["to"])
    for fix in fixes.get("headings", []):
        places = [part for part in content["sections"] if part["heading"] == fix["from"]]
        if len(places) != 1:
            raise ValueError("A heading correction must match exactly one section: "+fix["from"])
        places[0]["heading"] = fix["to"]
    for fix in fixes.get("captions", []):
        figure = bundle["figures"][fix["figure"]]
        if figure["caption"].count(fix["from"]) != 1:
            raise ValueError("A caption correction must match exactly once: "+fix["from"])
        figure["caption"] = figure["caption"].replace(fix["from"], fix["to"])
    for fix in fixes.get("headers", []):
        columns = bundle["tables"][fix["table"]]["columns"]
        if columns.count(fix["from"]) != 1:
            raise ValueError("A header correction must match exactly once: "+fix["from"])
        columns[columns.index(fix["from"])] = fix["to"]
    for fix in fixes.get("cells", []):
        hits = [row for row in bundle["tables"][fix["table"]]["rows"] if row[fix["column"]-1] == fix["from"]]
        if not hits:
            raise ValueError("A cell correction has no match: "+fix["from"])
        for row in hits:
            row[fix["column"]-1] = fix["to"]
    for fix in fixes.get("notes", []):
        table = bundle["tables"][fix["table"]]
        if table.get("note"):
            raise ValueError("The table already carries a note: "+fix["table"])
        table["note"] = fix["to"]


def saved_content(out):
    receipt = verified_receipt(out,"solar")
    bundle = load(out/"evidence-bundle.json")
    if (out/"solar-edit-response.json").is_file():
        editor = verified_receipt(out,"solar-edit")
        if editor.get("draft_sha256") != digest(out/"solar-response.json") or editor["provider"] != receipt["provider"]:
            raise ValueError("Editorial response does not match the saved draft.")
        edit_prompt = load(out/"solar-edit-request.json")["messages"][1]["content"]
        plan = json.loads(edit_prompt.rsplit("\n",1)[-1])
        # Earlier editorial requests numbered sentences after JSON decoding kept the last duplicate.
        numbered_all = all("원문 문단 수" in spec for spec in plan.values())
        content = read_draft(receipt, bundle, join_repeated=numbered_all)
        if numbered_all and any(len(content["paragraphs_by_section"][key]) != spec["원문 문단 수"]
                                for key, spec in plan.items()):
            raise ValueError("Paragraph counts do not match the original editorial request.")
        content = apply_selection(content,parse_solar_content(editor["content"]),plan)
    elif bundle.get("reader_points"):
        raise ValueError("Complete the Solar editorial pass with publish.py edit --out <report folder>.")
    else:
        content = read_draft(receipt, bundle)
    if "section_layout" in bundle:
        layout = bundle["section_layout"]
        paragraphs = content.get("paragraphs_by_section")
        if not isinstance(paragraphs, dict) or paragraphs.keys() != layout.keys():
            raise ValueError("The Solar response must contain text for each planned section.")
        sections = []
        for key, slot in layout.items():
            body_text = paragraphs[key]
            if not isinstance(body_text, list) or not body_text or not all(isinstance(p, str) and p.strip() for p in body_text):
                raise ValueError(f"Missing Solar paragraph in {key}.")
            sections.append(dict(slot, paragraphs=body_text))
        content = {"title": content.get("title"), "lead": content.get("lead"), "sections": sections}
    apply_corrections(out, content, bundle)
    check_report(content, bundle)
    return content, bundle, receipt


def report_stem(bundle, out):
    target = bundle.get("target", {})
    for candidate in (target.get("english_name"), target.get("name")):
        if isinstance(candidate, str) and candidate.isascii():
            slug = re.sub(r"[^a-z0-9]+", "-", candidate.strip().lower()).strip("-")
            if slug:
                return f"{slug}-synthesis-report"
    existing = sorted(out.glob("*-synthesis-report.docx"))
    if len(existing) == 1:
        return existing[0].stem
    return "report"


def figure_revisions(out, bundle):
    """Redrawn figures recorded in figure-revisions.json; the bundle keeps the digest the writer saw."""
    path = out/"figure-revisions.json"
    if not path.is_file():
        return {}
    revisions = load(path)["figures"]
    for key, rev in revisions.items():
        asset = bundle["figures"].get(key)
        if asset is None or rev["file"] != asset["file"] or rev["bundle_sha256"] != asset["sha256"]:
            raise ValueError("Figure revision does not match the evidence bundle: "+key)
        print(f"안내: 그림 {asset['file']}은 figure-revisions.json에 기록된 개정본으로 조판합니다({rev['reason']}).")
    return revisions


def render_saved(out, stem=None):
    content, bundle, receipt = saved_content(out)
    if bundle.get("skill_sha256") != digest(SKILL):
        print("안내: 저장된 응답은 현재와 다른 SKILL.md 판본으로 작성됐습니다(skill_sha256 불일치). 조판은 계속합니다.")
    revisions = figure_revisions(out, bundle)
    for key, asset in bundle["figures"].items():
        expected = revisions[key]["sha256"] if key in revisions else asset["sha256"]
        if expected != digest(out/asset["file"]):
            raise ValueError("Figure digest mismatch: "+asset["file"])
    return render(content, bundle, out, receipt["model"], stem or report_stem(bundle, out))


def comments(path):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with ZipFile(path) as doc:
        if "word/comments.xml" not in doc.namelist():
            return []
        anchors = {}
        active = set()
        for node in ElementTree.fromstring(doc.read("word/document.xml")).iter():
            if node.tag == ns+"commentRangeStart":
                active.add(node.get(ns+"id"))
            if node.tag == ns+"commentRangeEnd":
                active.discard(node.get(ns+"id"))
            if node.tag == ns+"t":
                for cid in active:
                    anchors[cid] = anchors.get(cid,"") + (node.text or "")
        notes = ElementTree.fromstring(doc.read("word/comments.xml"))
        return [{"anchor":anchors.get(n.get(ns+"id"),""),"comment":" ".join(
            "".join(p.itertext()) for p in n.findall(ns+"p"))} for n in notes.findall(ns+"comment")]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode",required=True)
    for mode in ("review","solar"):
        cmd = sub.add_parser(mode)
        cmd.add_argument("--study",type=Path,required=True)
        cmd.add_argument("--out",type=Path,required=True)
        if mode == "solar":
            cmd.add_argument("--provider", choices=SOLAR_PROVIDERS, default="upstage",
                             help="Service that issued the API key (default: upstage).")
            cmd.add_argument("--reasoning-effort", choices=REASONING_EFFORT_CHOICES, default=REASONING_EFFORT,
                             help="Reasoning effort level (default: max; use 'off' to omit).")
    sub.add_parser("render").add_argument("--out",type=Path,required=True)
    edit_cmd = sub.add_parser("edit")
    edit_cmd.add_argument("--out",type=Path,required=True)
    edit_cmd.add_argument("--reasoning-effort", choices=REASONING_EFFORT_CHOICES, default=REASONING_EFFORT,
                          help="Reasoning effort level (default: max; use 'off' to omit).")
    sub.add_parser("comments").add_argument("docx",type=Path)
    args = p.parse_args()
    if args.mode == "review":
        existing=args.out/"review.docx"
        if existing.exists() and comments(existing):
            raise SystemExit("The existing review contains Word comments. Select a new --out directory.")
        print("Review PDF pages:",review(prepare(args.study,args.out),args.out))
    elif args.mode == "solar":
        print("Final PDF pages:",submit(args.study, args.out, args.provider, reasoning_effort=args.reasoning_effort))
    elif args.mode == "render":
        print("Final PDF pages:",render_saved(args.out))
    elif args.mode == "edit":
        print("Edited PDF pages:",edit_saved(args.out, reasoning_effort=args.reasoning_effort))
    else:
        print(json.dumps(comments(args.docx),ensure_ascii=False,indent=2))
