"""Lay out the two native DS exports, monitor distances, and RDKit probe results."""
import argparse
import csv
import os
from pathlib import Path
from shutil import copyfile
from subprocess import list2cmdline
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps


def font(size, bold=False):
    paths = [os.environ.get("SYNTHESIS_FONT"),
             "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
             "/System/Library/Fonts/AppleSDGothicNeo.ttc"]
    for path in paths:
        if path and Path(path).is_file():
            return ImageFont.truetype(path, size)
    raise ValueError("Set SYNTHESIS_FONT to a Korean TrueType or OpenType font.")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def render_native(folder, executable):
    if os.name != "nt" or not executable.is_file():
        raise ValueError("--render-with needs an installed Windows Discovery Studio Visualizer executable.")
    # The embedded Perl runtime can lose non-ASCII characters in a repository path.
    with TemporaryDirectory(prefix="ds-guaifenesin-") as tmp:
        job = Path(tmp)
        for name in ("ds-conformer-01.sdf", "ds-conformer-10.sdf", "ds-views.pl"):
            copyfile(folder / name, job / name)
        os.startfile(str(executable.resolve()), "open", list2cmdline([str(job / "ds-views.pl")]), str(job))
        monitor_file = job / "ds-monitor-distances.csv"
        deadline = monotonic() + 120
        while not monitor_file.exists() or len(rows(monitor_file)) != 14:
            if monotonic() >= deadline:
                raise RuntimeError("DS did not finish the two exports. Check its script output and the TEMP path.")
            sleep(0.25)
        files = [job / f"ds-guaifenesin-conf{n}.{ext}" for n in ("01", "10") for ext in ("dsv", "png")]
        if not all(file.is_file() and file.stat().st_size for file in files):
            raise RuntimeError("DS produced the measurements but not all scene and image files.")
        for source in [*files, monitor_file]:
            copyfile(source, folder / source.name)


def build(folder):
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
    canvas = Image.new("RGB", (1680, 1070), "white")
    draw = ImageDraw.Draw(canvas)
    ink, muted, rule = "#183746", "#48606a", "#c9d4d7"
    regular, value_font, title = font(33), font(41, True), font(48, True)
    note_font = font(27)
    for i, (n, view) in enumerate(zip((1, 10), views)):
        left = i * 840
        draw.text((left + 48, 54), f"형태 {n}", font=title, fill=ink, anchor="lm")
        energy = float(rays[n, 12]["relative_kcal_mol"])
        draw.text((left + 798, 58), f"상대 에너지 {energy:.2f} kcal/mol", font=regular, fill=muted, anchor="rm")
        pic = ImageOps.contain(view.crop(crop), (745, 420), Image.Resampling.LANCZOS)
        canvas.paste(pic, (left + (840 - pic.width) // 2, 108 + (420 - pic.height) // 2))
        for x, site, label, note, color in [(65, 12, "가운데 O12", "(DS: O3)", "#ffba59"),
                                           (444, 14, "말단 O14", "(DS: O4)", "#66c9f0")]:
            x += left
            draw.ellipse((x, 562, x+29, 591), fill=color, outline=muted, width=2)
            draw.text((x + 42, 577), label, font=regular, fill=ink, anchor="lm")
            draw.text((x + 42, 614), note, font=note_font, fill=muted, anchor="lm")
            value = float(rays[n, site]["clearance_A"])
            draw.text((x + 235, 577), f"{value:.2f} Å", font=value_font, fill=ink, anchor="lm")
    draw.line((840, 24, 840, 630), fill=rule, width=2)
    draw.text((840, 662), "각 산소에서 2.8 Å 떨어진 가상점과 가장 가까운 다른 중원자 사이의 거리 (RDKit)", font=regular, fill=muted, anchor="mm")
    draw.line((44, 695, 1636, 695), fill=rule, width=3)
    draw.text((48, 749), "Discovery Studio에서 측정한 원자 간 거리 (Å · O3 = 가운데 O12, O4 = 말단 O14)", font=font(34, True), fill=ink, anchor="lm")
    positions = [366 + 279*i for i in range(len(pairs))]
    draw.rectangle((44, 803, 1636, 864), fill="#edf3f4")
    draw.text((69, 833), "원자 쌍", font=regular, fill=ink, anchor="lm")
    for x, (a, b) in zip(positions, pairs):
        draw.text((x, 833), f"{a}–{b}", font=regular, fill=ink, anchor="mm")
    for y, n in [(916, 1), (1008, 10)]:
        draw.text((69, y), f"형태 {n}", font=regular, fill=ink, anchor="lm")
        for x, (a, b) in zip(positions, pairs):
            draw.text((x, y), f"{distances[n, a, b]:.3f}", font=font(39), fill=ink, anchor="mm")
    draw.line((44, 962, 1636, 962), fill=rule, width=2)
    combined = folder / "ds-guaifenesin-comparison.png"
    canvas.save(combined)
    return [*files, combined]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-with", type=Path, help="First regenerate the measurements and images using this DS executable")
    parser.add_argument("--review-figures", type=Path, help="Also copy all three PNGs into a report figures directory")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    if args.render_with:
        render_native(folder, args.render_with)
    outputs = build(folder)
    if args.review_figures:
        args.review_figures.mkdir(parents=True, exist_ok=True)
        for file in outputs:
            dest = args.review_figures / file.name
            if file.resolve() != dest.resolve():
                copyfile(file, dest)
