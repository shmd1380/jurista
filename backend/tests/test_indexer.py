"""pgvector index store tests (issue #4 — normalize → embed → store).

Pure tests pin the rule-3 boundary (verbatim display text vs matching-only
key) and the record shape. The integration tests run against a REAL
disposable pgvector server (pgserver — bundled PostgreSQL 16 + pgvector
binaries, no Docker needed; the compose deployment uses pgvector/pgvector:pg16,
same extension) and prove the ticket's core semantics: idempotent upserts
keyed on chunk_id, model-swap re-embed overwriting in place, exact-scan
distance queries, and the end-to-end re-index command over the REAL
registered corpus.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from jurista.config import Settings
from jurista.indexer import ReindexResult, build_records, reindex
from jurista.normalization import normalize_for_matching

REPO_ROOT = Path(__file__).resolve().parents[2]
STRUCTURE_PATH = REPO_ROOT / "backend" / "evals" / "corpus" / "structure.yaml"
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"

pgserver = pytest.importorskip("pgserver", reason="pgserver (dev extra) not installed")
psycopg = pytest.importorskip("psycopg")


def _chunk(chunk_id: str, text: str, source_id: str = "risalah.sistani.minhaj.1445"):
    from jurista_ingestion.chunker import Chunk

    return Chunk(
        chunk_id=chunk_id,
        source_id=source_id,
        kind="masalah",
        title="مسألة 1",
        locator={"masalah": "1"},
        locator_path=(),
        text=text,
        segment_index=0,
    )


def _stub_embedder(dim: int = 8):
    """Deterministic stand-in embedding: normalized token-hash vector.

    The real client is unit-tested separately (test_embedding.py); the store
    and CLI tests need stable vectors, not a model server.
    """

    class StubEmbedder:
        model = "stub"

        def embed(self, texts: list[str]) -> list[list[float]]:
            vectors = []
            for text in texts:
                digest = hashlib.sha256(text.encode("utf-8")).digest()
                vector = [byte / 255.0 for byte in digest[:dim]]
                vectors.append(vector)
            return vectors

    return StubEmbedder()


# --- rule 3 boundary (pure) --------------------------------------------------------


def test_build_records_display_verbatim_matchkey_normalized() -> None:
    text = "الماءُ الطَّهورُ لا يَنقُضُ مي‌شود"
    chunk = _chunk("c1", text)
    records = build_records([chunk], layer="L6", model_name="m0", vectors=[[0.1, 0.2]])
    assert len(records) == 1
    record = records[0]
    assert record["display_text"] == text  # byte-identical display text (rule 3)
    assert record["match_key"] == normalize_for_matching(text)
    assert record["match_key"] != text  # spot-check: normalization actually folds
    assert record["vector"] == "[0.1,0.2]"  # pgvector text literal, full precision
    assert record["layer"] == "L6" and record["model_name"] == "m0"


def test_build_records_vector_count_mismatch() -> None:
    with pytest.raises(ValueError, match="vectors for"):
        build_records([_chunk("c1", "نص")], layer="L6", model_name="m", vectors=[])


# --- real pgvector integration (disposable server) ----------------------------------


@pytest.fixture(scope="module")
def pg(tmp_path_factory):
    datadir = tmp_path_factory.mktemp("pgdata")
    server = pgserver.get_server(str(datadir))
    with psycopg.connect(server.get_uri()) as conn:
        yield conn


def _reset(conn) -> None:
    conn.execute("DROP TABLE IF EXISTS chunks")
    conn.commit()


def test_extension_and_schema(pg) -> None:
    from jurista.indexer import ensure_schema

    _reset(pg)
    ensure_schema(pg)  # must load the pgvector extension + create the table
    version = pg.execute(
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()
    assert version is not None, "pgvector extension must be loadable"
    columns = {
        row[0] for row in pg.execute("SELECT column_name FROM information_schema.columns "
                                     "WHERE table_name = 'chunks'").fetchall()
    }
    assert columns == {
        "chunk_id", "source_id", "layer", "work_slug", "locator", "display_text",
        "match_key", "model_name", "vector",
    }
    # the vector column has no fixed dimension: model swaps never need DDL
    typmod = pg.execute(
        "SELECT atttypmod FROM pg_attribute WHERE attrelid = 'chunks'::regclass "
        "AND attname = 'vector'"
    ).fetchone()[0]
    assert typmod == -1


def test_upsert_idempotent_and_model_swap_overwrites(pg) -> None:
    from jurista.indexer import ensure_schema, upsert_chunks

    _reset(pg)
    ensure_schema(pg)
    chunks = [
        _chunk("chunk-a", "نص أ"),
        _chunk("chunk-b", "نص ب"),
        _chunk("chunk-c", "نص ج"),
    ]
    first = build_records(chunks, layer="L6", model_name="model-a", vectors=[[0.9, 0.0]] * 3)
    assert upsert_chunks(pg, first) == 3
    assert pg.execute("SELECT count(*) FROM chunks").fetchone()[0] == 3

    # re-embed with a DIFFERENT model: same chunk_ids -> overwrite, no duplicates
    second = build_records(chunks, layer="L6", model_name="model-b", vectors=[[0.0, 0.9]] * 3)
    upsert_chunks(pg, second)
    assert pg.execute("SELECT count(*) FROM chunks").fetchone()[0] == 3
    assert pg.execute("SELECT DISTINCT model_name FROM chunks").fetchall() == [("model-b",)]


def test_exact_scan_distance(pg) -> None:
    from jurista.indexer import ensure_schema, upsert_chunks

    _reset(pg)
    ensure_schema(pg)
    chunks = [_chunk("chunk-a", "نص أ"), _chunk("chunk-b", "نص ب")]
    records = build_records(chunks, layer="L6", model_name="m", vectors=[[1.0, 0.0], [0.0, 1.0]])
    upsert_chunks(pg, records)
    nearest = pg.execute(
        "SELECT chunk_id FROM chunks ORDER BY vector <=> %s LIMIT 1", ("[1.0,0.0]",)
    ).fetchone()[0]
    assert nearest == "chunk-a"
    nearest = pg.execute(
        "SELECT chunk_id FROM chunks ORDER BY vector <=> %s LIMIT 1", ("[0.0,1.0]",)
    ).fetchone()[0]
    assert nearest == "chunk-b"


def test_rule3_roundtrip_through_the_store(pg) -> None:
    """Stored display text comes back verbatim; match key is the folded form."""
    from jurista.indexer import ensure_schema, upsert_chunks

    _reset(pg)
    ensure_schema(pg)
    text = "الطَّهُورُ مِنَ الخَبَثِ، والمِياهُ لا تُنَقِّي مي‌شود"
    record = build_records([_chunk("chunk-d", text)], layer="L6", model_name="m",
                           vectors=[[0.5, 0.5]])[0]
    upsert_chunks(pg, [record])
    row = pg.execute(
        "SELECT display_text, match_key FROM chunks WHERE chunk_id = 'chunk-d'"
    ).fetchone()
    assert row[0] == text  # byte-for-byte verbatim display text
    assert row[1] == normalize_for_matching(text) != text


# --- end-to-end re-index command over the REAL registered corpus ---------------------


@pytest.fixture(scope="module")
def pg_uri(tmp_path_factory):
    datadir = tmp_path_factory.mktemp("pgdata-reindex")
    server = pgserver.get_server(str(datadir))
    return server.get_uri()


def _fake_client_factory(calls: list[str], dim: int = 8):
    """Stub client factory: records the requested model per embed call."""

    def factory(settings: Settings):
        class StubClient:
            model = settings.model_name

            def embed(self, texts: list[str]) -> list[list[float]]:
                calls.append(self.model)
                return _stub_embedder(dim).embed(texts)

        return StubClient()

    return factory


def test_reindex_command_end_to_end(pg_uri, monkeypatch) -> None:
    """The real re-index: registry -> parser -> chunker -> embed -> pgvector.

    Runs against the REAL registered corpus (risalah.sistani.minhaj.1445,
    95 mas'alahs + 1 structural intro = 96 chunks) with the embedding
    client stubbed at the same seam the CLI wires it (client_from_settings).
    """
    import jurista.indexer as indexer_module

    calls: list[str] = []
    monkeypatch.setattr(indexer_module, "client_from_settings", _fake_client_factory(calls))

    settings = Settings(model_name="stub-model-a", database_url="postgresql+psycopg://unused")
    result = reindex(STRUCTURE_PATH, REGISTRY_PATH, settings, database_url=pg_uri)
    assert isinstance(result, ReindexResult)
    assert result.source_id == "risalah.sistani.minhaj.1445"
    assert result.chunks == 96
    assert result.model_name == "stub-model-a"
    assert calls == ["stub-model-a"]

    with psycopg.connect(pg_uri) as conn:
        count = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
        assert count == 96  # 95 mas'alahs + 1 structural intro chunk
        models = conn.execute("SELECT DISTINCT model_name FROM chunks").fetchall()
        assert models == [("stub-model-a",)]
        stored = conn.execute(
            "SELECT display_text FROM chunks WHERE locator->>'masalah' = '116'"
        ).fetchone()
        canonical_line = next(
            line.split("\t", 1)[1].strip()
            for line in (REPO_ROOT / "backend" / "evals" / "corpus" / "minhaj-wudu-canonical.txt")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.startswith("116\t")
        )
        assert stored[0] == canonical_line  # verbatim display text (rule 3)


def test_reindex_model_swap_overwrites_without_code_edits(pg_uri, monkeypatch) -> None:
    """Acceptance: swapping MODEL_NAME re-embeds — same rows, new model stamp.

    Only the environment changes (Settings.model_name); the same command
    re-embeds and overwrites in place (idempotent, never duplicates).
    """
    import jurista.indexer as indexer_module

    calls: list[str] = []
    monkeypatch.setattr(indexer_module, "client_from_settings", _fake_client_factory(calls))

    settings_a = Settings(model_name="stub-model-a", database_url="postgresql+psycopg://unused")
    reindex(STRUCTURE_PATH, REGISTRY_PATH, settings_a, database_url=pg_uri)

    settings_b = Settings(model_name="stub-model-b", database_url="postgresql+psycopg://unused")
    result = reindex(STRUCTURE_PATH, REGISTRY_PATH, settings_b, database_url=pg_uri)
    assert result.model_name == "stub-model-b"
    assert calls == ["stub-model-a", "stub-model-b"]  # re-embedded, no code change

    with psycopg.connect(pg_uri) as conn:
        assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] == 96  # no duplicates
        assert conn.execute("SELECT DISTINCT model_name FROM chunks").fetchall() == [
            ("stub-model-b",)
        ]


def test_reindex_refuses_unregistered_source(pg_uri, monkeypatch, tmp_path) -> None:
    """Rule 5: a structure map whose source is not in the registry is refused."""
    import jurista.indexer as indexer_module

    with psycopg.connect(pg_uri) as conn:
        conn.execute("DROP TABLE IF EXISTS chunks")
        conn.commit()
        indexer_module.ensure_schema(conn)  # fresh empty table: post-refusal count is real
    monkeypatch.setattr(indexer_module, "client_from_settings", _fake_client_factory([]))
    raw = yaml.safe_load(STRUCTURE_PATH.read_text(encoding="utf-8"))
    raw["source"]["source_id"] = "risalah.unknown.source"
    forged = tmp_path / "structure.yaml"
    (tmp_path / "minhaj-wudu-canonical.txt").write_bytes(
        (REPO_ROOT / "backend" / "evals" / "corpus" / "minhaj-wudu-canonical.txt").read_bytes()
    )
    forged.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")

    settings = Settings(model_name="stub", database_url="postgresql+psycopg://unused")
    with pytest.raises(ValueError, match="not registered"):
        reindex(forged, REGISTRY_PATH, settings, database_url=pg_uri)
    with psycopg.connect(pg_uri) as conn:
        assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] == 0


def test_reindex_refuses_checksum_drift(pg_uri, monkeypatch, tmp_path) -> None:
    """§15 risk 6: canonical text drifting from the registry pin refuses to index."""
    import jurista.indexer as indexer_module

    monkeypatch.setattr(indexer_module, "client_from_settings", _fake_client_factory([]))
    raw = yaml.safe_load(STRUCTURE_PATH.read_text(encoding="utf-8"))
    # keep the registered source_id but swap in a DIFFERENT canonical text
    raw["source"]["canonical_text_file"] = "drifted.txt"
    raw["source"]["masalah_count"] = 1
    raw["source"]["canonical_text_sha256"] = (
        "sha256:" + hashlib.sha256(b"69\tdrifted body\n").hexdigest()
    )
    raw["structure"]["fasls"] = [
        {"title": "الفصل الأول", "locator": "fasl-1", "first_masalah": 69,
         "last_masalah": 69, "count": 1},
    ]
    drifted = tmp_path / "structure.yaml"
    (tmp_path / "drifted.txt").write_text("69\tdrifted body\n", encoding="utf-8")
    drifted.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")

    settings = Settings(model_name="stub", database_url="postgresql+psycopg://unused")
    with pytest.raises(ValueError, match="checksum mismatch"):
        reindex(drifted, REGISTRY_PATH, settings, database_url=pg_uri)


def test_cli_main_happy_path(pg_uri, monkeypatch, capsys) -> None:
    """python -m jurista.indexer: exit 0, summary on stderr, rows stored."""
    import jurista.indexer as indexer_module

    monkeypatch.setenv("MODEL_NAME", "stub-model-a")
    monkeypatch.setattr(indexer_module, "client_from_settings", _fake_client_factory([]))
    exit_code = indexer_module.main(
        ["--structure-map", str(STRUCTURE_PATH), "--registry", str(REGISTRY_PATH),
         "--database-url", pg_uri]
    )
    assert exit_code == 0
    err = capsys.readouterr().err
    assert "REINDEX OK" in err and "chunks=96" in err and "model=stub-model-a" in err


def test_cli_main_refuses_bad_registry(pg_uri, monkeypatch, capsys, tmp_path) -> None:
    import jurista.indexer as indexer_module

    monkeypatch.setattr(indexer_module, "client_from_settings", _fake_client_factory([]))
    missing = tmp_path / "registry.yaml"
    exit_code = indexer_module.main(
        ["--structure-map", str(STRUCTURE_PATH), "--registry", str(missing),
         "--database-url", pg_uri]
    )
    assert exit_code == 2
    assert "REINDEX FAILED" in capsys.readouterr().err
