"""Plant chemical attribution, denominator and model-confusion errors in a finished report.

The companion experiment to mutation_audit.py: there every planted change moves a digit, so a
number checker can see it. Here the digits mostly stay and only a reagent, compound, atom label,
denominator or model name moves, which is what a chemist reading the report would have to catch.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path

from docx import Document

from check_numbers import audit_document
from publish import saved_content
from report_layout import manuscript_paragraphs


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test(protocol, repo):
    root = repo / protocol["report_dir"]
    docx_path = root / "report.docx"
    if not docx_path.is_file():
        candidates = sorted(root.glob("*-synthesis-report.docx"))
        if len(candidates) == 1:
            docx_path = candidates[0]
    for path, field in ((docx_path, "docx_sha256"), (root / "evidence-bundle.json", "bundle_sha256")):
        if sha(path.read_bytes()) != protocol[field]:
            raise ValueError(f"{path.name} is not the registered baseline report.")
    content, bundle, _ = saved_content(root)
    paragraphs = manuscript_paragraphs(content)
    docx = docx_path.read_bytes()
    checks = {"evidence_only": lambda doc, b: audit_document(doc, b),
              "evidence_with_solar": lambda doc, b: audit_document(doc, b, paragraphs)}

    def run(case=None):
        doc = Document(io.BytesIO(docx))
        if case:
            p = doc.paragraphs[case["paragraph_index"]]
            if p.style.name != "Normal" or p.text.count(case["before"]) != 1:
                raise ValueError("Mutation did not select exactly one prose span: " + case["id"])
            p.text = p.text.replace(case["before"], case["after"], 1)
            modified = io.BytesIO()
            doc.save(modified)
            modified.seek(0)
            doc = Document(modified)
        flags = {}
        for name, checker in checks.items():
            try:
                checker(doc, bundle)
            except ValueError as exc:
                if "보고서 근거 불일치" not in str(exc):
                    raise
                flags[name] = True
            else:
                flags[name] = False
        return flags

    clean = run()
    if any(clean.values()):
        raise ValueError("Clean report was incorrectly flagged.")
    trials = [{"id": c["id"], "kind": c["kind"], "category": c["category"], "detected": run(c)}
              for c in protocol["cases"]]
    categories = sorted({row["category"] for row in trials})
    return {
        "report_dir": protocol["report_dir"], "total": len(trials), "clean_flagged": clean, "trials": trials,
        "caught": {method: sum(row["detected"][method] for row in trials) for method in checks},
        "by_category": {cat: {"total": sum(r["category"] == cat for r in trials),
                              **{method: sum(r["detected"][method] for r in trials if r["category"] == cat)
                                 for method in checks}} for cat in categories},
        "interpretation": "Prespecified one-span changes in a finished report of this pipeline. A planted "
                          "error counts as detected only when the checker raises on it and not on the clean "
                          "report. The outcome bounds what a numeric verifier covers; it does not measure "
                          "whether a human or a reviewing model would catch the same error.",
        "protocol_sha256": sha(json.dumps(protocol, ensure_ascii=False, sort_keys=True).encode("utf-8")),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    result = test(json.loads(args.protocol.read_text("utf-8-sig")), args.repo)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"caught": result["caught"], "by_category": result["by_category"]}, ensure_ascii=False))
