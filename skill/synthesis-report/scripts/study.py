"""Start a new compound study or extract condition-model inputs from its recorded route trees."""
import argparse
import json
from pathlib import Path

from rdkit import Chem


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def new_file(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(value,f,ensure_ascii=False,indent=2)
        f.write("\n")


def extract(study):
    target=Chem.MolToSmiles(Chem.MolFromSmiles(load(study/"input.json")["smiles"]))
    rows=[]
    def add(rxn,prefix,kind,source,mapped=None):
        number=sum(r["kind"]==kind for r in rows)+1
        rows.append({"id":prefix+str(number),"kind":kind,"source":source.relative_to(study).as_posix(),
                     "reaction_smiles":rxn,"reaction_class":"분류 확인 전",
                     "matches_buchwald_hartwig":False,"contains_training_conditions":False})
        if mapped:
            rows[-1]["mapped_reaction_smiles"]=mapped
    case=study/"raw"/"synthex"
    if (case/"manifest.json").is_file():
        manifest=load(case/"manifest.json")
        if Chem.MolToSmiles(Chem.MolFromSmiles(manifest["target"]))!=target:
            raise ValueError("SynthEx target mismatch.")
        reviewed=case/"reviewed_routes.tree.json"
        source=reviewed if ("reviewed_routes" in manifest["completed_stages"] and reviewed.is_file()) else case/"routes.tree.json"
        if source.is_file():
            def visit(node):
                for child in node.get("children",[]):
                    visit(child)
                if node.get("reaction_smiles"):
                    add(node["reaction_smiles"],"S","synthex_route",source,node.get("mapped_reaction_smiles"))
            tree=load(source)
            if tree:
                visit(tree[0])
    source=study/"raw"/"aizynth"/"baseline.json"
    if source.is_file():
        result=load(source)
        if Chem.MolToSmiles(Chem.MolFromSmiles(result["input_smiles"]))!=target:
            raise ValueError("AiZynthFinder target mismatch.")
        for route in result.get("routes",[])[:1]:
            for step in route["forward_steps"]:
                add(step["reaction_smiles"],"A","aizynth_route",source)
    if not rows:
        raise ValueError("No forward step in the selected route checkpoints.")
    return {"target_smiles":target,"reactions":rows}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode",required=True)
    init=modes.add_parser("init")
    init.add_argument("--name",required=True)
    init.add_argument("--smiles",required=True)
    init.add_argument("--source",required=True)
    init.add_argument("--study",type=Path,required=True)
    init.add_argument("--question",default="각 합성 단계의 경로·조건·수율에 어떤 근거가 있는가?")
    step=modes.add_parser("steps")
    step.add_argument("--study",type=Path,required=True)
    step.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.mode=="init":
        mol=Chem.MolFromSmiles(args.smiles)
        if mol is None:
            parser.error("Invalid SMILES.")
        new_file(args.study/"input.json",{"name":args.name,"smiles":Chem.MolToSmiles(mol),
                                          "source":args.source,"question":args.question,"references":[]})
    else:
        new_file(args.out,extract(args.study))
