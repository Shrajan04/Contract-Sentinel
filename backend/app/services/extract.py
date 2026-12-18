from pathlib import Path

import fitz  # PyMuPDF
from docx import Document


def extract_text(path: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        with fitz.open(path) as pdf:
            return "\n".join(page.get_text() for page in pdf)
    if suffix == ".docx":
        doc = Document(path)
        return "\n".join(p.text for p in doc.paragraphs)
    if suffix == ".txt":
        return Path(path).read_text(encoding="utf-8")
    raise ValueError(f"Unsupported file type: {suffix}")