"""Lay out saved Discovery Studio exports, monitor distances and RDKit probe results.

The native exports (scene, PNG and the measured distances) are produced once inside the study
folder and never regenerated here. This script only re-draws the printable plate from those
saved files, so the raw records keep the hashes the evidence bundle recorded.

Discovery Studio numbers the atoms of its own scene, which differs from the numbering the
report uses. The distance table therefore prints both: the scene label and, under it, the
report number for the same atom (SKILL 3.3 그림 안 원자 번호).
"""
import argparse
import csv
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps

from structure_figures import font as korean_font


def font(size, bold=False):
    """The Korean face structure_figures resolved; its bold file sits beside it when present."""
    face = korean_font(size)
    if bold:
        path = Path(face.path)
        companion = path.with_name(path.stem + "bd" + path.suffix)
        if companion.is_file():
            from PIL import ImageFont
            return ImageFont.truetype(str(companion), size)
    return face


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def aliases(values):
    """Scene label to report number, as `O3=O12` pairs."""
    pairs = {}
    for item in values or []:
        scene, _, reported = item.partition("=")
        if not scene.strip() or not reported.strip():
            raise ValueError("Write each alias as sceneLabel=reportNumber, e.g. O3=O12.")
        pairs[scene.strip()] = reported.strip()
    return pairs


def build(folder, output, alias=None, sites=(12, 14)):
    alias = alias or {}
    monitored = rows(folder / "ds-monitor-distances.csv")
    distances = {(int(r["conformer"]), r["atom_1"], r["atom_2"]): float(r["distance_A"])
                 for r in monitored if r["group"] == "requested"}
    pairs = [(a, b) for n, a, b in distances if n == 1]
    rays = {(int(r["conformer"]), int(r["oxygen"])): r for r in rows(folder / "rays.csv")
            if r["more_open_ray"] == "True"}
    files = [folder / f"ds-guaifenesin-conf{n:02d}.png" for n in (1, 10)]
    views = []
    for path in files:
        with Image.open(path) as image:
            views.append(image.convert("RGB"))
    # Remove only shared white margins; retain the native relative magnification.
    bounds = [ImageChops.difference(v, Image.new("RGB", v.size, "white")).getbbox() for v in views]
    crop = (min(b[0] for b in bounds) - 18, min(b[1] for b in bounds) - 18,
            max(b[2] for b in bounds) + 18, max(b[3] for b in bounds) + 18)
    canvas = Image.new("RGB", (1680, 1090), "white")
    draw = ImageDraw.Draw(canvas)
    ink, muted, rule = "#183746", "#48606a", "#c9d4d7"
    regular, value_font, title = font(33), font(41, True), font(48, True)
    note_font = font(27)
    for i, (n, view) in enumerate(zip((1, 10), views)):
        left = i * 840
        draw.text((left + 48, 54), f"형태 {n}", font=title, fill=ink, anchor="lm")
        energy = float(rays[n, sites[0]]["relative_kcal_mol"])
        draw.text((left + 798, 58), f"상대 에너지 {energy:.2f} kcal/mol", font=regular, fill=muted, anchor="rm")
        pic = ImageOps.contain(view.crop(crop), (745, 420), Image.Resampling.LANCZOS)
        canvas.paste(pic, (left + (840 - pic.width) // 2, 108 + (420 - pic.height) // 2))
        scene = {reported: label for label, reported in alias.items()}
        for x, site, label, color in [(65, sites[0], "가운데", "#ffba59"),
                                      (444, sites[1], "말단", "#66c9f0")]:
            x += left
            draw.ellipse((x, 562, x + 29, 591), fill=color, outline=muted, width=2)
            draw.text((x + 42, 577), f"{label} O{site}", font=regular, fill=ink, anchor="lm")
            if str(site) in scene or f"O{site}" in scene:
                tool = scene.get(str(site)) or scene.get(f"O{site}")
                draw.text((x + 42, 614), f"(DS: {tool})", font=note_font, fill=muted, anchor="lm")
            value = float(rays[n, site]["clearance_A"])
            draw.text((x + 235, 577), f"{value:.2f} Å", font=value_font, fill=ink, anchor="lm")
    draw.line((840, 24, 840, 630), fill=rule, width=2)
    draw.text((840, 662), "각 산소에서 2.8 Å 떨어진 가상점과 가장 가까운 다른 중원자 사이의 거리 (RDKit)",
              font=regular, fill=muted, anchor="mm")
    draw.line((44, 695, 1636, 695), fill=rule, width=3)
    legend = " · ".join(f"{scene_label} = {reported}" for scene_label, reported in alias.items())
    heading = "Discovery Studio에서 측정한 원자 간 거리 (Å)"
    draw.text((48, 749), f"{heading} · {legend}" if legend else heading,
              font=font(34, True), fill=ink, anchor="lm")
    positions = [366 + 279 * i for i in range(len(pairs))]
    draw.rectangle((44, 803, 1636, 884), fill="#edf3f4")
    draw.text((69, 826), "원자 쌍", font=regular, fill=ink, anchor="lm")
    draw.text((69, 862), "(본문 번호)", font=note_font, fill=muted, anchor="lm")
    for x, (a, b) in zip(positions, pairs):
        draw.text((x, 826), f"{a}–{b}", font=regular, fill=ink, anchor="mm")
        reported = [alias.get(atom) for atom in (a, b)]
        if any(reported):
            shown = "–".join(value or atom for value, atom in zip(reported, (a, b)))
            draw.text((x, 862), f"(={shown})", font=note_font, fill=muted, anchor="mm")
    for y, n in [(936, 1), (1028, 10)]:
        draw.text((69, y), f"형태 {n}", font=regular, fill=ink, anchor="lm")
        for x, (a, b) in zip(positions, pairs):
            draw.text((x, y), f"{distances[n, a, b]:.3f}", font=font(39), fill=ink, anchor="mm")
    draw.line((44, 982, 1636, 982), fill=rule, width=2)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True, help="Study folder holding the saved DS exports")
    parser.add_argument("--out", type=Path, required=True, help="PNG to write")
    parser.add_argument("--alias", nargs="*", help="Scene label to report number, e.g. O3=O12 O4=O14")
    parser.add_argument("--sites", nargs=2, type=int, default=[12, 14],
                        help="Report numbers of the two compared oxygens (middle first)")
    args = parser.parse_args()
    print(build(args.folder, args.out, aliases(args.alias), tuple(args.sites)))
