import io
from types import SimpleNamespace

from docx import Document

from app.models import ReviewStatus, Severity
from app.services.export import build_redline_docx, diff_runs


def test_diff_keeps_both_versions():
    runs = diff_runs("Pay in 90 days.", "Pay in 30 days.")
    assert ("del", "90") in runs and ("ins", "30") in runs


def finding(status, final):
    return SimpleNamespace(review_status=status, final_redline=final, severity=Severity.high,
                           reviewer="Asha", reviewed_at=None)


def test_only_approved_and_edited_clauses_change():
    clauses = [SimpleNamespace(id=1, text="1. Pay in 90 days."), SimpleNamespace(id=2, text="2. Term is 5 years.")]
    content = build_redline_docx("a.pdf", clauses, {
        1: [finding(ReviewStatus.edited, "Pay in 30 days.")],
        2: [finding(ReviewStatus.rejected, None)],
    })
    paragraphs = Document(io.BytesIO(content)).paragraphs
    changed = next(p for p in paragraphs if p.text.startswith("1."))
    assert [r.text for r in changed.runs if r.font.strike] == ["90"]
    assert [r.text for r in changed.runs if r.font.underline] == ["30"]
    assert any(p.text == "2. Term is 5 years." for p in paragraphs)
