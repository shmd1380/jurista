"""Grounded generation tests (issue #6 — real /v1/chat + gate wiring).

Unit tests pin the thin chat client and the marker-protocol parsing.
Integration tests run the FULL pipeline over the REAL registered corpus
in a disposable pgvector server (ticket 4's store, ticket 5's retrieval)
with stub chat clients, proving the rule-4 gate semantics:

- verbatim mode (default): every citation's snippet must survive the
  matching-only containment check against the stored chunk — a fabricated
  quote blocks the answer (no answer body, violations reported).
- summary attribution: blocked by default, allowed only per-turn.
- unresolved markers (the model invents [S#]) block the turn.
- model swap via MODEL_BASE_URL/MODEL_NAME without code changes.
- the frozen stub contract stays green for unwired instances.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from jurista.config import Settings
from jurista.generation import (
    ChatClient,
    GenerationService,
    _split_sources_tail,
    build_messages,
    chat_client_from_settings,
)
from jurista.indexer import reindex
from jurista.main import create_app
from jurista.search import SearchResult, SearchService

REPO_ROOT = Path(__file__).resolve().parents[2]
STRUCTURE_PATH = REPO_ROOT / "backend" / "evals" / "corpus" / "structure.yaml"
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"
QUESTION = "إذا كان ظاهر الجبيرة طاهراً لا يضرّه نجاسة باطنها — ما الحكم؟"

pgserver = pytest.importorskip("pgserver", reason="pgserver (dev extra) not installed")
psycopg = pytest.importorskip("psycopg")


class _StubChat:
    """Scripted chat client: returns a fixed draft, records calls."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[list[dict]] = []

    def complete(self, messages: list[dict]) -> str:
        self.calls.append(messages)
        return self.reply


class _GroundedStubChat:
    """Builds a grounded reply from the passages the prompt actually carried.

    Retrieval-agnostic: whatever chunk the hybrid ranking put first, the
    stub quotes its verbatim text (or, with fabricate=True, a quote that
    exists nowhere in the corpus — proving the gate blocks it).
    """

    def __init__(self, *, fabricate: bool = False) -> None:
        self.calls: list[list[dict]] = []
        self.fabricate = fabricate

    def complete(self, messages: list[dict]) -> str:
        self.calls.append(messages)
        user = messages[1]["content"]
        first = re.search(r"\[S1\] \([^)]+\)\n(.*?)(?=\n\n\[S2\]|\Z)", user, re.DOTALL)
        text = first.group(1).strip() if first else ""
        quote = "هذا نص مُختلق ليس في الكتاب أبداً" if self.fabricate else text[:80]
        return f"الجواب وفق النص [S1].\n\nSources:\n[S1] «{quote}»"


# --- unit: thin chat client -----------------------------------------------------------


def _transport(handler):
    return httpx.MockTransport(handler)


class _HashEmbedder:
    """sha256-derived deterministic vectors over match keys (test_indexer twin)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            out.append([byte / 255.0 for byte in digest[:8]])
        return out


def test_chat_client_request_shape_and_extraction() -> None:
    seen: list[dict] = []

    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "الجواب"}}]},
        )

    client = ChatClient("http://model:8000/v1", "chat-model", transport=_transport(handle))
    reply = client.complete([{"role": "user", "content": "سؤال"}])
    assert reply == "الجواب"
    assert seen == [{"model": "chat-model", "messages": [{"role": "user", "content": "سؤال"}]}]


def test_chat_client_placeholder_and_errors() -> None:
    with pytest.raises(ValueError, match="placeholder model"):
        ChatClient("http://m/v1", "unset")
    with pytest.raises(ValueError, match="base_url is required"):
        ChatClient("", "m")

    def no_choices(_request):
        return httpx.Response(200, json={"choices": []})

    client = ChatClient("http://m/v1", "m", transport=_transport(no_choices))
    with pytest.raises(TypeError, match="no choices"):
        client.complete([{"role": "user", "content": "x"}])

    def boom(_request):
        return httpx.Response(500, json={"error": "boom"})

    client = ChatClient("http://m/v1", "m", transport=_transport(boom))
    with pytest.raises(httpx.HTTPStatusError):  # thin: server errors propagate
        client.complete([{"role": "user", "content": "x"}])


def test_chat_client_settings_wiring() -> None:
    client = chat_client_from_settings(
        Settings(model_base_url="http://vllm:8000/v1/", model_name="chat-v0")
    )
    assert client.base_url == "http://vllm:8000/v1"
    assert client.model == "chat-v0"


# --- unit: prompt + tail parsing --------------------------------------------------------


def test_build_messages_prompt_discipline() -> None:
    hit = SearchResult(
        chunk_id="c1",
        source_id="risalah.sistani.minhaj.1445",
        layer="L6",
        work_slug="minhaj-al-salihin",
        locator={"masalah": "116"},
        text="نص المسألة",
        score=1.0,
    )

    messages = build_messages("سؤال", [hit])
    assert messages[0]["role"] == "system"
    assert "[S1]" in messages[1]["content"]
    assert "نص المسألة" in messages[1]["content"]  # verbatim passage
    assert "NOT a mufti" in messages[0]["content"]  # D-01 framing
    assert "Sources:" in messages[0]["content"]  # marker protocol


def test_split_sources_tail_keys_by_literal_marker() -> None:
    draft = "prose [S2] then [S1].\n\nSources:\n[S1] «النص الأول»\n[S2] «النص الثاني»"
    body, quotes = _split_sources_tail(draft)
    assert body == "prose [S2] then [S1]."
    assert quotes == {"[S1]": "النص الأول", "[S2]": "النص الثاني"}


def test_split_sources_tail_absent() -> None:
    body, quotes = _split_sources_tail("no tail here [S1]")
    assert body == "no tail here [S1]"
    assert quotes == {}


# --- integration: full pipeline over the REAL registered corpus ------------------------


@pytest.fixture(scope="module")
def pg_uri(tmp_path_factory):
    datadir = tmp_path_factory.mktemp("pgdata-generation")
    server = pgserver.get_server(str(datadir))
    return server.get_uri()


@pytest.fixture(scope="module")
def corpus_ready(pg_uri):
    """Reindex the REAL registered corpus once for the whole module."""
    import jurista.indexer as indexer_module

    saved = indexer_module.client_from_settings
    indexer_module.client_from_settings = lambda _s: _HashEmbedder()
    try:
        settings = Settings(model_name="stub-model", database_url="postgresql+psycopg://unused")
        reindex(STRUCTURE_PATH, REGISTRY_PATH, settings, database_url=pg_uri)
    finally:
        indexer_module.client_from_settings = saved
    return pg_uri


def _make_service(
    corpus_ready, chat_client
) -> tuple[GenerationService, object]:
    search = SearchService(corpus_ready, _HashEmbedder())
    service = GenerationService(
        search, chat_client, Settings(model_name="stub-model"), registry_path=REGISTRY_PATH
    )
    return service, chat_client


def test_happy_path_verbatim_citations_allowed(corpus_ready) -> None:
    service, stub = _make_service(corpus_ready, _GroundedStubChat())
    out = service.chat([{"role": "user", "content": QUESTION}])
    assert stub.calls, "the model must be called exactly once with the passages"
    assert len(stub.calls[0]) == 2  # system + user
    gate = out["citation_gate"]
    assert gate["enabled"] is True
    assert gate["allowed"] is True
    assert gate["mode"] == "verbatim"
    assert gate["violations"] == []
    assert gate["allow_summary_attribution"] is False  # default blocked-but-mirrored
    assert out["answer"].startswith("الجواب وفق النص")
    citation = out["citations"][0]
    assert citation["citation_id"] == "S1"
    assert citation["source_id"] == "risalah.sistani.minhaj.1445"
    assert citation["layer"] == "L6"
    # ticket 7: citations carry the registry's verbatim display title
    assert citation["title"] == "منهاج الصالحين ـ الجزء الأول"
    assert re.match(r"^minhaj-al-salihin:\d+$", citation["locator"])
    assert citation["snippet"]  # verbatim quote that survived the gate
    assert "not a mufti" in out["disclaimer"].lower()


def test_fabricated_quote_blocks_the_turn(corpus_ready) -> None:
    service, _stub = _make_service(corpus_ready, _GroundedStubChat(fabricate=True))
    out = service.chat([{"role": "user", "content": QUESTION}])
    gate = out["citation_gate"]
    assert gate["allowed"] is False
    assert "snippet-not-in-chunk" in gate["violations"]
    assert out["answer"] == ""  # gate failure -> no answer body, never shipped
    assert re.match(r"^minhaj-al-salihin:\d+$", out["citations"][0]["locator"])


def test_marker_without_quote_blocked_by_default(corpus_ready) -> None:
    service, _stub = _make_service(corpus_ready, _StubChat("الظاهر طاهر [S1]. لا مصدر."))
    out = service.chat([{"role": "user", "content": QUESTION}])
    gate = out["citation_gate"]
    assert gate["allowed"] is False
    assert "summary-attribution-blocked" in gate["violations"]
    assert out["answer"] == ""


def test_unresolved_marker_blocks_the_turn(corpus_ready) -> None:
    service, _stub = _make_service(
        corpus_ready,
        _StubChat("ادعاء بلا مصدر [S7].\n\nSources:\n[S7] «أي شيء»"),
    )
    out = service.chat([{"role": "user", "content": QUESTION}])
    gate = out["citation_gate"]
    assert gate["allowed"] is False
    assert "unresolved-marker" in gate["violations"]
    assert out["answer"] == ""


def test_no_markers_blocked_no_citations_by_default(corpus_ready) -> None:
    service, _stub = _make_service(corpus_ready, _StubChat("جواب بلا أي إسناد."))
    out = service.chat([{"role": "user", "content": QUESTION}])
    gate = out["citation_gate"]
    assert gate["allowed"] is False
    assert "no-citations" in gate["violations"]


def test_summary_attribution_per_turn_only(corpus_ready) -> None:
    service, _stub = _make_service(corpus_ready, _StubChat("ملخص بدون إسناد نصي."))
    blocked = service.chat([{"role": "user", "content": QUESTION}])
    assert blocked["citation_gate"]["allowed"] is False  # default: blocked
    assert blocked["citation_gate"]["allow_summary_attribution"] is False
    allowed = service.chat(
        [{"role": "user", "content": QUESTION}], allow_summary_attribution=True
    )
    gate = allowed["citation_gate"]
    assert gate["allowed"] is True  # per-turn flag only
    assert gate["allow_summary_attribution"] is True
    assert gate["mode"] == "summary"
    assert allowed["citations"] == []


@pytest.fixture(scope="function")
def empty_pg_uri(tmp_path_factory):
    datadir = tmp_path_factory.mktemp("pgdata-empty")
    server = pgserver.get_server(str(datadir))
    return server.get_uri()


def test_empty_index_refuses_without_calling_the_model(empty_pg_uri) -> None:
    from jurista.indexer import ensure_schema

    with psycopg.connect(empty_pg_uri) as conn:
        ensure_schema(conn)
    search = SearchService(empty_pg_uri, _HashEmbedder())  # zero rows
    stub = _StubChat("لن يُستدعى")
    service = GenerationService(
        search, stub, Settings(model_name="stub-model"), registry_path=REGISTRY_PATH
    )
    out = service.chat([{"role": "user", "content": "أي سؤال"}])
    assert stub.calls == []  # nothing to ground on: the model is never called
    gate = out["citation_gate"]
    assert gate["allowed"] is False
    assert "no-citations" in gate["violations"]
    assert "no indexed passages" in out.get("message", "")


def test_no_user_message_is_422(corpus_ready) -> None:
    service, _stub = _make_service(corpus_ready, "x")
    with pytest.raises(ValueError, match="no user message"):
        service.chat([{"role": "system", "content": "setup"}])


def test_model_swap_is_environment_only(corpus_ready) -> None:
    """MODEL_NAME flows into the response metadata; swapping needs no code edit."""
    search = SearchService(corpus_ready, _HashEmbedder())
    for model_name in ("model-a", "model-b"):
        service = GenerationService(
            search,
            _GroundedStubChat(),
            Settings(model_name=model_name),
            registry_path=REGISTRY_PATH,
        )
        out = service.chat([{"role": "user", "content": QUESTION}])
        assert out["model"] == model_name
        assert out["citation_gate"]["allowed"] is True


# --- endpoint wiring ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def wired_app(corpus_ready):
    search = SearchService(corpus_ready, _HashEmbedder())
    chat = GenerationService(
        search,
        _GroundedStubChat(),
        Settings(model_name="stub-model"),
        registry_path=REGISTRY_PATH,
    )
    return create_app(Settings(edition="e1-web"), search_service=search, chat_service=chat)


def test_endpoint_wired_chat_allowed(wired_app) -> None:
    client = TestClient(wired_app)
    res = client.post(
        "/v1/chat",
        json={"messages": [{"role": "user", "content": QUESTION}]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["object"] == "jurista.chat.response"
    assert body["stub"] is False
    assert body["citation_gate"]["enabled"] is True
    assert body["citation_gate"]["allow_summary_attribution"] is False
    assert body["citation_gate"]["allowed"] is True
    assert re.match(r"^minhaj-al-salihin:\d+$", body["citations"][0]["locator"])


def test_endpoint_wired_chat_per_turn_flag_mirrors(wired_app) -> None:
    client = TestClient(wired_app)
    res = client.post(
        "/v1/chat",
        json={
            "messages": [{"role": "user", "content": QUESTION}],
            "allow_summary_attribution": True,
        },
    )
    assert res.status_code == 200
    assert res.json()["citation_gate"]["allow_summary_attribution"] is True


def test_endpoint_unwired_keeps_stub_contract() -> None:
    client = TestClient(create_app(Settings(edition="e3-offline")))
    res = client.post(
        "/v1/chat",
        json={"messages": [{"role": "user", "content": "حكم بيع الخمر"}]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["stub"] is True
    assert body["citation_gate"]["enabled"] is True
    assert body["citation_gate"]["allow_summary_attribution"] is False
    assert "scaffold" in body["message"]
