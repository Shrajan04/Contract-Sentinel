import re
from dataclasses import dataclass

# Heading = "2.2 Title..." (dotted number) or "4. Title..." (number + dot), then a capital letter.
# "5 days' notice" and "1.5% per month" do not match.
HEADING_RE = re.compile(
    r"^\s*(?:(?:Section|Article|Clause)\s+)?(\d+(?:\.\d+)+\.?|\d+\.)[:)]?\s+([A-Z].*)$"
)


@dataclass
class Clause:
    position: int
    heading: str | None
    text: str


def _title(rest: str) -> str:
    # "Late Payment. Overdue amounts..." -> "Late Payment"
    first = re.split(r"[.:]\s|[.:]$", rest, maxsplit=1)[0].strip()
    return first if 2 <= len(first) <= 80 else rest[:60].strip()


def split_into_clauses(text: str) -> list[Clause]:
    clauses: list[Clause] = []
    title, buffer = None, []

    def flush():
        body = "\n".join(buffer).strip()
        if body:
            clauses.append(Clause(len(clauses), title, body))

    for line in text.splitlines():
        m = HEADING_RE.match(line)
        if m:
            flush()
            title, buffer = _title(m.group(2)), [line.strip()]
        else:
            buffer.append(line)
    flush()

    # Fallback: no headings found -> split on blank lines
    if len(clauses) < 2:
        parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        clauses = [Clause(i, None, p) for i, p in enumerate(parts)]
    return clauses