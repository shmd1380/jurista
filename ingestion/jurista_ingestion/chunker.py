"""Structure-aware chunker — pipeline stage 3 (rule 5).

Turns a StructureNode tree into chunk records for the normalize/embed
stages. The structure tree is authoritative: boundaries follow nodes, a
nass / mas'alah is never split across unrelated chunks, and oversized
leaf text is cut only at sentence boundaries (Arabic/Persian/ASCII
sentence enders, newline), never mid-sentence. A single sentence longer
than the budget becomes one oversized segment by design — cutting
inside a sentence would corrupt a display-faithful quote.

Rule 3 (display fidelity): this module never normalizes and never
rewrites anything. Chunk text is the verbatim display text, byte for
byte — reassembling a node's segments always reproduces its text
exactly. Matching-only normalization belongs to stage 4 (normalize)
and its output never flows back into this module.

Stability: chunk ids are a deterministic function of
(source_id, canonical locator, segment index), so re-ingesting an
unchanged source yields identical ids; re-ingestion overwrites instead
of reshuffling.

No orphans: a node that carries both text and children (kitab/bab
introductions, taqdim) emits its own chunk(s) before its children are
chunked, and every chunk carries its full ancestor locator path so the
citation chain resolves without guesswork. Whitespace-only text is the
one intentional drop: it carries no content.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from . import StructureNode

__all__ = ["Chunk", "chunk_tree"]

# Sentence enders that close a display unit in Arabic/Persian/ASCII text.
# Splitting happens only AFTER one of these (or a newline); the ender
# stays attached to the sentence it closes.
_SENTENCE_ENDERS = ".\u061f!\u06d4\u061b"  # . ؟ ! ۔ ؛

Locator = dict[str, str | int | None]


@dataclass(frozen=True)
class Chunk:
    """One indexable unit of verbatim display text (rule 3)."""

    chunk_id: str
    source_id: str
    kind: str
    title: str
    locator: Locator                                   # this node's anchors
    locator_path: tuple[Locator, ...]                  # ancestors, root first
    text: str                                          # verbatim display text
    segment_index: int                                 # 0 unless the text was split


def canonical_locator(locator: Locator) -> str:
    """Deterministic serialization used for ids (sort_keys fixes order)."""
    return json.dumps(locator, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _chunk_id(source_id: str, locator: Locator, segment_index: int) -> str:
    digest = hashlib.sha256(canonical_locator(locator).encode("utf-8")).hexdigest()[:12]
    return f"{source_id}#{digest}#{segment_index}"


def _split_sentences(text: str) -> list[str]:
    """Cut only after sentence enders / newline; "".join() reproduces text."""
    parts: list[str] = []
    start = 0
    for i, ch in enumerate(text):
        if ch in _SENTENCE_ENDERS or ch == "\n":
            parts.append(text[start : i + 1])
            start = i + 1
    if start < len(text):
        parts.append(text[start:])
    return parts


def _pack(sentences: list[str], max_chars: int) -> list[str]:
    """Greedy pack of whole sentences; never splits inside a sentence."""
    segments: list[str] = []
    current = ""
    for sentence in sentences:
        if not current:
            current = sentence
        elif len(current) + len(sentence) <= max_chars:
            current += sentence
        else:
            segments.append(current)
            current = sentence
    if current:
        segments.append(current)
    return segments


def chunk_tree(
    root: StructureNode,
    *,
    source_id: str,
    max_chars: int = 1200,
) -> list[Chunk]:
    """Walk the structure tree depth-first, emitting verbatim chunks.

    Order: a node's own text is chunked before its children are walked,
    so reading chunks in order follows the book's reading order.
    """
    if not source_id:
        raise ValueError("source_id must be a non-empty registry slug")
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    chunks: list[Chunk] = []
    _walk(root, source_id, (), max_chars, chunks)
    return chunks


def _walk(
    node: StructureNode,
    source_id: str,
    ancestors: tuple[Locator, ...],
    max_chars: int,
    out: list[Chunk],
) -> None:
    if node.text and node.text.strip():
        segments = _pack(_split_sentences(node.text), max_chars)
        for idx, segment in enumerate(segments):
            out.append(
                Chunk(
                    chunk_id=_chunk_id(source_id, node.locator, idx),
                    source_id=source_id,
                    kind=node.kind,
                    title=node.title,
                    locator=dict(node.locator),
                    locator_path=ancestors,
                    text=segment,
                    segment_index=idx,
                )
            )
    child_ancestors = ancestors + (dict(node.locator),)
    for child in node.children:
        _walk(child, source_id, child_ancestors, max_chars, out)
