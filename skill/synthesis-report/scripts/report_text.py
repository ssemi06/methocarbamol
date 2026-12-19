"""Typography the typesetter owes the reader, applied in one place.

Two notations used to be fixed per report in `corrections.json`: the percentage-point
unit written with a space (`15.87 %p`) and a molecular formula printed in plain digits
(`C11H15NO5`). Both are spelling rules that hold for every target, so they belong to the
typesetting code (SKILL 1.3), not to a per-report correction list.

The rules are text-only and idempotent: applying them twice changes nothing, so a saved
report folder that still carries the old `corrections.json` renders exactly as before.
Identifiers keep their plain digits — a SMILES, a file name, a hash, a template or model
ID, a URL or a DOI is a name, not a formula.
"""
import re

SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
# The periodic table through the elements a synthesis report can print.
ELEMENTS = {
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S",
    "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga",
    "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd",
    "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pt", "Au", "Hg",
    "Tl", "Pb", "Bi", "Po", "At", "Rn",
}
ELEMENT_RUN = re.compile(r"[A-Z][a-z]?\d*")
# A candidate stands alone: no identifier character may touch either end.
FORMULA = re.compile(r"(?<![0-9A-Za-z_@/.:\-−–=\[\]()+#$])((?:[A-Z][a-z]?\d*){2,})"
                     r"(?![0-9A-Za-z_@/.:\-−–=\[\]()+#$])")
PERCENT_POINT = re.compile(r"(\d)\s+(%\s*p\b)")
# "4/7" is read ending in a vowel or ㄹ either way round, so it takes 로, never 으로 (SKILL 3.1).
FRACTION_PARTICLE = re.compile(r"(\d*[1245789]/\d*[1245789])으로")
# A line that names a location is left alone from the first such token onwards.
IDENTIFIER_CONTEXT = re.compile(r"https?://|www\.|doi\.org|SMILES|\.(?:json|png|csv|docx|pdf|md|py)\b",
                                re.IGNORECASE)


def is_formula(token):
    """True when every symbol is an element and at least one count is printed."""
    parts = ELEMENT_RUN.findall(token)
    if "".join(parts) != token or len(parts) < 2:
        return False
    if not any(ch.isdigit() for ch in token):
        return False
    return all(re.match(r"[A-Z][a-z]?", part)[0] in ELEMENTS for part in parts)


def subscript_formulas(text):
    def replace(match):
        token = match[1]
        return token.translate(SUBSCRIPTS) if is_formula(token) else token
    # A SMILES, a URL or a file name is an address; nothing inside such a line is a formula.
    if IDENTIFIER_CONTEXT.search(text):
        pieces, last = [], 0
        for guard in re.finditer(r"\S*(?:https?://\S+|\S*\.(?:json|png|csv|docx|pdf|md|py)\b|SMILES\s*\S*)", text):
            pieces.append(FORMULA.sub(replace, text[last:guard.start()]))
            pieces.append(guard[0])
            last = guard.end()
        pieces.append(FORMULA.sub(replace, text[last:]))
        return "".join(pieces)
    return FORMULA.sub(replace, text)


def normalize_typography(value):
    """Apply every printing rule to one string; anything else is returned unchanged."""
    if not isinstance(value, str) or not value:
        return value
    text = PERCENT_POINT.sub(lambda m: m[1] + re.sub(r"\s+", "", m[2]), value)
    return subscript_formulas(FRACTION_PARTICLE.sub(r"\1로", text))


def normalize_bundle(bundle):
    """Normalize the printed strings of an evidence bundle in place."""
    for figure in bundle.get("figures", {}).values():
        figure["caption"] = normalize_typography(figure.get("caption", ""))
    for table in bundle.get("tables", {}).values():
        table["title"] = normalize_typography(table.get("title", ""))
        table["columns"] = [normalize_typography(c) for c in table.get("columns", [])]
        table["rows"] = [[normalize_typography(v) for v in row] for row in table.get("rows", [])]
        if table.get("note"):
            table["note"] = normalize_typography(table["note"])
    for item in bundle.get("observations", []):
        item["findings"] = [normalize_typography(t) for t in item.get("findings", [])]
    return bundle


def normalize_content(content):
    """Normalize the printed strings of a manuscript in place."""
    for key in ("title", "lead"):
        if isinstance(content.get(key), str):
            content[key] = normalize_typography(content[key])
    for part in content.get("sections", []):
        part["heading"] = normalize_typography(part["heading"])
        part["paragraphs"] = [normalize_typography(p) for p in part["paragraphs"]]
    return content


def normalize_report(content, bundle):
    normalize_content(content)
    normalize_bundle(bundle)
    return content, bundle


def typography_problems(text):
    """The same rules read as a gate: what a built report should no longer contain."""
    problems = []
    if PERCENT_POINT.search(text):
        problems.append("%p를 수치와 띄어 씀")
    plain = [m[1] for m in FORMULA.finditer(text) if is_formula(m[1])]
    if plain and not IDENTIFIER_CONTEXT.search(text):
        problems.append("평문 분자식 " + ", ".join(dict.fromkeys(plain)))
    return problems
