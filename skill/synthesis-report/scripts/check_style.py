"""Audit the built .docx against the skill's prose gates: sentence breath, numbers per
sentence, clause joining, repeated asset citations and repeated unique measurements.

The report is never edited by hand, so a failure here is fixed in SKILL.md or in the
scripts that build the sentences, and the report is regenerated.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import docx

from report_text import typography_problems

# Hard ceilings. The recommended band lives in SKILL.md; only the ceilings fail a build.
MAX_SENTENCE_CHARS = 140
MAX_NUMBERS_PER_SENTENCE = 2
MAX_SAME_ASSET_PER_PARAGRAPH = 1
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# A number that carries a measurement, not a label: two or more decimals, or a unit.
MEASUREMENT = re.compile(r"\d+\.\d{2,}")
CLAUSE_JOIN = re.compile(r";|\s[—–]\s|\s-\s")
# A plate label starts a word: "화살표 26596" and "대표 1" only end in the same letter.
# A range (표 14–15) is one pointer, so its last number goes with it.
ASSET = re.compile(r"(?<![가-힣A-Za-z0-9])(?:그림|표)\s*\d+(?:[–-]\d+(?![\d.]))?")
# Step, atom and model labels (A1, R5, O14, C7, PM6, Pro 4) name a thing; they are not
# values the reader has to hold in mind, so they do not count against the sentence.
LABEL = re.compile(r"[A-Za-zβα][A-Za-z]*\d+(?:[/-][A-Za-z]?\d+)*")
# Position numbers inside a compound name (3-알릴옥시프로판-1,2-다이올) are part of the name.
LOCANT = re.compile(r"(?<![0-9A-Za-z.,])\d{1,2}(?:,\d{1,2})*(?=-[가-힣A-Za-z(])")
# A software version names a release: X.Y.Z anywhere, X.Y only right after a software name.
# Measurements have one point, so neither form takes a value away from the count.
VERSION = re.compile(
    r"(?<![\d.])\d+\.\d+\.\d+(?!\.?\d)"
    r"|(?<![A-Za-z])(?:Python|PyTorch|TensorFlow|NumPy|CUDA|Node\.js)\s*\d+\.\d+(?!\.?\d)")
# Wording that points at a document the reader does not have, or judges a template instead
# of naming what it fails to explain (SKILL 3.3).
BANNED = ("기존 제출 Word 본문", "비현실 템플릿")
# SKILL 3.2: wording of the writing instructions that must not reach the report.
PROMPT_LEAK = re.compile(
    r"한 문장으로\s*(?:잇|쓴|쓰|맺|요약|정리|밝|결론)|(?:작성|집필|편집)\s*(?:지침|지시|규칙)"
    r"|(?:하세요|쓰세요|마세요|넣으세요|두세요|밝히세요)|설명해야 하며|구분해 적어야"
    r"|앞서 지시|지시한 대로|이 절에서는|필수 문장|본문에 (?:쓰지|옮기지) (?:않는다|말)")
# SKILL 3.2: raw field names of the source files.
RAW_FIELD = re.compile(
    r"(?<![A-Za-z0-9_])(?:(?:in_stock|is_leaf)(?![A-Za-z0-9_])"
    r"|[A-Za-z]+(?:_[A-Za-z0-9]+)+\s*=\s*(?:true|false)(?![A-Za-z]))", re.IGNORECASE)
# SKILL 4.2 checkpoint 4: harness manuscripts are not ranked by length.
HARNESS_RANK = re.compile(r"가장\s*(?:긴|짧은)\s*(?:(?:두|세|네|\d+)\s*)?(?:편|원고)")
# SKILL 4.2 checkpoint 2: a pKa difference means nothing once pyridine's own value (5.17) is gone.
PKA_GAP = r"(?<![\d.])\d+\.\d+\s*(?:단위\s*)?(?:(?:만큼|가량|정도)\s*)?(?:더\s*)?(?:낮|작)"
PKA_SHORTHAND = re.compile(
    r"^(?!.*(?<![\d.])5\.17(?!\d))(?:(?=.*(?:피리딘|피리디늄)).*" + PKA_GAP
    + r"|.*(?<![\d.])4\.8\s*(?:단위\s*)?(?:(?:만큼|가량|정도)\s*)?(?:더\s*)?(?:낮|작))")
# "모두 달랐다" about the hashes cannot stand beside a sentence that calls that very difference
# unconfirmed. Saying that only its cause is unconfirmed is the wording the harness section needs.
ALL_DIFFERED = re.compile(r"모두\s*(?:서로\s*)?(?:달랐|다르|다른|달라)")
DIFFERENCE_UNCONFIRMED = re.compile(
    r"^(?!.*(?:원인|이유|왜|까닭))(?=.*(?:해시|시스템 지침)).*확인(?:되지|하지)\s*(?:않|못)")
ASSET_CITATION = re.compile(r"(?<![가-힣A-Za-z0-9])(그림|표)\s*(\d+)")
CAPTION_LABEL = re.compile(r"(그림|표) \d+\.")
# SKILL 3.3: a plate of a cited paper or patent carries its author or patent number right in
# front ("Nemala 그림 2", "Zhang 등의 표 3", "US4390732A의 표 1"). It is not a plate of this
# report. Tool names look like surnames, so they are named here and stay under the rule.
TOOL_NAMES = r"(?!(?:Parrot|Solar|Feynman|Visualizer|Studio|Discovery|Critic|Suite|Python|Word)\b)"
LITERATURE = re.compile(
    r"(?<![A-Za-z0-9-])(?:"
    r"[A-Z][a-z]+(?:-[A-Z][a-z]+)?\s*(?:등|et al\.)(?:\s*\(\d{4}\))?의?"
    r"|"+TOOL_NAMES+r"[A-Z][a-z]{2,}(?:-[A-Z][a-z]+)?(?:\s*\(\d{4}\))?의?"
    r"|(?:US|EP|WO|CN|KR|JP|DE|GB)[ -]?\d[\d,/-]{4,}(?:\s?[A-Z]\d?)?의?"
    r")\s*(?:그림|표)\s*\d+")


def internal_text(text):
    """The text without plates that belong to a cited paper or patent."""
    return LITERATURE.sub(" ", text)


def leak_faults(text):
    """Leaked instructions and raw field names; these hold for captions and cells too."""
    faults = []
    if found := PROMPT_LEAK.search(text):
        faults.append(("지시문 누수", f"작성 지시문 누수 '{found[0]}'"))
    if found := RAW_FIELD.search(text):
        faults.append(("원시 필드명", f"원시 필드명 '{found[0]}' 노출 (풀어 쓸 것)"))
    return faults


# A summary that stops at "R5와 β 도입은 같은 템플릿을 쓴다." never says what that changes.
BARE_TEMPLATE = re.compile(r"^R5[^,.]*β[^,.]*같은 템플릿을 (?:쓴|사용한)다\.")


def guard_faults(sentence):
    """Wording one body sentence may never carry; style-fix asks for these to be rewritten."""
    faults = leak_faults(sentence)
    if HARNESS_RANK.search(sentence):
        faults.append(("하네스 순위", "하네스 원고 길이 순위 서술 (최솟값·최댓값 범위만 쓸 것)"))
    if PKA_SHORTHAND.search(sentence):
        faults.append(("pKa 기준값 누락", "피리디늄 pKa 5.17 없이 차이값만 씀"))
    if BARE_TEMPLATE.search(sentence):
        faults.append(("급종결", "같은 템플릿이라는 사실만 쓰고 끝남 (두 단계가 서로 독립 근거가 아니라는 뜻까지 이어 쓸 것)"))
    return faults


def contradictions(sentences):
    """Sentences that deny the difference another sentence of the report states."""
    if not any(ALL_DIFFERED.search(s) and re.search(r"해시|시스템 지침", s) for s in sentences):
        return []
    return [{"type": "앞뒤 모순", "detail": "'모두 달랐다'고 쓴 차이를 확인되지 않았다고 서술",
             "text": s[:70]} for s in sentences if DIFFERENCE_UNCONFIRMED.search(s)]


def body_paragraphs(document):
    return [p.text.strip() for p in document.paragraphs
            if p.text.strip() and p.style.name not in ("Caption", "Title")
            and not p.style.name.startswith("Heading")]


def split_sentences(paragraph):
    # Korean declarative sentences close with 다. ; keep a trailing reference in the sentence.
    parts = re.split(r"(?<=다\.)\s+", paragraph)
    return [part.strip() for part in parts if part.strip()]


# A ratio (43/50) and a range (20-30 °C, 3.41–4.06) are each one quantity for the
# reader, so they count once.
COMPOUND = re.compile(r"\d+(?:[.,]\d+)*\s*(?:/|[–~]|\s-\s|\s?이상\s)\s*\d+(?:[.,]\d+)*")


# A rank, a step, a class or a numbered item names something; it does not report a value.
# Counts and measurements (30건, 4.97 Å) stay numbers.
IDENTIFIER = re.compile(r"(?:(?:형태|템플릿|실시예|시드|회차)\s?\d+(?:[.,]\d+)*|\d+\s?(?:순위|단계|차(?![이원례])|회차))")


def count_numbers(sentence):
    # A figure or table reference is a pointer, not a reported value.
    text = LOCANT.sub("", LABEL.sub("", VERSION.sub("", ASSET.sub("", sentence))))
    text = IDENTIFIER.sub(" ", text)
    # Count the substitutions themselves: a marker letter would also match names such as QUARC.
    text, compounds = COMPOUND.subn(" ", text)
    return len(NUMBER.findall(text)) + compounds


def body_blocks(document):
    """Body paragraphs, captions and table cells, each with the kind of text it is."""
    blocks = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = paragraph.style.name
        kind = "caption" if style == "Caption" else "heading" if style.startswith("Heading") or style == "Title" else "body"
        blocks.append((kind, text))
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    blocks.append(("table", cell.text.strip()))
    return blocks


def plate_totals(document):
    """How many figures and tables the report prints, counted from their captions."""
    labels = (CAPTION_LABEL.match(p.text.strip()) for p in document.paragraphs if p.style.name == "Caption")
    return Counter(label[1] for label in labels if label)


def cited_plates(text, totals):
    """(kind, number) of this report's own plates; a number past the last plate is not one."""
    return [(kind, int(number)) for kind, number in ASSET_CITATION.findall(internal_text(text))
            if 1 <= int(number) <= totals[kind]]


def citation_order(paragraphs, totals):
    """First mention of each plate, in reading order: the numbers must not go backwards."""
    problems, first = [], {}
    for text in paragraphs:
        for kind, number in cited_plates(text, totals):
            seen = first.setdefault(kind, [])
            if number in seen:
                continue
            if seen and number < max(seen):
                problems.append({"type": "인용 번호 역전",
                                 "detail": f"{kind} {number}를 {kind} {max(seen)} 뒤에 처음 인용",
                                 "text": text[:70]})
            seen.append(number)
    return problems


def audit(path):
    document = docx.Document(path)
    paragraphs, totals = body_paragraphs(document), plate_totals(document)
    failures, sentences = [], []
    def fail(kind, detail, text):
        failures.append({"type": kind, "detail": detail, "text": text[:70]})
    for paragraph in paragraphs:
        assets = Counter(f"{kind} {number}" for kind, number in cited_plates(paragraph, totals))
        for asset, hits in assets.items():
            if hits > MAX_SAME_ASSET_PER_PARAGRAPH:
                fail("반복 인용", f"한 문단에서 {asset}을 {hits}회 인용", paragraph)
        for sentence in split_sentences(paragraph):
            sentences.append(sentence)
            if len(sentence) > MAX_SENTENCE_CHARS:
                fail("140자 초과", f"{len(sentence)}자 문장", sentence)
            if count_numbers(sentence) > MAX_NUMBERS_PER_SENTENCE:
                fail("숫자 3개+", f"숫자 {count_numbers(sentence)}개 문장", sentence)
            if CLAUSE_JOIN.search(sentence):
                fail("절을 기호로 이음", "절을 기호로 이음", sentence)
            for word in BANNED:
                if word in sentence:
                    fail("금지어", f"금지어 '{word}'", sentence)
            for guard, detail in guard_faults(sentence):
                fail(guard, detail, sentence)
    repeated = Counter(value for sentence in sentences for value in set(MEASUREMENT.findall(sentence)))
    for value, hits in sorted(repeated.items()):
        if hits > 1:
            fail("고유 측정치 중복", f"고유 측정치 {value}를 본문에서 {hits}회 출력", value)
    # Printing rules hold for the whole report, not only for the sentences.
    for kind, text in body_blocks(document):
        for problem in typography_problems(text):
            fail("표기", f"{problem} ({kind})", text)
        if kind != "body":
            for guard, detail in leak_faults(text):
                fail(guard, f"{detail} ({kind})", text)
    captions = [text for kind, text in body_blocks(document) if kind == "caption"]
    failures.extend(contradictions(sentences + captions))
    failures.extend(citation_order(paragraphs, totals))
    lengths = sorted(len(sentence) for sentence in sentences)
    median = lengths[len(lengths)//2] if lengths else 0
    summary = {"paragraphs": len(paragraphs), "sentences": len(sentences),
               "median_chars": median, "max_chars": lengths[-1] if lengths else 0,
               "failures": failures}
    return summary


def report(summary):
    failures = summary["failures"]
    print(f"본문 문단 {summary['paragraphs']}개 · 문장 {summary['sentences']}개 · "
          f"길이 중앙값 {summary['median_chars']}자 · 최대 {summary['max_chars']}자")
    if failures:
        print(f"문체 게이트 위반 {len(failures)}건")
        for item in failures[:40]:
            print(f"  - {item['detail']}: {item['text']}…")
        if len(failures) > 40:
            print(f"  … 외 {len(failures)-40}건")
    else:
        print("문체 게이트 위반 0건")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docx", type=Path, required=True)
    parser.add_argument("--max-failures", type=int, default=0,
                        help="허용할 위반 수. 기본 0이며, 밴드를 조정하는 중에만 올린다.")
    parser.add_argument("--json", action="store_true", help="집계와 위반 목록을 JSON으로 출력한다.")
    args = parser.parse_args()
    result = audit(args.docx)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        report(result)
    raise SystemExit(1 if len(result["failures"]) > args.max_failures else 0)
