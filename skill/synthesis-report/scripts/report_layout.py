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
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, PageBreak, Image as PDFImage
from check_numbers import audit_document


REFERENCE = re.compile(r"\[(그림|표):([^\]\n]+)\]")
REFERENCE_GROUP = re.compile(r"\[(?:그림|표):[^\]\n]+\](?:[ \t]+\[(?:그림|표):[^\]\n]+\])*(?P<particle>으로|이(?![다고며라었겠거지든])|[은는가을를과와로])?")


def format_references(text, numbers):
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

    return REFERENCE_GROUP.sub(replace, text)


def word_link(paragraph, title, url):
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
    run = paragraph.add_run(title)
    run.font.color.rgb = RGBColor.from_string("12625F")
    run.underline = True
    link.append(run._r)
    paragraph._p.append(link)


def asset_numbers(content):
    numbers = {}
    for field, kind in (("figures", "그림"), ("tables", "표")):
        ordered_ids = (asset_id for part in content["sections"] for asset_id in part[field])
        for number, asset_id in enumerate(ordered_ids, start=1):
            numbers[kind, asset_id] = number
    return numbers


def manuscript_paragraphs(content):
    numbers = asset_numbers(content)
    values = [content["lead"]]+[p for part in content["sections"] for p in part["paragraphs"]]
    return [format_references(p, numbers) for p in values]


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
    if compact:
        from matplotlib import get_data_path
        companion = Path(get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
        pdfmetrics.registerFont(TTFont("BodySymbols",str(companion)))
        main_glyphs = pdfmetrics.getFont("BodyKR").face.charToGlyph
        other_glyphs = pdfmetrics.getFont("BodySymbols").face.charToGlyph

    def pdf_text(value):
        if not compact:
            return escape(value)
        chunks = []
        for fallback, group in groupby(value, lambda ch: ord(ch) not in main_glyphs and ord(ch) in other_glyphs):
            segment = escape("".join(group))
            chunks.append(f'<font name="BodySymbols">{segment}</font>' if fallback else segment)
        return "".join(chunks)
    section = word.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    margin_y = 15 if compact else 18
    section.top_margin = section.bottom_margin = Cm(margin_y/10)
    footer_line = section.footer.paragraphs[0]
    footer_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    page_field = OxmlElement("w:fldSimple")
    page_field.set(qn("w:instr"), "PAGE")
    footer_line._p.append(page_field)
    definitions = {"body":(10,16,"263C45"),"title":(19,28,"153745"),
                   "heading":(14,23,"12625F"),"subheading":(12,19,"12625F"),"caption":(9,14,"405A65")}
    if compact:
        definitions.update(body=(10,14.8,"263C45"),caption=(9,12.3,"405A65"))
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
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_after = Pt(2 if compact else 5)
    if reading_layout:
        word.styles["Caption"].font.italic = False
        word.styles["Normal"].paragraph_format.line_spacing = 1.10 if compact else 1.15
        for name in ("Heading 1","Heading 2"):
            word.styles[name].paragraph_format.space_before = Pt(9)
            word.styles[name].paragraph_format.space_after = Pt(3)
    numbers = asset_numbers(content)

    flow = []
    def paragraph(value, key="body"):
        value = format_references(value, numbers)
        word.add_paragraph(value, style={"title":"Title","heading":"Heading 1","subheading":"Heading 2","body":"Normal","caption":"Caption"}[key])
        flow.append(Paragraph(pdf_text(value), pdf_styles[key]))
        if key not in ("heading","subheading","title"):
            flow.append(Spacer(1,4))
    paragraph(content["title"], "title")
    target = bundle["target"]
    if target.get("smiles"):
        paragraph(f"{target['name']} · 입력 SMILES {target['smiles']}", "caption")
    paragraph(content["lead"])
    for part in content["sections"]:
        if part.get("start_page"):
            flow.append(PageBreak())
        if part.get("chapter_heading"):
            paragraph(part["chapter_heading"], "heading")
        paragraph(part["heading"], "subheading" if part.get("level") == 2 else "heading")
        if part.get("start_page"):
            word.paragraphs[-1].paragraph_format.page_break_before = True
        evidence_first = part.get("evidence_first") is True
        figure_first = part.get("figure_first") is True and part["figures"] and not evidence_first
        leading_heading = []
        if (evidence_first or figure_first or not part["paragraphs"]) and (part["figures"] or part["tables"]):
            leading_heading.append(flow.pop())
        if not evidence_first and not figure_first:
            for value in part["paragraphs"]:
                paragraph(value)
        for key in part["figures"]:
            asset = bundle["figures"][key]
            path = out / asset["file"]
            caption = f"그림 {numbers['그림', key]}. {asset['caption']}"
            with Image.open(path) as image:
                w,h = image.size
            width = min(170*mm, (100 if compact else 115)*mm*w/h)
            pic = word.add_picture(str(path), width=Cm(width/mm/10))
            pic._inline.docPr.set("descr", asset["caption"])
            word.paragraphs[-1].paragraph_format.keep_with_next = True
            word.add_paragraph(caption, style="Caption")
            flow.extend([KeepTogether([*leading_heading, PDFImage(str(path),width=width,height=width*h/w),
                                       Paragraph(pdf_text(caption),pdf_styles["caption"])]), Spacer(1,5 if compact else 8)])
            leading_heading.clear()
        if figure_first:
            for value in part["paragraphs"]:
                paragraph(value)
        for key in part["tables"]:
            data = bundle["tables"][key]
            paragraph(f"표 {numbers['표', key]}. {data['title']}", "caption")
            word.paragraphs[-1].paragraph_format.keep_with_next=True
            flow.pop()  # Keep the PDF caption attached to the first table row.
            flow[-1].keepWithNext=True
            rows = [data["columns"], *data["rows"]]
            wt = word.add_table(rows=0,cols=len(rows[0]))
            wt.style = "Light Shading Accent 1"
            widths=data.get("widths",[1/len(rows[0])]*len(rows[0]))
            keep_together = data.get("keep_together", False)
            wt.autofit=False
            for col,weight in zip(wt.columns,widths,strict=True):
                col.width=Cm(17*weight)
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
                        word_link(col.paragraphs[0], str(text), url)
                        pdf_cell = f'<link href={quoteattr(url)} color="#12625F">{pdf_cell}</link>'
                    else:
                        col.text = str(text)
                    if reading_layout:
                        par = col.paragraphs[0]
                        par.paragraph_format.space_after = Pt(1 if compact else 2)
                        par.paragraph_format.space_before = Pt(1)
                        par.paragraph_format.line_spacing = 1.08
                        for run in par.runs:
                            run.font.size = Pt(9.5)
                            run.font.bold = i == 0
                            run.font.color.rgb = RGBColor.from_string("164858" if i == 0 else "263C45")
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:fill"), "DBECEA" if i == 0 else ("F4F8F8" if i % 2 == 0 else "FFFFFF"))
                        col._tc.get_or_add_tcPr().append(shade)
                    pdf_row.append(Paragraph(pdf_cell, pdf_styles["caption"]))
                    col.width=Cm(17*weight)
                    if keep_together and i < len(rows) - 1:
                        col.paragraphs[0].paragraph_format.keep_with_next = True
                pdf_rows.append(pdf_row)
            table = Table(pdf_rows,repeatRows=1,colWidths=[170*mm*w for w in widths])
            table.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),
                                       ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DBECEA")),
                                       ("LINEBELOW",(0,0),(-1,-1),0.3,colors.HexColor("#BFCFCE"))]))
            if reading_layout:
                table.setStyle(TableStyle([("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white, colors.HexColor("#F4F8F8")])]))
            if keep_together or leading_heading:
                title = flow.pop()
                flow.append(KeepTogether([*leading_heading, title, table]))
                leading_heading.clear()
            else:
                flow.append(table)
            flow.append(Spacer(1,5 if compact else 8))
        if evidence_first:
            for value in part["paragraphs"]:
                paragraph(value)
    refs = bundle["target"].get("references",[])
    if refs:
        paragraph("참고 자료","heading")
        for ref in refs:
            title=ref.get("title",ref["url"])
            url=ref["url"]
            par=word.add_paragraph(style="Caption")
            word_link(par,title,url)
            flow.append(Paragraph(f'<link href={quoteattr(url)} color="#12625F">{pdf_text(title)}</link>',pdf_styles["caption"]))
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
