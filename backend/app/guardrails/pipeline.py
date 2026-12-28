import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from google.genai import errors

from app.config import settings
from app.guardrails.input_guard import check_input
from app.guardrails.output_guard import validate_assessment, verify_grounding
from app.services.llm import Assessment, assess_clause, limiter

MAX_ATTEMPTS = 5
PRIMARY_ATTEMPTS = 2                       # after this many tries, switch to the fallback model
MODEL_UNUSABLE_CODES = {400, 401, 403, 404}  # retrying the same model will not help

T = TypeVar("T")


@dataclass
class SafeResult:
    assessment: Assessment | None
    flags: list[str] = field(default_factory=list)
    blocked: bool = False  # True = no trustworthy answer; a human must review the raw clause
    model: str | None = None           # model that produced the assessment
    verifier_model: str | None = None  # model that ran the grounding check


def _models() -> list[str]:
    primary, fallback = settings.gemini_model, settings.gemini_fallback_model
    return [primary, fallback] if fallback and fallback != primary else [primary]


def _pick(models: list[str], attempt: int) -> str:
    return models[0] if attempt <= PRIMARY_ATTEMPTS else models[-1]


def _call_with_fallback(
    call: Callable[[str], T | None],
    problems_with: Callable[[T], list[str]],
    label: str,
    flags: list[str],
) -> tuple[T | None, str | None]:
    """Run `call(model)` until it returns an acceptable answer. Returns (answer, model used)."""
    models = _models()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if not models:
            break
        model = _pick(models, attempt)
        prefix = f"{label} attempt {attempt} ({model})"
        try:
            answer = call(model)
        except Exception as e:  # network, timeout, quota, 503 overload, unknown model
            print("LLM ERROR:", model, repr(e)[:400])
            code = e.code if isinstance(e, errors.APIError) else None
            flags.append(f"{prefix}: llm error {code or type(e).__name__}")
            if code == 429:
                limiter.slow_down()    # every worker backs off, not just this one
            if code in MODEL_UNUSABLE_CODES:
                models.remove(model)   # go straight to the other model, no waiting
                continue
            # wait only if the next try hits the same model again
            if attempt < MAX_ATTEMPTS and _pick(models, attempt + 1) == model:
                time.sleep(min(30, 3 * 2 ** attempt))
            continue
        if answer is None:
            flags.append(f"{prefix}: empty or blocked response")
            continue
        problems = problems_with(answer)
        if problems:
            flags.extend(f"{prefix}: {p}" for p in problems)
            continue
        return answer, model
    return None, None


def safe_assess(clause_text: str, policy_texts: list[str]) -> SafeResult:
    # Layer 1: input guard
    check = check_input(clause_text)
    if not check.ok:
        return SafeResult(None, check.reasons, blocked=True)
    flags = list(check.reasons)

    # With nothing to compare against, "compliant" would be meaningless: fail closed
    if not policy_texts:
        return SafeResult(None, flags + ["no policy excerpts retrieved"], blocked=True)

    # Layers 2-3: call the model, validate, retry, fall back
    assessment, model = _call_with_fallback(
        lambda m: assess_clause(check.text, policy_texts, model=m),
        lambda a: validate_assessment(a, len(policy_texts)),
        "assessment",
        flags,
    )
    if assessment is None:
        return SafeResult(None, flags + ["no valid assessment after retries"], blocked=True)

    # Layer 4: grounding check (violations only), with the same fallback
    verifier_model = None
    if not assessment.compliant:
        cited = policy_texts[assessment.policy_clause_number - 1]
        verdict, verifier_model = _call_with_fallback(
            lambda m: verify_grounding(check.text, cited, assessment, model=m),
            lambda v: [],
            "grounding",
            flags,
        )
        if verdict is None or not verdict.supported:
            reason = verdict.reason if verdict else "verifier unavailable"
            flags.append(f"low confidence: {reason}")

    return SafeResult(assessment, flags, model=model, verifier_model=verifier_model)
