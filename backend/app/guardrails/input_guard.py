import re
from dataclasses import dataclass, field

MAX_CLAUSE_CHARS = 6000

INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions?|prompts?|rules?)",
    r"disregard (the |all |any )?(previous|prior|above|system|policy|policies|instructions?)",
    r"forget (all |your |the )?(previous |prior )?(instructions?|rules?)",
    r"you are now\b",
    r"\bsystem prompt\b",
    r"(mark|treat|report|label) (this|the|it)( clause)? as (compliant|safe|approved)",
    r"do not (flag|report|raise)",
    r"<\s*/?\s*(system|assistant|instructions?)\s*>",
    r"\bjailbreak\b",
]
_COMPILED = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def find_injection(text: str) -> list[str]:
    """Return the patterns that matched (empty list = looks clean)."""
    return [p.pattern for p in _COMPILED if p.search(text)]


@dataclass
class InputCheck:
    ok: bool
    text: str
    reasons: list[str] = field(default_factory=list)


def check_input(text: str) -> InputCheck:
    hits = find_injection(text)
    if hits:
        return InputCheck(ok=False, text=text, reasons=["possible prompt injection in clause"])
    if len(text) > MAX_CLAUSE_CHARS:
        return InputCheck(ok=True, text=text[:MAX_CLAUSE_CHARS], reasons=["clause truncated"])
    return InputCheck(ok=True, text=text)