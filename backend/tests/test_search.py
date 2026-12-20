"""Hybrid retrieval tests (issue #5 — real /v1/search).

Unit-level tests run the SearchService over synthetic rows in a REAL
disposable pgvector server (pgserver, ticket 4's dev extra) with a
controlled stub embedder, pinning: keyboard-candidate repair and merge
(ISIRI 9147 — the ticket's own sghl -> سلام example), layer filtering
with L7 opt-in default OFF, RRF fusion across candidates and engines,
citation-metadata result fields, and refusal of unknown layers.

Endpoint tests wire the REAL registered corpus (ticket 4's reindex) and
assert the frozen contract stays backward-compatible (stub tests in
test_api_stubs.py must keep passing untouched).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jurista.config import Settings
from jurista.indexer import build_records, reindex
from jurista.main import create_app
from jurista.normalization import keyboard_candidates, normalize_for_matching
from jurista.search import SearchService, default_layers, validate_layers

REPO_ROOT = Path(__file__).resolve().parents[2]
STRUCTURE_PATH = REPO_ROOT / "backend" / "evals" / "corpus" / "structure.yaml"
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"
CANONICAL_PATH = REPO_ROOT / "backend" / "evals" / "corpus" / "minhaj-wudu-canonical.txt"

pgserver = pytest.importorskip("pgserver", reason="pgserver (dev extra) not installed")
psycopg = pytest.importorskip("psycopg")


# --- embedder stubs -----------------------------------------------------------------


class _MappedEmbedder:
    """Known match keys -> orthogonal unit vectors; anything unknown -> far.

    Keys are NORMALIZED on construction: the service embeds normalized
    candidate match keys (ticket 4/5 seam), so the stub must speak the
    same normalized space (e.g. 'الوضوء' stores/queries as 'الوضو' —
    standalone hamza drops).
    """

    def __init__(self, known: list[str]) -> None:
        keys = list(dict.fromkeys(normalize_for_matching(key) for key in known))
        dim = max(len(keys), 2)
        self._vectors = {
            key: [1.0 if i == j else 0.0 for j in range(dim)]
            for i, key in enumerate(keys)
        }
        self._far = [-1.0] * dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vectors.get(text, self._far) for text in texts]


class _HashEmbedder:
    """sha256-derived deterministic vectors (mirrors test_indexer's stub)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            out.append([byte / 255.0 for byte in digest[:8]])
        return out


# --- synthetic-row helpers -----------------------------------------------------------


def _chunk(chunk_id: str, text: str, source_id: str = "risalah.sistani.minhaj.1445"):
    from jurista_ingestion.chunker import Chunk

    return Chunk(
        chunk_id=chunk_id,
        source_id=source_id,
        kind="masalah",
        title="مسألة",
        locator={"masalah": chunk_id},
        locator_path=(),
        text=text,
        segment_index=0,
    )


def _insert(conn, chunks, layer: str, vectors: list[list[float]]) -> None:
    from jurista.indexer import ensure_schema, upsert_chunks

    ensure_schema(conn)
    upsert_chunks(conn, build_records(chunks, layer=layer, model_name="stub", vectors=vectors))


# --- pure helpers ---------------------------------------------------------------------


def test_sghl_keyboard_candidates_repair_to_salam() -> None:
    """Ticket acceptance, verbatim: sghl-style query repairs to سلام (ISIRI 9147)."""
    assert keyboard_candidates("sghl") == ("sghl", "سلام")


def test_default_layers_exclude_l7() -> None:
    assert "L7" not in default_layers()
    assert default_layers() == frozenset({f"L{i}" for i in range(1, 7)})


def test_validate_layers_refuses_unknown() -> None:
    with pytest.raises(ValueError, match="unknown layer"):
        validate_layers(["L6", "L9"])
    assert validate_layers(["L1", "L7"]) == frozenset({"L1", "L7"})


# --- service behavior over a REAL pgvector server (synthetic rows) --------------------


@pytest.fixture(scope="module")
def pg(tmp_path_factory):
    datadir = tmp_path_factory.mktemp("pgdata-search")
    server = pgserver.get_server(str(datadir))
    # autocommit: statement errors can never poison later tests on this
    # shared connection (no half-open transactions across tests)
    with psycopg.connect(server.get_uri(), autocommit=True) as conn:
        yield conn


@pytest.fixture(scope="module")
def pg_uri(tmp_path_factory):
    datadir = tmp_path_factory.mktemp("pgdata-search-uri")
    server = pgserver.get_server(str(datadir))
    return server.get_uri()


def test_sparse_recovers_keyboard_repaired_query(pg) -> None:
    """'sghl' typed with the wrong layout retrieves the سلام chunk (acceptance)."""
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    conn.commit()
    salam_chunk = _chunk("salam-chunk", "السلام على من التزم الوضوء", source_id="risalah.x")
    other_chunk = _chunk("other-chunk", "مسألة في المياه", source_id="risalah.x")
    # the سلام chunk's stored vector is exactly the stub's vector for its match
    # key, so the repaired candidate ("سلام") agrees with the sparse engine
    embedder = _MappedEmbedder(["سلام"])
    _insert(
        conn,
        [salam_chunk, other_chunk],
        layer="L6",
        vectors=[embedder.embed(["سلام"])[0], embedder.embed(["مياه"])[0]],
    )
    service = SearchService("postgresql://stub", embedder, conn_factory=lambda _url: conn)
    hits = service.search("sghl", top_k=5)
    assert hits, "keyboard-repaired query must retrieve"
    assert hits[0].chunk_id == "salam-chunk"
    assert hits[0].text == "السلام على من التزم الوضوء"  # verbatim display text (rule 3)


def test_both_candidates_queried_and_merged(pg) -> None:
    """Plain and repaired candidates each retrieve their own hits (§ ticket 5)."""
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    conn.commit()
    plain_hit = _chunk("plain-hit", "sghl token stays latin", source_id="risalah.x")
    repaired_hit = _chunk("repaired-hit", "السلام هنا", source_id="risalah.x")
    embedder = _MappedEmbedder(["sghl", "السلام"])
    _insert(
        conn,
        [plain_hit, repaired_hit],
        layer="L6",
        vectors=[
            embedder.embed(["sghl"])[0],
            embedder.embed(["السلام"])[0],
        ],
    )
    service = SearchService("postgresql://stub", embedder, conn_factory=lambda _url: conn)
    hits = service.search("sghl", top_k=5)
    retrieved = {hit.chunk_id for hit in hits}
    assert {"plain-hit", "repaired-hit"} <= retrieved  # merged across candidates


def test_layer_filter_l7_opt_in_default_off(pg) -> None:
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    conn.commit()
    corpus_chunk = _chunk("corpus-hit", "نص فقهي للطبقات الست")
    contemporary = _chunk("contemporary-hit", "نص فقهي للمعاصرة", source_id="risalah.l7")
    embedder = _MappedEmbedder(["نص"])
    _insert(conn, [corpus_chunk], layer="L6", vectors=[embedder.embed(["نص"])[0]])
    _insert(
        conn,
        [contemporary],
        layer="L7",
        vectors=[embedder.embed(["نص"])[0]],
    )
    service = SearchService("postgresql://stub", embedder, conn_factory=lambda _url: conn)
    default_hits = service.search("نص فقهي", top_k=10)
    assert {hit.layer for hit in default_hits} == {"L6"}  # L7 excluded by default
    opt_in = service.search("نص فقهي", top_k=10, layers=["L7"])
    assert {hit.layer for hit in opt_in} == {"L7"}  # included only when requested
    both = service.search("نص فقهي", top_k=10, layers=["L6", "L7"])
    assert {hit.layer for hit in both} == {"L6", "L7"}


def test_invalid_layer_refused(pg) -> None:
    service = SearchService(
        "postgresql://stub", _MappedEmbedder([]), conn_factory=lambda _url: pg
    )
    with pytest.raises(ValueError, match="unknown layer"):
        service.search("نص", layers=["L9"])


def test_results_carry_citation_metadata(pg) -> None:
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    conn.commit()
    chunk = _chunk("meta-hit", "مسألة الوضوء بالنواوي")
    embedder = _MappedEmbedder(["وضوء"])
    _insert(conn, [chunk], layer="L6", vectors=[embedder.embed(["وضوء"])[0]])
    service = SearchService("postgresql://stub", embedder, conn_factory=lambda _url: conn)
    hits = service.search("الوضوء", top_k=3)
    assert len(hits) == 1
    hit = hits[0]
    assert hit.source_id == "risalah.sistani.minhaj.1445"
    assert hit.layer == "L6"
    assert hit.locator == {"masalah": "meta-hit"}
    assert hit.text == "مسألة الوضوء بالنواوي"
    assert hit.score > 0.0


def test_empty_index_returns_empty(pg) -> None:
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    conn.commit()
    from jurista.indexer import ensure_schema

    ensure_schema(conn)
    service = SearchService("postgresql://stub", _MappedEmbedder([]), conn_factory=lambda _url: conn)
    assert service.search("anything", top_k=5) == []


def test_refresh_picks_up_new_rows(pg) -> None:
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    from jurista.indexer import ensure_schema

    ensure_schema(conn)
    embedder = _MappedEmbedder(["طهارة"])
    service = SearchService("postgresql://stub", embedder, conn_factory=lambda _url: conn)
    assert service.search("طهارة", top_k=3) == []  # empty until refresh
    _insert(conn, [_chunk("late-hit", "كتاب الطهارة باب الأول")], layer="L6",
            vectors=[embedder.embed(["طهارة"])[0]])
    service.refresh()
    hits = service.search("طهارة", top_k=3)
    assert [hit.chunk_id for hit in hits] == ["late-hit"]


def test_fusion_prefers_double_engine_hits(pg) -> None:
    """A chunk found by BOTH engines outranks the sparse-only hit."""
    conn = pg
    conn.execute("DROP TABLE IF EXISTS chunks")
    both = _chunk("both-engines", "الوضوء واجب")
    sparse_only = _chunk("sparse-only", "الوضوء سقط بالجبين")
    embedder = _MappedEmbedder(["الوضوء"])
    # distinct vectors: dense ranks 'both' first deterministically (no ties)
    _insert(
        conn,
        [both, sparse_only],
        layer="L6",
        vectors=[embedder.embed(["الوضوء"])[0], embedder.embed(["واحب"])[0]],
    )
    # 'both' wins the sparse engine too: BM25 length normalization favors the
    # shorter match key; RRF then sums dense rank 1 + sparse rank 1 for it
    service = SearchService("postgresql://stub", embedder, conn_factory=lambda _url: conn)
    hits = service.search("الوضوء", top_k=2)
    assert [hit.chunk_id for hit in hits] == ["both-engines", "sparse-only"]
    assert hits[0].score > hits[1].score


# --- endpoint over the REAL registered corpus -----------------------------------------


@pytest.fixture(scope="module")
def wired_app(pg_uri):
    """Real corpus reindexed into a disposable server; app wired with the service."""
    import jurista.indexer as indexer_module

    saved = indexer_module.client_from_settings
    indexer_module.client_from_settings = lambda _settings: _HashEmbedder()
    try:
        settings = Settings(model_name="stub-model", database_url="postgresql+psycopg://unused")
        reindex(STRUCTURE_PATH, REGISTRY_PATH, settings, database_url=pg_uri)
    finally:
        indexer_module.client_from_settings = saved

    app = create_app(
        Settings(edition="e1-web"),
        search_service=SearchService(pg_uri, _HashEmbedder()),
    )
    return app


def test_endpoint_real_corpus_returns_verbatim_hits(wired_app) -> None:
    client = TestClient(wired_app)
    res = client.get("/v1/search", params={"q": "إذا كان ظاهر الجبيرة طاهرا", "top_k": 5})
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == "إذا كان ظاهر الجبيرة طاهرا"
    assert body["edition"] == "e1-web"
    assert body["results"], "real corpus must return hits"
    assert len(body["results"]) <= 5
    for hit in body["results"]:
        assert set(hit) == {"chunk_id", "source_id", "layer", "locator", "text", "score"}
        assert hit["source_id"] == "risalah.sistani.minhaj.1445"
        assert hit["layer"] == "L6"
    # the golden quote lives in mas'alah 116 — its match key shares the query
    # tokens, so the sparse engine must surface it inside the top 5
    masalahs = {hit["locator"].get("masalah") for hit in body["results"]}
    assert "116" in masalahs
    hit116 = next(hit for hit in body["results"] if hit["locator"].get("masalah") == "116")
    canonical_line = next(
        line.split("\t", 1)[1].strip()
        for line in CANONICAL_PATH.read_text(encoding="utf-8").splitlines()
        if line.startswith("116\t")
    )
    assert hit116["text"] == canonical_line  # verbatim display text (rule 3)


def test_endpoint_layer_param_excludes_l7_by_default(wired_app) -> None:
    client = TestClient(wired_app)
    res = client.get("/v1/search", params={"q": "الوضوء", "top_k": 10})
    assert res.status_code == 200
    assert all(hit["layer"] != "L7" for hit in res.json()["results"])


def test_endpoint_invalid_layer_is_422(wired_app) -> None:
    client = TestClient(wired_app)
    res = client.get("/v1/search", params={"q": "الوضوء", "layers": ["L9"]})
    assert res.status_code == 422
    assert "unknown layer" in res.json()["detail"]


def test_endpoint_valid_layer_filter_passes_through(wired_app) -> None:
    client = TestClient(wired_app)
    res = client.get("/v1/search", params={"q": "الوضوء", "top_k": 3, "layers": ["L6"]})
    assert res.status_code == 200
    assert res.json()["results"]
    assert all(hit["layer"] == "L6" for hit in res.json()["results"])


def test_endpoint_unwired_instance_keeps_stub_contract() -> None:
    """No service wired: frozen contract shape, honest note, empty results."""
    app = create_app(Settings(edition="e2-office"))
    client = TestClient(app)
    res = client.get("/v1/search", params={"q": "بيع الخمر", "top_k": 5})
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == "بيع الخمر"
    assert body["top_k"] == 5
    assert body["edition"] == "e2-office"
    assert body["results"] == []
    assert "not wired" in body["note"]


def test_real_corpus_rows_satisfy_reindex_count(pg_uri) -> None:
    """Sanity: the wired corpus is the full registered slice (96 chunks)."""
    with psycopg.connect(pg_uri) as conn:
        count = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    assert count == 96
