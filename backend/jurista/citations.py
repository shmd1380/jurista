"""Citation validator gate (rule 4: no chunk, no claim).

Rule 4 is binding: an answer may only carry a claim that is backed by a
citation, and a citation is only valid when it names a source registered
in sources/registry.yaml, carries a locator matching that layer's
citation scheme, and — unless summary attribution is explicitly enabled
for the turn — quotes a verbatim snippet that really occurs in the
cited chunk (verified through matching-only normalization, rule 3, so
diacritic/letterform/digit variants never create false mismatches).

This module is the v0.1 gate contract. The generation ticket wires it
into /v1/chat; the frozen response contract already reports
``citation_gate.enabled`` and the per-turn ``allow_summary_attribution``
flag (backend default False, from Settings).

Violation codes (returned in GateReport.violations):

* ``unknown-source``            — source_id not in the registered set
* ``invalid-layer``             — layer not in L1..L7
* ``invalid-locator``           — locator empty / whitespace / wrong
                                  segment count for the layer's scheme
* ``summary-attribution-blocked`` — citation without a verbatim snippet
                                  while the per-turn flag is False
* ``snippet-not-in-chunk``      — snippet (normalized) not found in the
                                  cited chunk text
* ``no-citations``              — a turn with content but zero citations
                                  and no summary-attribution allowance

Gate modes:

* ``verbatim`` — every citation carries a verified verbatim snippet
* ``summary``  — allowed via allow_summary_attribution; citations may
                 omit snippets but still name a real source + locator
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from .normalization import normalize_for_matching

__all__ = [
    "DEFAULT_LAYER_SCHEMES",
    "LAYERS",
    "Citation",
    "GateReport",
    "gate_answer",
    "parse_citation_markers",
    "validate_citation",
]

CITATION_MARKER_RE = re.compile(r"\[S\d+\]")

LAYERS = frozenset({f"L{i}" for i in range(1, 8)})

# Mirrors sources/registry.yaml (citation_scheme per layer, D-09 layers).
# The registry file is authoritative; if they drift, the registry loader
# ticket realigns this table.
DEFAULT_LAYER_SCHEMES = {
    "L1": "book:volume:page | book:hadith_no",
    "L2": "book:volume:page | book:hadith_no",
    "L3": "work:root:entry | work:volume:page",
    "L4": "work:volume:page | work:entry_no",
    "L5": "work:volume:page",
    "L6": "work:masalah | work:issue_no",
    "L7": "work:volume:page | site:question_id",
}


@dataclass(frozen=True)
class Citation:
    """One citation attached to a draft answer."""

    citation_id: str   # e.g. "S1" — matches the [S1] marker in the draft
    source_id: str     # registry id, e.g. "risalah.tahrir-al-wasilah"
    layer: str         # L1..L7 per sources/registry.yaml (D-09)
    locator: str       # segments per the layer's citation_scheme
    snippet: str = ""  # verbatim quote; empty only in summary mode


@dataclass(frozen=True)
class GateReport:
    allowed: bool
    mode: str  # "verbatim" | "summary"
    violations: tuple[str, ...]
    checked_citations: int


ChunkLookup = Callable[[str, str], "str | None"]


def _null_lookup(source_id: str, locator: str) -> str | None:
    """Default lookup: nothing is verifiable without a chunk store."""
    return None


def _scheme_parts(scheme: str) -> frozenset[int]:
    """Segment counts accepted by a citation_scheme string.

    "work:masalah | work:issue_no" -> {2}; "book:volume:page | ..." -> {3}.
    """
    counts = set()
    for alternative in (scheme or "").split("|"):
        alternative = alternative.strip()
        if alternative:
            counts.add(alternative.count(":") + 1)
    return frozenset(counts)


def parse_citation_markers(text: str) -> tuple[str, ...]:
    """Unique [S#] markers in a draft, in order of first appearance."""
    seen: list[str] = []
    for match in CITATION_MARKER_RE.finditer(text or ""):
        marker = match.group(0)
        if marker not in seen:
            seen.append(marker)
    return tuple(seen)


def validate_citation(
    citation: Citation,
    *,
    registered_source_ids: frozenset[str] | set[str],
    layer_schemes: dict[str, str] = DEFAULT_LAYER_SCHEMES,
) -> list[str]:
    """Structural validation: layer, registration, locator shape.

    Snippet policy (verbatim vs summary) lives in :func:`gate_answer`
    because the per-turn flag is a whole-answer decision.
    """
    violations: list[str] = []
    if citation.layer not in LAYERS:
        violations.append("invalid-layer")
    if citation.source_id not in registered_source_ids:
        violations.append("unknown-source")
    locator = citation.locator or ""
    allowed_counts = _scheme_parts(layer_schemes.get(citation.layer, ""))
    if (
        not locator
        or any(ch.isspace() for ch in locator)
        or (locator.count(":") + 1) not in allowed_counts
    ):
        violations.append("invalid-locator")
    return violations


def gate_answer(
    citations: list[Citation] | tuple[Citation, ...] | None,
    *,
    registered_source_ids: frozenset[str] | set[str] = frozenset(),
    layer_schemes: dict[str, str] = DEFAULT_LAYER_SCHEMES,
    chunk_text_lookup: ChunkLookup = _null_lookup,
    allow_summary_attribution: bool = False,
) -> GateReport:
    """Gate a whole draft turn. Never raises; returns a report."""
    items = list(citations or [])
    if not items:
        if allow_summary_attribution:
            return GateReport(True, "summary", (), 0)
        return GateReport(False, "summary", ("no-citations",), 0)

    violations: list[str] = []
    verbatim_count = 0
    for citation in items:
        violations.extend(
            validate_citation(
                citation,
                registered_source_ids=registered_source_ids,
                layer_schemes=layer_schemes,
            )
        )
        snippet = (citation.snippet or "").strip()
        if snippet:
            verbatim_count += 1
            chunk_text = chunk_text_lookup(citation.source_id, citation.locator)
            if not chunk_text or normalize_for_matching(snippet) not in normalize_for_matching(chunk_text):
                violations.append("snippet-not-in-chunk")
        elif not allow_summary_attribution:
            violations.append("summary-attribution-blocked")

    mode = "verbatim" if verbatim_count == len(items) else "summary"
    return GateReport(
        allowed=not violations,
        mode=mode,
        violations=tuple(violations),
        checked_citations=len(items),
    )
