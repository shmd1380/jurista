"""Source-specific parser: canonical text + structure map → StructureNode tree.

Pipeline stages 1–2 (parse → structure) for the v0.1 vertical-slice risalah
(issue #2). The canonical text is one mas'alah per line ``N<TAB>body`` —
edition-pinned mas'alah numbering as digitized (ticket #1's registry entry) —
and the structure map is the source's skeleton (work > kitab > mabhath >
fasls with mas'alah ranges, kinds/titles/locators verbatim from the source's
structure record).

Binding rules honored here:
* rule 3 — this module NEVER normalizes. Titles, edition pin and mas'alah
  bodies flow through verbatim as display strings; normalization for the
  index is stage 4's job and never flows back into the parse tree.
* rule 5 — the tree this module returns is the structure-aware chunking
  input (chunker.py); a mas'alah is never split across fasls and every
  mas'alah must land in exactly one fasl range.
* §4.3 — locators are edition-aware: the caller passes the printed edition
  pin (the registry entry's ``edition.print_pin``) and it is stamped into
  the work node's locator, so every locator chain resolves only within the
  pinned edition and cross-edition citations can never be confused.

Determinism: a pure function of (structure map, canonical text, edition
pin) — no timestamps, no randomness, stable iteration order. The same
inputs always produce an identical tree.

Rejections (ValueError) rather than guesses: a canonical line without
exactly one tab, a non-integer or duplicated or non-increasing mas'alah
number, a mas'alah landing outside every fasl range, a fasl whose range
does not hold exactly its declared count — all refuse to parse.
"""

from __future__ import annotations

from . import StructureNode

__all__ = ["build_structure_tree", "parse_canonical_text", "parse_risalah"]


def parse_canonical_text(text: str) -> list[tuple[int, str]]:
    """Split canonical text into (mas'alah number, verbatim body) pairs.

    One mas'alah per line ``N<TAB>body``; blank lines are skipped. The
    body is the line's remainder after the first tab, stripped of the
    trailing newline only — interior whitespace is display text (rule 3).
    Numbers must be strictly increasing and unique: the canonical text is
    the edition's ordered mas'alah sequence, and any reordering or
    duplication would silently corrupt the locators.
    """
    masalahs: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        if "\t" not in line:
            raise ValueError(f"canonical text line {lineno}: expected 'N<TAB>body'")
        raw_no, body = line.split("\t", 1)
        try:
            no = int(raw_no)
        except ValueError as error:
            raise ValueError(
                f"canonical text line {lineno}: mas'alah number {raw_no!r} is not an integer"
            ) from error
        if masalahs and no <= masalahs[-1][0]:
            raise ValueError(
                f"canonical text line {lineno}: mas'alah number {no} is duplicated "
                "or out of order (must be strictly increasing)"
            )
        masalahs.append((no, body.strip()))
    return masalahs


def _node(
    kind: str,
    title: str,
    locator: dict,
    text: str | None = None,
    children: list[StructureNode] | None = None,
) -> StructureNode:
    return StructureNode(
        kind=kind,
        title=title,
        locator=locator,
        text=text,
        children=children if children is not None else [],
    )


def build_structure_tree(
    structure_map: dict,
    masalahs: list[tuple[int, str]],
    edition_pin: str | None = None,
) -> StructureNode:
    """Assemble the StructureNode tree from the structure map + parsed mas'alahs.

    ``structure_map`` is the source's own structure record (the ``structure``
    section of its structure.yaml): kind/title/locator for the work, kitab and
    mabhath, plus the fasl map — each fasl declaring ``first_masalah``,
    ``last_masalah`` and ``count``. The fasl ranges must partition the parsed
    mas'alahs exactly: every mas'alah lands in exactly one fasl, and each fasl
    holds precisely its declared count.

    ``edition_pin`` (ticket #1's ``edition.print_pin``) is stamped into the
    work node's locator under ``edition``; without it the locator carries no
    edition anchor and the tree must not be used for citations (callers that
    cite pass the pin; the eval fixture passes the structure record's own pin).
    """
    work = structure_map
    fasl_defs = work["fasls"]

    def masalah_node(no: int, body: str) -> StructureNode:
        return _node("masalah", f"مسألة {no}", {"masalah": str(no)}, body)

    fasl_nodes: list[StructureNode] = []
    for index, fasl in enumerate(fasl_defs, start=1):
        in_range = [m for m in masalahs if fasl["first_masalah"] <= m[0] <= fasl["last_masalah"]]
        if len(in_range) != fasl["count"]:
            raise ValueError(
                f"fasl-{index} ({fasl['title']}): expected {fasl['count']} masalahs in "
                f"[{fasl['first_masalah']}, {fasl['last_masalah']}], found {len(in_range)}"
            )
        fasl_nodes.append(
            _node(
                "fasl",
                fasl["title"],
                {"fasl": fasl["locator"]},
                children=[masalah_node(no, body) for no, body in in_range],
            )
        )
    covered = sum(len(node.children) for node in fasl_nodes)
    if covered != len(masalahs):
        raise ValueError(
            f"fasl map covers {covered} of {len(masalahs)} masalahs — "
            "ranges must partition the canonical text"
        )

    work_locator = dict(work["locator"])
    if edition_pin:
        work_locator["edition"] = edition_pin

    mabhath = work["mabhath"]
    kitab = work["kitab"]
    return _node(
        work["kind"],
        work["title"],
        work_locator,
        children=[
            _node(
                kitab["kind"],
                kitab["title"],
                dict(kitab["locator"]),
                children=[
                    _node(
                        mabhath["kind"],
                        mabhath["title"],
                        dict(mabhath["locator"]),
                        text=mabhath.get("text"),
                        children=fasl_nodes,
                    )
                ],
            )
        ],
    )


def parse_risalah(
    structure_map: dict,
    canonical_text: str,
    edition_pin: str | None = None,
) -> StructureNode:
    """Full parse: canonical text + structure map → StructureNode tree.

    Convenience composition of :func:`parse_canonical_text` and
    :func:`build_structure_tree`; arguments and guarantees are theirs.
    """
    return build_structure_tree(
        structure_map, parse_canonical_text(canonical_text), edition_pin=edition_pin
    )
