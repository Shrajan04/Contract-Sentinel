"""Builds the reviewed contract as a Word file with tracked-change styling."""
import difflib
import io
import re
from collections import Counter
from datetime import datetime, timezone

from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import RGBColor

from app.models import ReviewStatus, Severity

RED = RGBColor(0xC0, 0x00, 0x00)
GREEN = RGBColor(0x00, 0x7A, 0x33)
TOKEN = re.compile(r"\s+|\w+|[^\w\s]")
NUMBER = re.compile(r"^(\d+(?:\.\d+)*\.?[:)]?)\s+")


def _flat(text: str) -> str:
    # PDF text has a line break at every visual line; join them
    return " ".join(text.split())


def diff_runs(old: str, new: str) -> list[tuple[str, str]]:
    """Word-level diff as [("same" | "del" | "ins", text)]."""
    a, b = TOKEN.findall(old), TOKEN.findall(new)
    out: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("same", "".join(a[i1:i2])))
            continue
        if i2 > i1:
            out.append(("del", "".join(a[i1:i2])))
        if j2 > j1:
            out.append(("ins", "".join(b[j1:j2])))
    return out


def _replacement(findings) -> str | None:
    for f in findings:
        if f.review_status in (ReviewStatus.approved, ReviewStatus.edited) and f.final_redline:
            return f.final_redline
    return None


def _summary(doc, filename: str, findings: list) -> None:
    doc.add_heading("Compliance summary", level=1)
    reviewers = sorted({f.reviewer for f in findings if f.reviewer})
    dates = [f.reviewed_at for f in findings if f.reviewed_at]
    reviewed = max(dates) if dates else datetime.now(timezone.utc)
    doc.add_paragraph(f"Contract: {filename}")
    doc.add_paragraph(f"Reviewer: {', '.join(reviewers) or 'none'}")
    doc.add_paragraph(f"Date: {reviewed:%d %B %Y}")

    severities = Counter(f.severity for f in findings)
    decisions = Counter(f.review_status for f in findings)
    for title, rows in (
        ("Findings by severity", [(s.value, severities[s]) for s in reversed(list(Severity))]),
        ("Findings by decision",
         [(s.value, decisions[s]) for s in (ReviewStatus.approved, ReviewStatus.edited, ReviewStatus.rejected)]),
    ):
        doc.add_heading(title, level=2)
        table = doc.add_table(rows=0, cols=2)
        table.style = "Light List Accent 1"
        for label, count in rows:
            cells = table.add_row().cells
            cells[0].text, cells[1].text = label.capitalize(), str(count)
    doc.add_paragraph(f"Total findings: {len(findings)}")


def build_redline_docx(filename: str, clauses, findings_by_clause: dict) -> bytes:
    doc = Document()
    _summary(doc, filename, [f for fs in findings_by_clause.values() for f in fs])
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    for clause in clauses:
        original = _flat(clause.text)
        new = _replacement(findings_by_clause.get(clause.id, []))
        paragraph = doc.add_paragraph()
        if new is None:
            paragraph.add_run(original)
            continue
        new = _flat(new)
        number = NUMBER.match(original)
        if number and not NUMBER.match(new):   # keep the clause number if the redline dropped it
            new = f"{number.group(1)} {new}"
        for kind, text in diff_runs(original, new):
            run = paragraph.add_run(text)
            if kind == "del":
                run.font.strike = True
                run.font.color.rgb = RED
            elif kind == "ins":
                run.font.underline = True
                run.font.color.rgb = GREEN

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
