"""Draw chemically defined comparison panels and the forward steps in an evidence index."""
import io
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from rdkit import Chem
from rdkit.Chem import rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D

INK = "#183746"
BLUE, GOLD = (0.40, 0.79, 0.94), (1.0, 0.73, 0.35)


def font(size):
    for item in (os.getenv("SYNTHESIS_FONT"), "C:/Windows/Fonts/malgun.ttf",
                 "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                 "/System/Library/Fonts/AppleSDGothicNeo.ttc"):
        if item and Path(item).exists():
            return ImageFont.truetype(item, size)
    raise RuntimeError("Set SYNTHESIS_FONT to a Korean TTF/TTC font.")


def molecule(smiles, width, height, colors=None, scaffold=None, changed=None):
    mol = Chem.MolFromSmiles(smiles)
    if not mol:
        raise ValueError(f"Invalid SMILES {smiles}")
    bond_colors = {}
    if changed:
        for bond in mol.GetBonds():
            pair=tuple(sorted((bond.GetBeginAtom().GetAtomMapNum(),bond.GetEndAtom().GetAtomMapNum())))
            if pair in changed:
                bond_colors[bond.GetIdx()]=changed[pair]
    for atom in mol.GetAtoms():
        atom.SetAtomMapNum(0)
    rdDepictor.Compute2DCoords(mol)
    if scaffold is not None:
        rdDepictor.GenerateDepictionMatching2DStructure(mol, scaffold)
    drawer = rdMolDraw2D.MolDraw2DCairo(width, height)
    drawer.drawOptions().padding = 0.10
    drawer.DrawMolecule(mol, highlightAtoms=list(colors or {}),highlightBonds=list(bond_colors),
                        highlightAtomColors=colors or {}, highlightBondColors=bond_colors)
    drawer.FinishDrawing()
    return Image.open(io.BytesIO(drawer.GetDrawingText())).convert("RGB")


def centered(draw, point, text, size):
    draw.text(point, text, font=font(size), fill=INK, anchor="mm")


def draw_tree(tree,path):
    nodes,edges=[],[]
    next_row=0
    def assign(node,depth):
        nonlocal next_row
        children=[assign(c,depth+1) for c in node["children"]]
        if children:
            y=sum(pos[1] for pos in children)/len(children)
        else:
            y=next_row
            next_row+=1
        pos=(depth,y)
        nodes.append((node,pos))
        edges.extend((child,pos) for child in children)
        return pos
    assign(tree,0)
    max_depth=max(pos[0] for _,pos in nodes)
    tile_w,tile_h=420,254
    canvas=Image.new("RGB",((max_depth+1)*tile_w+30,next_row*tile_h+12),"white")
    pen=ImageDraw.Draw(canvas)
    def center(pos):
        return ((max_depth-pos[0])*tile_w+tile_w//2+15,pos[1]*tile_h+tile_h//2+5)
    for a,b in edges:
        ax,ay=center(a)
        bx,by=center(b)
        px=bx-155
        pen.line([(ax+155,ay),(ax+190,ay),(px-18,by),(px,by)], fill="#617882",width=4)
        pen.polygon([(px,by),(px-11,by-6),(px-11,by+6)],fill="#617882")
    for node,pos in nodes:
        x,y=center(pos)
        border="#427F78" if node["stock"] else "#A9B8BC"
        pen.rounded_rectangle((x-150,y-112,x+150,y+112),radius=12,outline=border,width=3)
        canvas.paste(molecule(node["smiles"],288,141),(int(x-144),int(y-101)))
        name=node["label"] or ("경로 중간체" if node["children"] else "전구체")
        size=23
        while size>12 and font(size).getlength(name)>276:
            size-=1
        centered(pen,(x,y+58),name,size)
        status=("표적" if pos[0]==0 else ("재고 확인" if node["stock"] else ("중간체" if node["children"] else "재고 미확인")))
        centered(pen,(x,y+91),status,18)
    canvas.save(path)


def figures(target, evidence, out):
    out.mkdir(parents=True, exist_ok=True)
    panels = target.get("comparison") or [target]
    fork = target.get("comparison_fork") if len(panels) == 3 else None
    width = 580
    page = Image.new("RGB", (1420,584) if fork else (width*len(panels), 395), "white")
    draw = ImageDraw.Draw(page)
    scaffold_smiles = target.get("comparison_scaffold")
    scaffold = Chem.MolFromSmiles(scaffold_smiles) if scaffold_smiles else None
    if scaffold is not None:
        rdDepictor.Compute2DCoords(scaffold)
    for index, panel in enumerate(panels):
        smiles = panel["smiles"]
        colors = {}
        if scaffold is not None:
            match = Chem.MolFromSmiles(smiles).GetSubstructMatch(scaffold)
            if not match:
                raise ValueError("Comparison scaffold does not match a panel.")
            colors = {match[i]:col for i,col in zip(target["comparison_oxygen_offsets"], (BLUE, GOLD))}
        if fork:
            if index == 0:
                page.paste(molecule(smiles, 510, 228, colors, scaffold), (0,174))
                centered(draw,(255,151),panel["name"],30)
                centered(draw,(255,400),panel.get("detail",""),24)
            else:
                y=0 if index==1 else 289
                page.paste(molecule(smiles,625,192,colors,scaffold),(786,y+47))
                centered(draw,(1096,y+29),panel["name"],30)
                centered(draw,(1096,y+255),panel.get("detail",""),24)
        else:
            start = width*index
            page.paste(molecule(smiles, width, 260, colors, scaffold), (start, 54))
            centered(draw, (start+width//2, 35), panel["name"], 32)
            centered(draw, (start+width//2, 350), panel.get("detail", ""), 26)
            if index:
                draw.line((start, 22, start, 372), fill="#d1dfe4", width=2)
    if fork:
        for y,caption,color in zip((148,433),fork,("#2876a9","#aa5d20"),strict=True):
            draw.line([(500,290),(540,290),(583,y),(772,y)],fill=color,width=4)
            draw.polygon([(772,y),(755,y-8),(755,y+8)],fill=color)
            draw.text((675,y-23),caption,font=font(24),anchor="mm",fill=color)
    page.save(out / "structures.png")
    inventory = {"structures":{"file":"figures/structures.png","caption":target.get("comparison_caption","표적 분자 구조")}}
    alternatives=evidence.get("alternatives",[])
    if alternatives:
        w=650
        card=Image.new("RGB",(w*len(alternatives),385),"white")
        pen=ImageDraw.Draw(card)
        legend=evidence["alternative_legend"]
        for i,item in enumerate(alternatives):
            mol=Chem.MolFromSmiles(item["smiles"])
            highlights={}
            for (smarts,offset),color in zip(legend.get("highlights",[]),(BLUE,GOLD)):
                match=mol.GetSubstructMatch(Chem.MolFromSmarts(smarts))
                if match:
                    highlights[match[offset]]=color
            card.paste(molecule(item["smiles"],w,250,highlights),(i*w,57))
            centered(pen,(i*w+w//2,30),item["name"],32)
            centered(pen,(i*w+w//2,338),item["detail"],24)
        card.save(out/"alternatives.png")
        inventory["alternatives"]={"file":"figures/alternatives.png","caption":legend["caption"]}
    for key,tree in evidence.get("trees",{}).items():
        draw_tree(tree["root"],out/(key+".png"))
        inventory[key]={"file":"figures/"+key+".png","caption":tree["caption"]}
    for index, step in enumerate(evidence.get("steps", []), 1):
        mapped = step.get("mapped_reaction_smiles")
        left, _, right = (mapped or step["reaction_smiles"]).split(">")
        reactants, products = left.split("."), right.split(".")
        changes={}
        if mapped:
            left_mol,right_mol=Chem.MolFromSmiles(left),Chem.MolFromSmiles(right)
            common={a.GetAtomMapNum() for a in left_mol.GetAtoms()} & {a.GetAtomMapNum() for a in right_mol.GetAtoms()}
            common.discard(0)
            def bonds(mol):
                result={}
                for bond in mol.GetBonds():
                    pair=tuple(sorted([bond.GetBeginAtom().GetAtomMapNum(),bond.GetEndAtom().GetAtomMapNum()]))
                    if all(num in common for num in pair):
                        result[pair]=bond.GetBondTypeAsDouble()
                return result
            orig,final=bonds(left_mol),bonds(right_mol)
            changes={pair:GOLD for pair in orig.keys()-final.keys()}
            changes.update({pair:BLUE for pair in final.keys()-orig.keys()})
            changes.update({pair:(0.78,0.62,0.86) for pair in orig.keys()&final.keys() if orig[pair]!=final[pair]})
        tile = min(495, 1880//max(1,len(reactants)+len(products)))
        w = tile*(len(reactants)+len(products)) + 166
        drawing = Image.new("RGB", (w, 390), "white")
        pen = ImageDraw.Draw(drawing)
        x = 0
        for side, group in enumerate((reactants, products)):
            if side:
                pen.line((x+12, 163, x+142, 163), fill=INK, width=5)
                pen.polygon([(x+149,163),(x+124,151),(x+124,175)], fill=INK)
                x += 166
            for j, smi in enumerate(group):
                drawing.paste(molecule(smi, tile, 280, changed=changes), (x, 15))
                if j:
                    centered(pen, (x, 163), "+", 35)
                names = step.get("products" if side else "reactants", [])
                if j < len(names):
                    name=names[j]
                    if len(name)>26:
                        name=("생성물" if side else "반응물")+f" {j+1}"
                    centered(pen, (x+tile//2, 326), name, min(26,max(16,tile//max(1,len(name)))))
                x += tile
        key = f"step-{index}"
        drawing.save(out / (key+".png"))
        caption=step["label"]
        if changes:
            caption+=". 양쪽에 남는 원자의 결합을 비교했다. "
            legend=[name for color,name in [(BLUE,"파랑은 새 결합"),(GOLD,"주황은 끊어진 결합"),((0.78,0.62,0.86),"보라는 결합 차수 변화")] if color in changes.values()]
            caption+=", ".join(legend)+"에 해당한다."
        inventory[key] = {"file":"figures/"+key+".png","caption":caption}
    for key,plot in evidence.get("plots",{}).items():
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
        from matplotlib.font_manager import FontProperties
        face = FontProperties(fname=font(14).path)
        fig, ax = plt.subplots(figsize=(6.8,2.35), layout="constrained")
        for i,series in enumerate(plot["rows"]):
            ax.plot(series[1:], [i,i], color="#a3afa9", linewidth=2)
            for j,(value,color) in enumerate(zip(series[1:],["#176a8b","#ae6321"],strict=True)):
                ax.scatter(value,i,s=60,color=color,marker=["o","s"][j],zorder=3,
                           label=plot["labels"][j] if i==0 else None)
        ax.set_yticks(range(len(plot["rows"])),[row[0] for row in plot["rows"]],fontproperties=face)
        ax.set_ylim(len(plot["rows"])-0.55,-0.55)
        ax.set_xlabel(plot["axis"],fontproperties=face)
        ax.legend(prop=face,loc="lower center",bbox_to_anchor=(0.5,1.0),ncol=2,frameon=False)
        ax.spines[["top","right","left"]].set_visible(False)
        ax.grid(axis="x",color="#DEE5E3")
        fig.savefig(out/(key+".png"),dpi=220)
        plt.close(fig)
        inventory[key] = {"file":"figures/"+key+".png","caption":plot["caption"]}
    return inventory
