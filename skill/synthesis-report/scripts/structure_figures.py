"""Draw chemically defined comparison panels and the forward steps in an evidence index."""
import io
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from rdkit import Chem
from rdkit.Chem import rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D

INK = "#183746"
BLUE, GOLD = (0.40, 0.79, 0.94), (1.0, 0.73, 0.35)
STEP_INK, STEP_ACCENT = "#43606B", "#14698C"


def font(size):
    for item in (os.getenv("SYNTHESIS_FONT"), "C:/Windows/Fonts/malgun.ttf",
                 "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                 "/System/Library/Fonts/AppleSDGothicNeo.ttc"):
        if item and Path(item).exists():
            return ImageFont.truetype(item, size)
    raise RuntimeError("Set SYNTHESIS_FONT to a Korean TTF/TTC font.")


def molecule(smiles, width, height, colors=None, scaffold=None, changed=None, atom_notes=None):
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
    for index, note in (atom_notes or {}).items():
        mol.GetAtomWithIdx(index).SetProp("atomNote", note)
    rdDepictor.Compute2DCoords(mol)
    if scaffold is not None:
        rdDepictor.GenerateDepictionMatching2DStructure(mol, scaffold)
    drawer = rdMolDraw2D.MolDraw2DCairo(width, height)
    drawer.drawOptions().padding = 0.10
    drawer.drawOptions().annotationFontScale = 0.82
    drawer.DrawMolecule(mol, highlightAtoms=list(colors or {}),highlightBonds=list(bond_colors),
                        highlightAtomColors=colors or {}, highlightBondColors=bond_colors)
    drawer.FinishDrawing()
    return Image.open(io.BytesIO(drawer.GetDrawingText())).convert("RGB")


def centered(draw, point, text, size):
    draw.text(point, text, font=font(size), fill=INK, anchor="mm")


STEP_ID = re.compile(r"[A-Z][A-Za-z]?\d+")


def step_aliases(evidence):
    """Second names of a step, taken from the tables that print both ids for one reaction.

    A row whose first cell joins two ids ("A2 / S1") is the record that the two names mean
    the same stage, so a drawing can write the lone alias as A2(S1) without a per-target
    branch here. Only an id that no numbered step uses is treated as the alias.
    """
    primary = {step["label"].split(" · ",1)[0] for step in evidence.get("steps",[])}
    aliases = {}
    for table in evidence.get("tables",{}).values():
        for row in table["rows"]:
            ids = [piece.strip() for piece in str(row[0]).split("/")]
            if len(ids) != 2 or not all(STEP_ID.fullmatch(i) for i in ids):
                continue
            named = [i for i in ids if i in primary]
            other = [i for i in ids if i not in primary]
            if len(named) == 1 and len(other) == 1:
                aliases[other[0]] = f"{named[0]}({other[0]})"
    return aliases


def with_aliases(text, aliases):
    for alias, combined in aliases.items():
        text = re.sub(rf"(?<![A-Za-z0-9(]){re.escape(alias)}(?![A-Za-z0-9)])", combined, text)
    return text


def step_badges(evidence):
    """Map each forward step to the short ID the report cites it by (A1, A2, R5 ...).

    The key is the reaction itself — product name plus the set of reactant names — so a tree
    drawn for any target picks up the same IDs its tables use, with no per-target branch here.
    A step the tables print under two ids is badged with the same combined form they use.
    """
    combined = {value.split("(", 1)[0]: value for value in step_aliases(evidence).values()}
    badges = {}
    for step in evidence.get("steps", []):
        marker = step["label"].split("·")[0].strip()
        if not marker:
            continue
        marker = combined.get(marker, marker)
        for product in step["products"]:
            badges[(product, tuple(sorted(step["reactants"])))] = marker
    return badges


def reaction_key(node):
    return (node["label"] or "", tuple(sorted(child["label"] or "" for child in node["children"])))


def draw_step_badge(pen, point, text, accent):
    """A reaction ID that sits on its arrow, on an opaque plate so no stroke shows through."""
    face = font(26)
    half = face.getlength(text)/2 + 15
    x, y = point
    pen.rounded_rectangle((x-half, y-22, x+half, y+22), radius=11,
                          fill="white", outline=accent, width=3)
    pen.text((x, y), text, font=face, fill=accent, anchor="mm")


def linear_sequence(root):
    """Keep every input. A route with parallel syntheses needs the full tree instead."""
    sequence = []
    node = root
    while node["children"]:
        children = node["children"]
        growing = [c for c in children if c["children"]]
        if len(growing) > 1 or len(children) > 2:
            return []
        main = growing[0] if growing else children[0]
        other = next((c for c in children if c is not main), None)
        if other and not other["label"]:
            return []
        sequence.append((node, other))
        node = main
    return [(node, None), *reversed(sequence)]


def draw_folded_route(sequence, path):
    cols, card_w, card_h, gutter, margin = 3, 470, 320, 70, 14
    rows = (len(sequence) + cols - 1) // cols
    canvas = Image.new("RGB", (2*margin + cols*card_w + (cols-1)*gutter,
                               2*margin + rows*card_h + (rows-1)*gutter), "white")
    pen = ImageDraw.Draw(canvas)
    positions = []
    for index, (node, reagent) in enumerate(sequence):
        row, col = divmod(index, cols)
        if row % 2:
            col = cols - 1 - col
        x, y = margin + col*(card_w+gutter), margin + row*(card_h+gutter)
        positions.append((x,y))
        pen.rounded_rectangle((x,y,x+card_w,y+card_h),radius=15,outline="#A3BAB9",width=3)
        tag = "출발물질" if index == 0 else f"{index}단계"
        status = "재고 등재" if node["stock"] else ("표적" if index == len(sequence)-1 else
                                                  ("중간체" if node["children"] else "재고 미등재"))
        pen.text((x+18,y+10),tag,font=font(27),fill="#195B65")
        pen.text((x+card_w-16,y+12),status,font=font(23),anchor="ra",fill="#4B5D64")
        canvas.paste(molecule(node["smiles"],card_w-16,161),(x+8,y+55))
        name = node["label"] or ("중간체" if node["children"] else "출발물질")
        size = 31
        while size > 18 and font(size).getlength(name) > card_w-24:
            size -= 1
        centered(pen,(x+card_w//2,y+237),name,size)
        if reagent:
            caption = "+ " + reagent["label"] + (" · 재고 등재" if reagent["stock"] else " · 재고 미등재")
            size = 25
            while size > 17 and font(size).getlength(caption) > card_w-20:
                size -= 1
            pen.line((x+12,y+265,x+card_w-12,y+265), fill="#D2DDDE", width=2)
            centered(pen,(x+card_w//2,y+291),caption,size)
    for (x,y), (nx,ny) in zip(positions,positions[1:]):
        if y != ny:
            start=(x+card_w//2,y+card_h+5); end=(start[0],ny-5); dx,dy=0,1
        else:
            dx,dy=(1 if nx>x else -1),0
            start=(x+card_w+5 if dx>0 else x-5,y+card_h//2)
            end=(nx-5 if dx>0 else nx+card_w+5,start[1])
        ex,ey=end
        pen.line((start,end),fill="#366875",width=5)
        pen.polygon((end,(ex-16*dx+8*dy,ey-16*dy-8*dx),
                     (ex-16*dx-8*dy,ey-16*dy+8*dx)),fill="#366875")
    canvas.save(path)


def draw_tree(tree,path,badges=None,overrides=None):
    sequence = linear_sequence(tree)
    if len(sequence) >= 5:
        draw_folded_route(sequence, path)
        return
    badges, overrides = badges or {}, overrides or {}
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
        status=("표적" if pos[0]==0 else ("재고 확인" if node["stock"] else ("중간체" if node["children"] else "재고 미등재")))
        centered(pen,(x,y+91),status,18)
    for node,pos in nodes:
        if not node["children"]:
            continue
        marker = overrides.get(node["label"]) or badges.get(reaction_key(node))
        if not marker:
            continue
        x,y=center(pos)
        draw_step_badge(pen,(x-210,y-40),marker,STEP_ACCENT if pos[0]==0 else STEP_INK)
    canvas.save(path)


def figures(target, evidence, out):
    out.mkdir(parents=True, exist_ok=True)
    panels = target.get("comparison") or [target]
    fork = target.get("comparison_fork") if len(panels) == 3 else None
    width = 580
    page = Image.new("RGB", (width*len(panels), 410 if fork else 395), "white")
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
            x = index * width
            notes = ({match[i]: str(i+1) for i in target["comparison_oxygen_offsets"]}
                     if scaffold is not None else {})
            title = "기준 구조" if index == 0 else fork[index-1]
            color = ("#3E5963","#14698C","#97571D")[index]
            draw.text((x+width//2,27),title,font=font(30),anchor="mm",fill=color)
            centered(draw,(x+width//2,76),panel["name"],38)
            page.paste(molecule(smiles,width-16,224,colors,scaffold,atom_notes=notes),(x+8,100))
            centered(draw,(x+width//2,362),panel.get("detail",""),29)
            if index:
                draw.line((x,12,x,383),fill="#CCD9D9",width=3)
        else:
            start = width*index
            page.paste(molecule(smiles, width, 260, colors, scaffold), (start, 54))
            centered(draw, (start+width//2, 35), panel["name"], 32)
            centered(draw, (start+width//2, 350), panel.get("detail", ""), 26)
            if index:
                draw.line((start, 22, start, 372), fill="#d1dfe4", width=2)
    page.save(out / "structures.png")
    inventory = {"structures":{"file":"figures/structures.png","caption":target.get("comparison_caption","표적 분자 구조")}}
    alternatives=evidence.get("alternatives",[])
    aliases=step_aliases(evidence)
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
            centered(pen,(i*w+w//2,30),with_aliases(item["name"],aliases),32)
            centered(pen,(i*w+w//2,338),with_aliases(item["detail"],aliases),24)
        card.save(out/"alternatives.png")
        inventory["alternatives"]={"file":"figures/alternatives.png",
                                   "caption":with_aliases(legend["caption"],aliases)}
    badges = step_badges(evidence)
    for key,tree in evidence.get("trees",{}).items():
        draw_tree(tree["root"],out/(key+".png"),badges,tree.get("step_labels"))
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
            caption+=". 반응 전후 유지되는 원자 사이의 결합 변화를 표시했다. "
            legend=[name for color,name in [(BLUE,"파랑은 새 결합"),(GOLD,"주황은 끊어진 결합"),((0.78,0.62,0.86),"보라는 결합 차수 변화")] if color in changes.values()]
            caption+=", ".join(legend)+"에 해당한다."
        inventory[key] = {"file":"figures/"+key+".png","caption":caption}
    for key,plot in evidence.get("plots",{}).items():
        if plot.get("type") == "structure_ranks":
            panels = plot["panels"]
            w, h = 600, 237
            columns = 3 if len(panels) > 4 else 2
            sheet = Image.new("RGB",(columns*w, ((len(panels)+columns-1)//columns)*h),"white")
            pen = ImageDraw.Draw(sheet)
            for i, item in enumerate(panels):
                row, col = divmod(i, columns)
                x, y = col*w, row*h
                scaffold = None
                location = {}
                if substrate := item.get("align_to"):
                    scaffold = Chem.MolFromSmiles(substrate)
                    rdDepictor.Compute2DCoords(scaffold)
                    product = Chem.MolFromSmiles(item["smiles"])
                    sites = product.GetSubstructMatches(Chem.MolFromSmarts(item["site_smarts"]))
                    if len(sites) != 1 or not product.HasSubstructMatch(scaffold):
                        raise ValueError("The highlighted regioisomer site or substrate is ambiguous.")
                    location[sites[0][0]] = BLUE if item["position"]=="terminal" else GOLD
                sheet.paste(molecule(item["smiles"], w-22, h-82, location, scaffold), (x+11, y+39))
                centered(pen, (x+w//2, y+24), item["title"], 30)
                centered(pen, (x+w//2, y+h-24), item["rank"], 28)
            for x in range(w, sheet.width, w):
                pen.line((x, 10, x, sheet.height-10), fill="#CDDBDE", width=2)
            for y in range(h, sheet.height, h):
                pen.line((12, y, sheet.width-12, y), fill="#CDDBDE", width=2)
            sheet.save(out/(key+".png"))
            inventory[key] = {"file":"figures/"+key+".png", "caption":plot["caption"]}
            continue
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
        from matplotlib.font_manager import FontProperties
        face = FontProperties(fname=font(14).path)
        if plot.get("type") == "yield_error_distance":
            fig, axes = plt.subplots(2, 1, sharex=True, figsize=(7.4, 3.45), layout="constrained",
                                     gridspec_kw={"height_ratios":[3.1, 1.15], "hspace":.02})
            ax, lane = axes
            for panel in axes:
                panel.axvspan(plot["max_test_distance"], 1, color="#FCF0E3", zorder=0)
                if panel is ax:
                    panel.axvline(plot["max_test_distance"], color="#A36C39", lw=1, ls="--")
                panel.spines[["top","right"]].set_visible(False)
            x, y = zip(*plot["points"], strict=True)
            ax.scatter(x,y, s=13, alpha=.43, color="#487989", edgecolors="none",
                       label=f"시험 반응 {len(x)}건")
            bins = plot["bins"]
            bx = [r["median_distance"] for r in bins]
            med = [r["median"] for r in bins]
            ax.errorbar(bx, med, yerr=[[r["median"]-r["q25"] for r in bins],
                                       [r["q75"]-r["median"] for r in bins]],
                        marker="D", ms=5, capsize=3, color="#163E56", lw=1.8, linestyle="none",
                        label="거리 구간별 중앙값과 사분위 범위")
            ax.set_ylabel("수율 절대오차 (%p)",fontproperties=face)
            ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(-.01,1.22), ncol=2, prop=face)
            ax.grid(axis="y", color="#D8E2E5", linewidth=.6)
            ax.set_axisbelow(True)
            ax.tick_params(axis="x",bottom=False)
            ax.text(.985,.95,"시험 범위 밖",transform=ax.transAxes,ha="right",va="top",
                    color="#87461E",fontproperties=face)
            targets=plot["targets"]
            for i, row in enumerate(targets):
                d=row["distance"]
                lane.plot(d, i, marker="v", markersize=6, color="#A74C1D")
                lane.annotate(f'{row["stage"]}   {d:.3f}',(d,i),xytext=(-7,0),textcoords="offset points",
                              ha="right",va="center",color="#693C26",fontproperties=face)
            lane.set(ylim=(len(targets)-.52,-.50), xlim=(-.025,1.0), yticks=[])
            lane.set_ylabel("표적 위치",fontproperties=face)
            lane.set_xlabel("가장 가까운 학습 반응까지의 거리 (1 - Tanimoto 유사도)",fontproperties=face)
            lane.spines["left"].set_visible(False)
            fig.savefig(out/(key+".png"),dpi=230,facecolor="white")
            plt.close(fig)
            inventory[key]={"file":"figures/"+key+".png","caption":plot["caption"]}
            continue
        if plot.get("type") == "literature_yields":
            fig, ax = plt.subplots(figsize=(7, 2.25), layout="constrained")
            series = [("Yield-BERT", "#31629B", "o"), ("DRFP 회귀", "#A55214", "s"), ("특허 분석 수율", "#14634F", "D")]
            for y, row in enumerate(plot["rows"]):
                ax.hlines(y, 0, 100, color="#CAD5D6", linewidth=1.2)
                for value, (label, color, marker) in zip(row[1:], series, strict=True):
                    ax.scatter(value, y, color=color, marker=marker, s=52, zorder=3, label=label if y == 0 else None)
                    ax.annotate(f"{value:.1f}%", (value, y), xytext=(0, 7), textcoords="offset points",
                                ha="center", fontsize=9, color=color, weight="bold")
            ax.set_xlim(-1, 102)
            ax.set_ylim(len(plot["rows"])-.53, -.58)
            ax.set_yticks(range(len(plot["rows"])), [r[0] for r in plot["rows"]], fontproperties=face)
            ax.set_xlabel("수율 (%)", fontproperties=face)
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(axis="y", length=0)
            ax.legend(prop=face, loc="lower center", bbox_to_anchor=(.5, 1), ncol=3, frameon=False)
            fig.savefig(out/(key+".png"), dpi=220)
            plt.close(fig)
            inventory[key] = {"file":"figures/"+key+".png", "caption":plot["caption"]}
            continue
        if plot.get("type") in ("neighbour_distances", "temperature_boiling"):
            from matplotlib.ticker import MaxNLocator
            is_similarity = plot["type"] == "neighbour_distances"
            n = len(plot["targets"]) + 1 if is_similarity else len(plot["rows"])
            fig, ax = plt.subplots(figsize=(7.5, 0.5*n+0.83), layout="constrained")
            if is_similarity:
                reference = sorted(plot["reference"])
                median = plot["median"]
                ax.hlines(0,reference[0],reference[-1],lw=2.5,color="#558085")
                ax.plot(reference,[0]*len(reference),linestyle="none",marker="|",color="#497980",alpha=.30,markersize=12)
                ax.scatter([reference[0],median],[0,0], marker="D",color="#215B64",s=35,zorder=3)
                for name,val in (("최솟값",reference[0]),("중앙값",median)):
                    ax.annotate(f"{name} {val:.4f}",(val,0),xytext=(0,12),textcoords="offset points",
                                ha="center",fontproperties=face,color="#214B53")
                labels = [f"시험 반응 {len(reference)}건"]
                for pos,(name,value) in enumerate(plot["targets"],1):
                    labels.append(name)
                    ax.scatter(value,pos,marker="o",color="#AE5B22",s=55,zorder=3)
                    ax.annotate(f"{value:.4f}",(value,pos),xytext=(9,0),textcoords="offset points",
                                va="center",fontsize=11,color="#833F18")
                ax.set(xlim=(-.015,1.03),ylim=(n-.55,-.85))
                ax.set_xlabel("가장 닮은 학습 반응과의 지문 유사도",fontproperties=face)
            else:
                labels = []
                # Labels sit the same gap outside each marker: the dot's top edge, the bar's bottom end.
                dot_area, bar_size, gap = 58, 16, 4
                dot_radius = dot_area**.5/2
                for pos,row in enumerate(plot["rows"]):
                    temp, boiling = row["temperature"], row["boiling"]
                    labels.append(f'{row["stage"]} · {row["solvent"]}\n{row["model"]}')
                    ax.hlines(pos,temp,boiling,color="#8DA6AA",linewidth=2)
                    ax.scatter(temp,pos,s=dot_area,color="#12677E",zorder=3)
                    ax.plot(boiling,pos,marker="|",color="#A55320",markersize=bar_size,markeredgewidth=3)
                    ax.annotate(f"{temp:g}",(temp,pos),xytext=(0,dot_radius+gap),textcoords="offset points",
                                ha="center",va="bottom",color="#085870",fontsize=10)
                    ax.annotate(f'{boiling:g} ({row["source"]})',(boiling,pos),xytext=(0,-(bar_size/2+gap)),
                                textcoords="offset points",ha="center",va="top",fontproperties=face,color="#803F13")
                endpoints = [r[k] for r in plot["rows"] for k in ("temperature","boiling")]
                margin = max((max(endpoints)-min(endpoints))*.14,3)
                ax.set(xlim=(min(min(endpoints)-margin,0),max(endpoints)+margin),ylim=(n-.41,-.53))
                ax.xaxis.set_major_locator(MaxNLocator(nbins=7))
                ax.set_xlabel("온도 (°C)",fontproperties=face)
            ax.set_yticks(range(n),labels,fontproperties=face)
            ax.tick_params(axis="y",length=0,pad=8)
            ax.spines[["top","right","left"]].set_visible(False)
            ax.grid(axis="x",color="#DAE4E5",linewidth=.7)
            ax.set_axisbelow(True)
            fig.savefig(out/(key+".png"),dpi=200,facecolor="white")
            plt.close(fig)
            inventory[key]={"file":"figures/"+key+".png","caption":plot["caption"]}
            continue
        if plot.get("type") == "similarity_cdf":
            values=sorted(plot["reference"])
            fig,ax=plt.subplots(figsize=(7.2,2.75),layout="constrained")
            ax.step([0,*values,1],[0,*[100*i/len(values) for i in range(1,len(values)+1)],100],
                    where="post",color="#287087",linewidth=2.1,label=f"시험 반응 {len(values)}건")
            ax.scatter(plot["targets"],[0]*len(plot["targets"]),marker="^",s=65,color="#ab601c",
                       zorder=3,label=f'합성 단계 {len(plot["targets"])}개')
            median=plot["median"]
            ax.plot([median,median],[0,50],ls="--",linewidth=1.1,color="#728087")
            ax.scatter([median],[50],s=30,color="#287087",zorder=3)
            ax.annotate(f"시험 중앙값 {median:.3f}",(median,50),xytext=(-8,11),textcoords="offset points",
                        ha="right",fontproperties=face,color="#1b4e60")
            ax.set(xlim=(-.015,1.02),ylim=(-5,104),yticks=[0,25,50,75,100])
            ax.set_ylabel("시험 누적 비율 (%)",fontproperties=face)
            ax.set_xlabel("학습 반응과의 최대 Tanimoto 유사도",fontproperties=face)
            ax.spines[["top","right"]].set_visible(False)
            ax.grid(axis="y",alpha=.18)
            ax.legend(loc="upper left",frameon=False,prop=face)
            fig.savefig(out/(key+".png"),dpi=185,facecolor="white")
            plt.close(fig)
            inventory[key]={"file":"figures/"+key+".png","caption":plot["caption"]}
            continue
        fig, ax = plt.subplots(figsize=(6.8,2.35), layout="constrained")
        for i,series in enumerate(plot["rows"]):
            ax.plot(series[1:], [i,i], color="#a3afa9", linewidth=2)
            for j,(value,color) in enumerate(zip(series[1:],plot.get("colors",["#176a8b","#ae6321"]),strict=True)):
                ax.scatter(value,i,s=60,color=color,marker=plot.get("markers",["o","s"])[j],zorder=3,
                           label=plot["labels"][j] if i==0 else None)
        ax.set_yticks(range(len(plot["rows"])),[row[0] for row in plot["rows"]],fontproperties=face)
        ax.set_ylim(len(plot["rows"])-0.55,-0.55)
        ax.set_xlabel(plot["axis"],fontproperties=face)
        if plot.get("percent_axis"):
            values = [v for row in plot["rows"] for v in row[1:]]
            ax.set_xlim(min(0,min(values))-2,max(100,max(values))+2)
            for i, row in enumerate(plot["rows"]):
                ax.annotate(f"{row[1]:.2f}", (row[1],i), xytext=(-7,0),textcoords="offset points",ha="right",va="center",fontsize=9,color="#12526E")
                ax.annotate(f"{row[2]:.2f}", (row[2],i), xytext=(7,0),textcoords="offset points",ha="left",va="center",fontsize=9,color="#83410F")
        if plot.get("zero"):
            ax.axvline(0,color="#5E7077",lw=1.2,ls="--")
        ax.legend(prop=face,loc="lower center",bbox_to_anchor=(0.5,1.0),ncol=2,frameon=False)
        ax.spines[["top","right","left"]].set_visible(False)
        ax.grid(axis="x",color="#DEE5E3")
        fig.savefig(out/(key+".png"),dpi=220)
        plt.close(fig)
        inventory[key] = {"file":"figures/"+key+".png","caption":plot["caption"]}
    return inventory
