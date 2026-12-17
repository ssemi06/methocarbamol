"""Check report measurements and table cells against the evidence for this run."""
import argparse
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
import json
from pathlib import Path
import re

from docx import Document
from docx.table import Table


NUMBER = r"[+−-]?\d+(?:\.\d+)?"
UNIT = r"%\s*p|%|°\s*C|Å|Da|kcal/mol|K|건|개|쌍|회|단계|턴"
TOKEN = re.compile(rf"(?<![0-9A-Za-z_.+−-])({NUMBER})(?!\d|\.\d)(?:\s*({UNIT})(?![A-Za-z]))?")
RANGE = re.compile(rf"({NUMBER})\s*[–~]\s*({NUMBER})\s*({UNIT})(?![A-Za-z])")
# Measured values joined by 와/과/및/· share the unit printed once after the last one:
# "가운데는 3.82와 3.81 Å다". Every value is still checked against the evidence.
JOINED = rf"(?<![0-9A-Za-z_.])({NUMBER}(?:\s*(?:와|과|및|·)\s*{NUMBER})+)\s*({{unit}})(?![A-Za-z])"
PAIR = re.compile(JOINED.format(unit=UNIT))
# A bracketed range right after a measured value carries that value's unit:
# "중앙값은 4.96 Å(범위 3.62–5.00)". Both ends are still checked against the evidence.
BRACKET_RANGE = re.compile(rf"({NUMBER})\s*({UNIT})(?![A-Za-z])\s*[(（]\s*([^()（）0-9]{{0,8}})({NUMBER})\s*[–~]\s*({NUMBER})\s*[)）]")
HEADER_UNIT = re.compile(rf"\(({UNIT})\)")
# A heading can name the counting word itself instead of putting a unit in brackets.
# The manuscript then writes the same figure with that unit ("2회차"), so the cells
# under such a column belong in the evidence bank with the unit the heading names.
HEADER_WORDS = {"회차": "회", "단계": "단계", "건수": "건", "개수": "개", "쌍수": "쌍", "턴": "턴"}
CAPTION = re.compile(r"표 \d+\. (.+)")


def cell_text(value):
    """A cell whose items are split by line breaks keeps a visible separator.

    Word and the PDF both print the break, but extracted text joins the lines: without a
    separator two items read as one word. The typesetter and this audit share the rule so
    the printed cell still matches the evidence it came from.
    """
    lines = str(value).split("\n")
    return "\n· ".join(lines) if len(lines) > 1 else lines[0]


def share_unit(text, pattern=PAIR):
    """Print the shared unit after every joined value. A pH has no unit to share."""
    def spread(match):
        if re.search(rf"pH\s*(?:{NUMBER}\s*[–~]\s*)?$", text[:match.start()]):
            return match[0]
        return " / ".join(f"{value} {match[2]}" for value in re.findall(NUMBER, match[1]))
    return pattern.sub(spread, text)


def quantities(text):
    text = re.sub(r"https?://\S+|\[(?:표|그림):[^\]]+\]", " ", str(text))
    text = re.sub(r"(?<=\d),(?=\d{3}(?:,|[^\d]|$))", "", text)
    text = BRACKET_RANGE.sub(lambda m: f"{m[1]} {m[2]} ({m[3]}{m[4]} {m[2]} – {m[5]} {m[2]})", text)
    text = RANGE.sub(lambda m: f"{m[1]} {m[3]} / {m[2]} {m[3]}", text)
    text = share_unit(text)
    for match in TOKEN.finditer(text):
        value, unit = match.groups()
        if unit or "." in value:
            if unit in ("건", "개") and re.search(r"쌍(?:은|는|이|가)\s*$",text[:match.start()]):
                unit = "쌍"
            yield Decimal(value.replace("−", "-")), (unit or "").replace(" ", "")


def quantity_cell(value, column):
    unit = HEADER_UNIT.search(column)
    label = unit[1] if unit else HEADER_WORDS.get(str(column).strip())
    parts = str(value).split("/")
    if label and all(part.strip() in ("—", "") or
                     re.fullmatch(rf"{NUMBER}(?:\s*[–~]\s*{NUMBER})?", part.strip()) for part in parts):
        for part in parts:
            if part.strip() not in ("—", ""):
                yield from quantities(f"{part.strip()} {label}")
    else:
        yield from quantities(str(value))


def numeric_evidence(bundle):
    bank = defaultdict(set)

    def include(text):
        for value, unit in quantities(text):
            bank[unit].add(value)

    for item in bundle.get("observations", []):
        for text in item["findings"]:
            include(text)
            # Grant and application archives are separate files. The evidence can list
            # each recovered control separately while the manuscript gives their total.
            controls = re.search(r"등록·출원에서 알려진 양성 대조는 각각 (\d+)건·(\d+)건 회수", text)
            if controls:
                bank["건"].add(sum(Decimal(n) for n in controls.groups()))
    for ref in bundle["target"].get("references", []):
        include(ref.get("finding", ""))
    include(bundle["target"].get("review_lead", ""))
    for figure in bundle["figures"].values():
        include(figure["caption"])
    for table in bundle["tables"].values():
        include(table["title"])
        for row in table["rows"]:
            for value, column in zip(row, table["columns"], strict=True):
                for amount, unit in quantity_cell(value, column):
                    bank[unit].add(amount)
    return bank


def supported(value, candidates):
    if value in candidates:
        return True
    precision = Decimal(1).scaleb(value.as_tuple().exponent)
    return any(c.quantize(precision, rounding=rounding) == value
               for c in candidates for rounding in (ROUND_HALF_EVEN, ROUND_HALF_UP))


MODEL_PERCENT = re.compile(r"(Yield-BERT|DRFP)(?: 회귀)?\s+("+NUMBER+r")\s*%(?!\s*p)")
PRINTED_UNIT = rf"{UNIT}|위|순위|차|M"
PRINTED_NUMBER = re.compile(rf"({NUMBER})(?:\s*({PRINTED_UNIT})(?![A-Za-z]))?")
PRINTED_PAIR = re.compile(JOINED.format(unit=PRINTED_UNIT))
# One reading of a printed number: a ratio, a value with its unit, or digits inside a name.
PRINTED_TOKEN = re.compile(
    r"(?<![0-9A-Za-z.,])(?P<locant>\d{1,2}(?:,\d{1,2})*)(?=-[가-힣A-Za-z])|"
    r"(?<![0-9A-Za-z_.])(?P<ratio>\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?)(?![0-9]|\.\d)"
    rf"|(?<![0-9A-Za-z_.])(?P<value>{NUMBER})(?!\d|\.\d)(?:\s*(?P<unit>{PRINTED_UNIT})(?![A-Za-z]))?"
    r"|(?P<name>\d+(?:\.\d+)*)")


def printed_signature(text):
    # Include integers inside atom labels, ranks, formulae and denominators.
    return [(Decimal(value.replace("−", "-")), unit.replace(" ", ""))
            for value, unit in PRINTED_NUMBER.findall(share_unit(text, PRINTED_PAIR))]


def printed_tokens(text):
    """Printed numbers as (kind, value, unit), so a 14 in "14/26" is not the 14 in "14건"."""
    text = re.sub(r"(?<=\d),(?=\d{3}(?:,|[^\d]|$))", "", str(text))
    text = RANGE.sub(lambda m: f"{m[1]} {m[3]} / {m[2]} {m[3]}", text)
    # The hyphen in "프로판-1,2-다이올" joins a name; it is not a minus sign.
    text = re.sub(r"(?<=[가-힣A-Za-z])-(?=\d{1,2}(?:,\d{1,2})*-[가-힣A-Za-z])", " ", text)
    tokens = []
    for match in PRINTED_TOKEN.finditer(share_unit(text, PRINTED_PAIR)):
        if match["ratio"]:
            tokens.append(("ratio", re.sub(r"\s", "", match["ratio"]), ""))
        elif match["value"]:
            tokens.append(("value", Decimal(match["value"].replace("−", "-")), (match["unit"] or "").replace(" ", "")))
        else:
            tokens.append(("name", match["name"] or match["locant"], ""))
    return tokens


# Names that happen to hold digits: compound names, plates and examples of a cited source,
# registry and template numbers, atom and step labels, version numbers.
FIXED_NAME = re.compile(
    r"(?<![0-9A-Za-z.,])\d{1,2}(?:,\d{1,2})*-[가-힣A-Za-z]+(?:-\d{1,2}(?:,\d{1,2})*-[가-힣A-Za-z]{2})*"
    r"|(?<![가-힣A-Za-z0-9])(?:표|그림)\s*\d+|(?:실시예|CID)\s*\d+|(?<=템플릿 )\d+"
    r"|(?<![A-Za-z0-9])[A-Za-zβα][A-Za-z]*\d+[A-Za-z]?(?![A-Za-z0-9])|\d+(?:\.\d+){2,}")
COUNT_UNITS = ("건", "개", "회", "쌍", "위", "순위", "차", "단계", "턴")
STATISTIC = re.compile(r"McNemar|검정|(?<![A-Za-z])p\s*(?:값|[=<>])")


def fixed_names(text):
    """The names a rewrite has to repeat letter for letter. A single-locant name is compared
    by its first two letters, because the particle after it may change."""
    found = [re.sub(r"\s+", " ", match.group()) for match in FIXED_NAME.finditer(text)]
    return [re.sub(r"^([\d,]+-[가-힣A-Za-z]{2})[가-힣A-Za-z]*$", r"\1", name) for name in found]


def may_leave(token):
    """Whether a number is a measurement a table can stand in for.

    A bare integer is an identifier or a locant, and a single-digit count is too common to
    tell one fact from another ("1건"), so neither is recognised by its value.
    """
    kind, value, unit = token
    if kind != "value":
        return kind == "ratio"
    whole = value.as_tuple().exponent >= 0
    return not (whole and not unit or whole and unit in COUNT_UNITS and abs(value) < 10)


def table_numbers(bundle):
    """The numbers each evidence table prints in its cells and the prose may leave to it."""
    printed = {}
    for key, table in bundle["tables"].items():
        found = printed[key] = set()
        for row in table["rows"]:
            for value, column in zip(row, table["columns"], strict=True):
                found.update(token for token in printed_tokens(value) if token[0] != "name")
                found.update(("value", amount, unit) for amount, unit in quantity_cell(value, column))
        # A decimal is specific enough to recognise where the sentence left its unit out.
        found.update(("value", amount, "") for kind, amount, _ in list(found)
                     if kind == "value" and amount.as_tuple().exponent < 0)
        found.intersection_update([token for token in found if may_leave(token)])
    return printed


def role_evidence(bundle):
    models = defaultdict(set)
    for item in bundle.get("observations", []):
        for line in item["findings"]:
            for name, number in MODEL_PERCENT.findall(line):
                models[name].add(Decimal(number))
    for table in bundle["tables"].values():
        for j, heading in enumerate(table["columns"]):
            if "(%)" not in heading:
                continue
            for name in ("Yield-BERT", "DRFP"):
                if name in heading:
                    models[name].update(Decimal(str(r[j])) for r in table["rows"]
                                        if re.fullmatch(NUMBER, str(r[j])))
    for row in bundle["tables"].get("yields", {}).get("rows", []):
        if row[1] in ("Yield-BERT", "DRFP") and re.fullmatch(NUMBER+"%", str(row[2])):
            models[row[1]].add(Decimal(row[2][:-1]))
    groups = {int(row[1]): Decimal(row[2]) for row in bundle["tables"].get("drfp-test-mae", {}).get("rows", [])
              if str(row[1]).isdigit() and re.fullmatch(NUMBER, str(row[2]))}
    return models, groups


def audit_document(document, bundle, approved_paragraphs=None):
    bank = numeric_evidence(bundle)
    models, groups = role_evidence(bundle)
    prose = []
    expected = {t["title"]: t for t in bundle["tables"].values()}
    seen = set()
    checks = {"prose_values": 0, "table_cells": 0}
    problems = []
    title = None
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            if title not in expected or title in seen:
                problems.append(f"근거를 찾지 못했거나 중복된 표: {title}")
                title = None
                continue
            seen.add(title)
            table = expected[title]
            rows = [table["columns"], *table["rows"]]
            if len(rows) != len(block.rows):
                problems.append(f"{title}: 행 수 불일치")
            for i, (actual, source) in enumerate(zip(block.rows, rows), 1):
                if len(actual.cells) != len(source):
                    problems.append(f"{title}: {i}행 열 수 불일치")
                for j, (cell, value) in enumerate(zip(actual.cells, source), 1):
                    checks["table_cells"] += 1
                    if cell.text != cell_text(value):
                        problems.append(f"{title} {i}행 {j}열: {cell.text!r} / 근거 {value!r}")
            title = None
        elif match := CAPTION.fullmatch(block.text.strip()):
            title = match[1]
        elif block.style.name == "Normal" and block.text.strip():
            prose.append(block.text)
            for name, number in MODEL_PERCENT.findall(block.text):
                if models[name] and not supported(Decimal(number), models[name]):
                    problems.append(f"모델별 수율 {name} {number}%")
            for count, value in re.findall(r"(\d+)건의 MAE는\s*("+NUMBER+r")\s*%\s*p", block.text):
                if int(count) in groups and not supported(Decimal(value), {groups[int(count)]}):
                    problems.append(f"시험 집단의 MAE 불일치: {count}건 {value}%p")
            for value, unit in quantities(block.text):
                checks["prose_values"] += 1
                if not supported(value, bank[unit]):
                    problems.append(f"본문 수치 {value} {unit}: {block.text[:95]}")
    problems.extend(f"빠진 표: {name}" for name in sorted(set(expected) - seen))
    if approved_paragraphs is not None:
        if len(approved_paragraphs) != len(prose):
            problems.append("Solar 원고와 본문 문단 수 불일치")
        for i, (source, written) in enumerate(zip(approved_paragraphs, prose), 1):
            if printed_signature(source) != printed_signature(written):
                problems.append(f"Solar 원고의 수치·단위와 다른 본문 {i}번째 문단")
    if problems:
        raise ValueError(f"보고서 근거 불일치 {len(problems)}건\n" + "\n".join(problems))
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docx", required=True, type=Path)
    parser.add_argument("--bundle", type=Path, help="Defaults to the evidence-bundle.json next to the DOCX.")
    args = parser.parse_args()
    path = args.bundle or args.docx.with_name("evidence-bundle.json")
    approved = None
    bundle = json.loads(path.read_text(encoding="utf-8-sig"))
    if (path.parent / "solar-response.json").is_file() and path.name == "evidence-bundle.json":
        from publish import saved_content
        from report_layout import manuscript_paragraphs
        content, bundle, _ = saved_content(path.parent)
        approved = manuscript_paragraphs(content)
    result = audit_document(Document(args.docx), bundle, approved)
    print(f"본문 수치 {result['prose_values']}회, 표 {result['table_cells']}셀 대조 · 불일치 0건")
