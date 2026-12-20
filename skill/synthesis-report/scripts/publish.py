"""Prepare evidence, export a review sheet, or explicitly ask Solar Pro 4 to author a report."""
import argparse
import hashlib
import json
import os
import re
import time
from collections import Counter
from copy import deepcopy
from pathlib import Path
from shutil import copyfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile
from xml.etree import ElementTree

from report_layout import render
from report_text import normalize_report
from solar_edit import apply_selection, edit_request
from structure_figures import figures, font

SKILL = Path(__file__).resolve().parents[1] / "SKILL.md"
REPO_ROOT = Path(__file__).resolve().parents[3]
FINAL_REPORT_DIR = (REPO_ROOT / "report" / "final").resolve()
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


def redraw_attachment(study, destination, recipe, sources):
    """Rebuild a saved plate from the raw exports it was drawn from.

    The native records keep the hashes the evidence bundle recorded; only the printed
    plate is drawn again, so the report no longer needs a figure-revisions.json to show
    the report's own atom numbers beside the tool's scene labels.
    """
    folder = (study / recipe["folder"]).resolve()
    if not folder.is_relative_to(study.resolve()) or not folder.is_dir():
        raise ValueError(f"Invalid redraw folder: {recipe['folder']}")
    for rel in recipe.get("inputs", []):
        if rel not in sources:
            raise ValueError(f"Redraw input is not part of the evidence: {rel}")
    if recipe["script"] != "ds_comparison":
        raise ValueError(f"Unknown redraw script: {recipe['script']}")
    from ds_comparison import aliases, build
    destination.parent.mkdir(parents=True, exist_ok=True)
    build(folder, destination, aliases(recipe.get("alias", [])), tuple(recipe.get("sites", (12, 14))))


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
        if recipe := asset.get("redraw"):
            redraw_attachment(study, out/rel, recipe, sources)
        elif geometry := asset.get("epoxide_geometry"):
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
        from collect import shorten_reader_points
        bundle["reader_points"] = shorten_reader_points(index["reader_points"])
    bundle["section_layout"] = section_layout(bundle)
    check_assets(bundle["section_layout"].values(), bundle)
    # Spelling rules that hold for every target are applied once, here, so a report folder
    # no longer needs a corrections.json to print %p and molecular formulae correctly.
    normalize_report({"sections": []}, bundle)
    save(out/"evidence-bundle.json",bundle)
    return bundle


def section_layout(bundle):
    sections = []
    first_sections = {}
    # The plates of the last step belong with the sentences that name that step, so they are
    # held back from the route section only when the report actually has that section. A target
    # without it keeps them with the other step and tree plates instead of dropping them.
    headings = {obs["heading"] for obs in bundle["observations"]}
    last_step = [k for k in ("tree-baseline-rank-5","step-3") if k in bundle["figures"]] \
        if "두 경로의 선택성이 정해지는 단계" in headings else []
    for obs in bundle["observations"]:
        heading=obs["heading"]
        if heading=="표적과 문헌 근거":
            assets=["structures"]
        elif heading=="두 경로의 선택성이 정해지는 단계":
            assets=list(last_step)
        elif heading in ("어느 결합이 생기는가", "합성 경로"):
            assets=[k for k in bundle["figures"]
                    if k.startswith(("step-","tree-")) and k not in last_step]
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


# A max-effort reply can stay silent for minutes before the first byte.
REQUEST_TIMEOUT = 1800


def find_api_key(key_name):
    value = os.environ.get(key_name)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def resolve_auto_provider(provider=None):
    """Return (provider, key_name) if a non-empty API key is set, else (None, None)."""
    order = [provider] if provider else ["upstage", "aimy"]
    for name in order:
        key_name = SOLAR_PROVIDERS[name][1]
        if find_api_key(key_name):
            return name, key_name
    return None, None


def ensure_safe_auto_out(out):
    resolved = out.resolve()
    if resolved == FINAL_REPORT_DIR or FINAL_REPORT_DIR in resolved.parents:
        raise SystemExit("기존 제출본 폴더(report/final)는 덮어쓸 수 없습니다. 별도 --out 경로를 지정하거나 생략하세요.")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"출력 폴더가 이미 비어 있지 않습니다: {out}. 새 출력 폴더를 지정하거나 --out을 생략하세요.")


def fresh_auto_out():
    base = REPO_ROOT / "runs" / f"auto_{time.strftime('%Y%m%d_%H%M%S')}"
    candidate = base
    suffix = 2
    while candidate.exists():
        candidate = base.with_name(f"{base.name}_{suffix}")
        suffix += 1
    return candidate


def complete_request(out, provider, prefix, request, draft_digest=None):
    endpoint, key_name = SOLAR_PROVIDERS[provider]
    token = find_api_key(key_name)
    if not token:
        raise SystemExit(f"Set {key_name} to use Solar Pro 4 through {provider}.")
    request.pop("max_tokens", None)
    request_path = out / (prefix+"-request.json")
    save(request_path, request)
    http = Request(endpoint, data=json.dumps(request).encode(),
                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    started = time.monotonic()
    with urlopen(http, timeout=REQUEST_TIMEOUT) as stream:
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
        "elapsed_seconds": round(time.monotonic()-started, 1),
    }
    if draft_digest:
        receipt["draft_sha256"] = draft_digest
    save(out / (prefix+"-response.json"), receipt)


BLANK_TRIES = 3


def is_blank(receipt):
    """A reply can stop normally after spending every token on reasoning."""
    return not (receipt["content"] or "").strip()


class MissingSections(ValueError):
    """A reply that leaves out planned sections; `names` lists their IDs."""

    def __init__(self, names):
        self.names = list(names)
        super().__init__("빠진 절: " + ", ".join(self.names))


def check_draft(receipt, bundle):
    """Raise when the draft cannot be typeset: wrong shape, or planned sections left out."""
    expected = bundle.get("section_layout") or {}
    content = parse_solar_content(receipt["content"], expected)
    if not all(isinstance(content.get(key), str) and content[key].strip() for key in ("title", "lead")):
        raise ValueError("제목 또는 요약이 없습니다.")
    if missing := [key for key in expected if not content["paragraphs_by_section"].get(key)]:
        raise MissingSections(missing)
    read_draft(receipt, bundle)


def check_selection(receipt, draft, plan):
    """Raise when the editorial selection cannot be applied to the draft."""
    choices = parse_solar_content(receipt["content"])
    if not isinstance(choices, dict):
        raise ValueError("편집 응답이 JSON 객체가 아닙니다.")
    if missing := [key for key in plan if not choices.get(key)]:
        raise MissingSections(missing)
    apply_selection(deepcopy(draft), choices, plan)


def complete_answer(out, provider, prefix, request, check, draft_digest=None):
    """complete_request, asked again with the same settings until `check` accepts the answer.

    Every try keeps its own <prefix>-try<n> receipts. The accepted one is copied to the usual
    names, so a saved folder renders as before. Nothing is filled in on the writer's behalf.
    """
    first = 1
    while (out/f"{prefix}-try{first}-request.json").exists():
        first += 1
    hint, reasons = "", []
    for attempt in range(first, first+BLANK_TRIES):
        name = f"{prefix}-try{attempt}"
        asked = deepcopy(request)
        if hint:
            # The last line holds the JSON that rendering reads back, so the hint goes above it.
            message = asked["messages"][-1]
            head, _, tail = message["content"].rpartition("\n")
            message["content"] = f"{head}\n{hint}\n{tail}" if head else f"{hint}\n{tail}"
        complete_request(out, provider, name, asked, draft_digest)
        try:
            if is_blank(load(out/f"{name}-response.json")):
                raise ValueError("빈 응답")
            check(name)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            reasons.append(f"{name}: {error if isinstance(error, ValueError) else type(error).__name__+' '+str(error)}")
            print("WARN: 응답을 쓸 수 없습니다 —", reasons[-1])
            if isinstance(error, MissingSections):
                hint = f"직전 응답에서 다음 절이 빠졌습니다: {', '.join(error.names)}. 이번에는 모든 절 ID를 빠짐없이 담으세요."
            elif isinstance(error, ValueError) and "ineligible" in str(error):
                hint = "직전 응답이 거절되었습니다: " + " ".join(str(error).split()) + " 후보 번호 안에서만 다시 고르세요."
            else:
                hint = ""
            continue
        for part in ("request", "response"):
            copyfile(out/f"{name}-{part}.json", out/f"{prefix}-{part}.json")
        return
    raise SystemExit(f"{prefix} 응답을 {BLANK_TRIES}회 모두 쓸 수 없어 중단합니다.\n" + "\n".join(reasons))


def submit(study, out, provider="upstage", reasoning_effort=REASONING_EFFORT,
           corrections=None, revisions_path=None):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Use a new output directory for each final report.")
    if not find_api_key(SOLAR_PROVIDERS[provider][1]):
        raise SystemExit(f"Set {SOLAR_PROVIDERS[provider][1]} to use Solar Pro 4 through {provider}.")
    bundle = prepare(study, out)
    complete_answer(out, provider, "solar", solar_request(bundle, provider, reasoning_effort=reasoning_effort),
                    lambda prefix: check_draft(verified_receipt(out, prefix), bundle))
    if bundle.get("reader_points"):
        return edit_saved(out, reasoning_effort=reasoning_effort,
                          corrections=corrections, revisions_path=revisions_path)
    return render_saved(out, corrections=corrections, revisions_path=revisions_path)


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
    # A code fence can open, close or only trail the object; the stored reply keeps it.
    body = re.sub(r"^```[A-Za-z]*\s*", "", raw.strip())
    body = re.sub(r"\s*```$", "", body)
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


def edit_saved(out, reasoning_effort=REASONING_EFFORT, corrections=None, revisions_path=None):
    if not (out/"solar-edit-response.json").exists():
        receipt = verified_receipt(out, "solar")
        bundle = load(out/"evidence-bundle.json")
        if bundle["skill_sha256"] != digest(SKILL):
            raise ValueError("The saved draft was written with a different SKILL.md.")
        draft = read_draft(receipt,bundle)
        request = edit_request(draft, bundle, SKILL.read_text(encoding="utf-8"), MODEL,
                               reasoning_effort=reasoning_effort)
        plan = json.loads(request["messages"][1]["content"].rsplit("\n",1)[-1])
        complete_answer(out, receipt["provider"], "solar-edit", request,
                        lambda prefix: check_selection(verified_receipt(out, prefix), draft, plan),
                        digest(out/"solar-response.json"))
    return render_saved(out, corrections=corrections, revisions_path=revisions_path)


def corrections_path(out, override=None):
    """The label fixes to apply: an explicit file, otherwise the one beside the report."""
    if override is not None:
        if not override.is_file():
            raise SystemExit(f"corrections.json을 찾을 수 없습니다: {override}")
        return override
    path = out/"corrections.json"
    return path if path.is_file() else None


def apply_corrections(out, content, bundle, path=None):
    """Apply the recorded label fixes; the stored Solar replies and evidence stay as received.

    A fix whose wording the scripts now produce by themselves is reported as already
    applied instead of failing the build, so a folder written before that promotion keeps
    rendering with the same correction list (SKILL 1.3).
    """
    path = corrections_path(out, path)
    if path is None:
        print("INFO: corrections.json이 없어 표기 교정을 적용하지 않습니다.")
        return
    fixes = load(path)
    done = []
    for fix in fixes.get("text", []):
        slots = [(content, "lead")] + [(part["paragraphs"], i) for part in content["sections"]
                                       for i in range(len(part["paragraphs"]))]
        places = [(holder, key) for holder, key in slots if fix["from"] in holder[key]]
        if not places and any(fix["to"] in holder[key] for holder, key in slots):
            done.append(fix["from"])
            continue
        if len(places) != 1 or places[0][0][places[0][1]].count(fix["from"]) != 1:
            raise ValueError("A text correction must match exactly once: "+fix["from"])
        holder, key = places[0]
        holder[key] = holder[key].replace(fix["from"], fix["to"])
    for fix in fixes.get("headings", []):
        places = [part for part in content["sections"] if part["heading"] == fix["from"]]
        if not places and any(part["heading"] == fix["to"] for part in content["sections"]):
            done.append(fix["from"])
            continue
        if len(places) != 1:
            raise ValueError("A heading correction must match exactly one section: "+fix["from"])
        places[0]["heading"] = fix["to"]
    for fix in fixes.get("captions", []):
        figure = bundle["figures"][fix["figure"]]
        if fix["from"] not in figure["caption"] and fix["to"] in figure["caption"]:
            done.append(fix["from"])
            continue
        if figure["caption"].count(fix["from"]) != 1:
            raise ValueError("A caption correction must match exactly once: "+fix["from"])
        figure["caption"] = figure["caption"].replace(fix["from"], fix["to"])
    for fix in fixes.get("headers", []):
        columns = bundle["tables"][fix["table"]]["columns"]
        if fix["from"] not in columns and fix["to"] in columns:
            done.append(fix["from"])
            continue
        if columns.count(fix["from"]) != 1:
            raise ValueError("A header correction must match exactly once: "+fix["from"])
        columns[columns.index(fix["from"])] = fix["to"]
    for fix in fixes.get("cells", []):
        rows = bundle["tables"][fix["table"]]["rows"]
        hits = [row for row in rows if row[fix["column"]-1] == fix["from"]]
        if not hits:
            if any(row[fix["column"]-1] == fix["to"] for row in rows):
                done.append(fix["from"])
                continue
            raise ValueError("A cell correction has no match: "+fix["from"])
        for row in hits:
            row[fix["column"]-1] = fix["to"]
    for fix in fixes.get("notes", []):
        table = bundle["tables"][fix["table"]]
        if table.get("note"):
            if table["note"] == fix["to"]:
                done.append(fix["table"]+" 표 주석")
                continue
            raise ValueError("The table already carries a note: "+fix["table"])
        table["note"] = fix["to"]
    print(f"INFO: {path} 표기 교정 적용" + (f" · 코드에 이미 반영되어 건너뛴 항목 {len(done)}건" if done else ""))


def style_patch_path(out):
    path = out/"style-fix.json"
    return path if path.is_file() else None


def patch_paragraphs(key, value):
    """A replacement as a list of paragraphs, whether it was stored as a string or a list."""
    value = [value] if isinstance(value, str) else value
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError("Invalid style patch for "+key)
    return [v.strip() for v in value]


def apply_patch(content, patch):
    """Replace the paragraphs one round names, in place; the count of replacements."""
    replaced = 0
    known = {"lead"}
    for part in content["sections"]:
        rebuilt = []
        for index, value in enumerate(part["paragraphs"]):
            key = f"{part['heading']}#{index+1}"
            known.add(key)
            if patch.get(key) is None:
                rebuilt.append(value)
                continue
            rebuilt.extend(patch_paragraphs(key, patch[key]))
            replaced += 1
        part["paragraphs"] = rebuilt
    # A slot the manuscript no longer has would silently keep its old text beside the new one.
    if stray := [key for key, value in patch.items() if value is not None and key not in known]:
        raise ValueError("Style patch names paragraphs the manuscript does not have: "+", ".join(stray))
    if patch.get("lead") is not None:
        content["lead"] = " ".join(patch_paragraphs("lead", patch["lead"]))
        replaced += 1
    return replaced


def patched(content, patch):
    """The manuscript as it would read with this patch; the original is left alone."""
    trial = deepcopy(content)
    apply_patch(trial, patch)
    return trial


def apply_style_patch(out, content):
    """Replace whole paragraphs with the sentence splits the style pass returned.

    The stored Solar replies are never edited. A patch records the replacement text for a
    paragraph slot, and the typesetter applies it the way corrections.json is applied.
    """
    path = style_patch_path(out)
    if path is None:
        return 0
    saved = load(path)
    # A round can split a paragraph, so the next round numbers its slots on the result.
    # Rounds are therefore applied in order, each to the text the previous one left.
    replaced = sum(apply_patch(content, patch) for patch in saved.get("rounds", [saved.get("paragraphs", {})]))
    print(f"INFO: style-fix.json 문단 교체 {replaced}건")
    return replaced


def saved_content(out, corrections=None):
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
    apply_corrections(out, content, bundle, corrections)
    apply_style_patch(out, content)
    normalize_report(content, bundle)
    check_report(content, bundle)
    return content, bundle, receipt


def report_stem(bundle, out):
    # An auto clean run carries its timestamp, so it never shares a file name with the submission.
    run = "-" + out.name[5:] if out.name.startswith("auto_") else ""
    target = bundle.get("target", {})
    for candidate in (target.get("english_name"), target.get("name")):
        if isinstance(candidate, str) and candidate.isascii():
            slug = re.sub(r"[^a-z0-9]+", "-", candidate.strip().lower()).strip("-")
            if slug:
                return f"{slug}-synthesis-report{run}"
    existing = sorted(out.glob("*-synthesis-report.docx"))
    if len(existing) == 1:
        return existing[0].stem
    return "report" + run


def figure_revisions(out, bundle, path=None):
    """Redrawn figures recorded in figure-revisions.json; the bundle keeps the digest the writer saw."""
    if path is not None and not path.is_file():
        raise SystemExit(f"figure-revisions.json을 찾을 수 없습니다: {path}")
    path = path or out/"figure-revisions.json"
    if not path.is_file():
        print("INFO: figure-revisions.json이 없어 개정 도판을 적용하지 않습니다(근거 묶음의 그림을 그대로 조판).")
        return {}
    revisions = load(path)["figures"]
    for key, rev in revisions.items():
        asset = bundle["figures"].get(key)
        if asset is None or rev["file"] != asset["file"] or rev["bundle_sha256"] != asset["sha256"]:
            raise ValueError("Figure revision does not match the evidence bundle: "+key)
        print(f"안내: 그림 {asset['file']}은 figure-revisions.json에 기록된 개정본으로 조판합니다({rev['reason']}).")
    return revisions


def render_saved(out, stem=None, corrections=None, revisions_path=None):
    content, bundle, receipt = saved_content(out, corrections)
    if bundle.get("skill_sha256") != digest(SKILL):
        print("안내: 저장된 응답은 현재와 다른 SKILL.md 판본으로 작성됐습니다(skill_sha256 불일치). "
              "저장된 응답의 재조판(render)에서만 허용되며, solar 신규 집필은 같은 커밋·같은 해시에서 실행합니다.")
    revisions = figure_revisions(out, bundle, revisions_path)
    for key, asset in bundle["figures"].items():
        expected = revisions[key]["sha256"] if key in revisions else asset["sha256"]
        if expected != digest(out/asset["file"]):
            raise ValueError("Figure digest mismatch: "+asset["file"])
    return render(content, bundle, out, receipt["model"], stem or report_stem(bundle, out))


def assemble(out, manuscript, author):
    """Typeset a manuscript the running agent wrote itself; no Solar receipt is read or made."""
    from check_numbers import audit_document
    from check_style import audit
    from docx import Document
    from report_layout import manuscript_paragraphs
    if out.resolve().is_relative_to(REPO_ROOT / "report"):
        raise SystemExit("제출본 폴더(report/)에는 조판할 수 없습니다. evidence로 만든 새 폴더를 지정하세요.")
    bundle = load(out/"evidence-bundle.json")
    if bundle["skill_sha256"] != digest(SKILL):
        raise SystemExit("SKILL.md가 근거 묶음을 만든 뒤 바뀌었습니다. 새 폴더에서 evidence부터 다시 실행하세요.")
    for asset in bundle["figures"].values():
        if asset["sha256"] != digest(out/asset["file"]):
            raise SystemExit("Figure digest mismatch: "+asset["file"])
    draft = load(manuscript)
    layout = bundle["section_layout"]
    paragraphs = draft.get("paragraphs_by_section")
    if not isinstance(paragraphs, dict) or paragraphs.keys() != layout.keys():
        raise SystemExit("원고의 paragraphs_by_section은 절 ID를 빠짐없이, 더함 없이 담아야 합니다: " + ", ".join(layout))
    for key, value in paragraphs.items():
        if not isinstance(value, list) or not value or not all(isinstance(p, str) and p.strip() for p in value):
            raise SystemExit(f"{key}: 비어 있지 않은 문단 문자열 배열이어야 합니다.")
    content = {"title": draft.get("title"), "lead": draft.get("lead"),
               "sections": [dict(slot, paragraphs=paragraphs[key]) for key, slot in layout.items()]}
    normalize_report(content, bundle)
    check_report(content, bundle)
    stem = report_stem(bundle, out) + "-agent"
    pages = render(content, bundle, out, author, stem)
    docx_path = out/(stem+".docx")
    audit_document(Document(docx_path), bundle, manuscript_paragraphs(content))
    failures = audit(docx_path)["failures"]
    for failure in failures:
        print(f"  문체 위반 [{failure['type']}] {failure['detail']}: {failure['text']}")
    if failures or pages > 20:
        raise SystemExit(f"게이트 미통과: PDF {pages}쪽 (20쪽 이하), 문체 위반 {len(failures)}건. "
                         "원고를 고친 뒤 assemble을 다시 실행하세요.")
    print("수치 불일치 0건 · 문체 위반 0건")
    return pages


def paragraph_slots(content):
    """Every printable paragraph with the key a style patch uses to replace it."""
    slots = [("lead", content["lead"])]
    for part in content["sections"]:
        for index, value in enumerate(part["paragraphs"], 1):
            slots.append((f"{part['heading']}#{index}", value))
    return slots


ASSET_TAG = re.compile(r"\[(?:그림|표):[^\]]+\]")
INVERSION = re.compile(r"(그림|표) (\d+)[을를] (?:그림|표) (\d+) 뒤에 처음 인용")
# The gate closes a sentence at "다. "; a citation set after that full stop stays with it.
SENTENCE_END = re.compile(r"다\.(?:\s+\[(?:그림|표):[^\]]+\](?:\s*\[(?:그림|표):[^\]]+\])*(?=\s|$))?(?:\s+|$)")
# "…였다 [표:x]." says the same as "…였다. [표:x]", but the gate cannot close a sentence there.
TAG_BEFORE_STOP = re.compile(r"다((?:[\s,·]*\[(?:그림|표):[^\]]+\])+)\s*\.")
# "…이다(…)." does not close one either, so it runs into the sentence after it.
OPEN_BRACKET_END = re.compile(r"다\s*\((?:[^()]|\([^()]*\))*\)\.")
WEAK_START = re.compile(r"^(?:이|그|두|이는|이를|이런|그런|따라서|반면|그러나|하지만|다만|또|또한|즉)\s")


def raw_sentences(text):
    """Sentences of a manuscript paragraph, each keeping the plate tags that follow it."""
    parts, start = [], 0
    for match in SENTENCE_END.finditer(text):
        parts.append(text[start:match.end()])
        start = match.end()
    parts.append(text[start:])
    return [" ".join(part.split()) for part in parts if part.strip()]


def stop_before_tags(text):
    """Move the full stop in front of the plate tags that follow a closing 다."""
    return TAG_BEFORE_STOP.sub(lambda m: "다. " + " ".join(ASSET_TAG.findall(m[1])), text)


def sentence_count(text):
    return len(raw_sentences(text))


def regroup(sentences):
    """Cut six or more sentences into paragraphs of three to five, text and order untouched."""
    if len(sentences) <= 5:
        return [" ".join(sentences)]

    def cuts(left):
        if not left:
            yield []
        for size in (3, 4, 5):
            if size <= left:
                yield from ([size]+rest for rest in cuts(left-size))

    def paragraphs(sizes):
        start, parts = 0, []
        for size in sizes:
            parts.append(" ".join(sentences[start:start+size]))
            start += size
        return parts

    # Prefer fewer paragraphs, then openings that do not point back, then even lengths.
    best = min(cuts(len(sentences)), key=lambda sizes: (
        len(sizes), sum(bool(WEAK_START.match(p)) for p in paragraphs(sizes)[1:]), max(sizes)-min(sizes)))
    return paragraphs(best)


def sentence_faults(printed):
    """The sentence rules of check_style.audit, for one printed sentence."""
    import check_style as gate
    faults = []
    if len(printed) > gate.MAX_SENTENCE_CHARS:
        faults.append(("140자 초과", f"{len(printed)}자 문장"))
    if gate.count_numbers(printed) > gate.MAX_NUMBERS_PER_SENTENCE:
        faults.append(("숫자 3개+", f"숫자 {gate.count_numbers(printed)}개 문장"))
    if gate.CLAUSE_JOIN.search(printed):
        faults.append(("절을 기호로 이음", "절을 기호로 이음"))
    faults.extend(("금지어", f"금지어 '{word}'") for word in gate.BANNED if word in printed)
    faults.extend(gate.guard_faults(printed))
    return faults


def printed_sentences(value, numbers):
    """(manuscript sentence, printed sentence) pairs of one paragraph."""
    from check_style import split_sentences
    from report_layout import format_references
    raw = raw_sentences(value)
    printed = split_sentences(format_references(value, numbers))
    # A citation after the last full stop prints as a piece of its own.
    if len(printed) not in (len(raw), len(raw)+1):
        printed = [format_references(sentence, numbers) for sentence in raw]
    return list(zip(raw, printed))


def fewest_sentences(key):
    """The lead under the title is one or two sentences by design; asking for three invents one."""
    return 1 if key == "lead" else 3


def plate_totals(numbers):
    return Counter(kind for kind, _ in numbers)


def paragraph_faults(value, numbers, fewest=3):
    """Rules that belong to the paragraph as a whole: its length and repeated plates."""
    import check_style as gate
    from report_layout import format_references
    faults = []
    count = sentence_count(value)
    if not fewest <= count <= 5:
        faults.append(("문장 수", f"문단이 {count}문장 (3–5문장 규칙)"))
    cited = gate.cited_plates(format_references(value, numbers), plate_totals(numbers))
    for (kind, number), hits in Counter(cited).items():
        if hits > gate.MAX_SAME_ASSET_PER_PARAGRAPH:
            faults.append(("반복 인용", f"한 문단에서 {kind} {number}을 {hits}회 인용"))
    return faults


def all_faults(value, numbers, fewest=3):
    return paragraph_faults(value, numbers, fewest) + [
        fault for _, printed in printed_sentences(value, numbers) for fault in sentence_faults(printed)]


def inversions(content):
    from check_style import citation_order
    from report_layout import asset_numbers, manuscript_paragraphs
    totals = plate_totals(asset_numbers(content))
    return [problem["detail"] for problem in citation_order(manuscript_paragraphs(content), totals)]


def length_faults(content):
    return sum(not fewest_sentences(key) <= sentence_count(value) <= 5 for key, value in paragraph_slots(content))


def style_items(content):
    """What one round asks for: single sentences, or whole paragraphs when order or length is at fault.

    Paragraphs tied by a citation inversion are merged into connected components, because
    one paragraph can be out of order with several others and they only settle together.
    """
    import check_style as gate
    from report_layout import asset_numbers, format_references
    numbers = asset_numbers(content)
    slots = dict(paragraph_slots(content))

    # A measurement printed in several sentences stays in the first and leaves the others.
    carriers = {}
    for key, value in slots.items():
        for index, (_, printed) in enumerate(printed_sentences(value, numbers)):
            for number in set(gate.MEASUREMENT.findall(printed)):
                carriers.setdefault(number, []).append((key, index))
    repeated = {}
    for number, places in sorted(carriers.items()):
        for place in places[1:]:
            repeated.setdefault(place, []).append(number)

    sections = {part["heading"]: f"s{n:02d}" for n, part in enumerate(content["sections"], 1)}

    def identifier(key, tail):
        # Not a running count: an answer that skips one entry cannot slide onto the next.
        if key == "lead":
            return f"F-lead-{tail}"
        heading, position = key.rsplit("#", 1)
        return f"F-{sections[heading]}-p{position}-{tail}"

    parent, tied, droppable = {}, {}, []

    def find(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            key = parent[key]
        return key

    first = {}
    for key, value in slots.items():
        for kind, number in gate.cited_plates(format_references(value, numbers), plate_totals(numbers)):
            first.setdefault((kind, str(number)), key)
    for detail in inversions(content):
        kind, late, early = INVERSION.search(detail).groups()
        left, right = first[kind, late], first[kind, early]
        if right == "lead" != left:
            # The summary ran ahead with a plate the body cites again: only its tag has to go.
            ahead = [tag for tag in ASSET_TAG.findall(slots["lead"])
                     if numbers.get(tuple(tag[1:-1].split(":", 1))) == int(early) and tag.startswith("["+kind)
                     and any(tag in value for key, value in slots.items() if key != "lead")]
            if ahead:
                droppable.extend(tag for tag in ahead if tag not in droppable)
                left = "lead"
        parent[find(left)] = find(right)
        tied.setdefault(left, []).append(detail)
    components = {}
    for key in slots:
        if key in parent:
            components.setdefault(find(key), []).append(key)

    items = []

    def paragraph_item(keys):
        faults = [(kind, message) for key in keys for kind, message in all_faults(slots[key], numbers, fewest_sentences(key))]
        order = [detail for key in keys for detail in tied.get(key, [])]
        faults += [("인용 역전", detail) for detail in order]
        return {"kind": "문단", "slots": keys, "texts": [slots[key] for key in keys], "faults": faults,
                "duplicates": [n for (key, _), found in repeated.items() if key in keys for n in found],
                "droppable": droppable if "lead" in keys else [], "ids": [identifier(key, "all") for key in keys]}

    grouped = {key: keys for keys in components.values() for key in keys}
    for key, value in slots.items():
        if key in grouped:
            if key == grouped[key][0]:
                items.append(paragraph_item(grouped[key]))
            continue
        whole = paragraph_faults(value, numbers, fewest_sentences(key))
        found = []
        for index, (sentence, printed) in enumerate(printed_sentences(value, numbers)):
            faults = sentence_faults(printed)
            duplicates = repeated.get((key, index), [])
            if faults or duplicates:
                found.append({"kind": "문장", "slots": [key], "index": index, "texts": [sentence],
                              "faults": faults, "duplicates": duplicates, "droppable": [],
                              "ids": [identifier(key, index)]})
        if any(kind == "반복 인용" for kind, _ in whole) or (whole and not found):
            items.append(paragraph_item([key]))
        else:
            items.extend(found)
    return items


# Fewer entries a call: a long list is where answers were skipped and slid.
BATCH_ENTRIES = 10
# Paragraphs tied by an inversion are taken or refused together; a group past this is suspect.
LARGE_GROUP = 6
NO_ANSWER = "응답 없음"
BANNED_HINTS = {"기존 제출 Word 본문": "검증기 보완 전 기준 Word 원고",
                "비현실 템플릿": "원자 수지·메커니즘 설명이 부족한 템플릿"}


def item_identity(item):
    # The same sentence can stand in two sections; slot numbers shift, headings do not.
    return (item["kind"], item["slots"][0].rsplit("#", 1)[0], *(" ".join(text.split()) for text in item["texts"]))


def style_batches(items, size=BATCH_ENTRIES):
    """Consecutive items, about `size` entries a call; paragraphs of one group stay together."""
    batches, filled = [], 0
    for item in items:
        if not batches or filled+len(item["ids"]) > size:
            batches.append([])
            filled = 0
        batches[-1].append(item)
        filled += len(item["ids"])
    return batches


def bound_numbers(text):
    """Ranges, ratios and joined ranks that lose their unit when they are taken apart."""
    from check_numbers import NUMBER, UNIT
    pattern = rf"{NUMBER}(?:\s*[·–~/]\s*{NUMBER})+(?:\s*(?:{UNIT}|위|순위|차|M)(?![A-Za-z]))?"
    return [match.group() for match in re.finditer(pattern, ASSET_TAG.sub("", text))]


MIN_SENTENCE_CHARS = 16
FRAGMENT_NOTE = ("16자 미만 토막 문장으로 억지 분할 금지. 표에 이미 실린 수치는 덜어내고 "
                 "결론과 대표값 중심으로 50–90자 자연스러운 문장으로 이어 쓰세요.")
PADDING_TAIL = re.compile(r"(?:확인되어\s*있는|되어\s*있는)\s*상태였다|차지하는\s*수준이었다")
PADDING_NOTE = ("`~되어 있는 상태였다`·`~확인되어 있는 상태였다`·`~차지하는 수준이었다` 같은 말꼬리로 "
                "길이를 늘리지 말고, 앞 문장의 주어·맥락을 살려 자연스러운 두 문장으로 나누세요.")


COMPARISON_NOTE = ("두 물질·두 모델·두 조건 비교를 나눌 때 '이후', '그다음', '이어서' 같은 "
                   "시간 순서 표현을 쓰지 말고, 두 비교 대상을 한 문장에 유지하세요.")


def new_fragments(before, after):
    """Sentences under the floor that the source did not have; a bare citation is not one."""
    def bare(text):
        return [" ".join(ASSET_TAG.sub("", sentence).split()) for sentence in raw_sentences(text)]
    return [text for text in (Counter(bare(after))-Counter(bare(before))).elements()
            if 0 < len(text) < MIN_SENTENCE_CHARS]


# Stubs of 16–25 characters pass the floor above but read as a list cut into one-line sentences.
SHORT_SENTENCE_CHARS = 26
STUB_RUN = 3
STUB_NOTE = ("조건·값을 항목마다 한 문장씩 쪼개지 말고, 대상과 값을 한 문장에 두고 그 값이 뜻하는 바를 붙여 "
             "50–90자 문장으로 쓰세요.")
SIMILAR_SENTENCE = 0.85
# A rewrite may grow by splitting sentences, not by taking in what a neighbour already says.
MAX_GROWTH = 1.3
MERGE_SHARED_TOKENS = 5
MERGE_SHARED_SHARE = 0.4
CONTENT_WORD = re.compile(r"[가-힣]{2,}|[A-Za-z][A-Za-z0-9]+|\d+(?:\.\d+)?")


def short_burst(before, after):
    """Three or more new sentences under SHORT_SENTENCE_CHARS: a split into stubs, not a rewrite."""
    def plain(text):
        return [" ".join(ASSET_TAG.sub("", sentence).split()) for sentence in raw_sentences(text)]
    fresh = [text for text in (Counter(plain(after))-Counter(plain(before))).elements()
             if MIN_SENTENCE_CHARS <= len(text) < SHORT_SENTENCE_CHARS]
    return fresh if len(fresh) >= STUB_RUN else []


def sentence_key(sentence):
    return re.sub(r"[\W_]+", "", ASSET_TAG.sub("", sentence))


def same_sentence(left, right):
    from difflib import SequenceMatcher
    if left == right:
        return True
    matcher = SequenceMatcher(None, left, right)
    return matcher.real_quick_ratio() >= SIMILAR_SENTENCE and matcher.quick_ratio() >= SIMILAR_SENTENCE \
        and matcher.ratio() >= SIMILAR_SENTENCE


def content_tokens(text):
    """Words of a passage, Korean ones cut to their first three syllables so a particle does not split them."""
    return {word[:3] if "가" <= word[0] <= "힣" else word for word in CONTENT_WORD.findall(ASSET_TAG.sub("", text))}


def neighbor_problem(before, after, outside):
    """Why an answer reaches past its own paragraph, or None.

    `before` and `after` are the joined texts of the slots the answer replaces; `outside` is
    the text of every other paragraph the same slot range leaves in place. Whatever the answer
    says that its source did not has to be new to the report: a sentence the neighbour already
    prints, or a neighbour's content folded into the answer, would print twice.
    """
    old = [key for key in map(sentence_key, raw_sentences(before)) if len(key) >= 12]
    mine = [(sentence, sentence_key(sentence)) for sentence in raw_sentences(after)]
    mine = [(sentence, key) for sentence, key in mine if len(key) >= 12]
    for index, (sentence, key) in enumerate(mine):
        if any(same_sentence(key, other) for _, other in mine[:index]):
            return f"답 안에서 같은 문장이 반복됨: '{sentence[:30]}…'"
    fresh = [(sentence, key) for sentence, key in mine if not any(same_sentence(key, other) for other in old)]
    for sentence, key in fresh:
        for text in outside:
            if any(len(other) >= 12 and same_sentence(key, other) for other in map(sentence_key, raw_sentences(text))):
                return f"이웃 문단에 이미 있는 문장: '{sentence[:30]}…' — 지정한 문단 안의 내용만 쓰세요."
    if len(sentence_key(after)) > len(sentence_key(before))*MAX_GROWTH+60:
        return "원문보다 분량이 크게 늘어남(이웃 문단 내용을 끌어온 것으로 의심) — 지정한 문단 안의 내용만 쓰세요."
    gained = content_tokens(after)-content_tokens(before)
    for text in outside:
        theirs = content_tokens(text)
        shared = gained & theirs
        if len(theirs) >= 8 and len(shared) >= MERGE_SHARED_TOKENS and len(shared) >= MERGE_SHARED_SHARE*len(theirs):
            return f"이웃 문단 내용을 끌어와 합침: '{' '.join(text.split())[:30]}…' — 이웃 문단은 그대로 두고 지정한 문단만 고치세요."
    return None


def item_tables(content, item, table_numbers):
    """Numbers printed in the tables of the item's own section or cited in its text.

    The same "6건" can stand in an unrelated table, so the whole report is not searched.
    """
    headings = {key.rsplit("#", 1)[0] for key in item["slots"]}
    keys = {key for part in content["sections"] if part["heading"] in headings for key in part.get("tables", [])}
    keys.update(re.findall(r"\[표:([^\]]+)\]", " ".join(item["texts"])))
    return set().union(*(table_numbers.get(key, ()) for key in keys))


def spare_tokens(text, printed, duplicates):
    """The numbers of a passage that may be left out, sentence by sentence."""
    from check_numbers import STATISTIC, printed_tokens
    spare = []
    for sentence in raw_sentences(text):
        sentence = ASSET_TAG.sub("", sentence)
        tested = STATISTIC.search(sentence)
        spare.extend(token for token in printed_tokens(sentence)
                     if str(token[1]) in duplicates or token in printed and not tested)
    return spare


# A caveat may be reworded inside its group, but one that was there has to stay.
CAVEATS = {"다만": r"다만|(?<![가-힣])단,|그러나|하지만", "한계": r"한계", "유리한": r"유리(?:한|하)",
           "측정하지 않": r"측정(?:하지|되지) 않|미측정", "미확인": r"미확인|확인(?:하지|되지) 않", "구별": r"구별|구분"}


def caveats(text):
    return [name for name, pattern in CAVEATS.items() if re.search(pattern, text)]


HARNESS = re.compile(r"하네스|OpenCode|Feynman")
COUNTED_MODELS = re.compile(r"(?:두|세|네|여러|각)\s*모델|그 모델")


# A normal ring-opening plate must not end up closing the sentence about the other isomer.
OTHER_ISOMER = re.compile(r"가상\s*(?:구조|이성질체)|약전\s*(?:β-)?\s*불순물|\[그림:alternatives\]")


def step_tag_strayed(before, after):
    def astray(text):
        return any("[그림:step-2]" in s and OTHER_ISOMER.search(s) for s in raw_sentences(text))
    return "[그림:step-2]" in before and astray(after) and not astray(before)


def changed_meaning(before, after):
    """Why a rewrite says something else in the few wordings known to slip, or None.

    Each rule only asks to keep, or not to introduce, one phrase, so an answer always exists.
    """
    def appears(pattern):
        return re.search(pattern, after) and not re.search(pattern, before)

    if "하네스" in before and "하네스" not in after or HARNESS.search(before) and appears(COUNTED_MODELS):
        return "핵심 용어 '하네스' 유지 필수, '모델'로 대체 금지"
    if appears(r"두 형태"):
        return "비교 대상은 '두 형태'가 아니라 '두 표적/약물'"
    if appears(r"수소\s*결합") or appears(r"접근\s*거리"):
        return "원문에 없는 용어 추가 금지; 23개·16개·7개는 고립 분자 형태 수"
    if appears(r"함께\s*쏠려"):
        return "원문에 없는 '함께 쏠려' 추가 금지 — 글자 수를 채우는 군더더기를 덧붙이지 마세요."
    dates = {re.sub(r"\s+", " ", date) for date in re.findall(r"\d{4}년\s*\d{1,2}월", before)}
    if torn := [date for date in sorted(dates) if date not in re.sub(r"\s+", " ", after)]:
        return "연월 표기를 나누거나 바꿈: " + ", ".join(torn) + " — 원문 그대로 한 번에 쓰세요."
    return None


def key_nouns(text):
    """Content words without their particles, long enough to name something."""
    words = re.findall(r"[가-힣]+|[A-Za-zβα][A-Za-z0-9]*", ASSET_TAG.sub("", text))
    stems = (re.sub(r"(?:에서는|에서|으로|이며|이고|이다|에는|은|는|이|가|을|를|의|에|와|과|로|도|만)$", "", word)
             for word in words)
    return {stem for stem in stems if len(stem) >= 2}


def stray_figures(before, after, captions):
    """Figure tags that now close a sentence about something else than the figure shows.

    The subject is what the source sentence and the caption both name. A tag is reported only
    when another new sentence still names it, so there is always a place to put the tag.
    """
    stray, rewritten = [], raw_sentences(after)
    for sentence in raw_sentences(before):
        for tag in re.findall(r"\[그림:[^\]]+\]", sentence):
            caption = key_nouns(captions.get(tag[4:-1], ""))
            subject = {noun for noun in key_nouns(sentence)
                       if any(noun in word or word in noun for word in caption)} or key_nouns(sentence)
            naming = [text for text in rewritten if any(noun in ASSET_TAG.sub("", text) for noun in subject)]
            if naming and not any(tag in text for text in naming):
                stray.append(tag)
    return stray


def show_tokens(tokens):
    return ", ".join(f"{value}{unit}" for _, value, unit in tokens) or "없음"


STYLE_FIX_PURPOSE = (
    "당신이 쓴 보고서에서 조판 규칙을 어긴 문장과 문단만 고치는 편집입니다. 아래 [ID] 항목마다 같은 사실로 다시 쓰세요. "
    "원문을 그대로 돌려주면 거부됩니다.\n"
    "\n[문장 규칙]\n"
    "- 한 문장은 140자 이하(목표 50–90자), 표·그림 번호를 제외한 문장당 수치는 2개 이하입니다. 화합물 이름·등록번호 속 숫자도 수치로 셉니다. 소프트웨어 버전은 세지 않습니다.\n"
    "- 수치가 3개 이상이면 먼저 '덜어내도 되는 수치'를 빼고 비교의 결론과 대표값만 남깁니다. 그래도 3개 이상일 때만 문장을 나눕니다.\n"
    f"- {FRAGMENT_NOTE}\n"
    f"- {COMPARISON_NOTE}\n"
    "- 문장 수나 글자 수를 맞추려고 원문에 없는 새 주장·해석·용어·군더더기('함께 쏠려 있는 것으로 기록되어 있다' 등)를 덧붙이지 않습니다.\n"
    "- `표 19`의 `10/20`·`12/20`·`20/20`이나 EPI의 구아이아콜 실측·DB·추정치처럼 다음 문단의 근거가 되는 비교 수치는 "
    "'일부/더 많이'로 뭉개거나 통째로 지우지 말고 두 문장으로 자연스럽게 나눕니다.\n"
    "- 중복 측정치(예: `3.81 Å`)를 생략할 때 한 약물 값만 남은 것처럼 쓰지 말고, "
    "'두 약물 모두 거의 불변'처럼 두 약물의 비교 결론이 드러나게 씁니다.\n"
    "- 중복 값이나 표 수치를 뺄 때는 비교 대상을 섞지 말고 무엇과 무엇이 비슷한지 주어를 분명히 씁니다. "
    "'두 약물 사이의 차이'와 '말단·가운데 자리 사이의 차이'는 다른 비교입니다.\n"
    "- 비교 문장에서 주체 자신의 값(예: A2의 0.0526)만 지우고 비교군 값(최솟값·중앙값)만 남겨 주체가 바뀐 것처럼 읽히게 쓰지 않습니다. "
    "표 수치를 덜어낼 때는 비교군 수치부터 덜어내거나 전부 정성 비교로 바꿉니다.\n"
    "- '동점이었고 점수가 같았다' 같은 동어반복과 '검토한에서', '출력였고' 같은 조사·어미 오류를 남기지 않습니다.\n"
    "- '하네스'를 '모델'로, '두 약물'이나 '두 표적'을 '두 형태'로 바꾸지 않습니다.\n"
    "- 모든 문장은 '다.'로 끝내고, '다(…).'처럼 괄호로 끝내지 않습니다.\n"
    "- '보존할 수치'는 표에 없는 값이므로 값과 단위를 하나도 빼지 않고 원문과 같은 횟수로 씁니다.\n"
    "- '덜어내도 되는 수치'는 표가 이미 싣는 값입니다. 빼도 되고 남겨도 되지만, 남길 때는 값과 단위를 바꾸지 않습니다.\n"
    "- 비교 결론이 걸린 핵심 대표값(예: `10/20 → 20/20`, `3/3 → 1/3`)과 템플릿 ID는 "
    "'일부/더 많이/뒤집혔다'처럼 모호하게 뭉개지 말고 방향이 읽히게 최소 대표값을 남기세요.\n"
    "- '그대로 둘 이름'은 화합물명·문헌의 표와 실시예 번호·식별 번호이므로 글자 하나도 바꾸거나 빼지 않습니다.\n"
    "- '다만', '단,', '그러나', '한계'가 든 단서 문장을 나눌 때는 원문의 한계·단서 결론절을 지우지 말고 마지막 문장에 둡니다. "
    "'보존할 단서 표현'이 사라지면 거부됩니다.\n"
    "- `[그림:ID]`·`[표:ID]`는 문단 맨 앞이나 쉼표(`,`) 바로 뒤에 두지 않습니다. 그 기호가 설명하는 문장의 끝(`다.` 뒤)에 둡니다.\n"
    "- `[그림:ID]`가 붙은 문장을 나눌 때는 그 그림이 가리키던 대상(앞절 또는 뒤절)을 설명하는 문장에 기호를 둡니다. "
    "대상이 다른 문장으로 옮기지 않습니다.\n"
    "- 원문에 없는 '1순위', '2건' 같은 수를 새로 만들지 않습니다.\n"
    "- 작성 지시 말투를 옮기지 않습니다. 원시 필드명은 풀어 씁니다(`in_stock=false`는 '재고에 없음', `is_leaf=true`는 '더 분해하지 않은 말단').\n"
    "- 하네스 원고를 길이 순위('가장 긴 두 편')로 쓰지 않고 최솟값·최댓값 범위만 씁니다.\n"
    "- 피리딘의 pKa 차이값을 쓰는 문장에는 피리디늄 pKa 5.17을 함께 둡니다.\n"
    "- '쪼개지 않을 표기'는 글자 그대로 한 문장에 둡니다. 범위의 앞뒤 값이나 분수의 분자·분모를 따로 떼지 않습니다.\n"
    "- 단위가 다른 두 값을 '와/과'로 잇지 않습니다. 'pH 8.0–10.0과 70 °C'가 아니라 'pH 8.0–10.0이고 온도는 70 °C'처럼 씁니다.\n"
    "- '보존할 근거 기호'는 그 도표를 원래 설명하던 문장 한 곳에만, 원문과 같은 순서로 남깁니다. 나눈 문장마다 되풀이하지 않습니다.\n"
    "- '이 값', '두 단계'처럼 앞을 가리키는 말이 가리킬 명사를 각 문장 안에 남깁니다. 세미콜론·대시로 절을 잇지 않습니다.\n"
    "- '덜어낼 중복 값'이 있으면 그 값만 한 번 덜어냅니다. 두 번 나온 값이 서로 다른 대상이나 다른 측정치인데 숫자만 우연히 같다면, "
    "앞 절을 가리키지 말고 숫자를 빼서 정성 표현(예: '거의 변하지 않았다')으로 바꾸고 그 값을 싣는 표를 안내합니다. "
    "같은 물리량을 다시 말하는 경우에만 '앞서 보고한 값'처럼 가리킵니다.\n"
    "\n[문단 규칙 — 종류가 '문단'인 항목]\n"
    "- 한 문단은 3~5문장입니다(제목 아래 도입부는 1~2문장이어도 됩니다). 6문장 이상이 되면 빈 줄을 넣어 3~5문장짜리 문단으로 나눕니다.\n"
    "- 인용 순서가 뒤집혔으면 '처음 인용할 순서'대로 도표가 나오게 문장을 옮깁니다. 근거 기호만 떼지 말고 그 도표를 설명하는 문장째 옮깁니다.\n"
    "- '함께 고칠 ID'의 문단들은 한 묶음입니다. 문장을 묶음 안의 다른 문단으로 옮겨도 되지만, 보존할 수치와 근거 기호의 종류·개수는 묶음 전체에서 원문과 같아야 합니다.\n"
    "\n[반환 형식]\n"
    "JSON이 아니라 평문입니다. 항목의 ID 표식을 그대로 옮긴 줄 다음 줄에 그 항목을 고쳐 쓴 글만 적고, 원문·설명·제목은 적지 마세요. "
    "첫 항목부터 마지막 항목까지 모든 ID를 한 번씩 쓰고 마지막 줄에 [끝]을 적습니다. 글은 반드시 자기 ID 아래에 둡니다.\n"
    "[F-x01-p1-0]\n첫 문장이다. 나눈 둘째 문장이다.\n[F-x07-p2-3]\n고친 문장이다.\n[끝]\n"
    "\n[고칠 항목]\n"
)


# Four plates and a two-rank table sentence cannot share one paragraph of five sentences.
BOND_PLATES = {"tree-synthex", "step-1", "step-2", "alternatives", "tie-baseline"}
BOND_PLATES_HINT = (
    "해결 방법: 빈 줄로 나눈 3문장짜리 두 문단, 모두 6문장으로 쓰세요. 첫 문단은 ① SynthEx 후보 경로의 S1이 A2와 같은 단계라는 "
    "문장 [그림:tree-synthex] ② A1 문장 [그림:step-1] ③ A2 정상 개환의 결합 변화 문장 [그림:step-2]입니다. "
    "둘째 문단은 ④ 반대쪽 탄소를 고른 가상 구조 문장 [그림:alternatives] ⑤ 1순위와 2순위의 동점 문장 "
    "⑥ 2순위 첫 화살표 템플릿 문장 [표:tie-baseline]입니다. 순위를 줄이거나 합치지 말고, "
    "A1·A2·S1은 원문과 같은 횟수로 쓰세요. ④에는 A2를 다시 쓰지 않습니다.")


def style_fix_request(content, items, skill_text, table_numbers, reasoning_effort=REASONING_EFFORT, feedback=None):
    from check_numbers import fixed_names, printed_tokens
    from report_layout import asset_numbers
    numbers = asset_numbers(content)
    slots = dict(paragraph_slots(content))
    blocks = []
    for item, position in ((item, position) for item in items for position in range(len(item["ids"]))):
        text = " ".join(item["texts"][position].split())
        lines = [f"[{item['ids'][position]}]", f"종류: {item['kind']}", f"원문: {text}"]
        if position == 0:
            lines.append("고칠 위반: " + "; ".join(
                [message for _, message in item["faults"]]
                + [f"고유 측정치 {value}가 본문에서 두 번 이상 인쇄됨" for value in item["duplicates"]]))
        if OPEN_BRACKET_END.search(ASSET_TAG.sub("", text)):
            lines.append("괄호 안내: 검사기가 `다.`에서만 문장을 끊어 `다(…).`는 뒤 문장과 하나로 합쳐진다. "
                         "괄호를 풀어 두 문장 모두 `다.`로 끝나게 고쳐라.")
        lines.extend(f"대체 표현: '{word}' → '{hint}'" for word, hint in BANNED_HINTS.items() if word in text)
        tokens, printed = printed_tokens(ASSET_TAG.sub("", text)), item_tables(content, item, table_numbers)
        spare = spare_tokens(text, printed, item["duplicates"])
        lines.append("보존할 수치: " + show_tokens((Counter(tokens)-Counter(spare)).elements()))
        lines.append("덜어내도 되는 수치: " + show_tokens(spare))
        if names := fixed_names(ASSET_TAG.sub("", text)):
            lines.append("그대로 둘 이름: " + ", ".join(dict.fromkeys(names)))
        if kept := caveats(text):
            lines.append("보존할 단서 표현: " + ", ".join(kept))
        if bound := bound_numbers(text):
            lines.append("쪼개지 않을 표기: " + ", ".join(bound))
        lines.append("보존할 근거 기호: " + (" ".join(ASSET_TAG.findall(text)) or "없음"))
        if item["duplicates"] and position == 0:
            lines.append("덜어낼 중복 값: " + ", ".join(item["duplicates"]))
        if item["kind"] == "문단":
            if len(item["texts"]) > 1:
                lines.append("함께 고칠 ID: " + ", ".join(f"[{name}]" for name in item["ids"]))
            if item["slots"][position] == "lead" and item["droppable"]:
                lines.append("도입부에서 뺄 근거 기호: " + " ".join(item["droppable"])
                             + " — 본문에서 다시 인용하므로 문장은 두고 기호만 뺍니다.")
            if position == 0 and any(kind == "인용 역전" for kind, _ in item["faults"]):
                cited = {(kind, asset) for t in item["texts"] for kind, asset in re.findall(r"\[(그림|표):([^\]]+)\]", t)
                         if (kind, asset) in numbers}
                for kind in ("그림", "표"):
                    order = sorted((numbers[k, a], a) for k, a in cited if k == kind)
                    if order:
                        lines.append(f"처음 인용할 순서({kind}): " + " → ".join(f"[{kind}:{a}]={kind} {n}" for n, a in order))
                if BOND_PLATES <= {asset for _, asset in cited}:
                    lines.append(BOND_PLATES_HINT)
        if item["slots"][position] == "lead":
            others = sentence_count(slots["lead"]) - (1 if item["kind"] == "문장" else sentence_count(text))
            lines.append(f"도입부는 한 문단 5문장 이하라서 이 항목은 {max(1, 5-others)}문장까지만 쓸 수 있습니다.")
        if position == 0 and feedback and item_identity(item) in feedback:
            lines.append("직전 회차 거부 사유: " + feedback[item_identity(item)] + " — 이 사유를 없애고 다시 쓰세요.")
        blocks.append("\n".join(lines))
    request = {"model": MODEL, "temperature": 0,
               "messages": [{"role": "system", "content": skill_text},
                            {"role": "user", "content": STYLE_FIX_PURPOSE + "\n\n".join(blocks) + "\n"}]}
    if reasoning_effort and reasoning_effort != "off":
        request["reasoning_effort"] = reasoning_effort
    return request


def parse_answers(raw, ids):
    """Plain-text answers by exact ID, and why an ID has no usable answer."""
    lines = [line for line in raw.replace("\r\n", "\n").split("\n") if not re.match(r"\s*(?:```|[-=*_]{3,}\s*$)", line)]
    body = "\n".join(lines)
    end = re.search(r"(?m)^\s*\**\[끝\]", body)
    if end:
        body = body[:end.start()]
    markers = list(re.finditer(r"(?m)^[ \t]*\**\[(F-[^\]\s]+)\]\**:?[ \t]*", body))
    answers, seen = {}, Counter(marker[1] for marker in markers)
    for index, marker in enumerate(markers):
        last = index+1 == len(markers)
        text = body[marker.end():None if last else markers[index+1].start()]
        blocks = [" ".join(block.split()) for block in re.split(r"\n\s*\n", text) if block.strip()]
        blocks = [re.sub(r"^(?:수정문|수정|고친 글|고쳐 쓴 글)\s*[:：]\s*", "", block) for block in blocks]
        # Without the end mark, anything after a blank line in the last answer may be a remark.
        answers[marker[1]] = blocks[:1] if last and not end else blocks
    problems = {}
    for name in ids:
        if seen[name] > 1:
            problems[name] = f"ID 중복: [{name}] {seen[name]}번"
        elif not answers.get(name):
            problems[name] = f"ID 누락: [{name}]"
    return {name: answers[name] for name in ids if name not in problems}, problems


def values_removed(before, after, duplicates):
    """How many of the repeated values the rewrite really prints fewer times."""
    import check_style as gate
    old, new = (Counter(gate.MEASUREMENT.findall(ASSET_TAG.sub("", text))) for text in (before, after))
    return sum(new[value] < old[value] for value in duplicates)


def rewrite_problem(before, after, faults, duplicates, droppable=(), printed=frozenset()):
    """Why a rewrite cannot replace its source, or None. Both sides are joined text.

    `printed` holds the numbers the section's tables already show: only those, and the
    repeated values the item names, may leave the sentence. Nothing new may enter it.
    """
    from check_numbers import fixed_names, printed_signature, printed_tokens, quantities
    from report_layout import leading_references

    def bare(text):
        return re.sub(r"[\W_]+", "", text)

    # Punctuation alone is no rewrite, except where the punctuation was the fault.
    if (bare(before) == bare(after) and stop_before_tags(before) == before
            and not any(kind == "절을 기호로 이음" for kind, _ in faults)):
        return "원문과 동일"
    show = lambda counter: "[" + ", ".join(f"{v}{u}" for v, u in counter.elements()) + "]"
    old, new = (Counter(printed_signature(ASSET_TAG.sub("", text))) for text in (before, after))
    added, dropped = new-old, old-new
    old, new = (Counter(printed_tokens(ASSET_TAG.sub("", text))) for text in (before, after))
    gone = list((old-new).elements())
    kept_only = list((old-new-Counter(spare_tokens(before, printed, duplicates))).elements())
    if added:
        return ("원문에 없는 수치 생성: " + show(added)
                + (f", 수치 누락: 덜어낼 수 없는 본문 수치 [{show_tokens(kept_only)}]" if kept_only else ""))
    plain = ASSET_TAG.sub("", after)
    if renamed := [name for name in dict.fromkeys(fixed_names(ASSET_TAG.sub("", before)))
                   if not re.search(re.escape(name).replace("\\ ", r"\s*")+r"(?!\d)", plain)]:
        return "이름·번호 훼손: " + ", ".join(renamed)
    if dropped and (kept_only or not gone):
        return "수치 누락: 덜어낼 수 없는 본문 수치 [" + (show_tokens(kept_only) if gone else show(dropped)) + "]"
    if silent := [name for name in caveats(before) if name not in caveats(after)]:
        return "단서 표현 삭제: " + ", ".join(silent) + " — 원문의 한계·단서 결론절을 마지막 문장에 유지하세요."
    if changed := changed_meaning(before, plain):
        return changed
    if step_tag_strayed(before, after):
        return ("[그림:step-2]는 A2 정상 개환 문장에 두세요. 가상 구조·약전 불순물 문장으로 옮기지 않습니다. "
                "가상 구조 문장에는 [그림:alternatives]만 붙이고, 개환 결합 변화는 그 앞에 별도 문장으로 쓰세요.")
    if duplicates and not faults and not values_removed(before, after, duplicates):
        return f"중복 값 {duplicates}를 덜어내지 않음"
    # The number audit shares a unit across 와/과, so a new pairing can change what it reads.
    reread = Counter(quantities(after)) - Counter(quantities(before))
    if reread:
        return f"수치 검증기가 단위를 다르게 읽음: {show(reread)} (단위가 다른 값을 와/과로 잇지 말 것)"
    from solar_edit import BASE_ALL, lost_anchors
    if lost := lost_anchors(ASSET_TAG.sub("", before), plain, duplicates):
        return "절의 핵심 앵커 소실: " + ", ".join(lost) + " — 문장을 나눠서라도 그대로 남기세요."
    if any(re.search(BASE_ALL, sentence) for sentence in raw_sentences(plain)) \
            and not any(re.search(BASE_ALL, sentence) for sentence in raw_sentences(before)):
        return "염기 pKa 문장에 '모두'를 쓰지 마세요 — 피리딘(5.17)은 구아이아콜보다 낮습니다. 유리한 염기와 불리한 염기를 나누어 쓰세요."
    import check_style as gate
    held, got = ({kind for s in raw_sentences(ASSET_TAG.sub("", text)) for kind, _ in gate.guard_faults(s)}
                 for text in (before, after))
    if got - held:
        return "금지 표현이 새로 생김: " + ", ".join(sorted(got - held))
    # A tag that opens the answer or a clause prints as a bare "그림 13" inside the sentence.
    if leading_references(after):
        return ("근거 기호 " + ", ".join(leading_references(after))
                + "가 문장 맨 앞이나 쉼표 바로 뒤에 있음 — 기호는 그것이 설명하는 문장의 끝(다. 뒤)에 두세요.")
    tags, kept = Counter(ASSET_TAG.findall(before)), Counter(ASSET_TAG.findall(after))
    if kept-tags or any(tag not in droppable for tag in tags-kept):
        return "근거 기호가 원문과 다름"
    if raw_sentences(before)[-1:] and re.search(r"다\.(?:\s*\[[^\]]+\])*$", before) \
            and not re.search(r"다\.(?:\s*\[[^\]]+\])*$", after):
        return "마지막 문장이 '다.'로 끝나지 않음"
    return None


def describe(faults):
    names = {"숫자 3개+": "여전히 숫자 3개 이상", "140자 초과": "여전히 140자 초과", "금지어": "여전히 금지어 사용",
             "절을 기호로 이음": "여전히 절을 기호로 이음"}
    return "위반이 줄지 않음: " + ", ".join(dict.fromkeys(names.get(kind, message) for kind, message in faults))


def accept_style_patch(content, items, answers, problems, table_numbers, captions):
    """Keep only rewrites that fix what was asked and print the same evidence.

    A value may leave a sentence only when a table of that section already prints it.

    Returns the patch for this round, the accepted items and the refusals with reasons.
    """
    from report_layout import asset_numbers
    numbers = asset_numbers(content)
    slots = dict(paragraph_slots(content))
    patch, accepted, refused = {}, [], []
    sentence_edits, removals = {}, {}
    for item in items:
        own = item["ids"]
        problem = next((problems[n] for n in own if n in problems), None)
        if problem:
            refused.append((item, problem))
            continue
        before = "\n".join(item["texts"])
        replies = [[stop_before_tags(block.strip()) for block in answers[n]] for n in own]
        after = "\n".join(text for blocks in replies for text in blocks)
        problem = rewrite_problem(before, after, item["faults"], item["duplicates"], item["droppable"],
                                  item_tables(content, item, table_numbers))
        # Paragraphs tied by an inversion move whole sentences, so only plain repairs are checked.
        if not problem and not any(kind == "인용 역전" for kind, _ in item["faults"]):
            if stray := stray_figures(before, after, captions):
                problem = "그림 기호가 다른 대상의 문장으로 옮겨감: " + " ".join(stray)
        if fragments := new_fragments(before, after):
            short = f"{MIN_SENTENCE_CHARS}자 미만 문장 {fragments}. {FRAGMENT_NOTE} {COMPARISON_NOTE}"
            problem = f"{problem}; {short}" if problem else short
        if (padded := PADDING_TAIL.findall(after)) and len(padded) > len(PADDING_TAIL.findall(before)):
            pad = f"상투적 늘림 표현 {padded[0]}. {PADDING_NOTE}"
            problem = f"{problem}; {pad}" if problem else pad
        if stubs := short_burst(before, after):
            stub = f"{MIN_SENTENCE_CHARS}–{SHORT_SENTENCE_CHARS-1}자 토막 문장 {len(stubs)}개. {STUB_NOTE}"
            problem = f"{problem}; {stub}" if problem else stub
        # Only what the item names may change: its neighbours stay as the manuscript has them.
        own = set(item["slots"])
        outside = [" ".join(patch[key]) if key in patch else value for key, value in slots.items() if key not in own]
        if item["kind"] == "문장":
            outside += [sentence for number, sentence in enumerate(raw_sentences(slots[item["slots"][0]]))
                        if number != item["index"]]
        if reach := neighbor_problem(before, after, outside):
            problem = f"{problem}; {reach}" if problem else reach
        removed = removals[item["ids"][0]] = values_removed(before, after, item["duplicates"])
        if item["kind"] == "문장":
            if not problem and ASSET_TAG.findall(before) != ASSET_TAG.findall(after):
                problem = "근거 기호의 순서가 원문과 다름"
            if not problem:
                left = [f for _, printed in printed_sentences(" ".join(after.split()), numbers) for f in sentence_faults(printed)]
                if left and len(left) >= len(item["faults"]):
                    problem = describe(left)
            if problem:
                refused.append((item, problem))
            else:
                sentence_edits.setdefault(item["slots"][0], []).append((item, raw_sentences(after)))
            continue
        # A whole paragraph, or several that are only right together.
        paragraphs = [[" ".join(blocks)] if key == "lead" or sentence_count(" ".join(blocks)) <= 5 else blocks
                      for key, blocks in zip(item["slots"], replies)]
        counts = [sentence_count(text) for blocks in paragraphs for text in blocks]
        if not problem and any(not fewest_sentences(key) <= sentence_count(text) <= 5
                               for key, blocks in zip(item["slots"], paragraphs) for text in blocks):
            problem = f"문단 문장 수 위반: {counts}"
        if not problem and any(hits > 1 for blocks in paragraphs for text in blocks
                               for hits in Counter(ASSET_TAG.findall(text)).values()):
            problem = "한 문단에 같은 근거 기호를 두 번 붙임"
        if not problem:
            trial = dict(zip(item["slots"], paragraphs))
            left = [f for key, blocks in trial.items() for text in blocks
                    for f in all_faults(text, numbers, fewest_sentences(key))]
            order = [("인용 역전", detail) for detail in inversions(patched(content, trial))]
            held = [f for key in item["slots"] for f in all_faults(slots[key], numbers, fewest_sentences(key))]
            held += [("인용 역전", detail) for detail in inversions(content)]
            if len(left+order) >= len(held)+removed:
                problem = describe(left+order)
        if problem:
            refused.append((item, problem))
        else:
            patch.update(trial)
            accepted.append(item)

    # Sentences go back to their own places; a paragraph that grew past five is cut again.
    for key, edits in sentence_edits.items():
        sentences = [[sentence] for sentence in raw_sentences(slots[key])]
        for item, rewritten in edits:
            sentences[item["index"]] = rewritten
        flat = [sentence for group in sentences for sentence in group]
        paragraphs = [" ".join(flat)] if key == "lead" else regroup(flat)
        problem = None
        if key == "lead" and len(flat) > 5:
            problem = f"도입부가 {len(flat)}문장이 됨 (5문장 이하)"
        else:
            left = [f for text in paragraphs for f in all_faults(text, numbers, fewest_sentences(key))]
            held = all_faults(slots[key], numbers, fewest_sentences(key))
            removed = sum(removals[item["ids"][0]] for item, _ in edits)
            if len(left) >= len(held)+removed:
                problem = describe(left)
        if problem:
            refused.extend((item, problem) for item, _ in edits)
        else:
            patch[key] = paragraphs
            accepted.extend(item for item, _ in edits)

    # A repeated value must still be printed once somewhere after the round, in text or table.
    import check_style as gate
    trial = patched(content, patch)
    printed = {value for _, text in paragraph_slots(trial) for value in gate.MEASUREMENT.findall(ASSET_TAG.sub("", text))}
    lost = [item for item in accepted
            if set(item["duplicates"]) - printed - {str(token[1]) for token in item_tables(content, item, table_numbers)}]
    undone = {key for item in lost for key in item["slots"]}
    for item in [item for item in accepted if undone & set(item["slots"])]:
        accepted.remove(item)
        refused.append((item, "중복 값이 문서 전체에서 사라져 되돌림"))
        for key in item["slots"]:
            patch.pop(key, None)
    return patch, accepted, refused


def slide_suspected(items, refused, problems):
    """Why a whole batch deserves a second request, or None."""
    if problems:
        return f"ID 누락·중복 {len(problems)}건"
    numeric = sum(reason.startswith(("원문에 없는 수치", "수치 누락")) for _, reason in refused)
    if len(items) >= 3 and numeric*2 > len(items):
        return f"수치 불일치 {numeric}/{len(items)}건"
    return None


def ask_batch(out, provider, content, batch, label, skill_text, table_numbers, captions,
              reasoning_effort, feedback):
    """Answers for one batch. Every try leaves its own receipt, and none of them ends the run."""
    tries = 0

    def ask(notes):
        nonlocal tries
        for _ in range(BLANK_TRIES):
            tries += 1
            prefix = f"{label}-try{tries}"
            request = style_fix_request(content, batch, skill_text, table_numbers, reasoning_effort, notes)
            try:
                complete_request(out, provider, prefix, request, digest(out/"solar-response.json"))
            except (URLError, TimeoutError, ConnectionError) as error:
                if isinstance(error, HTTPError) and error.code < 500 and error.code != 429:
                    raise
                print(f"  WARN: {prefix} 전송 실패 ({type(error).__name__})")
                continue
            receipt = load(out/(prefix+"-response.json"))
            if not is_blank(receipt):
                return receipt["content"]
            print(f"  WARN: {prefix} 빈 응답")
        return None

    ids = [name for item in batch for name in item["ids"]]
    raw = ask(feedback)
    if raw is None:
        print(f"  WARN: {label} {BLANK_TRIES}회 모두 응답이 없어 이 배치를 건너뜁니다.")
        return {}, {name: NO_ANSWER for name in ids}
    answers, problems = parse_answers(raw, ids)
    _, _, refused = accept_style_patch(content, batch, answers, problems, table_numbers, captions)
    if reason := slide_suspected(batch, refused, problems):
        print(f"  {label} 재요청: {reason}")
        raw = ask({**feedback, **{item_identity(item): why for item, why in refused}})
        if raw is not None:
            # Answers that already passed stay; only the refused ones take the second reply.
            again, missing = parse_answers(raw, ids)
            for item, _ in refused:
                for name in item["ids"]:
                    answers.pop(name, None)
                    problems.pop(name, None)
                    if name in again:
                        answers[name] = again[name]
                    else:
                        problems[name] = missing[name]
    return answers, problems


def style_state(out, docx_path, corrections=None):
    """(gate failures, paragraphs outside 3–5 sentences) of the report as typeset.

    Raises ValueError when the typeset numbers no longer match the evidence.
    """
    from docx import Document
    from check_numbers import audit_document
    from check_style import audit
    from report_layout import manuscript_paragraphs
    content, bundle, _ = saved_content(out, corrections)
    audit_document(Document(docx_path), bundle, manuscript_paragraphs(content))
    return len(audit(docx_path)["failures"]), length_faults(content)


def style_fix(out, reasoning_effort=REASONING_EFFORT, rounds=4, corrections=None, revisions_path=None):
    """Render, measure the style gate, and ask Solar to rewrite what fails — up to `rounds` times.

    Every round keeps the same call settings as the first draft. The stored replies are
    never edited: an accepted round is appended to style-fix.json, which the typesetter
    applies in order. A refusal goes back to the model with its reason. A round that breaks
    the number audit or does not beat the best state so far is undone and ends the loop, and
    a report that still fails the gate exits non-zero.
    """
    from check_numbers import table_numbers
    patch_path = out/"style-fix.json"
    receipt = verified_receipt(out, "solar")
    pages = render_saved(out, corrections=corrections, revisions_path=revisions_path)
    docx_path = out/(report_stem(load(out/"evidence-bundle.json"), out)+".docx")
    best = style_state(out, docx_path, corrections)
    print(f"style-fix 시작 전 위반 {best[0]}건 · 3–5문장 위반 {best[1]}건")
    feedback = {}
    for attempt in range(1, rounds+1):
        if best == (0, 0):
            return pages
        content, bundle, _ = saved_content(out, corrections)
        in_tables = table_numbers(bundle)
        captions = {key: figure["caption"] for key, figure in bundle["figures"].items()}
        items = style_items(content)
        if not items:
            print("조판된 보고서의 위반이 문단 단위로 매핑되지 않습니다. SKILL·스크립트에서 고칠 항목입니다.")
            break
        for item in items:
            if len(item["ids"]) > LARGE_GROUP:
                print(f"  WARN: 인용 역전 묶음이 {len(item['ids'])}문단으로 큽니다. 잘못 읽은 도표 번호가 없는지 확인하세요: "
                      + "; ".join(detail for kind, detail in item["faults"] if kind == "인용 역전")[:300])
        batches = style_batches(items)
        answers, problems = {}, {}
        for number, batch in enumerate(batches, 1):
            got, missing = ask_batch(out, receipt["provider"], content, batch, f"solar-style-fix-{attempt}-b{number}",
                                     SKILL.read_text(encoding="utf-8"), in_tables, captions,
                                     reasoning_effort, feedback)
            answers.update(got)
            problems.update(missing)
        patch, accepted, refused = accept_style_patch(content, items, answers, problems, in_tables, captions)
        same = sum(reason == "원문과 동일" for _, reason in refused)
        print(f"style-fix {attempt}회차 요청 {len(items)}건({len(batches)}배치) · 수락 {len(accepted)}건 · 거부 {len(refused)}건 (원문과 동일 {same}건)")
        for item, reason in refused:
            print(f"  거부: {' + '.join(item['slots'])} ({item['kind']}): {reason}")
        feedback = {item_identity(item): reason for item, reason in refused if reason != NO_ANSWER}
        if not patch:
            print("  적용할 교정이 없어 거부 사유를 다음 회차에 전달합니다.")
            continue
        previous = patch_path.read_text(encoding="utf-8") if patch_path.is_file() else None
        saved = load(patch_path) if previous else {"rounds": []}
        save(patch_path, {"note": "조판 단계에서만 적용하는 문체 교정. 저장된 Solar 응답은 그대로 둔다.",
                          "rounds": saved.get("rounds", [saved.get("paragraphs", {})]) + [patch]})
        try:
            pages = render_saved(out, corrections=corrections, revisions_path=revisions_path)
            state = style_state(out, docx_path, corrections)
            trouble = None if state < best else f"위반이 줄지 않음 ({best[0]} → {state[0]}건)"
        except ValueError as error:
            trouble = f"수치 검증 실패: {error}"
        if trouble:
            if previous is None:
                patch_path.unlink()
            else:
                patch_path.write_text(previous, encoding="utf-8", newline="\n")
            pages = render_saved(out, corrections=corrections, revisions_path=revisions_path)
            print(f"style-fix {attempt}회차 롤백: {trouble}")
            break
        best = state
        print(f"style-fix {attempt}회차 후 위반 {best[0]}건 · 3–5문장 위반 {best[1]}건")
    if best[0]:
        raise SystemExit(f"문체 게이트 위반 {best[0]}건이 남았습니다. "
                         "SKILL.md 또는 scripts/에서 고친 뒤 새 출력 폴더에서 다시 생성하세요.")
    return pages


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

    def typesetting_options(cmd):
        cmd.add_argument("--corrections", type=Path,
                         help="표기 교정 파일. 생략하면 --out 폴더의 corrections.json을 쓰고, 없으면 적용하지 않는다.")
        cmd.add_argument("--figure-revisions", type=Path,
                         help="개정 도판 기록. 생략하면 --out 폴더의 figure-revisions.json을 쓰고, 없으면 적용하지 않는다.")

    auto_cmd = sub.add_parser("auto", help="API 키로 새 폴더에서 solar→style-fix 클린 런 (키가 없으면 안내 후 종료)")
    auto_cmd.add_argument("--study", type=Path, default=REPO_ROOT / "results" / "methocarbamol",
                          help="연구 폴더 경로 (기본값: results/methocarbamol).")
    auto_cmd.add_argument("--out", type=Path, default=None,
                          help="출력 폴더 (생략 시 runs/auto_YYYYMMDD_HHMMSS 자동 생성, report/final 덮어쓰기 차단).")
    auto_cmd.add_argument("--provider", choices=SOLAR_PROVIDERS, default=None,
                          help="API 공급자 (생략 시 UPSTAGE_API_KEY 우선, 다음 AIMY_API_KEY 자동 감지).")
    auto_cmd.add_argument("--reasoning-effort", choices=REASONING_EFFORT_CHOICES, default=REASONING_EFFORT,
                          help="Reasoning effort level (default: max; use 'off' to omit).")
    auto_cmd.add_argument("--rounds", type=int, default=4, help="style-fix 최대 교정 왕복 수 (기본 4).")
    typesetting_options(auto_cmd)

    for mode in ("review","solar","evidence"):
        cmd = sub.add_parser(mode)
        cmd.add_argument("--study",type=Path,required=True)
        cmd.add_argument("--out",type=Path,required=True)
        if mode == "solar":
            cmd.add_argument("--provider", choices=SOLAR_PROVIDERS, default="upstage",
                             help="Service that issued the API key (default: upstage).")
            cmd.add_argument("--reasoning-effort", choices=REASONING_EFFORT_CHOICES, default=REASONING_EFFORT,
                             help="Reasoning effort level (default: max; use 'off' to omit).")
            typesetting_options(cmd)
    assemble_cmd = sub.add_parser("assemble", help="에이전트가 직접 쓴 원고를 조판·검증 (API 호출 없음)")
    assemble_cmd.add_argument("--out",type=Path,required=True, help="evidence 명령으로 만든 폴더.")
    assemble_cmd.add_argument("--manuscript",type=Path,required=True)
    assemble_cmd.add_argument("--author",required=True, help="원고를 실제로 쓴 모델 이름.")
    render_cmd = sub.add_parser("render", help="저장된 Solar 응답 재조판 (명시적으로 요청받았을 때만)")
    render_cmd.add_argument("--out",type=Path,required=True)
    typesetting_options(render_cmd)
    edit_cmd = sub.add_parser("edit")
    edit_cmd.add_argument("--out",type=Path,required=True)
    edit_cmd.add_argument("--reasoning-effort", choices=REASONING_EFFORT_CHOICES, default=REASONING_EFFORT,
                          help="Reasoning effort level (default: max; use 'off' to omit).")
    typesetting_options(edit_cmd)
    style_cmd = sub.add_parser("style-fix")
    style_cmd.add_argument("--out",type=Path,required=True)
    style_cmd.add_argument("--reasoning-effort", choices=REASONING_EFFORT_CHOICES, default=REASONING_EFFORT,
                           help="Reasoning effort level (default: max; use 'off' to omit).")
    style_cmd.add_argument("--rounds", type=int, default=4, help="최대 교정 왕복 수 (기본 4).")
    typesetting_options(style_cmd)
    sub.add_parser("comments").add_argument("docx",type=Path)
    args = p.parse_args()
    paths = {"corrections": getattr(args, "corrections", None),
             "revisions_path": getattr(args, "figure_revisions", None)}
    if args.mode == "auto":
        detected_provider, detected_key = resolve_auto_provider(args.provider)
        if not detected_provider:
            checked = SOLAR_PROVIDERS[args.provider][1] if args.provider else "UPSTAGE_API_KEY/AIMY_API_KEY"
            raise SystemExit(
                f"[auto] API 키({checked})가 설정되지 않았습니다. 저장된 원고는 재조판하지 않습니다.\n"
                "에이전트 직접 집필: SKILL.md 첫머리 (b)의 evidence → 원고 작성 → assemble 절차를 따르세요.\n"
                "기존 제출본 검증/재조판을 명시적으로 요청받은 경우에만 render를 사용하세요."
            )
        out = args.out if args.out is not None else fresh_auto_out()
        ensure_safe_auto_out(out)
        print(f"[auto] API 키({detected_key}) 감지 → {detected_provider} solar-pro4 클린 런 실행 "
              f"(solar → style-fix, 출력 폴더: {out})", flush=True)
        submit(args.study, out, detected_provider,
               reasoning_effort=args.reasoning_effort, **paths)
        print("Final PDF pages:", style_fix(out, reasoning_effort=args.reasoning_effort,
                                            rounds=args.rounds, **paths))
    elif args.mode == "evidence":
        ensure_safe_auto_out(args.out)
        bundle = prepare(args.study, args.out)
        request = solar_request(bundle, reasoning_effort="off")
        (args.out/"writing-brief.txt").write_text(request["messages"][1]["content"]+"\n", encoding="utf-8", newline="\n")
        print(f"근거 묶음과 집필 지시: {args.out/'evidence-bundle.json'}, {args.out/'writing-brief.txt'}")
    elif args.mode == "assemble":
        print("Final PDF pages:", assemble(args.out, args.manuscript, args.author))
    elif args.mode == "review":
        existing=args.out/"review.docx"
        if existing.exists() and comments(existing):
            raise SystemExit("The existing review contains Word comments. Select a new --out directory.")
        print("Review PDF pages:",review(prepare(args.study,args.out),args.out))
    elif args.mode == "solar":
        print("Final PDF pages:",submit(args.study, args.out, args.provider,
                                        reasoning_effort=args.reasoning_effort, **paths))
    elif args.mode == "render":
        print("Final PDF pages:",render_saved(args.out, **paths))
    elif args.mode == "edit":
        print("Edited PDF pages:",edit_saved(args.out, reasoning_effort=args.reasoning_effort, **paths))
    elif args.mode == "style-fix":
        print("Final PDF pages:",style_fix(args.out, reasoning_effort=args.reasoning_effort,
                                           rounds=args.rounds, **paths))
    else:
        print(json.dumps(comments(args.docx),ensure_ascii=False,indent=2))
