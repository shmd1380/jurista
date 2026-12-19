"""Contract tests for the v0.1 stub endpoints.

The response shapes here are the frozen frontend contract; the retrieval and
chat tickets must keep them backward-compatible.
"""

from fastapi.testclient import TestClient

from jurista.main import app

client = TestClient(app)


def test_healthz_reports_profile() -> None:
    res = client.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["edition"] == "e1-web"


def test_search_stub_shape() -> None:
    res = client.get("/v1/search", params={"q": "بيع الخمر", "top_k": 5})
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == "بيع الخمر"
    assert body["top_k"] == 5
    assert body["results"] == []


def test_chat_stub_keeps_gate_in_contract() -> None:
    res = client.post(
        "/v1/chat",
        json={"messages": [{"role": "user", "content": "حكم بيع الخمر"}]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["citation_gate"]["enabled"] is True
    assert body["citation_gate"]["allow_summary_attribution"] is False


def test_chat_stub_accepts_per_turn_summary_flag() -> None:
    res = client.post(
        "/v1/chat",
        json={
            "messages": [{"role": "user", "content": "خلاصه کن"}],
            "allow_summary_attribution": True,
        },
    )
    assert res.status_code == 200
    assert res.json()["citation_gate"]["allow_summary_attribution"] is True
