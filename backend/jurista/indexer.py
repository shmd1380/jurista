"""pgvector index store + re-index command — pipeline tail (issue #4).

normalize → embed → store, keyed on the chunker's deterministic chunk_id:

- **match key (rule 3)**: ``normalize_for_matching(display_text)`` computed
  at INDEX time and stored alongside the chunk. The verbatim display text
  is stored untouched and is what retrieval returns (ticket 5 reads
  display text; the match key is matching-only and never displayed).
- **vectors**: the thin :class:`~jurista.embedding.EmbeddingClient`
  (``MODEL_BASE_URL`` / ``MODEL_NAME``, OpenAI-compatible contract) embeds
  the **normalized match key** — vectors live in the normalized space on
  BOTH sides (index-side embeds the match key, query-side embeds the
  normalized query, §11.2 / ticket 5), so dense retrieval is robust to
  tashkeel/keyboard variants and the two spaces are comparable. The
  verbatim display text stays untouched in ``display_text``. The
  ``vector`` column carries NO fixed dimension, so swapping
  ``MODEL_NAME`` (a different embedding model, vLLM <-> Ollama) needs no
  DDL and no code edits — just re-run the command. The v0.1 corpus is 96
  chunks: exact-scan distance is the right default; a hnsw ANN index
  needs fixed dims and lands with scale (ticket 5+).
- **idempotency**: every write is an upsert keyed on ``chunk_id`` (a
  deterministic function of (source_id, locator, segment index) per the
  chunker) — re-indexing overwrites in place, never duplicates. Each row
  stamps the ``model_name`` that produced its vector, so a model swap is
  observable in the data.
- **work_slug (ticket 6)**: each row carries the work slug from the
  source's structure record, so citations can be built in the layer's
  frozen scheme (L6: ``work:masalah`` — e.g. ``minhaj-al-salihin:116``)
  and the citation gate can resolve chunk text by (source_id, locator).

Re-index command (acceptance: "swapping MODEL_NAME re-embeds without code
edits")::

    # one-time: bring up the db (pgvector/pgvector:pg16, compose.yaml)
    docker compose --profile e1-web up -d db

    # index / re-index — idempotent; rerun after changing MODEL_NAME
    python -m jurista.indexer

    # env: DATABASE_URL (Settings; default
    #   postgresql+psycopg://jurista:jurista@localhost:5432/jurista),
    #   MODEL_BASE_URL + MODEL_NAME — all environment, no code changes.
    # Paths default to the repo layout; run from the repo root (as
    # ci/run.sh does) or pass --structure-map/--registry explicitly.
    # Needs backend + ingestion packages installed (pip install ./backend[dev]
    # ./ingestion[dev] — the ci/run.sh pattern).

Rule 5: only REGISTERED sources are indexed — the source of the structure
map must appear in sources/registry.yaml (§4.3 loader), and the canonical
text bytes are re-verified against the registry's checksum pin before
anything is embedded (§15 risk 6). For the v0.1 slice the source's
structure record (fasl map) is passed via --structure-map (the registered
fixture's own record); when the registry grows a structure-map pointer,
this flag goes away.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg
import yaml

from jurista.config import Settings
from jurista.embedding import client_from_settings
from jurista.normalization import normalize_for_matching

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from jurista_ingestion.chunker import Chunk

    from jurista.embedding import EmbeddingClient

__all__ = [
    "ReindexResult",
    "build_records",
    "ensure_schema",
    "main",
    "psycopg_url",
    "reindex",
    "upsert_chunks",
    "vector_literal",
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id     text PRIMARY KEY,
    source_id    text NOT NULL,
    layer        text NOT NULL,
    work_slug    text NOT NULL DEFAULT '',
    locator      jsonb NOT NULL,
    display_text text NOT NULL,
    match_key    text NOT NULL,
    model_name   text NOT NULL,
    vector       vector
)
"""

_UPSERT = """
INSERT INTO chunks
    (chunk_id, source_id, layer, work_slug, locator, display_text, match_key, model_name, vector)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (chunk_id) DO UPDATE SET
    source_id = EXCLUDED.source_id,
    layer = EXCLUDED.layer,
    work_slug = EXCLUDED.work_slug,
    locator = EXCLUDED.locator,
    display_text = EXCLUDED.display_text,
    match_key = EXCLUDED.match_key,
    model_name = EXCLUDED.model_name,
    vector = EXCLUDED.vector
"""


@dataclass(frozen=True)
class ReindexResult:
    """What one re-index run stored (CLI summary / test assertions)."""

    source_id: str
    chunks: int
    model_name: str


def psycopg_url(database_url: str) -> str:
    """Settings keeps the SQLAlchemy-style URL; psycopg3 wants the plain one."""
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def vector_literal(vector: Sequence[float]) -> str:
    """pgvector text form ('[1.5,2.5]') — full float precision, no adapter."""
    return "[" + ",".join(repr(float(component)) for component in vector) + "]"


def ensure_schema(conn: psycopg.Connection) -> None:
    """Create the extension + chunks table if absent (idempotent).

    The ALTER covers tables created before ticket 6: work_slug lands as a
    nullable-free column with an empty default; re-indexing stamps it.
    """
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(_SCHEMA)
    conn.execute(
        "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS work_slug text NOT NULL DEFAULT ''"
    )
    conn.commit()


def build_records(
    chunks: Iterable[Chunk],
    layer: str,
    model_name: str,
    vectors: Sequence[Sequence[float]],
    work_slug: str = "",
) -> list[dict]:
    """Chunk rows for the store: verbatim display text + matching-only key.

    Rule 3 boundary lives here: ``display_text`` is the chunk's text byte
    for byte; ``match_key`` is the index-time normalization of that same
    text and is the ONLY field allowed to carry normalized content.
    """
    texts = [chunk.text for chunk in chunks]
    if len(vectors) != len(texts):
        raise ValueError(f"{len(vectors)} vectors for {len(texts)} chunks")
    records = []
    for chunk, text, vector in zip(chunks, texts, vectors, strict=True):
        records.append(
            {
                "chunk_id": chunk.chunk_id,
                "source_id": chunk.source_id,
                "layer": layer,
                "work_slug": work_slug,
                "locator": chunk.locator,
                "display_text": text,
                "match_key": normalize_for_matching(text),
                "model_name": model_name,
                "vector": vector_literal(vector),
            }
        )
    return records


def upsert_chunks(conn: psycopg.Connection, records: Iterable[dict]) -> int:
    """Idempotent write: same chunk_id overwrites in place, never duplicates."""
    rows = [
        (
            record["chunk_id"],
            record["source_id"],
            record["layer"],
            record["work_slug"],
            json.dumps(record["locator"], ensure_ascii=False, sort_keys=True),
            record["display_text"],
            record["match_key"],
            record["model_name"],
            record["vector"],
        )
        for record in records
    ]
    with conn.cursor() as cur:
        cur.executemany(_UPSERT, rows)
    conn.commit()
    return len(rows)


def reindex(
    structure_map_path: str | Path,
    registry_path: str | Path,
    settings: Settings,
    embedder: EmbeddingClient | None = None,
    database_url: str | None = None,
) -> ReindexResult:
    """Full pipeline tail over a registered source: parse → chunk → embed → store.

    Rule 5 + §15 risk 6: the structure map's source must be registered, and
    the canonical-text bytes are checksum-cross-checked against the registry
    pin before anything is embedded. Embedding goes through the thin client
    wired from ``settings`` (``embedder`` overrides for tests).
    """
    from jurista_ingestion.chunker import chunk_tree
    from jurista_ingestion.parser import build_structure_tree, parse_canonical_text

    from jurista.evals.registry import load_registry

    registry = load_registry(registry_path)
    raw = yaml.safe_load(Path(structure_map_path).read_text(encoding="utf-8"))
    source = raw["source"]
    source_id = source["source_id"]
    if source_id not in registry.source_ids:
        raise ValueError(
            f"source {source_id} is not registered in {registry_path} "
            "(rule 5: nothing enters the index before registration)"
        )
    entry = next(item for item in registry.sources if item.source_id == source_id)

    text_path = Path(structure_map_path).parent / source["canonical_text_file"]
    canonical = text_path.read_text(encoding="utf-8")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if f"sha256:{digest}" != entry.checksum:
        raise ValueError(
            f"canonical text checksum mismatch against the registry pin for "
            f"{source_id} (§15 risk 6 — refusing to index)"
        )

    masalahs = parse_canonical_text(canonical)
    if len(masalahs) != source["masalah_count"]:
        raise ValueError("structure map masalah_count mismatch")
    edition_pin = (source.get("edition") or {}).get("print_pin")
    root = build_structure_tree(raw["structure"], masalahs, edition_pin=edition_pin)
    chunks = chunk_tree(root, source_id=source_id)

    client = embedder if embedder is not None else client_from_settings(settings)
    # §11.2 / ticket 5: vectors live in the normalized match-key space on both
    # sides — the index embeds the MATCH KEY, retrieval embeds the normalized
    # query. Display text itself is never embedded and stays verbatim in
    # display_text (rule 3).
    match_keys = [normalize_for_matching(chunk.text) for chunk in chunks]
    vectors = client.embed(match_keys)

    records = build_records(
        chunks,
        layer=entry.layer,
        model_name=settings.model_name,
        vectors=vectors,
        work_slug=str(source.get("work_slug") or ""),
    )
    url = psycopg_url(database_url if database_url else settings.database_url)
    with psycopg.connect(url) as conn:
        ensure_schema(conn)
        stored = upsert_chunks(conn, records)
    if stored != len(records):
        raise ValueError(f"stored {stored} of {len(records)} records")
    return ReindexResult(source_id=source_id, chunks=stored, model_name=settings.model_name)


def main(argv: list[str] | None = None) -> int:
    """CLI: ``python -m jurista.indexer`` — see module docstring for usage."""
    parser = argparse.ArgumentParser(description="Jurista pgvector re-index (issue #4)")
    parser.add_argument(
        "--structure-map",
        default="backend/evals/corpus/structure.yaml",
        help="source structure record (fasl map + provenance); default: the registered v0.1 slice",
    )
    parser.add_argument(
        "--registry",
        default="sources/registry.yaml",
        help="sources/registry.yaml (rule 5 gate); default: repo-root layout",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="default: DATABASE_URL / Settings (postgresql+psycopg://...)",
    )
    args = parser.parse_args(argv)
    settings = Settings()
    try:
        result = reindex(
            args.structure_map,
            args.registry,
            settings,
            database_url=args.database_url,
        )
    except (OSError, TypeError, ValueError, psycopg.Error) as error:
        print(f"REINDEX FAILED: {error}", file=sys.stderr)
        return 2
    print(
        f"REINDEX OK: source={result.source_id} chunks={result.chunks} model={result.model_name}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
