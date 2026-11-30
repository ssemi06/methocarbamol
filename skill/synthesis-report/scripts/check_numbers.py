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
HEADER_UNIT = re.compile(rf"\(({UNIT})\)")
CAPTION = re.compile(r"표 \d+\. (.+)")


def quantities(text):
    text = re.sub(r"https?://\S+|\[(?:표|그림):[^\]]+\]", " ", str(text))
    text = RANGE.sub(lambda m: f"{m[1]} {m[3]} / {m[2]} {m[3]}", text)
    for match in TOKEN.finditer(text):
        value, unit = match.groups()
        if unit or "." in value:
            if unit in ("건", "개") and re.search(r"쌍(?:은|는|이|가)\s*$",text[:match.start()]):
                unit = "쌍"
            yield Decimal(value.replace("−", "-")), (unit or "").replace(" ", "")


def numeric_evidence(bundle):
    bank = defaultdict(set)

    def include(text):
        for value, unit in quantities(text):
            bank[unit].add(value)

    for item in bundle.get("observations", []):
        for text in item["findings"]:
            include(text)
    for ref in bundle["target"].get("references", []):
        include(ref.get("finding", ""))
    include(bundle["target"].get("review_lead", ""))
    for figure in bundle["figures"].values():
        include(figure["caption"])
    for table in bundle["tables"].values():
        include(table["title"])
        for row in table["rows"]:
            for value, column in zip(row, table["columns"], strict=True):
                unit = HEADER_UNIT.search(column)
                if unit and re.fullmatch(rf"{NUMBER}(?:\s*[–~]\s*{NUMBER})?", str(value)):
                    include(f"{value} {unit[1]}")
                else:
                    include(value)
    return bank


def supported(value, candidates):
    if value in candidates:
        return True
    precision = Decimal(1).scaleb(value.as_tuple().exponent)
    return any(c.quantize(precision, rounding=rounding) == value
               for c in candidates for rounding in (ROUND_HALF_EVEN, ROUND_HALF_UP))


def audit_document(document, bundle):
    bank = numeric_evidence(bundle)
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
                    if cell.text != str(value):
                        problems.append(f"{title} {i}행 {j}열: {cell.text!r} / 근거 {value!r}")
            title = None
        elif match := CAPTION.fullmatch(block.text.strip()):
            title = match[1]
        elif block.style.name == "Normal":
            for value, unit in quantities(block.text):
                checks["prose_values"] += 1
                if not supported(value, bank[unit]):
                    problems.append(f"본문 수치 {value} {unit}: {block.text[:95]}")
    problems.extend(f"빠진 표: {name}" for name in sorted(set(expected) - seen))
    if problems:
        raise ValueError(f"보고서 근거 불일치 {len(problems)}건\n" + "\n".join(problems))
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docx", required=True, type=Path)
    parser.add_argument("--bundle", type=Path, help="Defaults to the evidence-bundle.json next to the DOCX.")
    args = parser.parse_args()
    path = args.bundle or args.docx.with_name("evidence-bundle.json")
    result = audit_document(Document(args.docx), json.loads(path.read_text(encoding="utf-8-sig")))
    print(f"본문 수치 {result['prose_values']}회, 표 {result['table_cells']}셀 대조 · 불일치 0건")
