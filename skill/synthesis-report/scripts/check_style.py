"""Audit the built .docx against the skill's prose gates: sentence breath, numbers per
sentence, clause joining, repeated asset citations and repeated unique measurements.

The report is never edited by hand, so a failure here is fixed in SKILL.md or in the
scripts that build the sentences, and the report is regenerated.
"""
import argparse
from collections import Counter
from pathlib import Path
import re

import docx

# Hard ceilings. The recommended band lives in SKILL.md; only the ceilings fail a build.
MAX_SENTENCE_CHARS = 140
MAX_NUMBERS_PER_SENTENCE = 2
MAX_SAME_ASSET_PER_PARAGRAPH = 1
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# A number that carries a measurement, not a label: two or more decimals, or a unit.
MEASUREMENT = re.compile(r"\d+\.\d{2,}")
CLAUSE_JOIN = re.compile(r";|\s[—–]\s|\s-\s")
ASSET = re.compile(r"(?:그림|표)\s*\d+")
# Step, atom and model labels (A1, R5, O14, C7, PM6, Pro 4) name a thing; they are not
# values the reader has to hold in mind, so they do not count against the sentence.
LABEL = re.compile(r"[A-Za-zβα][A-Za-z]*\d+(?:[/-][A-Za-z]?\d+)*")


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


def count_numbers(sentence):
    # A figure or table reference is a pointer, not a reported value.
    text = LABEL.sub("", ASSET.sub("", sentence))
    # Count the substitutions themselves: a marker letter would also match names such as QUARC.
    text, compounds = COMPOUND.subn(" ", text)
    return len(NUMBER.findall(text)) + compounds


def audit(path):
    document = docx.Document(path)
    paragraphs = body_paragraphs(document)
    failures, sentences = [], []
    for paragraph in paragraphs:
        assets = Counter(ASSET.findall(paragraph))
        for asset, hits in assets.items():
            if hits > MAX_SAME_ASSET_PER_PARAGRAPH:
                failures.append(f"한 문단에서 {asset}을 {hits}회 인용: {paragraph[:60]}…")
        for sentence in split_sentences(paragraph):
            sentences.append(sentence)
            if len(sentence) > MAX_SENTENCE_CHARS:
                failures.append(f"{len(sentence)}자 문장: {sentence[:70]}…")
            if count_numbers(sentence) > MAX_NUMBERS_PER_SENTENCE:
                failures.append(f"숫자 {count_numbers(sentence)}개 문장: {sentence[:70]}…")
            if CLAUSE_JOIN.search(sentence):
                failures.append(f"절을 기호로 이음: {sentence[:70]}…")
    repeated = Counter(value for sentence in sentences for value in set(MEASUREMENT.findall(sentence)))
    for value, hits in sorted(repeated.items()):
        if hits > 1:
            failures.append(f"고유 측정치 {value}를 본문에서 {hits}회 출력")
    lengths = sorted(len(sentence) for sentence in sentences)
    median = lengths[len(lengths)//2] if lengths else 0
    print(f"본문 문단 {len(paragraphs)}개 · 문장 {len(sentences)}개 · 길이 중앙값 {median}자 "
          f"· 최대 {lengths[-1] if lengths else 0}자")
    if failures:
        print(f"문체 게이트 위반 {len(failures)}건")
        for line in failures[:40]:
            print("  -", line)
        if len(failures) > 40:
            print(f"  … 외 {len(failures)-40}건")
    else:
        print("문체 게이트 위반 0건")
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docx", type=Path, required=True)
    parser.add_argument("--max-failures", type=int, default=0,
                        help="허용할 위반 수. 기본 0이며, 밴드를 조정하는 중에만 올린다.")
    args = parser.parse_args()
    raise SystemExit(1 if len(audit(args.docx)) > args.max_failures else 0)
