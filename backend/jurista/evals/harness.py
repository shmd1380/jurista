"""Golden evaluation harness (v0.1 — issue #8 part B).

The harness runs the three v0.1 stages per golden pair against the frozen
contracts, with deterministic stand-ins where the real components have not
landed yet:

1. retrieval   — ``BaselineRetriever`` (lexical, normalized, deterministic).
                 The hybrid dense+sparse retriever (ticket 5) replaces it
                 behind the same interface; until then the harness measures
                 regression, not quality ceiling.
2. generation  — ``compose_draft`` composes the draft turn from the pair's
                 expected citations via the frozen [S#] marker protocol. The
                 real generator (ticket 6) plugs into the same report.
3. gate        — the REAL rule-4 gate (``jurista.citations.gate_answer``)
                 over chunk texts built by the REAL ingestion chunker
                 (``jurista_ingestion.chunker``) from the fixture corpus.

Corpus: a quotation-scale fixture of the vertical-slice risalah
(منهاج الصالحين, mabhath al-wudu) with full provenance, registered in
sources/registry.yaml (ticket #1). The eval CLI validates the fixture
against the registry — registered source id + checksum pin (rule 5, §15
risk 6) — and passes the registered ids to the gate. Direct harness use
(tests) may omit the registry and falls back to fixture self-registration.

Binding rules honored here:
* rule 3 — normalization and match keys are matching-only; display text in
  chunks/citations is verbatim; the report carries locators and verdicts only.
* rule 4 — gate pass-rate on the golden set MUST be 1.0; negative gate cases
  MUST be blocked (the gate is real, not decorative).
* rule 5 — chunk boundaries come from the structure tree via the real
  chunker; the harness never re-chunks.

Reproducibility: no timestamps, no randomness; the report JSON is sort-keyed
with rounded floats — same inputs, byte-identical report.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from jurista.citations import Citation, gate_answer
from jurista.normalization import normalize_for_matching

if TYPE_CHECKING:
    from jurista_ingestion import StructureNode
    from jurista_ingestion.chunker import Chunk

    from jurista.evals.registry import Registry

__all__ = [
    "BaselineRetriever",
    "EvalReport",
    "Fixture",
    "GoldenCitation",
    "GoldenPair",
    "GoldenSet",
    "NegativeCase",
    "containment_key",
    "evaluate",
    "load_fixture",
    "load_golden",
]

_PUNCT_KEY_RE = re.compile(r"[^\w\s]")
_QUOTED_SPAN_RE = re.compile(r"«([^»]+)»")


def containment_key(text: str) -> str:
    """Matching-only key for substring containment (rule 3: never displayed).

    ``normalize_for_matching`` folds tashkil/letter/digit variants; this also
    strips punctuation so a quote stays contiguous across the source's commas
    and dashes. Never flows back to display text.
    """
    return " ".join(_PUNCT_KEY_RE.sub(" ", normalize_for_matching(text)).split())


def _token_forms(token: str) -> frozenset[str]:
    """Light deterministic prefix folding (harness baseline only).

    Folds the definite article and common preposition prefixes on token heads
    so a query 'جورب' matches corpus 'الجورب'. No suffix stemming — real light
    lemmatization with guard lists lands with the retriever (ticket 5), per
    §11.2 step 1.
    """
    forms = {token}
    if token.startswith("ال") and len(token) > 4:
        forms.add(token[2:])
    if token[0] in "وبلف" and len(token) > 2:
        forms.add(token[1:])
    return frozenset(forms)


def _tokens(text: str) -> list[str]:
    return [t for t in containment_key(text).split() if t]


# --- golden set records ---------------------------------------------------------


@dataclass(frozen=True)
class GoldenCitation:
    marker: str
    source_id: str
    layer: str
    locator: str
    snippet: str


@dataclass(frozen=True)
class GoldenPair:
    id: str
    tier: str
    question: str
    expect_locators: tuple[str, ...]
    expect_citations: tuple[GoldenCitation, ...]


@dataclass(frozen=True)
class NegativeCase:
    id: str
    why: str
    citation: GoldenCitation | None  # None -> empty turn (no citations at all)
    expect_violation: str


@dataclass(frozen=True)
class GoldenSet:
    schema_version: str
    source_id: str
    layer: str
    work_slug: str
    fixture_path: str
    top_k: int
    targets: dict
    tiers: tuple[str, ...]
    pairs: tuple[GoldenPair, ...]
    negatives: tuple[NegativeCase, ...]
    baselines: dict[str, float | None]
    sha256: str


@dataclass(frozen=True)
class Fixture:
    source_id: str
    layer: str
    work_slug: str
    chunks: tuple[Chunk, ...]
    citable_text: dict[str, str]  # citation locator -> joined chunk text
    corpus_sha256: str
    masalah_count: int


@dataclass(frozen=True)
class EvalReport:
    golden_sha256: str
    corpus_fixture_sha256: str
    source_id: str
    retriever: dict
    totals: dict
    tiers: dict
    pairs: tuple[dict, ...]
    negatives: tuple[dict, ...]
    gates: dict
    registry_sha256: str | None = None  # set when the eval ran against the registry

    def to_json(self) -> str:
        payload = {
            "schema": "jurista.eval-report.v1",
            "golden_sha256": self.golden_sha256,
            "corpus_fixture_sha256": self.corpus_fixture_sha256,
            "registry_sha256": self.registry_sha256,
            "source_id": self.source_id,
            "retriever": self.retriever,
            "totals": self.totals,
            "tiers": self.tiers,
            "pairs": [dict(p) for p in self.pairs],
            "negative_results": [dict(n) for n in self.negatives],
            "gates": self.gates,
        }
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=1)


# --- loading ----------------------------------------------------------------------


def _build_tree(structure: dict, masalahs: list[tuple[int, str]]) -> StructureNode:
    """Assemble the StructureNode tree: work > kitab > mabhath > fasls > masalahs.

    The fasl map in structure.yaml assigns mas'alah ranges to chapters; the
    canonical text file supplies the verbatim mas'alah bodies. Every mas'alah
    must land in exactly one fasl range.
    """
    from jurista_ingestion import StructureNode

    work = structure["structure"]
    fasl_defs = work["fasls"]

    def masalah_node(no: int, text: str) -> StructureNode:
        return StructureNode(
            kind="masalah",
            title=f"مسألة {no}",
            locator={"masalah": str(no)},
            text=text,
        )

    fasl_nodes: list[StructureNode] = []
    for index, fasl in enumerate(fasl_defs, start=1):
        in_range = [m for m in masalahs if fasl["first_masalah"] <= m[0] <= fasl["last_masalah"]]
        if len(in_range) != fasl["count"]:
            raise ValueError(
                f"fasl-{index} ({fasl['title']}): expected {fasl['count']} masalahs in "
                f"[{fasl['first_masalah']}, {fasl['last_masalah']}], found {len(in_range)}"
            )
        fasl_nodes.append(
            StructureNode(
                kind="fasl",
                title=fasl["title"],
                locator={"fasl": fasl["locator"]},
                children=[masalah_node(no, text) for no, text in in_range],
            )
        )
    covered = sum(len(node.children) for node in fasl_nodes)
    if covered != len(masalahs):
        raise ValueError(
            f"fasl map covers {covered} of {len(masalahs)} masalahs — "
            "ranges must partition the canonical text"
        )
    mabhath = work["mabhath"]
    kitab = work["kitab"]
    return StructureNode(
        kind=work["kind"],
        title=work["title"],
        locator=work["locator"],
        children=[
            StructureNode(
                kind=kitab["kind"],
                title=kitab["title"],
                locator=kitab["locator"],
                children=[
                    StructureNode(
                        kind=mabhath["kind"],
                        title=mabhath["title"],
                        locator=mabhath["locator"],
                        text=mabhath.get("text"),
                        children=fasl_nodes,
                    )
                ],
            )
        ],
    )


def load_fixture(path: str | Path) -> Fixture:
    """Load the corpus fixture, verify its checksum, chunk with the real chunker.

    ``path`` points at the fixture's structure.yaml; the canonical text
    (one mas'alah per line ``N<TAB>text``) sits beside it and its sha256 is
    verified before anything is evaluated (§15 risk 6).
    """
    from jurista_ingestion.chunker import chunk_tree

    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    source = raw["source"]
    text_path = Path(path).parent / source["canonical_text_file"]
    canonical = text_path.read_text(encoding="utf-8")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if digest != source["canonical_text_sha256"].removeprefix("sha256:"):
        raise ValueError(
            "fixture canonical-text checksum mismatch: corpus text drifted from "
            "the recorded provenance (refusing to evaluate — §15 risk 6)"
        )

    masalahs: list[tuple[int, str]] = []
    for line in canonical.splitlines():
        if not line.strip():
            continue
        no, body = line.split("\t", 1)
        masalahs.append((int(no), body.strip()))
    if len(masalahs) != source["masalah_count"]:
        raise ValueError("fixture masalah_count mismatch")

    root = _build_tree(raw, masalahs)
    chunks = chunk_tree(root, source_id=source["source_id"])
    citable: dict[str, str] = {}
    work_slug = source["work_slug"]
    for chunk in chunks:
        masalah = (chunk.locator or {}).get("masalah")
        if masalah is None:
            continue  # structural intro text: retrievable, not citable (L6)
        locator_key = f"{work_slug}:{masalah}"
        citable[locator_key] = citable.get(locator_key, "") + chunk.text
    return Fixture(
        source_id=source["source_id"],
        layer=source["layer"],
        work_slug=work_slug,
        chunks=tuple(chunks),
        citable_text=citable,
        corpus_sha256=f"sha256:{digest}",
        masalah_count=len(masalahs),
    )


def load_golden(path: str | Path) -> GoldenSet:
    text = Path(path).read_text(encoding="utf-8")
    raw = yaml.safe_load(text)
    sut = raw["source_under_test"]

    def citation_of(c: dict) -> GoldenCitation:
        return GoldenCitation(
            marker=c.get("marker", "S1"),
            source_id=c["source_id"],
            layer=c["layer"],
            locator=c["locator"],
            snippet=c["snippet"],
        )

    pairs = tuple(
        GoldenPair(
            id=p["id"],
            tier=p["tier"],
            question=p["question"],
            expect_locators=tuple(p["expect"]["locators"]),
            expect_citations=tuple(citation_of(c) for c in p["expect"]["citations"]),
        )
        for p in raw["pairs"]
    )
    negatives = tuple(
        NegativeCase(
            id=n["id"],
            why=n["why"],
            citation=citation_of(n["citation"]) if n["citation"] else None,
            expect_violation=n["expect_violation"],
        )
        for n in raw["negative_gate_cases"]
    )
    tiers = tuple(entry["tier"] for entry in raw["tier_contract"])
    baselines = {tier: raw.get("baselines", {}).get(tier) for tier in tiers}
    return GoldenSet(
        schema_version=raw["schema"],
        source_id=sut["source_id"],
        layer=sut["layer"],
        work_slug=sut["work_slug"],
        fixture_path=sut["fixture"],
        top_k=int(raw["baseline_retriever"]["top_k"]),
        targets=raw["targets"],
        tiers=tiers,
        pairs=pairs,
        negatives=negatives,
        baselines=baselines,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


# --- stage 1: baseline retriever ----------------------------------------------------


class BaselineRetriever:
    """Deterministic lexical retriever over fixture chunks (stage-1 stand-in).

    Scoring: containment boost for guillemet-quoted spans (exact-quote tier),
    normalized token overlap with light prefix folding, plus a small bonus for
    the longest contiguous matched query-token run. Ties break by corpus
    reading order — fully deterministic.
    """

    def __init__(self, fixture: Fixture, top_k: int = 5) -> None:
        self.top_k = top_k
        self._entries: list[dict] = []
        for index, chunk in enumerate(fixture.chunks):
            masalah = (chunk.locator or {}).get("masalah")
            tokens = _tokens(chunk.text)
            self._entries.append(
                {
                    "index": index,
                    "chunk": chunk,
                    "locator": f"{fixture.work_slug}:{masalah}" if masalah else None,
                    "norm": containment_key(chunk.text),
                    "forms": [_token_forms(token) for token in tokens],
                }
            )

    @staticmethod
    def _query_key(query: str) -> tuple[str, list[str], list[str]]:
        spans = [containment_key(span) for span in _QUOTED_SPAN_RE.findall(query or "")]
        return containment_key(query), _tokens(query), [s for s in spans if s]

    def _score(self, entry: dict, query_norm: str, query_tokens: list[str], spans: list[str]) -> float:
        score = 0.0
        for span in spans:
            if span in entry["norm"]:
                score += 100.0
        if not query_tokens:
            return score
        lookup: dict[str, int] = {}
        for forms in entry["forms"]:
            for form in forms:
                lookup[form] = lookup.get(form, 0) + 1
        matched_flags = [bool(lookup.get(token)) for token in query_tokens]
        matched = sum(matched_flags)
        score += matched / len(query_tokens)
        run = 0
        best_run = 0
        for flag in matched_flags:
            run = run + 1 if flag else 0
            best_run = max(best_run, run)
        score += 0.01 * best_run
        if query_norm and query_norm in entry["norm"]:
            score += 1.0  # whole (punctuation-stripped) question appears verbatim
        return score

    def search(self, query: str) -> list[tuple[Chunk, float]]:
        query_norm, query_tokens, spans = self._query_key(query)
        scored = [
            (self._score(entry, query_norm, query_tokens, spans), entry["index"], entry)
            for entry in self._entries
        ]
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [(entry["chunk"], score) for score, _index, entry in scored[: self.top_k]]

    def locator_of(self, chunk: Chunk) -> str | None:
        for entry in self._entries:
            if entry["chunk"] is chunk:
                return entry["locator"]
        return None


# --- stage 2: harness generator -------------------------------------------------------


def compose_draft(pair: GoldenPair) -> tuple[str, list[Citation]]:
    """Deterministic stage-2 stand-in: the frozen [S#] marker protocol.

    The real generator (ticket 6) replaces this; the gate stage and the report
    shape stay identical.
    """
    citations = [
        Citation(
            citation_id=c.marker,
            source_id=c.source_id,
            layer=c.layer,
            locator=c.locator,
            snippet=c.snippet,
        )
        for c in pair.expect_citations
    ]
    markers = " ".join(f"[{c.citation_id}]" for c in citations)
    return f"{pair.question}\n\n{markers}", citations


# --- stage 3 + report ------------------------------------------------------------------


def evaluate(golden: GoldenSet, fixture: Fixture, registry: Registry | None = None) -> EvalReport:
    if golden.source_id != fixture.source_id:
        raise ValueError("golden set and fixture reference different sources")
    retriever = BaselineRetriever(fixture, top_k=golden.top_k)
    if registry is not None:
        registered = registry.source_ids
        registry_sha256: str | None = registry.sha256
    else:
        # Direct harness use (tests): the fixture self-registers its source id.
        # The eval CLI (ci/run.sh) always passes the real registry (issue #1).
        registered = frozenset({fixture.source_id})
        registry_sha256 = None

    def lookup(source_id: str, locator: str) -> str | None:
        if source_id != fixture.source_id:
            return None
        return fixture.citable_text.get(locator)

    pair_rows: list[dict] = []
    tier_stats: dict[str, dict[str, int]] = {tier: {"pairs": 0, "hits": 0} for tier in golden.tiers}
    gate_passes = 0
    for pair in golden.pairs:
        results = retriever.search(pair.question)
        hit_rank = None
        best_score = 0.0
        for rank, (chunk, score) in enumerate(results, start=1):
            best_score = max(best_score, score)
            if hit_rank is None and retriever.locator_of(chunk) in pair.expect_locators:
                hit_rank = rank
        hit = hit_rank is not None

        _draft, citations = compose_draft(pair)
        report = gate_answer(
            citations,
            registered_source_ids=registered,
            chunk_text_lookup=lookup,
            allow_summary_attribution=False,
        )
        gate_passes += int(report.allowed)
        tier = pair.tier
        tier_stats.setdefault(tier, {"pairs": 0, "hits": 0})
        tier_stats[tier]["pairs"] += 1
        tier_stats[tier]["hits"] += int(hit)
        pair_rows.append(
            {
                "id": pair.id,
                "tier": tier,
                "hit": hit,
                "rank": hit_rank,
                "score": round(best_score, 4),
                "gate": {
                    "allowed": report.allowed,
                    "mode": report.mode,
                    "violations": list(report.violations),
                    "checked_citations": report.checked_citations,
                },
            }
        )

    negative_rows: list[dict] = []
    negatives_blocked = 0
    for case in golden.negatives:
        citations = (
            [
                Citation(
                    citation_id=case.citation.marker,
                    source_id=case.citation.source_id,
                    layer=case.citation.layer,
                    locator=case.citation.locator,
                    snippet=case.citation.snippet,
                )
            ]
            if case.citation is not None
            else []
        )
        report = gate_answer(
            citations,
            registered_source_ids=registered,
            chunk_text_lookup=lookup,
            allow_summary_attribution=False,
        )
        blocked = not report.allowed and case.expect_violation in report.violations
        negatives_blocked += int(blocked)
        negative_rows.append(
            {
                "id": case.id,
                "expect_violation": case.expect_violation,
                "blocked": blocked,
                "violations": list(report.violations),
            }
        )

    total_pairs = len(golden.pairs)
    total_hits = sum(1 for row in pair_rows if row["hit"])
    gate_rate = gate_passes / total_pairs if total_pairs else 0.0
    required_rate = float(golden.targets.get("gate_pass_rate", 1.0))
    tiers_out: dict[str, dict] = {}
    for tier, stats in tier_stats.items():
        if stats["pairs"] == 0:
            continue
        tiers_out[tier] = {
            "pairs": stats["pairs"],
            "hits": stats["hits"],
            "hit_rate": round(stats["hits"] / stats["pairs"], 4),
            "baseline": golden.baselines.get(tier),
            "target": (golden.targets.get("tier_targets") or {}).get(tier),
        }
    regression = [
        tier
        for tier, out in tiers_out.items()
        if out["baseline"] is not None and out["hit_rate"] < out["baseline"]
    ]
    gates = {
        "gate_pass_rate_required": required_rate,
        "gate_pass_rate": round(gate_rate, 4),
        "gate_ok": gate_rate == required_rate,
        "negative_controls_blocked": negatives_blocked == len(golden.negatives),
        "hit_rate_regression": regression,
        "pass": bool(gate_rate == required_rate and not regression),
    }
    return EvalReport(
        golden_sha256=golden.sha256,
        corpus_fixture_sha256=fixture.corpus_sha256,
        source_id=fixture.source_id,
        retriever={"kind": "lexical-normalized-v0", "top_k": golden.top_k},
        totals={
            "pairs": total_pairs,
            "hits": total_hits,
            "hit_rate": round(total_hits / total_pairs, 4) if total_pairs else 0.0,
            "gate_passes": gate_passes,
            "negative_cases": len(golden.negatives),
            "negatives_blocked": negatives_blocked,
        },
        tiers=tiers_out,
        pairs=tuple(pair_rows),
        negatives=tuple(negative_rows),
        gates=gates,
        registry_sha256=registry_sha256,
    )
