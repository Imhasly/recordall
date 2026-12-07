"""Lay a meeting summary out as a PDF: a title, one line about the meeting, an actions table
(who, action), then sections of bullets, and a closing note.  The words come from a JSON
file, written by a person or by an assistant reading the transcript; this file only does the
layout, so every summary looks the same.

Run with the installed Python, which needs ReportLab (py -3.12 -m pip install reportlab):

    python summary.py content.json "<the meeting's folder>\\<Project> - Meeting Summary <date>.pdf"

The JSON file (text between ** and ** comes out bold):

    {"title": "Project: meeting summary",
     "meta": "5 January 2026, 14:30 · 45 minutes · who was there",
     "footer": "Project · meeting 5 January 2026 · summary from the recording",
     "pdf_title": "Project: meeting summary, 5 January 2026",
     "sections": [
        {"heading": "Actions",
         "actions": [{"who": "Alex", "actions": ["Send the drawing.", "Book the test."]}]},
        {"heading": "Decided", "bullets": ["**Material:** aluminium, not steel."]},
        {"heading": "Open questions", "bullets": ["..."], "paragraphs": ["..."]}],
     "note": "Made from the meeting recording and its transcript."}
"""

from __future__ import annotations

import json
import sys
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

pdfmetrics.registerFont(TTFont("Arial", r"C:\Windows\Fonts\arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", r"C:\Windows\Fonts\arialbd.ttf"))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold")

INK, GREY, BLUE = colors.HexColor("#1F2937"), colors.HexColor("#6B7280"), colors.HexColor("#1F4E79")
SHADE, RULE = colors.HexColor("#EEF2F7"), colors.HexColor("#CBD5E1")
LEFT, RIGHT = 57, 55  # page margins, in points

TITLE = ParagraphStyle("title", fontName="Arial-Bold", fontSize=20, leading=24, textColor=INK)
META = ParagraphStyle("meta", fontName="Arial", fontSize=9.5, leading=13, textColor=GREY, spaceAfter=14)
HEAD = ParagraphStyle("head", fontName="Arial-Bold", fontSize=13, leading=16, textColor=BLUE, spaceBefore=12,
                      spaceAfter=6, keepWithNext=1)  # fmt: skip
BODY = ParagraphStyle("body", fontName="Arial", fontSize=10, leading=13.2, textColor=INK)
CELL_BOLD = ParagraphStyle("cellbold", parent=BODY, fontName="Arial-Bold")
TH = ParagraphStyle("th", parent=CELL_BOLD, textColor=colors.white)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=12, bulletIndent=0, bulletFontName="Arial",
                        bulletFontSize=10, bulletColor=BLUE, spaceAfter=1.5)  # fmt: skip
NOTE = ParagraphStyle("note", fontName="Arial", fontSize=8, leading=10.5, textColor=GREY, spaceBefore=12)


def rich(text: str) -> str:
    """Plain text as ReportLab markup: **bold** runs become bold, and & < > are made safe."""
    parts = escape(text).split("**")
    return "".join(f"<b>{part}</b>" if index % 2 else part for index, part in enumerate(parts))


def actions_table(groups: list, width: float) -> Table:
    """Who and what: one row per action, the name on the first row of each person's group,
    and every other group shaded so the groups are easy to tell apart."""
    rows, style = [[Paragraph("Who", TH), Paragraph("Action", TH)]], [
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for index, group in enumerate(groups):
        first = len(rows)
        for position, action in enumerate(group["actions"]):
            who = Paragraph(rich(group["who"]) if position == 0 else "", CELL_BOLD)
            rows.append([who, Paragraph(rich(action), BODY)])
        if index % 2 == 0:
            style.append(("BACKGROUND", (0, first), (-1, len(rows) - 1), SHADE))
    style.append(("LINEBELOW", (0, 1), (-1, -1), 0.5, RULE))
    table = Table(rows, colWidths=[86, width - 86], repeatRows=1)
    table.setStyle(TableStyle(style))
    return table


def build(content: dict, out: str) -> int:
    """Write the summary to `out` and return how many pages it came to."""

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(LEFT - 6, 28, content.get("footer", ""))
        canvas.drawRightString(A4[0] - RIGHT + 6, 28, f"Page {doc.page}")

    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=LEFT, rightMargin=RIGHT, topMargin=52, bottomMargin=52,
                            title=content.get("pdf_title", content["title"]), author="")  # fmt: skip
    story = [Paragraph(rich(content["title"]), TITLE), Spacer(1, 3), Paragraph(rich(content.get("meta", "")), META)]
    for section in content["sections"]:
        story.append(Paragraph(rich(section["heading"]), HEAD))
        if "actions" in section:
            story.append(actions_table(section["actions"], doc.width))
        for paragraph in section.get("paragraphs", []):
            story.append(Paragraph(rich(paragraph), BODY))
        for bullet in section.get("bullets", []):
            story.append(Paragraph(rich(bullet), BULLET, bulletText="•"))
    if content.get("note"):
        story.append(Paragraph(rich(content["note"]), NOTE))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return doc.page


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as handle:
        pages = build(json.load(handle), sys.argv[2])
    print(f"{sys.argv[2]} ({pages} pages)")
