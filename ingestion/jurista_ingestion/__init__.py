"""Jurista ingestion pipeline.

Binding rule 5: structure-aware chunking is a first-class pipeline stage,
not a preprocessing afterthought. Stage plan (each stage a module here):

1. parse      — source-specific parser produces the raw document tree
2. structure  — StructureNode tree (book -> kitab/bab -> nass) with locators
3. chunk      — chunk boundaries respect the structure tree; a hadith is
                never split across chunks
4. normalize  — matching-only normalization for the index (never stored as
                display text; the backend's jurista.normalization owns the rules)
5. embed      — embeddings + sparse index for hybrid retrieval

Implementation lands with the v0.1 tickets; the StructureNode below is the
shared contract between stages.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = ["StructureNode"]


@dataclass
class StructureNode:
    """A node in a source's structure tree (book, kitab, bab, nass, ...).

    `kind` values are per-source (declared in sources/registry.yaml);
    `locator` carries whatever citation anchors the source provides
    (volume, page, hadith number) so every chunk can emit a full-chain
    citation reference without guesswork.
    """

    kind: str
    title: str
    locator: dict[str, str | int | None] = field(default_factory=dict)
    children: list["StructureNode"] = field(default_factory=list)
    text: str | None = None
