import re
from dataclasses import dataclass

# A heading line looks like: "4.2 Termination", "4. Termination",
# "Section 4 Termination", "Article 7: Liability"
HEADING_RE = re.compile(
    r"^\s*(?:(?:Section|Article|Clause)\s+)?(\d+(?:\.\d+)*)[.):]?\s+(\S.*)$",
    re.IGNORECASE,
)


@dataclass
class Clause:
    position: int
    heading: str | None
    text: str


def split_into_clauses(text: str) -> list[Clause]:
    clauses: list[Clause] = []
    heading, buffer = None, []

    def flush():
        body = "\n".join(buffer).strip()
        if body:
            full = f"{heading}\n{body}" if heading else body
            clauses.append(Clause(len(clauses), heading, full))

    for line in text.splitlines():
        m = HEADING_RE.match(line)
        # Treat as a heading only if it is short (real headings are short)
        if m and len(line) < 100:
            flush()
            heading, buffer = line.strip(), []
        else:
            buffer.append(line)
    flush()

    # Fallback: no headings found -> split on blank lines
    if len(clauses) < 2:
        parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        clauses = [Clause(i, None, p) for i, p in enumerate(parts)]
    return clauses