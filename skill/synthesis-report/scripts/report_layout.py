"""Render the same structured section text to Word and a printable A4 PDF."""
import os
from pathlib import Path
from xml.sax.saxutils import escape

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
    section = word.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(1.8)
    footer_line = section.footer.paragraphs[0]
    footer_line.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    page_field = OxmlElement("w:fldSimple")
    page_field.set(qn("w:instr"), "PAGE")
    footer_line._p.append(page_field)
    definitions = {"body":(10,16,"263C45"),"title":(19,28,"153745"),
                   "heading":(14,23,"12625F"),"caption":(9,14,"405A65")}
    pdf_styles = {}
    for key,(size,leading,color) in definitions.items():
        pdf_styles[key] = ParagraphStyle(key, fontName="BodyKR", fontSize=size, leading=leading,
                                         textColor=colors.HexColor("#"+color), wordWrap="LTR" if key in ("title","caption") else "CJK",
                                         keepWithNext=key in ("heading","title"))
    for name,key in (("Normal","body"),("Title","title"),("Heading 1","heading"),("Caption","caption")):
        style = word.styles[name]
        style.font.name = "맑은 고딕"
        style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "맑은 고딕")
        size,leading,color = definitions[key]
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_after = Pt(5)
    flow = []
    def paragraph(value, key="body"):
        word.add_paragraph(value, style={"title":"Title","heading":"Heading 1","body":"Normal","caption":"Caption"}[key])
        flow.append(Paragraph(escape(value), pdf_styles[key]))
        if key not in ("heading","title"):
            flow.append(Spacer(1,4))
    paragraph(content["title"], "title")
    paragraph(content["lead"])
    for part in content["sections"]:
        paragraph(part["heading"],"heading")
        for value in part["paragraphs"]:
            paragraph(value)
        for key in part["figures"]:
            asset = bundle["figures"][key]
            path = out / asset["file"]
            with Image.open(path) as image:
                w,h = image.size
            width = min(170*mm, 115*mm*w/h)
            pic = word.add_picture(str(path), width=Cm(width/mm/10))
            pic._inline.docPr.set("descr", asset["caption"])
            word.paragraphs[-1].paragraph_format.keep_with_next = True
            word.add_paragraph(asset["caption"], style="Caption")
            flow.extend([KeepTogether([PDFImage(str(path),width=width,height=width*h/w),
                                       Paragraph(escape(asset["caption"]),pdf_styles["caption"])]), Spacer(1,8)])
        for key in part["tables"]:
            data = bundle["tables"][key]
            paragraph(data["title"],"caption")
            word.paragraphs[-1].paragraph_format.keep_with_next=True
            flow.pop()  # Keep the PDF caption attached to the first table row.
            flow[-1].keepWithNext=True
            rows = [data["columns"], *data["rows"]]
            wt = word.add_table(rows=0,cols=len(rows[0]))
            wt.style = "Light Shading Accent 1"
            widths=data.get("widths",[1/len(rows[0])]*len(rows[0]))
            wt.autofit=False
            for col,weight in zip(wt.columns,widths,strict=True):
                col.width=Cm(17*weight)
            for i,row in enumerate(rows):
                cells = wt.add_row().cells
                wt.rows[-1]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
                if i == 0:
                    wt.rows[-1]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                for col,text,weight in zip(cells,row,widths,strict=True):
                    col.text = str(text)
                    col.width=Cm(17*weight)
            pdf_rows = [[Paragraph(escape(str(v)),pdf_styles["caption"]) for v in row] for row in rows]
            table = Table(pdf_rows,repeatRows=1,colWidths=[170*mm*w for w in widths])
            table.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),
                                       ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DBECEA")),
                                       ("LINEBELOW",(0,0),(-1,-1),0.3,colors.HexColor("#BFCFCE"))]))
            flow.extend([table,Spacer(1,8)])
    refs = bundle["target"].get("references",[])
    if refs:
        paragraph("참고 자료","heading")
        for ref in refs:
            title=ref.get("title",ref["url"])
            url=ref["url"]
            par=word.add_paragraph(style="Caption")
            link=OxmlElement("w:hyperlink")
            link.set(qn("r:id"),word.part.relate_to(url,RT.HYPERLINK,is_external=True))
            run=par.add_run(title)
            link.append(run._r)
            par._p.append(link)
            flow.append(Paragraph(f'<link href="{escape(url)}" color="#12625F">{escape(title)}</link>',pdf_styles["caption"]))
    def footer(canvas, doc):
        canvas.setFont("BodyKR",8)
        canvas.drawRightString(190*mm,10*mm,f"{doc.page}")
    pdf = out/(stem+".pdf")
    SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=20*mm,leftMargin=20*mm,
                      topMargin=18*mm,bottomMargin=18*mm,title=content["title"],author=author).build(
                          flow,onFirstPage=footer,onLaterPages=footer)
    from pypdf import PdfReader
    count = len(PdfReader(str(pdf)).pages)
    if count > 20:
        raise ValueError(f"PDF has {count} pages; shorten the skill prompt and regenerate.")
    word.save(out/(stem+".docx"))
    return count
