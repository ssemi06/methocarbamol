"""Challenge two versions of the report checker with registered one-value changes to actual Word prose."""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from docx import Document
from check_numbers import audit_document
from publish import saved_content
from report_layout import manuscript_paragraphs


def test(protocol, repo):
    commit = protocol["baseline_commit"]

    def blob(path):
        return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=repo)

    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        old_code = root / "previous_checker.py"
        old_code.write_bytes(blob("skill/synthesis-report/scripts/check_numbers.py"))
        if hashlib.sha256(old_code.read_bytes()).hexdigest() != protocol["detector_sha256"]:
            raise ValueError("Original detector is different.")
        spec = importlib.util.spec_from_file_location("previous_checker", old_code)
        previous = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(previous)
        files = ["report.docx", "evidence-bundle.json", "solar-request.json", "solar-response.json",
                 "solar-edit-request.json", "solar-edit-response.json"]
        for name in files:
            (root / name).write_bytes(blob("report/final/" + name))
        for name, field in [("report.docx", "docx_sha256"), ("evidence-bundle.json", "bundle_sha256")]:
            if hashlib.sha256((root/name).read_bytes()).hexdigest() != protocol[field]:
                raise ValueError("The frozen Word report or its evidence has changed.")
        content, bundle, _ = saved_content(root)
        paragraphs = manuscript_paragraphs(content)
        docx = (root / "report.docx").read_bytes()
        checks = {"original_evidence": previous.audit_document, "revised_evidence": audit_document,
                  "revised_with_solar": lambda doc, b: audit_document(doc, b, paragraphs)}

        def run(case=None):
            doc = Document(io.BytesIO(docx))
            if case:
                p = doc.paragraphs[case["paragraph_index"]]
                if p.style.name != "Normal" or p.text.count(case["before"]) != 1:
                    raise ValueError("Mutation did not select exactly one prose span: " + case["id"])
                p.text = p.text.replace(case["before"], case["after"], 1)
                # Test a real round-trip through the DOCX package.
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
        trials = [{"id": c["id"], "kind": c["kind"], "detected": run(c)} for c in protocol["cases"]]
        return {"commit": commit, "total": len(trials), "clean_flagged": clean, "trials": trials,
                "caught": {method: sum(row["detected"][method] for row in trials) for method in checks},
                "interpretation": "Paired, prespecified stress cases in one real prior report. Solar comparison detects numerical changes during publication, including changes to supported values; it cannot establish that an author's original chemistry is correct."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    result = test(json.loads(args.protocol.read_text("utf-8-sig")), args.repo)
    result["protocol_sha256"] = hashlib.sha256(args.protocol.read_bytes()).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
    print(result["caught"], "out of", result["total"])
