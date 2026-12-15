"""Build a regioselectivity benchmark from recorded patent reactions, then score a forward model on it.

One target cannot show whether a model reads regiochemistry or repeats a frequent pattern. This
script mines Lowe's USPTO extraction for reactions in which a substrate carrying several free
hydroxyl groups leaves with exactly one of them substituted, so the recorded product itself says
which site reacted. For every such record it also builds the regioisomers the reaction did not
give, which makes a blind forward prediction scorable: the model has to put the recorded isomer
above the ones the patent did not report.

The recorded product is the ground truth of what the patent reports, not a measured isomer ratio:
an unreported minor isomer stays invisible here. Membership in the forward model's training split
is unknown, so the mined set is read as an upper bound and reported next to the journal cases.
"""

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")

HYDROXYL = Chem.MolFromSmarts("[OX2H1]")
ACID_OH = Chem.MolFromSmarts("[CX3](=[OX1])[OX2H1]")
PEROXIDE = Chem.MolFromSmarts("[OX2H1][OX2]")
MIN_HEAVY, MAX_HEAVY, MAX_PRODUCT_HEAVY = 5, 40, 60


def canonical(mol, stereo=False):
    """Atom maps, isotopes and stereochemistry are extraction artefacts here, not the endpoint."""
    plain = Chem.Mol(mol)
    for atom in plain.GetAtoms():
        atom.SetAtomMapNum(0)
        atom.SetIsotope(0)
    return Chem.MolToSmiles(plain, isomericSmiles=stereo)


def parse(smiles):
    """Atom maps block substructure matching in current RDKit, so the extraction's maps come off here."""
    mol = Chem.MolFromSmiles(smiles) if smiles else None
    if mol is None:
        return None
    for atom in mol.GetAtoms():
        atom.SetAtomMapNum(0)
        atom.SetIsotope(0)
    return mol


def donor_of(product, match, attached, others):
    """The reactant that carries the incoming group, so the input separates it from solvents."""
    fragment = Chem.RWMol(product)
    keep = {attached}
    stack = [attached]
    mapped = set(match)
    while stack:
        for neighbour in product.GetAtomWithIdx(stack.pop()).GetNeighbors():
            if neighbour.GetIdx() not in mapped and neighbour.GetIdx() not in keep:
                keep.add(neighbour.GetIdx())
                stack.append(neighbour.GetIdx())
    for idx in sorted(set(range(product.GetNumAtoms())) - keep, reverse=True):
        fragment.RemoveAtom(idx)
    # The atom that held the broken bond keeps an explicit-valence flag that would block matching.
    loose = fragment.GetAtomWithIdx(sorted(keep).index(attached))
    loose.SetNoImplicit(False)
    loose.SetNumExplicitHs(0)
    query = fragment.GetMol()
    try:
        Chem.SanitizeMol(query)
    except Exception:
        return None
    if query.GetNumHeavyAtoms() < 2:
        return None  # A single incoming atom matches almost any reagent, so the donor stays unproven.
    # The donor need not carry the group in its final bonding: an anhydride, an acid chloride and an
    # orthoester all deliver the same acyl skeleton. Bond orders are therefore not required to agree.
    params = Chem.AdjustQueryParameters.NoAdjustments()
    params.makeBondsGeneric = True
    skeleton_query = Chem.MolFromSmarts(Chem.MolToSmarts(Chem.AdjustQueryProperties(query, params)))
    if skeleton_query is None:
        return None
    hits = []
    for smiles in others:
        mol = parse(smiles)
        if mol is None or mol.GetNumHeavyAtoms() < query.GetNumHeavyAtoms():
            continue
        if mol.HasSubstructMatch(skeleton_query):
            hits.append((mol.GetNumHeavyAtoms(), smiles))
    if not hits:
        return None
    smallest = min(h[0] for h in hits)
    closest = [s for size, s in hits if size == smallest]
    return closest[0] if len(closest) == 1 else None


def hydroxyl_sites(mol):
    """Free C-OH oxygens that could carry the incoming group, excluding acid and peroxide OH."""
    excluded = {idx for match in mol.GetSubstructMatches(ACID_OH) for idx in match}
    excluded |= {idx for match in mol.GetSubstructMatches(PEROXIDE) for idx in match}
    sites = []
    for (idx,) in mol.GetSubstructMatches(HYDROXYL):
        atom = mol.GetAtomWithIdx(idx)
        if idx in excluded or atom.GetDegree() != 1:
            continue
        if atom.GetNeighbors()[0].GetSymbol() != "C":
            continue
        sites.append(idx)
    return sites


def added_fragment(substrate, product, match):
    """Atoms of the product outside the substrate match, with the bond that attaches them."""
    mapped = set(match)
    outside = [a.GetIdx() for a in product.GetAtoms() if a.GetIdx() not in mapped]
    if not outside:
        return None
    links = [(bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()) for bond in product.GetBonds()
             if (bond.GetBeginAtomIdx() in mapped) != (bond.GetEndAtomIdx() in mapped)]
    if len(links) != 1:
        return None
    anchor, attached = links[0] if links[0][0] in mapped else links[0][::-1]
    # The added atoms must form one piece hanging off that single bond.
    seen, stack = {attached}, [attached]
    while stack:
        for neighbour in product.GetAtomWithIdx(stack.pop()).GetNeighbors():
            if neighbour.GetIdx() not in mapped and neighbour.GetIdx() not in seen:
                seen.add(neighbour.GetIdx())
                stack.append(neighbour.GetIdx())
    if seen != set(outside):
        return None
    return anchor, attached


def move_group(product, anchor, attached, destination):
    """Rebuild the product with the added group on another hydroxyl oxygen."""
    editable = Chem.RWMol(product)
    editable.RemoveBond(anchor, attached)
    editable.AddBond(destination, attached, Chem.BondType.SINGLE)
    for idx in (anchor, destination):
        atom = editable.GetAtomWithIdx(idx)
        atom.SetNoImplicit(False)
        atom.SetNumExplicitHs(0)
    isomer = editable.GetMol()
    try:
        Chem.SanitizeMol(isomer)
    except Exception:
        return None
    return isomer


def scaffold_of(mol):
    from rdkit.Chem.Scaffolds import MurckoScaffold
    try:
        core = MurckoScaffold.GetScaffoldForMol(mol)
        return canonical(core) if core.GetNumHeavyAtoms() else "acyclic"
    except Exception:
        return "unknown"


def classify(product, attached):
    atom = product.GetAtomWithIdx(attached)
    if atom.GetSymbol() == "S":
        return "설폰일화"
    if atom.GetSymbol() == "Si":
        return "실릴화"
    if atom.GetSymbol() == "P":
        return "인산화"
    if atom.GetSymbol() == "C":
        carbonyl = any(bond.GetBondType() == Chem.BondType.DOUBLE and bond.GetOtherAtom(atom).GetSymbol() == "O"
                       for bond in atom.GetBonds())
        if carbonyl:
            nitrogen = any(n.GetSymbol() == "N" for n in atom.GetNeighbors())
            return "카바모일화" if nitrogen else "아실화"
        return "알킬화"
    return "기타"


def examine(record):
    """Return one benchmark case, or None when the record does not pin a single reacted site."""
    fields = record["ReactionSmiles"].split(maxsplit=1)[0].split(">")
    if len(fields) != 3 or not fields[-1] or "." in fields[-1]:
        return None
    product = parse(fields[-1])
    if product is None or product.GetNumHeavyAtoms() > MAX_PRODUCT_HEAVY:
        return None
    left = [s for s in fields[0].split(".") if s]
    agents = [s for s in fields[1].split(".") if s]
    polyols, others = [], []
    for smiles in left:
        mol = parse(smiles) if smiles.count("O") > 1 else None
        if mol is not None and len(hydroxyl_sites(mol)) > 1:
            polyols.append((smiles, mol))
        else:
            others.append(smiles)
    if len(polyols) != 1:
        return None
    substrate_smiles, substrate = polyols[0]
    if not MIN_HEAVY <= substrate.GetNumHeavyAtoms() <= MAX_HEAVY:
        return None
    sites = hydroxyl_sites(substrate)
    if product.GetNumHeavyAtoms() - substrate.GetNumHeavyAtoms() < 2:
        return None
    matches = product.GetSubstructMatches(substrate, uniquify=True, maxMatches=16)
    if not matches:
        return None
    outcomes = set()
    chosen = None
    for match in matches:
        substituted = [i for i in sites if product.GetAtomWithIdx(match[i]).GetDegree() == 2]
        free = [i for i in sites if product.GetAtomWithIdx(match[i]).GetDegree() == 1]
        if len(substituted) != 1 or len(free) != len(sites) - 1:
            return None
        link = added_fragment(substrate, product, match)
        if link is None:
            return None
        outcomes.add(canonical(Chem.MolFromSmiles(canonical(product))))
        chosen = (match, substituted[0], free, link)
    if chosen is None or len(outcomes) != 1:
        return None
    match, reacted, free, (anchor, attached) = chosen
    # An incoming group that carries its own free hydroxyl would make the site assignment ambiguous.
    fragment_sites = [i for i in hydroxyl_sites(product) if i not in set(match)]
    if fragment_sites:
        return None
    ranks = list(Chem.CanonicalRankAtoms(substrate, breakTies=False))
    alternatives = {}
    for site in free:
        if ranks[site] == ranks[reacted]:
            continue  # Symmetry-equivalent site: the record cannot distinguish it.
        isomer = move_group(product, anchor, attached, match[site])
        if isomer is None:
            continue
        smiles = canonical(isomer)
        if smiles != canonical(product):
            alternatives[f"alt_{len(alternatives) + 1}"] = smiles
    if not alternatives:
        return None
    pool = others + agents
    donor = donor_of(product, match, attached, pool)
    return {
        "substrate": canonical(substrate), "substrate_sites": len(sites),
        "donor": canonical(parse(donor)) if donor else None,
        "reagents": [canonical(parse(s)) for s in pool if s != donor and parse(s) is not None],
        "scaffold": scaffold_of(substrate), "observed": canonical(product),
        "alternatives": alternatives, "reaction_class": classify(product, attached),
        "patent": record["PatentNumber"], "year": record["Year"],
        "paragraph": record.get("ParagraphNum", ""),
    }


def scan(path, limit=None):
    cases, rows = [], 0
    with path.open(encoding="utf-8-sig") as stream:
        for record in csv.DictReader(stream, delimiter="\t"):
            rows += 1
            if limit and rows > limit:
                break
            try:
                case = examine(record)
            except Exception:
                case = None
            if case:
                cases.append(case)
            if rows % 100000 == 0:
                print(f"{rows} rows, {len(cases)} candidates", file=sys.stderr, flush=True)
    return rows, cases


def sample(cases, size, seed):
    """One case per substrate and per patent, spread over reaction classes."""
    unique = {}
    for case in cases:
        unique.setdefault((case["substrate"], case["observed"]), case)
    by_scaffold, by_patent = {}, set()
    for case in sorted(unique.values(), key=lambda c: (c["substrate"], c["patent"])):
        if case["patent"] in by_patent or case["donor"] is None:
            continue
        key = (case["scaffold"], case["reaction_class"])
        if key in by_scaffold:
            continue
        by_scaffold[key] = case
        by_patent.add(case["patent"])
    pool = list(by_scaffold.values())
    buckets = defaultdict(list)
    for case in pool:
        buckets[case["reaction_class"]].append(case)
    rng = random.Random(seed)
    for group in buckets.values():
        rng.shuffle(group)
    picked, order = [], sorted(buckets, key=lambda k: (-len(buckets[k]), k))
    while len(picked) < size and any(buckets[k] for k in order):
        for key in order:
            if buckets[key] and len(picked) < size:
                picked.append(buckets[key].pop())
    picked.sort(key=lambda c: (c["reaction_class"], c["substrate"]))
    return pool, picked


def select(args):
    digest = hashlib.sha256(args.corpus.read_bytes()).hexdigest() if args.verify else None
    rows, cases = scan(args.corpus, args.limit)
    pool, picked = sample(cases, args.size, args.seed)
    inputs = {"cases": [{"id": f"B{n:02d}", "reactants": [c["substrate"], c["donor"]],
                         "reagents": c["reagents"]} for n, c in enumerate(picked, 1)]}
    args.inputs.parent.mkdir(parents=True, exist_ok=True)
    args.inputs.write_text(json.dumps(inputs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    protocol = {
        "registered_utc": datetime.now(timezone.utc).isoformat(),
        "source": "https://doi.org/10.6084/m9.figshare.5104873.v1",
        "corpus": {"file": args.corpus.name, "rows": rows, "sha256": digest},
        "selection": {
            "rule": "A record enters the pool when exactly one reactant carries more than one free C-OH, "
                    "the record has a single product component, the substrate graph embeds in that product, "
                    "exactly one of its free hydroxyl oxygens gained a substituent, every other one stayed "
                    "free, and the added atoms hang off that oxygen alone. Acid and peroxide OH are not "
                    "sites, and an incoming group carrying its own free OH disqualifies the record. The "
                    "reactant carrying that incoming group must be identifiable, so the blinded input can "
                    "name it apart from solvents and catalysts. Atom maps, isotopes and stereochemistry are "
                    "dropped from every structure.",
            "sampling": f"Deduplicated by substrate and product, one case per Murcko scaffold and reaction "
                    f"class, per substrate and per patent, "
                        f"then filled round-robin over reaction classes with seed {args.seed}.",
            "candidates": len(cases), "distinct_substrates": len(pool), "selected": len(picked),
            "class_counts": dict(Counter(c["reaction_class"] for c in picked)),
        },
        "criterion": "Primary endpoint, fixed before prediction: the recorded product graph at beam 1, "
                     "stereochemistry ignored. Secondary endpoint: the recorded product ranked above every "
                     "regioisomer built by moving the same added group to another free hydroxyl of the same "
                     "substrate. Five raw beam slots are kept, duplicates included.",
        "limits": "The patent records one product; an unreported minor isomer is invisible. Training-split "
                  "membership of the forward model is unknown, so mined accuracy is an upper bound.",
        "blinded_input_sha256": hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
        "predefined_targets": {f"B{n:02d}": {"stage": c["substrate"],
                                             "targets": {"observed": c["observed"], **c["alternatives"]}}
                               for n, c in enumerate(picked, 1)},
        "provenance": {f"B{n:02d}": {k: c[k] for k in ("patent", "year", "paragraph", "reaction_class",
                                                        "substrate_sites", "donor", "reagents", "scaffold")}
                       for n, c in enumerate(picked, 1)},
    }
    args.protocol.write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if args.pool:
        args.pool.write_text(json.dumps({"rows": rows, "cases": cases}, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8", newline="\n")
    print(json.dumps({"rows": rows, "candidates": len(cases), "substrates": len(pool),
                      "selected": len(picked), "classes": protocol["selection"]["class_counts"]},
                     ensure_ascii=False))


def wilson(successes, total, z=1.959963984540054):
    if not total:
        return [0.0, 0.0]
    p = successes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z / (1 + z * z / total) * ((p * (1 - p) / total + z * z / (4 * total * total)) ** 0.5)
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


SITE_ORDER = ["1차 알코올", "페놀", "2차 알코올", "3차 알코올"]


def site_class(mol, idx):
    carbon = mol.GetAtomWithIdx(idx).GetNeighbors()[0]
    if carbon.GetIsAromatic():
        return "페놀"
    carbons = sum(1 for n in carbon.GetNeighbors() if n.GetSymbol() == "C")
    return {0: "1차 알코올", 1: "1차 알코올", 2: "2차 알코올"}.get(carbons, "3차 알코올")


def rule_baseline(protocol):
    """What a fixed preference order gets right, as the floor the model has to clear."""
    rows, hit, chance = [], 0, 0.0
    counted = 0
    for case_id, entry in protocol["predefined_targets"].items():
        layout = site_layout(entry["stage"], entry["targets"]["observed"])
        if layout is None:
            continue
        counted += 1
        classes = {site: site_class(layout["substrate"], site) for site in layout["sites"]}
        pick = min(layout["sites"], key=lambda s: (SITE_ORDER.index(classes[s]), s))
        hit += pick == layout["reacted"]
        chance += 1 / len(layout["sites"])
        rows.append({"id": case_id, "recorded_site": classes[layout["reacted"]],
                     "sites": sorted(Counter(classes.values()).items()),
                     "rule_correct": pick == layout["reacted"]})
    return {"rule": "Preference order " + " > ".join(SITE_ORDER) + ", ties broken by atom order.",
            "scored": counted, "correct": hit, "rate": round(hit / counted, 4) if counted else None,
            "wilson95": wilson(hit, counted),
            "uniform_choice_expectation": round(chance / counted, 4) if counted else None,
            "cases": rows}


def assess(args):
    protocol = json.loads(args.protocol.read_text("utf-8-sig"))
    scored = json.loads(args.scored.read_text("utf-8-sig"))
    if scored["protocol_sha256"] != hashlib.sha256(args.protocol.read_bytes()).hexdigest():
        raise ValueError("Scored run does not belong to this protocol.")
    rows, top1, pairwise, in_beams, informative, site_hit = [], 0, 0, 0, 0, 0
    by_class = defaultdict(lambda: {"total": 0, "top1": 0, "pairwise": 0})
    for case in scored["results"]:
        ranks = case["target_ranks"]
        observed = ranks.get("observed", [])
        others = [r for name, hits in ranks.items() if name != "observed" for r in hits]
        hit = bool(observed) and observed[0] == 1
        # The recorded isomer beats the ones the patent did not report, or no isomer was returned at all.
        beat = bool(observed) and (not others or observed[0] < min(others))
        klass = protocol["provenance"][case["id"]]["reaction_class"]
        by_class[klass]["total"] += 1
        by_class[klass]["top1"] += hit
        by_class[klass]["pairwise"] += beat
        top1 += hit
        pairwise += beat
        in_beams += bool(observed)
        # A record whose product the model never returns says nothing about which site it prefers.
        if observed or others:
            informative += 1
            site_hit += bool(observed) and (not others or observed[0] < min(others))
        rows.append({"id": case["id"], "class": klass, "patent": protocol["provenance"][case["id"]]["patent"],
                     "observed_rank": observed[0] if observed else None,
                     "alternative_ranks": sorted(others), "top1": hit, "beats_alternatives": beat,
                     "top1_structure": case["top1"], "valid_slots": case["valid_slots"]})
    total = len(rows)
    baseline = rule_baseline(protocol)
    verdicts = {row["id"]: row["rule_correct"] for row in baseline["cases"]}
    both_right = sum(r["beats_alternatives"] and verdicts.get(r["id"]) for r in rows)
    model_only = sum(r["beats_alternatives"] and verdicts.get(r["id"]) is False for r in rows)
    rule_only = sum((not r["beats_alternatives"]) and verdicts.get(r["id"]) for r in rows)
    neither = sum((not r["beats_alternatives"]) and verdicts.get(r["id"]) is False for r in rows)
    discordant = model_only + rule_only
    # Exact McNemar: with no difference between the two, each discordant pair is a coin toss.
    from math import comb
    tail = sum(comb(discordant, k) for k in range(min(model_only, rule_only) + 1)) / (2 ** discordant) if discordant else 1.0
    paired = {"endpoint": "recorded site ranked above the isomers the record does not report",
              "both": both_right, "model_only": model_only, "rule_only": rule_only, "neither": neither,
              "mcnemar_exact_two_sided": round(min(1.0, 2 * tail), 4)}
    result = {"protocol_sha256": scored["protocol_sha256"], "scored_sha256": hashlib.sha256(args.scored.read_bytes()).hexdigest(),
              "total": total,
              "top1": {"count": top1, "rate": round(top1 / total, 4) if total else 0.0, "wilson95": wilson(top1, total)},
              "beats_alternatives": {"count": pairwise, "rate": round(pairwise / total, 4) if total else 0.0,
                                     "wilson95": wilson(pairwise, total)},
              "recorded_in_five_beams": in_beams,
              "site_choice": {"informative": informative, "correct": site_hit,
                              "rate": round(site_hit / informative, 4) if informative else None,
                              "wilson95": wilson(site_hit, informative)},
              "by_class": {k: {**v, "wilson95_top1": wilson(v["top1"], v["total"])} for k, v in sorted(by_class.items())},
              "rule_baseline": baseline,
              "model_vs_rule": paired,
              "cases": rows,
              "interpretation": "Blind forward prediction on recorded patent reactions. Top-1 counts the exact "
                                "recorded graph in the first beam; the secondary count asks only that the "
                                "recorded isomer outrank the regioisomers the record does not report. "
                                "The site count is read only over records for which some registered isomer "
                                "came back at all; the others leave the question unanswered."}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary = {k: result[k] for k in ("total", "top1", "beats_alternatives", "site_choice",
                                      "recorded_in_five_beams")}
    summary["rule_baseline"] = {k: result["rule_baseline"][k] for k in ("correct", "scored", "rate",
                                                                        "uniform_choice_expectation")}
    summary["model_vs_rule"] = paired
    print(json.dumps(summary,
                     ensure_ascii=False))


def site_layout(substrate_smiles, observed_smiles):
    """Recover the reacted oxygen, the free ones, and the group that arrived."""
    substrate, product = parse(substrate_smiles), parse(observed_smiles)
    if substrate is None or product is None:
        return None
    sites = hydroxyl_sites(substrate)
    match = product.GetSubstructMatch(substrate)
    if not match or len(sites) < 2:
        return None
    reacted = [i for i in sites if product.GetAtomWithIdx(match[i]).GetDegree() == 2]
    if len(reacted) != 1:
        return None
    link = added_fragment(substrate, product, match)
    if link is None:
        return None
    return {"substrate": substrate, "product": product, "match": match, "sites": sites,
            "reacted": reacted[0], "anchor": link[0], "attached": link[1]}


def environment(mol, idx, radius=2):
    from rdkit.Chem import rdMolDescriptors
    bits = rdMolDescriptors.GetMorganFingerprint(mol, radius, fromAtoms=[idx]).GetNonzeroElements()
    return tuple(sorted(bits))


def remote_atom(mol, sites, distance=4):
    """An aromatic or aliphatic C-H far enough from every candidate oxygen to leave them alone."""
    table = Chem.GetDistanceMatrix(mol)
    best = None
    for atom in mol.GetAtoms():
        if atom.GetSymbol() != "C" or atom.GetTotalNumHs() < 1:
            continue
        # Aromatic C-F is ordinary; an sp3 C-F next to N, O or S is not, so those carbons are skipped.
        if not atom.GetIsAromatic():
            heteroatom = any(n.GetSymbol() not in ("C", "H") for n in atom.GetNeighbors())
            if heteroatom or atom.GetHybridization() != Chem.HybridizationType.SP3:
                continue
        idx = atom.GetIdx()
        if min(table[idx][site] for site in sites) < distance:
            continue
        rank = (0 if atom.GetIsAromatic() else 1, -min(table[idx][site] for site in sites), idx)
        if best is None or rank < best[0]:
            best = (rank, idx)
    return None if best is None else best[1]


def perturbed_substrate(substrate, sites):
    """Hang one fluorine on a remote carbon, leaving both candidate sites' surroundings untouched."""
    idx = remote_atom(substrate, sites)
    if idx is None:
        return None, None
    editable = Chem.RWMol(substrate)
    new = editable.AddAtom(Chem.Atom(9))
    editable.AddBond(idx, new, Chem.BondType.SINGLE)
    carbon = editable.GetAtomWithIdx(idx)
    carbon.SetNoImplicit(False)
    carbon.SetNumExplicitHs(0)  # One hydrogen makes way for the fluorine when valence is recomputed.
    changed = editable.GetMol()
    try:
        Chem.SanitizeMol(changed)
    except Exception:
        return None, None
    for site in sites:
        if environment(substrate, site) != environment(changed, site):
            return None, None
    return changed, idx


def attach(substrate, site, fragment, attached_in_fragment):
    """Put the recovered group on one hydroxyl oxygen of a substrate."""
    combined = Chem.RWMol(Chem.CombineMols(substrate, fragment))
    offset = substrate.GetNumAtoms()
    combined.AddBond(site, offset + attached_in_fragment, Chem.BondType.SINGLE)
    oxygen = combined.GetAtomWithIdx(site)
    oxygen.SetNoImplicit(False)
    oxygen.SetNumExplicitHs(0)
    product = combined.GetMol()
    try:
        Chem.SanitizeMol(product)
    except Exception:
        return None
    return product


def group_of(layout):
    """The arriving group as a standalone fragment, plus the index of its attachment atom."""
    product, match, attached = layout["product"], layout["match"], layout["attached"]
    mapped = set(match)
    keep, stack = {attached}, [attached]
    while stack:
        for neighbour in product.GetAtomWithIdx(stack.pop()).GetNeighbors():
            if neighbour.GetIdx() not in mapped and neighbour.GetIdx() not in keep:
                keep.add(neighbour.GetIdx())
                stack.append(neighbour.GetIdx())
    order = sorted(keep)
    fragment = Chem.RWMol(product)
    for idx in sorted(set(range(product.GetNumAtoms())) - keep, reverse=True):
        fragment.RemoveAtom(idx)
    loose = fragment.GetAtomWithIdx(order.index(attached))
    loose.SetNoImplicit(False)
    loose.SetNumExplicitHs(0)
    group = fragment.GetMol()
    try:
        Chem.SanitizeMol(group)
    except Exception:
        return None, None
    return group, order.index(attached)


def perturb(args):
    protocol = json.loads(args.protocol.read_text("utf-8-sig"))
    cases, skipped = [], {}
    targets, provenance = {}, {}
    for case_id, entry in protocol["predefined_targets"].items():
        layout = site_layout(entry["stage"], entry["targets"]["observed"])
        if layout is None:
            skipped[case_id] = "site layout could not be recovered"
            continue
        group, attached_in_group = group_of(layout)
        if group is None:
            skipped[case_id] = "arriving group could not be isolated"
            continue
        changed, touched = perturbed_substrate(layout["substrate"], layout["sites"])
        if changed is None:
            skipped[case_id] = "no remote C-H that leaves both sites unchanged"
            continue
        products = {}
        for site in layout["sites"]:
            built = attach(changed, site, group, attached_in_group)
            if built is None:
                products = {}
                break
            name = "observed_site" if site == layout["reacted"] else f"alt_{len(products)}"
            products[name] = canonical(built)
        if len(products) != len(layout["sites"]) or len(set(products.values())) != len(products):
            skipped[case_id] = "perturbed isomers are not distinct"
            continue
        donor = protocol["provenance"][case_id]["donor"]
        cases.append({"id": case_id, "reactants": [canonical(changed), donor],
                      "reagents": protocol["provenance"][case_id]["reagents"]})
        targets[case_id] = {"stage": canonical(changed), "targets": products}
        provenance[case_id] = {"source_case": case_id, "fluorinated_carbon": touched,
                               **{k: protocol["provenance"][case_id][k]
                                  for k in ("patent", "reaction_class", "donor", "reagents")}}
    args.inputs.parent.mkdir(parents=True, exist_ok=True)
    args.inputs.write_text(json.dumps({"cases": cases}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
    out = {"registered_utc": datetime.now(timezone.utc).isoformat(),
           "derived_from": {"protocol": args.protocol.name,
                            "sha256": hashlib.sha256(args.protocol.read_bytes()).hexdigest()},
           "design": "Every substrate of the recorded set gains one fluorine on a carbon at least four "
                     "bonds from each candidate hydroxyl oxygen, chosen so that both sites keep their "
                     "radius-2 surroundings. The reaction is then no longer a record anyone published, "
                     "while the question of which oxygen reacts is the same one. The endpoint is "
                     "agreement: does the model put the group on the same oxygen as before?",
           "limits": "The site that the unperturbed record reports is carried over as the expected site; "
                     "that transfer is an assumption about a remote substituent, not a measurement. A "
                     "fluorine still changes electron density, so disagreement is not proof of recall.",
           "blinded_input_sha256": hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
           "predefined_targets": targets, "provenance": provenance, "skipped": skipped}
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"perturbed": len(cases), "skipped": len(skipped)}, ensure_ascii=False))


def chosen_site(case):
    """Which registered isomer the model ranked highest, or None when it returned none of them."""
    ranked = sorted(((hits[0], name) for name, hits in case["target_ranks"].items() if hits))
    return ranked[0][1] if ranked else None


def consistency(args):
    """Compare the site the model prefers before and after the remote change.

    The two runs name their isomers independently, so the comparable statement is not which label
    each run picked but whether each run put the recorded site first.
    """
    recorded = {c["id"]: c for c in json.loads(args.recorded.read_text("utf-8-sig"))["results"]}
    changed = {c["id"]: c for c in json.loads(args.perturbed.read_text("utf-8-sig"))["results"]}
    rows, both, agree, before_right, after_right = [], 0, 0, 0, 0
    for case_id, case in changed.items():
        if case_id not in recorded:
            continue
        first_before, first_after = chosen_site(recorded[case_id]), chosen_site(case)
        kept_before = first_before == "observed"
        kept_after = first_after == "observed_site"
        comparable = bool(first_before) and bool(first_after)
        if comparable:
            both += 1
            agree += kept_before == kept_after
            before_right += kept_before
            after_right += kept_after
        rows.append({"id": case_id, "recorded_run_choice": first_before, "perturbed_run_choice": first_after,
                     "recorded_site_first_before": kept_before if first_before else None,
                     "recorded_site_first_after": kept_after if first_after else None,
                     "comparable": comparable})
    result = {"recorded_sha256": hashlib.sha256(args.recorded.read_bytes()).hexdigest(),
              "perturbed_sha256": hashlib.sha256(args.perturbed.read_bytes()).hexdigest(),
              "comparable": both,
              "same_verdict": {"count": agree, "rate": round(agree / both, 4) if both else None,
                               "wilson95": wilson(agree, both)},
              "recorded_site_first": {"before": before_right, "after": after_right,
                                      "before_rate": round(before_right / both, 4) if both else None,
                                      "after_rate": round(after_right / both, 4) if both else None,
                                      "wilson95_after": wilson(after_right, both)},
              "cases": rows,
              "interpretation": "Each run is read as one yes-or-no decision: did the model put the site the "
                                "patent records first among the isomers of that substrate? The paired "
                                "comparison asks how often that decision survives one fluorine placed away "
                                "from both sites. Runs that returned none of the registered isomers are not "
                                "comparable and are left out of every rate."}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: result[k] for k in ("comparable", "same_verdict", "recorded_site_first")},
                     ensure_ascii=False))



def summarize(args):
    """Put the recorded set, its perturbed twin, the rule baseline and the journal cases side by side."""
    def read_json(path):
        return json.loads(path.read_text("utf-8-sig"))

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    recorded = read_json(args.assessment)
    moved = read_json(args.consistency)
    journal = read_json(args.journal) if args.journal else None
    rows = [["특허 기록 반응 50건", str(recorded["total"]) + "건",
             f'{recorded["beats_alternatives"]["count"]}건 ({recorded["beats_alternatives"]["rate"]:.0%})',
             f'{recorded["top1"]["count"]}건 ({recorded["top1"]["rate"]:.0%})'],
            ["같은 기질에 먼 플루오린 하나", f'{moved["comparable"]}건',
             f'{moved["recorded_site_first"]["after"]}건 ({moved["recorded_site_first"]["after_rate"]:.0%})', "대조 없음"],
            ["규칙 기준선 · 1차>페놀>2차>3차", f'{recorded["rule_baseline"]["scored"]}건',
             f'{recorded["rule_baseline"]["correct"]}건 ({recorded["rule_baseline"]["rate"]:.0%})', "해당 없음"]]
    if journal:
        site = sum(1 for r in journal["results"]
                   if r["target_ranks"].get("terminal_major")
                   and (not r["target_ranks"].get("central")
                        or r["target_ranks"]["terminal_major"][0] < r["target_ranks"]["central"][0]))
        top = sum(1 for r in journal["results"] if r["target_ranks"].get("terminal_major") == [1])
        rows.append(["코퍼스 밖 문헌 반응", f'{len(journal["results"])}건', f"{site}건", f"{top}건"])
    result = {"columns": ["시험 세트", "대조한 사례", "기록된 자리를 1순위로", "완전 구조 1순위"], "rows": rows,
              "model": "sagawa/ReactionT5v2-forward-USPTO_MIT",
              "statistics": {"top1_wilson95": recorded["top1"]["wilson95"],
                             "site_wilson95": recorded["beats_alternatives"]["wilson95"],
                             "perturbed_wilson95": moved["recorded_site_first"]["wilson95_after"],
                             "rule_wilson95": recorded["rule_baseline"]["wilson95"],
                             "uniform_choice": recorded["rule_baseline"]["uniform_choice_expectation"],
                             "model_vs_rule": recorded["model_vs_rule"]},
              "sources_sha256": {str(path): sha(path) for path in
                                 [args.assessment, args.consistency] + ([args.journal] if args.journal else [])},
              "reading": "The recorded set says what the model reproduces, the perturbed twin says whether "
                         "that survives when the reaction is no longer on record, the rule baseline says how "
                         "much of it a four-line preference order already gives, and the journal cases are "
                         "the only ones outside the patent corpus the training data is drawn from."}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result["rows"], ensure_ascii=False))



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="mode", required=True)
    pick = subs.add_parser("select")
    pick.add_argument("--corpus", type=Path, required=True)
    pick.add_argument("--inputs", type=Path, required=True)
    pick.add_argument("--protocol", type=Path, required=True)
    pick.add_argument("--pool", type=Path)
    pick.add_argument("--size", type=int, default=30)
    pick.add_argument("--seed", type=int, default=20261213)
    pick.add_argument("--limit", type=int)
    pick.add_argument("--verify", action="store_true")
    pick.set_defaults(run=select)
    grade = subs.add_parser("assess")
    grade.add_argument("--protocol", type=Path, required=True)
    grade.add_argument("--scored", type=Path, required=True)
    grade.add_argument("--out", type=Path, required=True)
    grade.set_defaults(run=assess)
    shift = subs.add_parser("perturb")
    shift.add_argument("--protocol", type=Path, required=True)
    shift.add_argument("--inputs", type=Path, required=True)
    shift.add_argument("--out", type=Path, required=True)
    shift.set_defaults(run=perturb)
    agree = subs.add_parser("consistency")
    agree.add_argument("--recorded", type=Path, required=True)
    agree.add_argument("--perturbed", type=Path, required=True)
    agree.add_argument("--out", type=Path, required=True)
    agree.set_defaults(run=consistency)
    brief = subs.add_parser("summarize")
    brief.add_argument("--assessment", type=Path, required=True)
    brief.add_argument("--consistency", type=Path, required=True)
    brief.add_argument("--journal", type=Path)
    brief.add_argument("--out", type=Path, required=True)
    brief.set_defaults(run=summarize)
    args = parser.parse_args()
    args.run(args)
