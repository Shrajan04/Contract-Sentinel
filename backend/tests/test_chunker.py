from app.services.chunker import split_into_clauses


def test_splits_on_numbered_headings():
    text = "1. Payment. Due in 30 days.\nmore text\n2.1 Liability: capped at fees."
    clauses = split_into_clauses(text)
    assert [c.heading for c in clauses] == ["Payment", "Liability"]
    assert [c.position for c in clauses] == [0, 1]
    assert "more text" in clauses[0].text


def test_numbers_inside_sentences_are_not_headings():
    text = "1. Notice. Give notice.\n5 days' notice applies\n1.5% per month\n2. Term. One year."
    assert len(split_into_clauses(text)) == 2


def test_falls_back_to_blank_lines():
    clauses = split_into_clauses("First paragraph.\n\nSecond paragraph.")
    assert [c.text for c in clauses] == ["First paragraph.", "Second paragraph."]
    assert clauses[0].heading is None


def test_empty_text():
    assert split_into_clauses("") == []
