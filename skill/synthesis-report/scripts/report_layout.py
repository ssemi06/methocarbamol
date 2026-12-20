"""Render the same structured section text to Word and a printable A4 PDF."""
import os
import re
from itertools import groupby
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, Image as PDFImage
from check_numbers import audit_document, cell_text


# Word sets Malgun Gothic looser than ReportLab, so compact reports need tighter Word-only values.
# The line values are exact heights in points: a multiple would follow the font's own tall line box.
WORD_COMPACT = {"margin_x":2.0, "margin_y":2.0, "footer":1.0, "body":10, "line":12.6, "body_gap":7, "table":9, "table_line":11.8,
                "cell_gap":1.5, "caption":9, "caption_line":11.8, "caption_gap":6, "heading_before":9, "figure_scale":0.95, "after_table":9,
                "cell_margin_x":0.12, "title":17, "heading":13, "subheading":11.5, "reference":8, "reference_line":10.5}
PDF_COMPACT = {"figure_scale":0.90, "cell_pad_x":4, "cell_pad_y":2}
# Longer tables may break between rows; their header row repeats on the next page.
KEEP_TOGETHER_ROWS = 5


REFERENCE = re.compile(r"\[(그림|표):([^\]\n]+)\]")
# A line break separates citations that close one sentence from a citation that opens the next,
# so a group only spans blanks within a line.
REFERENCE_GROUP = re.compile(r"\[(?:그림|표):[^\]\n]+\](?:[ \t]+\[(?:그림|표):[^\]\n]+\])*(?P<particle>으로|이(?![다고며라었겠거지든])|[은는가을를과와로])?")


# A plate tag that opens a paragraph or a clause ("…였고, [표:x] 이 시험에서") would print as a bare
# "표 15" inside the sentence. Such a tag belongs after the sentence it opens, where a citation reads
# as a closing note. A tag after "다. " is already a closing note of the previous sentence.
LEADING_REFERENCE = re.compile(
    r"(?P<before>\A\s*|,[ \t]+|\n[ \t]*)(?P<tags>\[(?:그림|표):[^\]\n]+\](?:[ \t]+\[(?:그림|표):[^\]\n]+\])*)[ \t]+(?=[^\s\[.,;:)\]])")


def leading_references(text):
    """The plate tags of `text` that open a paragraph or follow a comma and are followed by prose."""
    return [m["tags"] for m in LEADING_REFERENCE.finditer(text)]


def move_leading_references(text):
    """Move each such tag group behind the sentence it opens."""
    while match := LEADING_REFERENCE.search(text):
        rest = text[match.end():]
        stop = re.search(r"[.!?](?=\s|$)", rest)
        cut = match.end()+stop.end() if stop else len(text)
        text = text[:match.start()]+match["before"]+text[match.end():cut]+" "+match["tags"]+text[cut:]
    return text


def format_references(text, numbers):
    text = move_leading_references(text)
    # Some authors put multiple typed citations inside one bracket.
    def expand(match):
        refs = re.split(r"\s*[,;·]\s*(?=(?:그림|표):)", match[0][1:-1])
        return " ".join("["+ref+"]" for ref in refs)
    text = REFERENCE.sub(expand, text)
    def replace(group):
        ranges = []
        for kind, asset in dict.fromkeys(REFERENCE.findall(group[0])):
            if (kind, asset) not in numbers:
                raise ValueError(f"Unknown report reference: [{kind}:{asset}]")
            number = numbers[kind, asset]
            if ranges and ranges[-1][0] == kind and ranges[-1][2] + 1 == number:
                ranges[-1] = (kind, ranges[-1][1], number)
            else:
                ranges.append((kind, number, number))
        label = ", ".join(f"{kind} {first}" if first == last else f"{kind} {first}–{last}"
                          for kind, first, last in ranges)
        particle = group["particle"]
        if particle:
            end_digit = ranges[-1][2] % 10
            consonant = end_digit not in (2,4,5,9)
            if particle in ("로","으로"):
                return label+("으로" if consonant and end_digit not in (1,7,8) else "로")
            for closed,open_ in (("은","는"),("이","가"),("을","를"),("과","와")):
                if particle in (closed,open_):
                    return label+(closed if consonant else open_)
        suffix = text[group.end():]
        if text[:group.start()].rstrip().endswith((".", "?", "!")) and not re.match(r"(?:에서|처럼|[의에도])", suffix):
            return f"({label})"
        return label

    return re.sub(r"[ \t]*\n[ \t]*", " ", REFERENCE_GROUP.sub(replace, text))


def fit_widths(rows, weights, total, size, padding):
    """Column shares that avoid needless wrapping: one line per row if the table allows it."""
    def measure(split):
        return [max(pdfmetrics.stringWidth(piece, "BodyKR", size)*(1.06 if i == 0 else 1)
                    for i, row in enumerate(rows) for piece in split(str(row[j])) or [""]) + padding
                for j in range(len(rows[0]))]
    natural = measure(str.splitlines)
    if sum(natural) <= total:
        return [w/sum(natural) for w in natural]
    floor = measure(str.split)
    if weights is None:
        weights = [w**.5 for w in natural]
    weights = [w/sum(weights) for w in weights]
    if sum(floor) >= total:
        return weights
    widths = [max(total*w, f) for w, f in zip(weights, floor, strict=True)]
    excess = sum(widths)-total
    slack = [w-f for w, f in zip(widths, floor, strict=True)]
    return [(w-excess*s/sum(slack))/total for w, s in zip(widths, slack, strict=True)]


def word_link(paragraph, title, url, size=None):
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
    run = paragraph.add_run(title)
    run.font.color.rgb = RGBColor.from_string("12625F")
    run.underline = True
    if size:
        # A run inside a hyperlink is not listed in paragraph.runs, so size it here.
        run.font.size = Pt(size)
    link.append(run._r)
    paragraph._p.append(link)


def ordered_figures(part, field="figures", label="그림"):
    """A section's figures (or tables) in the order its text first cites them.

    Figures are numbered and printed in this order, so a figure the prose mentions first can
    never carry a higher number than one it mentions later. Figures the text never cites keep
    their original relative order after the cited ones.
    """
    listed = list(part[field])
    cited = [asset for paragraph in part["paragraphs"] for kind, asset in REFERENCE.findall(paragraph)
             if kind == label and asset in listed]
    first = list(dict.fromkeys(cited))
    return first + [asset for asset in listed if asset not in first]


def asset_numbers(content):
    numbers = {}
    for field, kind in (("figures", "그림"), ("tables", "표")):
        ordered_ids = (asset_id for part in content["sections"]
                       for asset_id in ordered_figures(part, field, kind))
        for number, asset_id in enumerate(ordered_ids, start=1):
            numbers[kind, asset_id] = number
    return numbers


def manuscript_paragraphs(content):
    numbers = asset_numbers(content)
    values = [content["lead"]]+[p for part in content["sections"] for p in part["paragraphs"]]
    return [format_references(p, numbers) for p in values]


def reference_text(ref):
    """Print the locator next to the title.

    A Word hyperlink hides the address inside the file, so a reader of the PDF or of
    extracted text never sees which paper or patent a line points at. Only what the raw
    record holds is printed: no author, journal or year is invented here.
    """
    title = ref.get("title") or ref["url"]
    url = ref["url"]
    locator = re.sub(r"^https?://(?:dx\.)?doi\.org/", "DOI ", url)
    if locator == url:
        locator = re.sub(r"^https?://(?:www\.)?", "", url).rstrip("/")
    if locator in title:
        return title
    return f"{title} · {locator}"


def render(content, bundle, out, author, stem):
    fonts = [os.getenv("SYNTHESIS_PDF_FONT"), "C:/Windows/Fonts/malgun.ttf",
             "/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "/Library/Fonts/Arial Unicode.ttf"]
    font = next((str(p) for p in fonts if p and Path(p).is_file()), None)
    if not font:
        raise ValueError("Set SYNTHESIS_PDF_FONT to a Hangul TrueType font.")
    pdfmetrics.registerFont(TTFont("BodyKR", font))
    word = Document()
    word.core_properties.author = author
    word.core_properties.title = content["title"]
    reading_layout = bundle.get("report_schema_version", 1) >= 4
    compact = bundle.get("report_schema_version", 1) >= 5
    # Subscripts and other symbols the Hangul font omits are drawn from a companion font in
    # every report, not only the compact ones, so an older bundle does not print empty boxes.
    from matplotlib import get_data_path
    companion = Path(get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
    pdfmetrics.registerFont(TTFont("BodySymbols",str(companion)))
    main_glyphs = pdfmetrics.getFont("BodyKR").face.charToGlyph
    other_glyphs = pdfmetrics.getFont("BodySymbols").face.charToGlyph

    def pdf_text(value):
        chunks = []
        for fallback, group in groupby(value, lambda ch: ord(ch) not in main_glyphs and ord(ch) in other_glyphs):
            segment = escape("".join(group))
            chunks.append(f'<font name="BodySymbols">{segment}</font>' if fallback else segment)
        return "".join(chunks)
    section = word.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    margin_y = 15 if compact else 18
    word_margin_x = WORD_COMPACT["margin_x"] if compact else 2
    word_width = 21-2*word_margin_x if compact else 17
    section.left_margin = section.right_margin = Cm(word_margin_x)
    section.top_margin = section.bottom_margin = Cm(WORD_COMPACT["margin_y"] if compact else margin_y/10)
    if compact:
        # The default footer distance pushes body text above the configured bottom margin.
        section.footer_distance = Cm(WORD_COMPACT["footer"])
    footer_line = section.footer.paragraphs[0]
    footer_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    page_field = OxmlElement("w:fldSimple")
    page_field.set(qn("w:instr"), "PAGE")
    footer_line._p.append(page_field)
    definitions = {"body":(10,16,"263C45"),"title":(19,28,"153745"),
                   "heading":(14,23,"12625F"),"subheading":(12,19,"12625F"),"caption":(9,14,"405A65")}
    if compact:
        definitions.update(body=(10,14.8,"263C45"),caption=(9,12.3,"405A65"),title=(17,24,"153745"),
                           heading=(13,20,"12625F"),subheading=(11.5,17,"12625F"),reference=(8,10.5,"405A65"))
    pdf_styles = {}
    for key,(size,leading,color) in definitions.items():
        pdf_styles[key] = ParagraphStyle(key, fontName="BodyKR", fontSize=size, leading=leading,
                                         textColor=colors.HexColor("#"+color), wordWrap="LTR" if reading_layout or key in ("title","caption") else "CJK",
                                         keepWithNext=key in ("heading","subheading","title"))
    for name,key in (("Normal","body"),("Title","title"),("Heading 1","heading"),("Heading 2","subheading"),("Caption","caption")):
        style = word.styles[name]
        style.font.name = "맑은 고딕"
        style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "맑은 고딕")
        size,leading,color = definitions[key]
        if compact:
            size = WORD_COMPACT.get(key, size)
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_after = Pt(2 if compact else 5)
    if reading_layout:
        word.styles["Caption"].font.italic = False
        word.styles["Normal"].paragraph_format.line_spacing = Pt(WORD_COMPACT["line"]) if compact else 1.15
        if compact:
            word.styles["Caption"].paragraph_format.line_spacing = Pt(WORD_COMPACT["caption_line"])
        if compact:
            word.styles["Normal"].paragraph_format.space_after = Pt(WORD_COMPACT["body_gap"])
            word.styles["Caption"].paragraph_format.space_after = Pt(WORD_COMPACT["caption_gap"])
        for name in ("Heading 1","Heading 2"):
            word.styles[name].paragraph_format.space_before = Pt(WORD_COMPACT["heading_before"] if compact else 9)
            word.styles[name].paragraph_format.space_after = Pt(3)
    numbers = asset_numbers(content)

    flow = []
    def paragraph(value, key="body"):
        value = format_references(value, numbers)
        after_table = compact and len(word.element.body) > 1 and word.element.body[-2].tag == qn("w:tbl")
        word.add_paragraph(value, style={"title":"Title","heading":"Heading 1","subheading":"Heading 2","body":"Normal","caption":"Caption"}[key])
        if after_table:
            word.paragraphs[-1].paragraph_format.space_before = Pt(WORD_COMPACT["after_table"])
        flow.append(Paragraph(pdf_text(value), pdf_styles[key]))
        if key not in ("heading","subheading","title"):
            flow.append(Spacer(1,4))
    paragraph(content["title"], "title")
    target = bundle["target"]
    if target.get("smiles"):
        paragraph(f"{target['name']} · 입력 SMILES {target['smiles']}", "caption")
    paragraph(content["lead"])
    for part in content["sections"]:
        if part.get("chapter_heading"):
            paragraph(part["chapter_heading"], "heading")
        paragraph(part["heading"], "subheading" if part.get("level") == 2 else "heading")
        evidence_first = part.get("evidence_first") is True
        figure_first = part.get("figure_first") is True and part["figures"] and not evidence_first
        leading_heading = []
        if (evidence_first or figure_first or not part["paragraphs"]) and (part["figures"] or part["tables"]):
            leading_heading.append(flow.pop())
        if not evidence_first and not figure_first:
            for value in part["paragraphs"]:
                paragraph(value)
        for key in ordered_figures(part):
            asset = bundle["figures"][key]
            path = out / asset["file"]
            caption = f"그림 {numbers['그림', key]}. {asset['caption']}"
            with Image.open(path) as image:
                w,h = image.size
            width = min(170*mm, (100 if compact else 115)*mm*w/h)
            pic = word.add_picture(str(path), width=Cm(width/mm/10*(WORD_COMPACT["figure_scale"] if compact else 1)))
            pic._inline.docPr.set("descr", asset["caption"])
            word.paragraphs[-1].paragraph_format.keep_with_next = True
            if compact:
                word.paragraphs[-1].paragraph_format.line_spacing = 1.0
                word.paragraphs[-1].paragraph_format.space_after = Pt(0)
            word.add_paragraph(caption, style="Caption")
            if compact:
                width *= PDF_COMPACT["figure_scale"]
            flow.extend([KeepTogether([*leading_heading, PDFImage(str(path),width=width,height=width*h/w),
                                       Paragraph(pdf_text(caption),pdf_styles["caption"])]), Spacer(1,5 if compact else 8)])
            leading_heading.clear()
        if figure_first:
            for value in part["paragraphs"]:
                paragraph(value)
        for key in ordered_figures(part, "tables", "표"):
            data = bundle["tables"][key]
            paragraph(f"표 {numbers['표', key]}. {data['title']}", "caption")
            word.paragraphs[-1].paragraph_format.keep_with_next=True
            flow.pop()  # Keep the PDF caption attached to the first table row.
            flow[-1].keepWithNext=True
            rows = [[cell_text(value) for value in row] for row in (data["columns"], *data["rows"])]
            wt = word.add_table(rows=0,cols=len(rows[0]))
            wt.style = "Light Shading Accent 1"
            if compact:
                # Measured at the PDF size, the tighter of the two layouts.
                widths = fit_widths(rows, data.get("widths"), 170*mm, 9, 2*PDF_COMPACT["cell_pad_x"]+2)
            else:
                widths=data.get("widths",[1/len(rows[0])]*len(rows[0]))
            keep_together = data.get("keep_together", False) and (not compact or len(data["rows"]) <= KEEP_TOGETHER_ROWS)
            wt.autofit=False
            if compact:
                cell_margins = OxmlElement("w:tblCellMar")
                for side, value in (("top",0),("left",WORD_COMPACT["cell_margin_x"]),
                                    ("bottom",0),("right",WORD_COMPACT["cell_margin_x"])):
                    edge = OxmlElement(f"w:{side}")
                    edge.set(qn("w:w"), str(Cm(value).twips))
                    edge.set(qn("w:type"), "dxa")
                    cell_margins.append(edge)
                # The schema places cell margins before the table look.
                wt._tbl.tblPr.find(qn("w:tblLook")).addprevious(cell_margins)
            for col,weight in zip(wt.columns,widths,strict=True):
                col.width=Cm(word_width*weight)
            pdf_rows = []
            source_urls = data.get("row_source_urls", [])
            for i,row in enumerate(rows):
                cells = wt.add_row().cells
                wt.rows[-1]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
                if i == 0:
                    wt.rows[-1]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                pdf_row = []
                for j,(col,text,weight) in enumerate(zip(cells,row,widths,strict=True)):
                    pdf_cell = pdf_text(str(text)).replace("\n","<br/>")
                    if source_urls and i > 0 and j == 0:
                        url = source_urls[i-1]
                        word_link(col.paragraphs[0], str(text), url, WORD_COMPACT["table"] if compact else 9.5)
                        pdf_cell = f'<link href={quoteattr(url)} color="#12625F">{pdf_cell}</link>'
                    else:
                        col.text = str(text)
                    if reading_layout:
                        par = col.paragraphs[0]
                        par.paragraph_format.space_after = Pt(WORD_COMPACT["cell_gap"] if compact else 2)
                        par.paragraph_format.space_before = Pt(WORD_COMPACT["cell_gap"] if compact else 1)
                        par.paragraph_format.line_spacing = Pt(WORD_COMPACT["table_line"]) if compact else 1.08
                        for run in par.runs:
                            run.font.size = Pt(WORD_COMPACT["table"] if compact else 9.5)
                            run.font.bold = i == 0
                            run.font.color.rgb = RGBColor.from_string("164858" if i == 0 else "263C45")
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:fill"), "DBECEA" if i == 0 else ("F4F8F8" if i % 2 == 0 else "FFFFFF"))
                        col._tc.get_or_add_tcPr().append(shade)
                    pdf_row.append(Paragraph(pdf_cell, pdf_styles["caption"]))
                    col.width=Cm(word_width*weight)
                    if (keep_together and i < len(rows) - 1) or (compact and i == 0):
                        col.paragraphs[0].paragraph_format.keep_with_next = True
                pdf_rows.append(pdf_row)
            table = Table(pdf_rows,repeatRows=1,colWidths=[170*mm*w for w in widths])
            table.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),
                                       ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DBECEA")),
                                       ("LINEBELOW",(0,0),(-1,-1),0.3,colors.HexColor("#BFCFCE"))]))
            if compact:
                x, y = PDF_COMPACT["cell_pad_x"], PDF_COMPACT["cell_pad_y"]
                table.setStyle(TableStyle([(name,(0,0),(-1,-1),pad) for name, pad in
                                           (("LEFTPADDING",x),("RIGHTPADDING",x),("TOPPADDING",y),("BOTTOMPADDING",y+1))]))
            if reading_layout:
                table.setStyle(TableStyle([("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white, colors.HexColor("#F4F8F8")])]))
            if keep_together or leading_heading:
                title = flow.pop()
                flow.append(KeepTogether([*leading_heading, title, table]))
                leading_heading.clear()
            else:
                flow.append(table)
            if data.get("note"):
                paragraph(data["note"], "caption")
                word.paragraphs[-1].paragraph_format.space_before = Pt(2)
            flow.append(Spacer(1,5 if compact else 8))
        if evidence_first:
            for value in part["paragraphs"]:
                paragraph(value)
    refs = bundle["target"].get("references",[])
    if refs:
        paragraph("참고 자료","heading")
        for ref in refs:
            url=ref["url"]
            title=reference_text(ref)
            par=word.add_paragraph(style="Caption")
            word_link(par,title,url,WORD_COMPACT["reference"] if compact else 9)
            if compact:
                par.paragraph_format.line_spacing = Pt(WORD_COMPACT["reference_line"])
                par.paragraph_format.space_after = Pt(0)
            flow.append(Paragraph(f'<link href={quoteattr(url)} color="#12625F">{pdf_text(title)}</link>',pdf_styles["reference" if compact else "caption"]))
    def footer(canvas, doc):
        canvas.setFont("BodyKR",8)
        canvas.drawRightString(190*mm,10*mm,f"{doc.page}")
    if bundle.get("report_schema_version", 1) >= 2:
        audit_document(word, bundle, manuscript_paragraphs(content))
    pdf = out/(stem+".pdf")
    SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=20*mm,leftMargin=20*mm,
                      topMargin=margin_y*mm,bottomMargin=margin_y*mm,title=content["title"],author=author).build(
                          flow,onFirstPage=footer,onLaterPages=footer)
    from pypdf import PdfReader
    count = len(PdfReader(str(pdf)).pages)
    if count > 20:
        raise ValueError(f"PDF has {count} pages; shorten the skill prompt and regenerate.")
    word.save(out/(stem+".docx"))
    return count
