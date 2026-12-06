"""Trace stored templates and search Lowe's full mapped product corpus for exact molecule graphs."""
import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from rdkit import Chem

from aizynth_compare import describe

ATOM = re.compile(r"\[(?:\d+)?([A-Z][a-z]?|[bcnops]|se|as|\*)[^\]]*\]|(Cl|Br|[BCNOPSFIbcnops]|\*)")
CORPUS = {
    "1976_Sep2016_USPTOgrants_smiles": ("https://ndownloader.figshare.com/files/8664379", "b0d94806fe7479fad6db9b894cff858e",
                                          "5e91117efdb228642647ff26fc5f41b8babf544ca60b2967d76adf243352b626"),
    "2001_Sep2016_USPTOapplications_smiles": ("https://ndownloader.figshare.com/files/8664370", "9c35a32067329abf2bdbdac5f4820286",
                                                "354458be6cb6418727353ac6cc2982fca6f87ed0d1efaa067135b65daf08b05c"),
}


def checksum(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def skeleton(smiles):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    for atom in mol.GetAtoms():
        atom.SetAtomMapNum(0)
        atom.SetIsotope(0)
    return Chem.MolToSmiles(Chem.RemoveHs(mol), isomericSmiles=False)


def signature(smiles):
    counts = Counter((bracket or plain).upper() for bracket, plain in ATOM.findall(smiles))
    counts.pop("H", None)
    return tuple(sorted(counts.items()))


def scan(path, expected):
    # Formula only discards impossible matches. All positive calls require the full RDKit graph.
    signatures = {signature(s) for s in expected}
    # Known reactions from the first published row of each source exercise the same graph comparison.
    grant = "grants" in path.name
    control_patent, control_left, control_right = (("US03930836", "OCCBr", "CCS(=O)(=O)OCCBr") if grant else
        ("US20010000035A1","CC(C)(C)c1ccc(O)cc1","CC(C)(C)C1CCC(O)CC1"))
    control_key = skeleton(control_right)
    controls = 0
    reference_patent_rows = 0
    foreign_atom = re.compile(r"Cl|Br|[FISP]|[bs]|Na|Li")
    only_cno = all({k for k,_ in f} <= {"C","N","O"} for f in signatures)
    hits = []
    rows = invalid = missing_product = 0
    candidate_components = 0
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            rows += 1
            # Lowe appends CXSMILES fragment-group annotations, e.g. " |f:2.3|".
            # They belong to the whole reaction; their periods are not molecule separators.
            reaction = row["ReactionSmiles"].split(maxsplit=1)[0].split(">")
            patent = row["PatentNumber"]
            if re.fullmatch(r"US0?4390732(?:[A-Z]\d?)?", patent):
                reference_patent_rows += 1
            if len(reaction) != 3 or not reaction[-1]:
                missing_product += 1
                continue
            for component in set(reaction[-1].split(".")):
                if patent == control_patent and signature(component) == signature(control_right):
                    precursors = [s for field in reaction[:2] for s in field.split(".") if s]
                    if skeleton(component) == control_key and skeleton(control_left) in {skeleton(s) for s in precursors}:
                        controls += 1
                if only_cno and foreign_atom.search(component):
                    continue
                if signature(component) not in signatures:
                    continue
                candidate_components += 1
                product = skeleton(component)
                if product is None:
                    invalid += 1
                if product not in expected:
                    continue
                parts = [s for field in reaction[:2] for s in field.split(".") if s]
                upstream = {skeleton(s) for s in parts}
                for label, precursors in expected[product]:
                    hits.append({"row":rows, "product_query":label, "patent":row["PatentNumber"],
                                 "year":row["Year"], "paragraph":row["ParagraphNum"],
                                 "all_model_precursors_present":set(precursors) <= upstream,
                                 "matched_precursors":sorted(set(precursors) & upstream),
                                 "reaction_smiles":row["ReactionSmiles"]})
    if not controls:
        raise ValueError(f"Published positive-control record was not recovered in {path.name}.")
    return {"file":path.name, "rows":rows, "positive_control":{"patent":control_patent,"precursor":control_left,
            "product":control_right,"matched_records":controls}, "us4390732_rows":reference_patent_rows, "missing_or_malformed_product":missing_product,
            "formula_candidates":candidate_components, "unparsed_candidate_components":invalid, "hits":hits}


def trace(study, library, corpus_dir):
    raw = study / "raw/aizynth"
    paths = [raw/"baseline.json", raw/"comparisons/beta.json"]
    baseline, beta = [json.loads(p.read_text("utf-8")) for p in paths]
    route = describe(baseline["routes"][4])["steps"]
    impurity = describe(beta["routes"][0])["steps"]
    steps = {"A2":describe(baseline["routes"][0])["steps"][-1], "R5":route[-1],
             "R5_guaifenesin":route[-2], "beta_install":impurity[-2], "beta_deprotect":impurity[-1]}
    codes = {v["template_code"] for v in steps.values()}
    with gzip.open(library, "rt", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        entries = {}
        count = 0
        for row in reader:
            count += 1
            if int(row["template_code"]) in codes:
                entries[int(row["template_code"])] = row
        columns = reader.fieldnames
    expected = defaultdict(list)
    for key, step in steps.items():
        if entries[step["template_code"]]["template_hash"] != step["template_hash"]:
            raise ValueError("Stored route and public policy library disagree on template identity.")
        expected[skeleton(step["product"])].append((key, [skeleton(s) for s in step["precursors"]]))
    corpora = []
    for stem, (url, md5, extracted_sha256) in CORPUS.items():
        archive = corpus_dir / (stem+".7z")
        if checksum(archive, "md5") != md5:
            raise ValueError(f"Unexpected Figshare archive: {archive.name}")
        source = corpus_dir / (stem+".rsmi")
        if checksum(source) != extracted_sha256:
            raise ValueError(f"Unexpected decompressed reaction file: {source.name}")
        result = scan(source, expected)
        result.update(url=url, archive_md5=md5)
        corpora.append(result)
    return {"library":{"file":library.name, "sha256":checksum(library), "columns":columns,
                       "rows":count, "selected_templates":list(entries.values()),
                       "source":"https://zenodo.org/records/7341155"},
            "route_source_sha256":[checksum(p) for p in paths], "steps":steps, "corpora":corpora,
            "source":"https://doi.org/10.6084/m9.figshare.5104873.v1",
            "match_rule":"Exact connected product graph ignoring atom maps, isotopes and stereochemistry. Reactants and agents may contain additional species. One product can satisfy multiple queries. A corpus hit does not establish membership in the expansion-policy training split."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("study", "library", "corpus-dir", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    result = trace(args.study, args.library, args.corpus_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
