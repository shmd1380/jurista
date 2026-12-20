"""Hybrid retrieval over the pgvector index — §11.2, ticket 5.

Dense + sparse engines operate in the NORMALIZED match-key space on both
sides and their results fuse (reciprocal-rank fusion, §11.2 step 4):

- **sparse** — BM25 over the stored ``match_key`` column (precision on
  exact strings: names, numbers, rare juristic terms). Document tokens
  carry the golden-set baseline's light prefix folding (ال/و/ب/ل/ف on
  token heads — no stemming, §11.2 step 1 "light"). The corpus is small
  (96 chunks in v0.1), so the tokenized index lives in memory at service
  start; :meth:`SearchService.refresh` re-reads after a re-index.
- **dense** — pgvector exact-scan distance (``<=>``) between the query's
  embedded match key and the stored vectors (the index embeds match keys,
  §11.2: index-side and query-side share the normalized space, ticket 4/5).
- **keyboard candidates (ISIRI 9147, query-side only)**:
  :func:`jurista.normalization.keyboard_candidates` produces the plain
  normalized form plus the keyboard-repaired form (``sghl`` -> ``سلام``);
  BOTH forms are queried and their results merged — keyboard repair is
  never applied corpus-side.

Rule 3 (display fidelity): results carry the VERBATIM ``display_text``
from the store; match keys, embeddings and normalized forms never reach
the response.

Layer filter: a request may restrict layers; **L7 (contemporary) is
opt-in and defaults OFF** (§4.2 — never silently mixed into corpus
answers). Invalid layer ids are refused (422), not ignored.

Citation support (ticket 6): each row carries its work slug, so
:func:`citation_locator` can render the layer's frozen citation scheme
(L6: ``work:masalah`` — e.g. ``minhaj-al-salihin:116``) and
:meth:`SearchService.lookup` resolves ``(source_id, locator)`` to the
verbatim chunk text for the rule-4 gate.

Wiring (rule 1: all core logic backend-side): construct the service with
the environment's database URL and embedding client and attach it to the
app — ``app.state.search_service = SearchService(settings.database_url,
client_from_settings(settings))``. The /v1/search endpoint falls back to
the frozen stub shape when no service is attached (unwired instances keep
serving the contract).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import psycopg

from jurista.citations import LAYERS
from jurista.indexer import psycopg_url, vector_literal
from jurista.normalization import keyboard_candidates

__all__ = [
    "SearchResult",
    "SearchService",
    "citation_locator",
    "default_layers",
    "validate_layers",
]

_RRF_K = 60  # standard reciprocal-rank-fusion constant (§11.2 step 4)
_BM25_K1 = 1.5
_BM25_B = 0.75


def default_layers() -> frozenset[str]:
    """L1..L6 — L7 (contemporary) is opt-in and defaults OFF (§4.2)."""
    return frozenset(layer for layer in LAYERS if layer != "L7")


def validate_layers(layers: Iterable[str]) -> frozenset[str]:
    """Validate a request's layer filter against the registry layer ids."""
    requested = set(layers)
    unknown = sorted(requested - LAYERS)
    if unknown:
        raise ValueError(f"unknown layer id(s): {', '.join(unknown)}")
    return frozenset(requested)


@dataclass(frozen=True)
class SearchResult:
    """One fused hit — everything citation display needs (ticket 5/6)."""

    chunk_id: str
    source_id: str
    layer: str
    work_slug: str
    locator: dict
    text: str  # verbatim display text (rule 3)
    score: float


def citation_locator(work_slug: str, layer: str, locator: dict) -> str:
    """Render a chunk's locator in its layer's frozen citation scheme.

    L6 ("work:masalah | work:issue_no"): ``work_slug:masalah`` — e.g.
    ``minhaj-al-salihin:116``. Other layers' shapes land with their
    sources; an unrenderable shape is a programming error, not a guess.
    """
    masalah = locator.get("masalah") if isinstance(locator, dict) else None
    if layer in ("L6",) and masalah is not None and work_slug:
        return f"{work_slug}:{masalah}"
    raise ValueError(
        f"cannot render locator {locator!r} in the citation scheme for {layer} "
        "(work_slug missing or layer shape not supported yet)"
    )


def _token_forms(token: str) -> tuple[str, ...]:
    """Light prefix folding — mirrors the golden-set baseline (§11.2 step 1).

    Folds the definite article and common preposition prefixes on token
    heads (ال/و/ب/ل/ف) so a query token ``سلام`` matches document token
    ``السلام``. No stemming; guard is the same as the harness baseline.
    """
    forms = [token]
    if token.startswith("ال") and len(token) > 4:
        forms.append(token[2:])
    if len(token) > 2 and token[0] in "وبلف":
        forms.append(token[1:])
    return tuple(dict.fromkeys(forms))


class _BM25:
    """Okapi BM25 over tokenized match keys (sparse engine, §11.2 step 2)."""

    def __init__(self, docs: dict[str, list[str]]) -> None:
        expanded: dict[str, list[str]] = {
            cid: [form for token in tokens for form in _token_forms(token)]
            for cid, tokens in docs.items()
        }
        self._doc_ids = list(expanded)
        self._doc_tokens = expanded
        self._doc_len = {cid: len(tokens) for cid, tokens in expanded.items()}
        self._total = len(expanded)
        self._avgdl = (
            sum(self._doc_len.values()) / self._total if self._total else 0.0
        )
        self._df: dict[str, int] = {}
        for tokens in expanded.values():
            for token in set(tokens):
                self._df[token] = self._df.get(token, 0) + 1

    def _idf(self, token: str) -> float:
        df = self._df.get(token, 0)
        return math.log(1.0 + (self._total - df + 0.5) / (df + 0.5))

    def scores(self, query_tokens: Sequence[str]) -> dict[str, float]:
        """BM25 scores for every document sharing at least one query token."""
        out: dict[str, float] = {}
        for token in query_tokens:
            idf = self._idf(token)
            if idf <= 0.0:
                continue
            for cid in self._doc_ids:
                tokens = self._doc_tokens[cid]
                freq = tokens.count(token)
                if freq == 0:
                    continue
                dl = self._doc_len[cid]
                norm = freq * (_BM25_K1 + 1.0) / (
                    freq + _BM25_K1 * (1.0 - _BM25_B + _BM25_B * dl / self._avgdl)
                )
                out[cid] = out.get(cid, 0.0) + idf * norm
        return out


def _rrf(rankings: Iterable[Iterable[str]], k: int = _RRF_K) -> dict[str, float]:
    """Reciprocal-rank fusion (§11.2 step 4): score(d) = Σ 1/(k + rank)."""
    fused: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return fused


class SearchService:
    """Hybrid dense+sparse retrieval over the indexed chunks (ticket 5)."""

    def __init__(
        self,
        database_url: str,
        embedder,  # EmbeddingClient-compatible: embed(texts) -> vectors
        conn_factory: Callable[[str], psycopg.Connection] | None = None,
    ) -> None:
        self._embedder = embedder
        connect = conn_factory or (lambda url: psycopg.connect(url, autocommit=True))
        self._conn = connect(psycopg_url(database_url))
        self._corpus: dict[str, dict] = {}
        self._bm25 = _BM25({})
        self.refresh()

    def refresh(self) -> None:
        """Re-read the corpus (call after ``python -m jurista.indexer``)."""
        rows = self._conn.execute(
            "SELECT chunk_id, source_id, layer, work_slug, locator, display_text, "
            "match_key FROM chunks"
        ).fetchall()
        self._corpus = {
            row[0]: {
                "chunk_id": row[0],
                "source_id": row[1],
                "layer": row[2],
                "work_slug": row[3],
                "locator": row[4],
                "display_text": row[5],
                "match_key": row[6],
            }
            for row in rows
        }
        self._bm25 = _BM25(
            {cid: row["match_key"].split() for cid, row in self._corpus.items()}
        )

    def lookup(self, source_id: str, locator: str) -> str | None:
        """Rule-4 gate seam: (source_id, citation locator) -> verbatim chunk text."""
        for row in self._corpus.values():
            if row["source_id"] != source_id:
                continue
            try:
                rendered = citation_locator(row["work_slug"], row["layer"], row["locator"])
            except ValueError:
                continue
            if rendered == locator:
                return row["display_text"]
        return None

    def _dense(self, match_key: str, allowed: frozenset[str], top_k: int) -> list[str]:
        vector = self._embedder.embed([match_key])[0]
        rows = self._conn.execute(
            "SELECT chunk_id FROM chunks WHERE layer = ANY(%s) "
            "ORDER BY vector <=> %s LIMIT %s",
            (sorted(allowed), vector_literal(vector), top_k),
        ).fetchall()
        return [row[0] for row in rows]

    def _sparse(self, match_key: str, allowed: frozenset[str], top_k: int) -> list[str]:
        scored = self._bm25.scores(match_key.split())
        eligible = [
            (score, cid)
            for cid, score in scored.items()
            if self._corpus[cid]["layer"] in allowed
        ]
        eligible.sort(key=lambda item: (-item[0], item[1]))
        return [cid for _score, cid in eligible[:top_k]]

    def search(
        self, q: str, top_k: int = 10, layers: Sequence[str] | None = None
    ) -> list[SearchResult]:
        """Hybrid search: keyboard candidates -> dense+sparse per candidate -> RRF."""
        allowed = default_layers() if not layers else validate_layers(layers)
        if not self._corpus or top_k <= 0:
            return []
        rankings: list[list[str]] = []
        for candidate in keyboard_candidates(q):
            rankings.append(self._dense(candidate, allowed, top_k))
            rankings.append(self._sparse(candidate, allowed, top_k))
        fused = _rrf(rankings)
        ranked = sorted(fused.items(), key=lambda item: (-item[1], item[0]))[:top_k]
        return [
            SearchResult(
                chunk_id=cid,
                source_id=self._corpus[cid]["source_id"],
                layer=self._corpus[cid]["layer"],
                work_slug=self._corpus[cid]["work_slug"],
                locator=self._corpus[cid]["locator"],
                text=self._corpus[cid]["display_text"],
                score=round(score, 6),
            )
            for cid, score in ranked
        ]
