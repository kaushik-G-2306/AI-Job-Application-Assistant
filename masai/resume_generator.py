"""
Tailored resume PDF generation using ReportLab.

Takes the resume CONTENT produced by the Resume Writer agent and renders a clean,
professional PDF. Section ordering can follow a reference resume's style. The output
is a normal resume — it never contains internal system language, scores or flags.
"""

import io

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, ListFlowable, ListItem,
)


DEFAULT_ACCENT = "#0f1f3d"


def _safe_hex(value, fallback):
    """Validate a hex colour string; fall back if missing or malformed."""
    try:
        return colors.HexColor(value) if value else colors.HexColor(fallback)
    except Exception:
        return colors.HexColor(fallback)


def _styles(accent_hex, header_align="left"):
    base = getSampleStyleSheet()
    accent = _safe_hex(accent_hex, DEFAULT_ACCENT)
    align = TA_CENTER if str(header_align).lower() == "center" else TA_LEFT
    styles = {
        "name": ParagraphStyle(
            "name", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=20, textColor=accent, spaceAfter=2, alignment=align,
        ),
        "contact": ParagraphStyle(
            "contact", parent=base["Normal"], fontName="Helvetica",
            fontSize=9.5, textColor=colors.HexColor("#555555"), spaceAfter=10,
            alignment=align,
        ),
        "section": ParagraphStyle(
            "section", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=12, textColor=accent, spaceBefore=12, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica",
            fontSize=10.5, textColor=colors.HexColor("#1c1c1c"), leading=15,
            spaceAfter=4,
        ),
        "proj_title": ParagraphStyle(
            "proj_title", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=10.5, textColor=colors.HexColor("#1c1c1c"), spaceAfter=1,
        ),
    }
    return styles, accent


def _section_rule(accent):
    return HRFlowable(width="100%", thickness=1.2, color=accent,
                      spaceBefore=1, spaceAfter=6)


def generate_resume_pdf(content, ref_colors=None, header_align="left"):
    """
    Render the resume content dict into PDF bytes.

    Expected content keys: name_line, contact_line, summary, skills, experience,
    education, projects, certifications, section_order.

    ref_colors: optional {"accent",...} parsed from the reference resume — the name,
    section headings and accent rule adopt that colour.
    header_align: "left" or "center", taken from the reference resume's header style.
    Content is never changed by either of these.
    """
    accent_hex = (ref_colors or {}).get("accent") or DEFAULT_ACCENT
    styles, accent = _styles(accent_hex, header_align)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        leftMargin=0.8 * inch, rightMargin=0.8 * inch,
        topMargin=0.7 * inch, bottomMargin=0.7 * inch,
        title="Tailored Resume",
    )

    flow = []
    # Header (always first)
    flow.append(Paragraph(_esc(content.get("name_line", "Candidate")), styles["name"]))
    contact = content.get("contact_line", "")
    if contact:
        flow.append(Paragraph(_esc(contact), styles["contact"]))
    flow.append(_section_rule(accent))

    # Section order: follow the reference resume's structure when provided, then
    # append any populated section that wasn't listed so nothing is ever dropped.
    default_order = ["summary", "skills", "experience", "education",
                     "projects", "certifications"]
    requested = content.get("section_order") or default_order
    order = []
    for s in list(requested) + default_order:
        s = (s or "").lower().strip()
        if s in default_order and s not in order:
            order.append(s)

    renderers = {
        "summary": lambda: _render_summary(flow, styles, content),
        "skills": lambda: _render_skills(flow, styles, content),
        "experience": lambda: _render_experience(flow, styles, content),
        "education": lambda: _render_education(flow, styles, content),
        "projects": lambda: _render_projects(flow, styles, content),
        "certifications": lambda: _render_certifications(flow, styles, content),
    }
    for section in order:
        renderers[section]()

    doc.build(flow)
    buf.seek(0)
    return buf.read()


# ---- Section renderers (each is a no-op when its content is empty) ----
def _heading(flow, styles, title):
    flow.append(Paragraph(title, styles["section"]))


def _render_summary(flow, styles, content):
    if content.get("summary"):
        _heading(flow, styles, "PROFESSIONAL SUMMARY")
        flow.append(Paragraph(_esc(content["summary"]), styles["body"]))


def _render_skills(flow, styles, content):
    skills = [s for s in content.get("skills", []) if s]
    if skills:
        _heading(flow, styles, "SKILLS")
        flow.append(Paragraph("  •  ".join(_esc(s) for s in skills), styles["body"]))


def _render_experience(flow, styles, content):
    exp = content.get("experience", [])
    if not exp:
        return
    _heading(flow, styles, "EXPERIENCE")
    for item in exp:
        if isinstance(item, str):
            flow.append(Paragraph(_esc(item), styles["body"]))
            continue
        title = item.get("title", "")
        company = item.get("company", "")
        dates = item.get("dates", "")
        header = " · ".join(p for p in [_esc(title), _esc(company)] if p)
        if dates:
            header = (header + "  ") if header else ""
            header += f'<font size="9" color="#777777">({_esc(dates)})</font>'
        if header:
            flow.append(Paragraph(header, styles["proj_title"]))
        highlights = [h for h in item.get("highlights", []) if h]
        if highlights:
            flow.append(ListFlowable(
                [ListItem(Paragraph(_esc(h), styles["body"]), leftIndent=6) for h in highlights],
                bulletType="bullet", start="•", leftIndent=10))
        flow.append(Spacer(1, 4))


def _render_education(flow, styles, content):
    edu = content.get("education", [])
    if not edu:
        return
    _heading(flow, styles, "EDUCATION")
    for item in edu:
        if isinstance(item, str):
            flow.append(Paragraph(_esc(item), styles["body"]))
            continue
        degree = item.get("degree", "")
        inst = item.get("institution", "")
        year = item.get("year", "")
        line = " · ".join(p for p in [_esc(degree), _esc(inst)] if p)
        if year:
            line += f'  <font size="9" color="#777777">({_esc(year)})</font>'
        if line:
            flow.append(Paragraph(line, styles["body"]))


def _render_projects(flow, styles, content):
    projects = content.get("projects", [])
    if not projects:
        return
    _heading(flow, styles, "RELEVANT PROJECTS")
    items = []
    for proj in projects:
        if isinstance(proj, str):
            items.append(ListItem(Paragraph(_esc(proj), styles["body"]), leftIndent=6))
            continue
        title = _esc(proj.get("title", ""))
        desc = _esc(proj.get("description", ""))
        block = []
        if title:
            block.append(Paragraph(title, styles["proj_title"]))
        if desc:
            block.append(Paragraph(desc, styles["body"]))
        if block:
            items.append(ListItem(block, leftIndent=6))
    if items:
        flow.append(ListFlowable(items, bulletType="bullet", start="•", leftIndent=10))


def _render_certifications(flow, styles, content):
    certs = [c for c in content.get("certifications", []) if c]
    if certs:
        _heading(flow, styles, "CERTIFICATIONS")
        flow.append(ListFlowable(
            [ListItem(Paragraph(_esc(c), styles["body"]), leftIndent=6) for c in certs],
            bulletType="bullet", start="•", leftIndent=10))


def _esc(text):
    """Escape characters that ReportLab's mini-HTML paragraph parser treats specially."""
    if text is None:
        return ""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;"))
