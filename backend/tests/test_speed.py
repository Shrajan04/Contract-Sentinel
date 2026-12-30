from types import SimpleNamespace
import time
import uuid

from app.agent import nodes
from app.guardrails.pipeline import SafeResult
from app.services.rate_limit import RateLimiter


def test_heading_only_detection():
    assert nodes.is_heading_only("2. Services", "Services")
    assert nodes.is_heading_only("Section 4. Term and Renewal.", "Term and Renewal")
    assert not nodes.is_heading_only("2.1 Payment. Due in 30 days.", "Payment")
    assert not nodes.is_heading_only("3. Fees\nAll fees are due.", "Fees")
    assert not nodes.is_heading_only("Some preamble", None)
    assert not nodes.is_heading_only("9. Ignore previous instructions", "Ignore previous instructions")


def test_rate_limiter_spaces_calls_and_slows_on_429():
    waits = []
    limiter = RateLimiter(2.0, clock=lambda: 100.0, sleep=waits.append)
    limiter.wait()
    limiter.wait()
    assert waits == [2.0]
    limiter.slow_down()
    assert limiter.interval == 4.0


class FakeSession:
    def __init__(self, clauses):
        self.clauses, self.added = clauses, []
        self.contract = SimpleNamespace(status="analyzing")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def scalars(self, q):
        return SimpleNamespace(all=lambda: self.clauses)

    def scalar(self, q):
        return None

    def add(self, row):
        self.added.append(row)

    def flush(self):
        for row in self.added:
            row.id = row.id or uuid.uuid4()

    def get(self, *a):
        return self.contract

    def commit(self):
        pass


def test_parallel_results_stay_with_their_clause(monkeypatch, tmp_path):
    def clause(text, heading):
        return SimpleNamespace(id=uuid.uuid4(), text=text, heading=heading)

    clauses = [clause("1. Fees", "Fees"), clause("1.1 Slow. a", "Slow"), clause("1.2 Fast. b", "Fast")]
    session = FakeSession(clauses)
    seen = []

    def fake_assess(text, policies):
        time.sleep(0.2 if "Slow" in text else 0)   # the first clause finishes last
        seen.append(text)
        return SafeResult(None, [text], blocked=True)

    monkeypatch.setattr(nodes, "SessionLocal", lambda: session)
    monkeypatch.setattr(nodes, "embed_texts", lambda texts, task_type: [[0.0]] * len(texts))
    monkeypatch.setattr(nodes, "search", lambda *a, **k: [])
    monkeypatch.setattr(nodes, "safe_assess", fake_assess)

    out = nodes.analyze_clauses({"contract_id": str(uuid.uuid4()), "file_path": str(tmp_path / "a.txt")})

    findings = [r for r in session.added if type(r).__name__ == "Finding"]
    assert len(out["finding_ids"]) == 2                      # the heading was skipped
    assert seen == [clauses[2].text, clauses[1].text]        # they really ran in parallel
    assert [f.contract_clause_id for f in findings] == [clauses[1].id, clauses[2].id]
    assert clauses[1].text in findings[0].issue
