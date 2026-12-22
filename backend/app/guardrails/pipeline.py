from dataclasses import dataclass, field

from app.guardrails.input_guard import check_input
from app.guardrails.output_guard import validate_assessment, verify_grounding
from app.services.llm import Assessment, assess_clause

MAX_ATTEMPTS = 3


@dataclass
class SafeResult:
    assessment: Assessment | None
    flags: list[str] = field(default_factory=list)
    blocked: bool = False  # True = no trustworthy answer; a human must review the raw clause


def safe_assess(clause_text: str, policy_texts: list[str]) -> SafeResult:
    # Layer 1: input guard
    check = check_input(clause_text)
    if not check.ok:
        return SafeResult(None, check.reasons, blocked=True)
    flags = list(check.reasons)

    # Layers 2-3: call the model, validate, retry
    assessment: Assessment | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            candidate = assess_clause(check.text, policy_texts)
        except Exception as e:  # network, quota, API errors
            flags.append(f"attempt {attempt}: llm error {type(e).__name__}")
            continue
        if candidate is None:
            flags.append(f"attempt {attempt}: empty or blocked response")
            continue
        problems = validate_assessment(candidate, len(policy_texts))
        if problems:
            flags.extend(f"attempt {attempt}: {p}" for p in problems)
            continue
        assessment = candidate
        break

    if assessment is None:
        return SafeResult(None, flags + ["no valid assessment after retries"], blocked=True)

    # Layer 4: grounding check (violations only)
    if not assessment.compliant:
        cited = policy_texts[assessment.policy_clause_number - 1]
        try:
            verdict = verify_grounding(check.text, cited, assessment)
        except Exception as e:
            verdict = None
            flags.append(f"grounding check failed to run: {type(e).__name__}")
        if verdict is None or not verdict.supported:
            reason = verdict.reason if verdict else "verifier unavailable"
            flags.append(f"low confidence: {reason}")

    return SafeResult(assessment, flags)