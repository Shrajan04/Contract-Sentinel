from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import contracts
from app.api.deps import get_graph
from app.db import get_db
from app.main import app

PENDING = [{"findings": [{"finding_id": "f1"}, {"finding_id": "f2"}]}]


def snapshot(values=None, interrupts=None, next_nodes=()):
    tasks = [SimpleNamespace(interrupts=[SimpleNamespace(value=v) for v in interrupts or []])]
    return SimpleNamespace(values=values or {}, tasks=tasks, next=next_nodes)


WAITING = snapshot({"contract_id": "x"}, PENDING, ("human_review",))


class FakeGraph:
    def __init__(self):
        self.snap, self.calls = snapshot(), []

    def get_state(self, config):
        return self.snap

    def invoke(self, value, config):
        self.calls.append(value)


@pytest.fixture
def graph():
    return FakeGraph()


@pytest.fixture
def client(graph, tmp_path, monkeypatch):
    monkeypatch.setattr(contracts, "UPLOAD_DIR", tmp_path)
    contracts._RUNNING.clear()
    app.dependency_overrides[get_graph] = lambda: graph
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app)    # no "with": the lifespan (real database) must not run
    app.dependency_overrides.clear()


def upload(client):
    return client.post("/contracts", files={"file": ("a.txt", b"1. Term. One year.", "text/plain")})


@pytest.mark.parametrize("snap, expected", [
    (snapshot(), "processing"),
    (snapshot({"a": 1}, next_nodes=("analyze_clauses",)), "processing"),
    (WAITING, "awaiting_review"),
    (snapshot({"a": 1}), "completed"),
])
def test_status_helper(client, graph, tmp_path, snap, expected):
    (tmp_path / "c1").mkdir()
    graph.snap = snap
    assert contracts._status(graph, "c1") == expected


def test_status_failed_and_timed_out(client, graph, tmp_path):
    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "meta.json").write_text('{"uploaded_at": "2020-01-01T00:00:00+00:00"}')
    assert contracts._status(graph, "c1") == "failed"           # no progress for years
    (tmp_path / "c2").mkdir()
    (tmp_path / "c2" / "error.txt").write_text("boom")
    assert contracts._status(graph, "c2") == "failed"


def test_upload_and_list(client, graph):
    response = upload(client)
    assert response.status_code == 202
    assert graph.calls[0]["policy_id"] is None
    items = client.get("/contracts").json()
    assert [(i["id"], i["filename"]) for i in items] == [(response.json()["contract_id"], "a.txt")]


def test_upload_rejects_unknown_type(client):
    assert client.post("/contracts", files={"file": ("a.exe", b"x", "application/octet-stream")}).status_code == 400


def test_review(client, graph):
    cid = upload(client).json()["contract_id"]
    graph.snap = WAITING
    url = f"/contracts/{cid}/review"
    one = [{"clause_id": "f1", "action": "approve"}]
    both = one + [{"clause_id": "f2", "action": "edit", "edited_text": "New wording"}]

    assert client.post(url, json={"decisions": one}).status_code == 400
    assert client.post(url, json={"decisions": one + [{"clause_id": "f2", "action": "edit"}]}).status_code == 400
    assert client.post(url, json={"decisions": both}, headers={"X-Reviewer": "Asha%20Rao"}).status_code == 202
    assert [d["reviewer"] for d in graph.calls[-1].resume] == ["Asha Rao", "Asha Rao"]


def test_review_refused_when_not_waiting(client, graph):
    cid = upload(client).json()["contract_id"]
    graph.snap = snapshot({"a": 1})
    assert client.post(f"/contracts/{cid}/review", json={"decisions": []}).status_code == 409
