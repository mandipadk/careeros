"""Render a résumé (Markdown) into a clean one-column PDF with reportlab.

Pure Python — no LaTeX or system dependencies, so it works everywhere. Parses
the simple Markdown our résumés use (# name, contact line, ## sections,
### roles, - bullets, **bold**) into a tidy, professional layout.
"""
import html
import io
import re

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

INK = "#1A1815"
ACCENT = "#9A3412"
MUTED = "#57534E"


def _md_inline(text: str) -> str:
    """Escape HTML, then convert **bold** / *italic* to reportlab markup."""
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", text)
    # Markdown links [t](u) -> just the text
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", text)
    return text


def render_markdown_pdf(md: str, title: str = "Résumé") -> bytes:
    ss = getSampleStyleSheet()
    name_style = ParagraphStyle("name", parent=ss["Title"], fontName="Helvetica-Bold",
                                fontSize=18, leading=21, textColor=INK, spaceAfter=2, alignment=TA_CENTER)
    contact_style = ParagraphStyle("contact", parent=ss["Normal"], fontSize=8.5, leading=11,
                                   textColor=MUTED, alignment=TA_CENTER, spaceAfter=8)
    section_style = ParagraphStyle("section", parent=ss["Heading2"], fontName="Helvetica-Bold",
                                   fontSize=10.5, leading=13, textColor=ACCENT, spaceBefore=9, spaceAfter=2)
    role_style = ParagraphStyle("role", parent=ss["Normal"], fontName="Helvetica-Bold",
                                fontSize=9.5, leading=12, textColor=INK, spaceBefore=4, spaceAfter=1)
    body_style = ParagraphStyle("body", parent=ss["Normal"], fontSize=9, leading=12.5, textColor=INK)
    bullet_style = ParagraphStyle("bullet", parent=body_style, leftIndent=10, spaceAfter=1.5)

    flow = []
    lines = md.replace("\r\n", "\n").split("\n")
    i, n = 0, len(lines)
    pending_bullets = []

    def flush_bullets():
        if pending_bullets:
            flow.append(ListFlowable(
                [ListItem(Paragraph(b, bullet_style), leftIndent=12, value="•") for b in pending_bullets],
                bulletType="bullet", start="•", leftIndent=10, bulletColor=MUTED,
            ))
            pending_bullets.clear()

    while i < n:
        raw = lines[i].rstrip()
        line = raw.strip()
        if not line:
            flush_bullets()
            i += 1
            continue
        if line.startswith("# "):
            flush_bullets()
            flow.append(Paragraph(_md_inline(line[2:]), name_style))
            # The immediately-following non-empty line is the contact line.
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n and not lines[j].strip().startswith("#") and not lines[j].strip().startswith("-"):
                flow.append(Paragraph(_md_inline(lines[j].strip()), contact_style))
                i = j
        elif line.startswith("## "):
            flush_bullets()
            flow.append(Paragraph(_md_inline(line[3:]).upper(), section_style))
            flow.append(HRFlowable(width="100%", thickness=0.5, color="#D8D2C6", spaceAfter=3, spaceBefore=1))
        elif line.startswith("### "):
            flush_bullets()
            flow.append(Paragraph(_md_inline(line[4:]), role_style))
        elif line.startswith(("- ", "* ")):
            pending_bullets.append(_md_inline(line[2:]))
        else:
            flush_bullets()
            flow.append(Paragraph(_md_inline(line), body_style))
        i += 1
    flush_bullets()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=LETTER, title=title,
                            topMargin=0.5 * inch, bottomMargin=0.5 * inch,
                            leftMargin=0.7 * inch, rightMargin=0.7 * inch)
    doc.build(flow or [Spacer(1, 1)])
    return buf.getvalue()
