#!/usr/bin/env python3
"""Render the Markdown research report to PDF with embedded fonts and figures."""

import argparse
from functools import partial
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import markdown
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, KeepTogether, ListFlowable, ListItem, Paragraph, Preformatted,
    SimpleDocTemplate, Table, TableStyle,
)

INK = colors.HexColor("#161616")
MUTED = colors.HexColor("#484848")
LINK = colors.HexColor("#254d76")
RULE = colors.HexColor("#bcbcbc")
MARGIN = 46
WIDTH = A4[0] - 2 * MARGIN


def styles(fonts):
    for name, filename in (("Lato", "Lato-Regular.ttf"), ("LatoBold", "Lato-Bold.ttf"),
                           ("LatoItalic", "Lato-Italic.ttf"), ("LatoBoldItalic", "Lato-BoldItalic.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(fonts / filename)))
    pdfmetrics.registerFontFamily("Lato", normal="Lato", bold="LatoBold",
                                  italic="LatoItalic", boldItalic="LatoBoldItalic")
    body = ParagraphStyle("body", fontName="Lato", fontSize=10.6, leading=14.45,
                          textColor=INK, spaceAfter=7, allowWidows=0, allowOrphans=0)
    style = partial(ParagraphStyle, parent=body)
    return {
        "p": body,
        "h1": style("title", fontName="LatoBold", fontSize=23, leading=27, alignment=TA_CENTER,
                    spaceBefore=5, spaceAfter=5, keepWithNext=True),
        "subtitle": style("subtitle", fontSize=13, leading=17, alignment=TA_CENTER,
                          spaceAfter=9, keepWithNext=True),
        "author": style("author", alignment=TA_CENTER, spaceAfter=12, keepWithNext=True),
        "h2": style("section", fontName="LatoBold", fontSize=15, leading=19,
                    spaceBefore=13, spaceAfter=7, keepWithNext=True),
        "h3": style("subsection", fontName="LatoBold", fontSize=12, leading=16,
                    spaceBefore=9, spaceAfter=5, keepWithNext=True),
        "caption": style("caption", fontSize=9.2, leading=12.5, spaceBefore=3, spaceAfter=9),
        "table_caption": style("table_caption", fontSize=9.2, leading=12.5,
                               spaceBefore=4, spaceAfter=2, keepWithNext=True),
        "cell": style("cell", fontSize=9.1, leading=12.0, alignment=TA_LEFT, spaceAfter=0),
        "header": style("header", fontName="LatoBold", fontSize=9.1, leading=12.0,
                        alignment=TA_LEFT, spaceAfter=0),
        "code": style("code", fontName="Courier", fontSize=8, leading=11,
                      leftIndent=9, spaceBefore=3, spaceAfter=10),
    }


def inline(element):
    value = escape(element.text or "")
    for child in element:
        content = inline(child)
        tag = child.tag
        if tag in ("em", "strong", "code"):
            start, stop = {"em": ("<i>", "</i>"), "strong": ("<b>", "</b>"),
                           "code": ("<font name='Courier' size='8.5'>", "</font>")}[tag]
            content = start + content + stop
        if tag == "a" and child.attrib["href"].startswith(("https://", "http://")):
            href = escape(child.attrib["href"], {'"': "&quot;"})
            content = f'<link href="{href}" color="{LINK.hexval()}">{content}</link>'
        value += content + escape(child.tail or "")
    return value


def header_footer(canvas, doc, running_title):
    width, height = A4
    canvas.saveState()
    canvas.setFillColor(MUTED)
    canvas.setFont("Lato", 8)
    if doc.page > 1:
        canvas.drawString(MARGIN, height - 34, f"Singh | {running_title}")
    canvas.drawCentredString(width / 2, 29, str(doc.page))
    canvas.restoreState()


def table(element, look):
    data = []
    for row in element.findall(".//tr"):
        data.append([Paragraph(inline(cell), look["header" if cell.tag == "th" else "cell"])
                     for cell in row])
    first_width = WIDTH * (0.30 if len(data[0]) <= 4 else 0.23)
    widths = [first_width] + [(WIDTH - first_width) / (len(data[0]) - 1)] * (len(data[0]) - 1)
    result = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT", spaceBefore=5, spaceAfter=10)
    result.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.7, INK),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, -1), (-1, -1), 0.7, INK),
    ]))
    return result


def build(source, output, fonts):
    look = styles(fonts)
    html = markdown.markdown(source.read_text(), extensions=["markdown.extensions.tables", "markdown.extensions.fenced_code"], output_format="xhtml")
    root = ET.fromstring("<report>" + html + "</report>")
    title = root.find("h1").text
    has_front_matter = len(root) >= 3 and [block.tag for block in root[:3]] == ["h1", "p", "p"]
    story = []
    for position, element in enumerate(root):
        if element.tag == "p" and element.find("img") is not None:
            figure = element.find("img")
            image = Image(str(source.parent / figure.attrib["src"]))
            scale = min(WIDTH / image.imageWidth, 255 / image.imageHeight)
            image.drawWidth, image.drawHeight = scale * image.imageWidth, scale * image.imageHeight
            image.hAlign = "CENTER"
            story.append(KeepTogether([image, Paragraph(escape(figure.attrib["alt"]), look["caption"])]))
        elif element.tag == "p":
            if position + 1 < len(root) and root[position + 1].tag == "table":
                continue
            style = "p"
            if has_front_matter and position in (1, 2):
                style = "subtitle" if position == 1 else "author"
            story.append(Paragraph(inline(element), look[style]))
        elif element.tag in ("h1", "h2", "h3"):
            story.append(Paragraph(inline(element), look[element.tag]))
        elif element.tag == "table":
            table_block = [table(element, look)]
            if position and root[position - 1].tag == "p":
                caption = Paragraph(inline(root[position - 1]), look["table_caption"])
                table_block.insert(0, caption)
            story.append(KeepTogether(table_block))
        elif element.tag == "pre":
            code = Preformatted("".join(element.itertext()).rstrip(), look["code"], maxLineLength=94)
            story.append(KeepTogether([code]))
        elif element.tag in ("ol", "ul"):
            items = [ListItem(Paragraph(inline(item), look["p"])) for item in element]
            story.append(ListFlowable(items, bulletType="1" if element.tag == "ol" else "bullet",
                                      leftIndent=17, bulletFontName="Lato", bulletFontSize=9))
        else:
            raise ValueError(f"unsupported Markdown block {element.tag}")
    doc = SimpleDocTemplate(
        str(output), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=55,
        bottomMargin=53, title=title, author="Jashandeep Singh", invariant=1,
    )
    running_title = "Communication resource isolation on InfiniBand"
    if title.startswith("Small-Message Latency"):
        running_title = "Small-message latency on InfiniBand"
    decorate = partial(header_footer, running_title=running_title)
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fonts", type=Path, default=Path("/usr/share/fonts/truetype/lato"))
    args = parser.parse_args()
    build(args.source, args.output, args.fonts)
