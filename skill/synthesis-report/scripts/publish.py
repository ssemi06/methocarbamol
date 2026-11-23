"""Prepare evidence, export a review sheet, or explicitly ask Solar Pro 4 to author a report."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from shutil import copyfile
from urllib.request import Request, urlopen
from zipfile import ZipFile
from xml.etree import ElementTree

from report_layout import render
from structure_figures import figures

SKILL = Path(__file__).resolve().parents[1] / "SKILL.md"
ENDPOINT = "https://api.upstage.ai/v1/chat/completions"
MODEL = "solar-pro4"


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
    bundle = {"target":target,"observations":index["observations"],"steps":index["steps"],
              "tables":index["tables"],"figures":figures(target,index,out/"figures"),
              "source_sha256":sources, "skill_sha256":digest(SKILL)}
    for key,asset in index.get("attachments",{}).items():
        if asset["path"] not in sources or not key.replace("-","").isalnum():
            raise ValueError("Invalid attachment reference")
        rel="figures/"+key+".png"
        copyfile(study/asset["path"],out/rel)
        bundle["figures"][key]={"file":rel,"caption":asset["caption"]}
    for asset in bundle["figures"].values():
        asset["sha256"]=digest(out/asset["file"])
    save(out/"evidence-bundle.json",bundle)
    return bundle


def review(bundle,out):
    sections = []
    for obs in bundle["observations"]:
        heading=obs["heading"]
        if heading=="표적과 문헌 근거":
            assets=["structures"]
        elif heading=="어느 결합이 생기는가":
            assets=[k for k in bundle["figures"] if k.startswith(("step-","tree-"))]
            if "alternatives" in bundle["figures"]:
                assets.append("alternatives")
        elif heading=="어느 O–H에서 수소가 더 쉽게 떨어지는가":
            assets=[k for k in bundle["figures"] if k.startswith("pka-")]
        else:
            assets=obs.get("figure_keys",[])
        sections.append({"heading":obs["heading"], "paragraphs":obs["findings"], "figures":assets,
                         "tables":obs.get("tables",[])})
    target = bundle["target"]
    content = {"title":target.get("review_title", target["name"]+" 합성 예측 실행자료"),
               "lead":"Word 메모용 검토본 · "+target.get("review_lead", "원본 출력에서 정리한 구조와 수치."),
               "sections":sections}
    return render(content,bundle,out,"실행자료 자동 조판","review")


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
    for key in ["figures","tables"]:
        referenced = [item for part in sections for item in part[key]]
        if sorted(referenced) != sorted(bundle[key]):
            raise ValueError(f"Use each available {key} ID once: {list(bundle[key])}")


def submit(study,out):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Use a new output directory for each final report.")
    token = os.environ.get("UPSTAGE_API_KEY")
    if not token:
        raise SystemExit("UPSTAGE_API_KEY is required for this explicitly requested Solar run.")
    bundle = prepare(study,out)
    instructions = SKILL.read_text(encoding="utf-8")
    shape = {"title":"...","lead":"...","sections":[{"heading":"...","paragraphs":["..."],"figures":[],"tables":[]}]}
    request = {"model":MODEL,"messages":[{"role":"system","content":instructions},
                  {"role":"user","content":"아래 실행 근거로 최종 한국어 보고서를 작성하세요. JSON 객체 하나만 반환하세요. "
                   "모든 표와 그림 ID를 각각 한 번 배치하세요. 표와 그림은 조판기가 원자료로 삽입합니다. "
                   "서식 예시 " + json.dumps(shape,ensure_ascii=False) + "\n근거 " + json.dumps(bundle,ensure_ascii=False)}],
               "temperature":0}
    save(out/"solar-request.json",request)
    http = Request(ENDPOINT,data=json.dumps(request).encode(),headers={
        "Authorization":"Bearer "+token,"Content-Type":"application/json"})
    with urlopen(http,timeout=300) as stream:
        response = json.load(stream)
    choice = response["choices"][0]
    # Store visible answer and provenance. Authentication and internal reasoning stay outside artifacts.
    receipt = {"model":response["model"],"requested_model":MODEL,"id":response["id"],
               "finish_reason":choice["finish_reason"],"usage":response.get("usage",{}),
               "content":choice["message"]["content"],"request_sha256":digest(out/"solar-request.json"),
               "evidence_sha256":digest(out/"evidence-bundle.json")}
    save(out/"solar-response.json",receipt)
    return render_saved(out)


def render_saved(out):
    receipt = load(out/"solar-response.json")
    if (receipt["model"] != MODEL and not receipt["model"].startswith(MODEL+"-")) or receipt["finish_reason"]!="stop":
        raise ValueError("Response is incomplete or was produced by a different model.")
    if receipt["request_sha256"] != digest(out/"solar-request.json"):
        raise ValueError("Request digest mismatch.")
    if receipt["evidence_sha256"] != digest(out/"evidence-bundle.json"):
        raise ValueError("Evidence bundle digest mismatch.")
    body = receipt["content"].strip()
    if body.startswith("```") and body.endswith("```"):
        body = body.split("\n",1)[1].rsplit("```",1)[0]
    content = json.loads(body)
    bundle = load(out/"evidence-bundle.json")
    for asset in bundle["figures"].values():
        if asset["sha256"] != digest(out/asset["file"]):
            raise ValueError("Figure digest mismatch: "+asset["file"])
    check_report(content,bundle)
    return render(content,bundle,out,receipt["model"],"report")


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
    sub.add_parser("render").add_argument("--out",type=Path,required=True)
    sub.add_parser("comments").add_argument("docx",type=Path)
    args = p.parse_args()
    if args.mode == "review":
        existing=args.out/"review.docx"
        if existing.exists() and comments(existing):
            raise SystemExit("The existing review contains Word comments. Select a new --out directory.")
        print("Review PDF pages:",review(prepare(args.study,args.out),args.out))
    elif args.mode == "solar":
        print("Final PDF pages:",submit(args.study,args.out))
    elif args.mode == "render":
        print("Final PDF pages:",render_saved(args.out))
    else:
        print(json.dumps(comments(args.docx),ensure_ascii=False,indent=2))
