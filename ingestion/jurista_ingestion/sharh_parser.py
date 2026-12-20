"""Source-specific parser for the sharh genre: canonical text + structure map
→ StructureNode tree.

Pipeline stages 1–2 for the classical-fiqh layer (L8, decision D-19): works
whose text interleaves a terse matn with its sharh — starting with al-Rawdha
al-Bahiyya fi Sharh al-Lum'a al-Dimashqiyya (ticket #23, the wudu section of
Kitab al-Tahara). The genre's defining feature is that interleaving, which
the risalah parser cannot express. The same page-flow ``nass`` path also
carries quotation-scale fixtures of single-voice matns — works with no
interleaving to express: starting with Fara'id al-Usul (ticket #26), whose
committee-edition rendering is captured as verbatim page-flow units.

Canonical text: one unit per line ``N<TAB>kind<TAB>body`` where ``kind`` is
``matn`` (the commented source text), ``sharh`` (commentary) or ``nass``
(verbatim rendered flow whose matn/sharh attribution is not yet verified —
ticket #23's page-flow units). Unit numbers are strictly increasing and
edition-aware via the structure record; the body is the line's remainder,
stripped of the trailing newline only — interior whitespace is display text
(rule 3).

The structure map carries work > kitab > babs, each bab declaring
``first_unit``, ``last_unit``, ``count`` and (for page-anchored sources)
``unit_pages`` — the digitized page of every unit in its range. The ranges
must partition the parsed units exactly, and each bab must hold precisely
its declared count; ``unit_pages`` keys must cover the bab's whole range
with digit-string values, because citations of a printed classical work
resolve through volume:page.

Binding rules honored here:
* rule 3 — this module NEVER normalizes. Titles, edition pin and unit
  bodies flow through verbatim as display strings; normalization for the
  index is stage 4's job and never flows back into the parse tree.
* rule 5 — the tree this module returns is the structure-aware chunking
  input (chunker.py); a unit is never split across babs and every unit
  lands in exactly one bab range.
* §4.3 — locators are edition-aware: the caller passes the printed edition
  pin (the registry entry's ``edition.print_pin``) and it is stamped into
  the work node's locator, so every locator chain resolves only within the
  pinned edition.

Determinism: a pure function of (structure map, canonical text, edition
pin) — no timestamps, no randomness, stable iteration order. The same
inputs always produce an identical tree.

Rejections (ValueError) rather than guesses: a canonical line without
exactly two tabs, an unknown unit kind, a non-integer or duplicated or
non-increasing unit number, a tab inside the body, a unit landing outside
every bab range, a bab whose range does not hold exactly its declared
count, a ``unit_pages`` key outside its bab's range or with a non-digit
value — all refuse to parse.
"""

from __future__ import annotations

from . import StructureNode

__all__ = ["UNIT_KINDS", "build_structure_tree", "parse_canonical_text", "parse_sharh"]

UNIT_KINDS = ("matn", "sharh", "nass")

_UNIT_TITLES = {"matn": "متن {}", "sharh": "شرح {}", "nass": "نص {}"}


def parse_canonical_text(text: str) -> list[tuple[int, str, str]]:
    """Split canonical text into (unit number, kind, verbatim body) triples.

    One unit per line ``N<TAB>kind<TAB>body``; blank lines are skipped.
    The body is the line's remainder after the second tab, stripped of the
    trailing newline only — interior whitespace is display text (rule 3).
    Numbers must be strictly increasing and unique: the canonical text is
    the edition's ordered unit sequence, and any reordering or duplication
    would silently corrupt the locators. A tab inside the body is rejected:
    the canonical format is two tabs per line, and a third tab signals a
    corrupted line rather than display content.
    """
    units: list[tuple[int, str, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.split("\t", 2)
        if len(parts) < 3:
            raise ValueError(f"canonical text line {lineno}: expected 'N<TAB>kind<TAB>body'")
        raw_no, kind, body = parts
        if kind not in UNIT_KINDS:
            raise ValueError(
                f"canonical text line {lineno}: unknown unit kind {kind!r} "
                f"(must be one of {', '.join(UNIT_KINDS)})"
            )
        try:
            no = int(raw_no)
        except ValueError as error:
            raise ValueError(
                f"canonical text line {lineno}: unit number {raw_no!r} is not an integer"
            ) from error
        if units and no <= units[-1][0]:
            raise ValueError(
                f"canonical text line {lineno}: unit number {no} is duplicated "
                "or out of order (must be strictly increasing)"
            )
        if "\t" in body:
            raise ValueError(f"canonical text line {lineno}: unexpected tab inside the body")
        units.append((no, kind, body.strip()))
    return units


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


def _unit_node(no: int, kind: str, body: str, pages: dict[str, str] | None) -> StructureNode:
    locator: dict = {"unit": str(no)}
    if pages is not None:
        locator["page"] = pages[str(no)]
    return _node(kind, _UNIT_TITLES[kind].format(no), locator, body)


def build_structure_tree(
    structure_map: dict,
    units: list[tuple[int, str, str]],
    edition_pin: str | None = None,
) -> StructureNode:
    """Assemble the StructureNode tree from the structure map + parsed units.

    ``structure_map`` is the source's own structure record (the ``structure``
    section of its structure.yaml): kind/title/locator for the work and kitab,
    plus the bab map — each bab declaring ``first_unit``, ``last_unit``,
    ``count`` and optionally ``unit_pages``. The bab ranges must partition the
    parsed units exactly: every unit lands in exactly one bab, and each bab
    holds precisely its declared count. When ``unit_pages`` is present, its
    digit-string keys must cover the bab's whole range and nothing outside
    it, and every value stamps the unit node's locator as its digitized page.

    ``edition_pin`` (the registry entry's ``edition.print_pin``) is stamped
    into the work node's locator under ``edition``; without it the locator
    carries no edition anchor and the tree must not be used for citations.
    """
    work = structure_map
    bab_defs = work["babs"]

    bab_nodes: list[StructureNode] = []
    for index, bab in enumerate(bab_defs, start=1):
        first, last = bab["first_unit"], bab["last_unit"]
        in_range = [u for u in units if first <= u[0] <= last]
        if len(in_range) != bab["count"]:
            raise ValueError(
                f"bab-{index} ({bab['title']}): expected {bab['count']} units in "
                f"[{first}, {last}], found {len(in_range)}"
            )
        pages: dict[str, str] | None = None
        if bab.get("unit_pages") is not None:
            raw_pages = bab["unit_pages"]
            pages = {}
            for key, value in raw_pages.items():
                if not (isinstance(key, str) and key.isdigit() and first <= int(key) <= last):
                    raise ValueError(
                        f"bab-{index} ({bab['title']}): unit_pages key {key!r} "
                        f"outside its range [{first}, {last}]"
                    )
                if not (isinstance(value, str) and value.isdigit()):
                    raise ValueError(
                        f"bab-{index} ({bab['title']}): page {value!r} must be a digit string"
                    )
                pages[key] = value
            for no, _kind, _body in in_range:
                if str(no) not in pages:
                    raise ValueError(
                        f"bab-{index} ({bab['title']}): unit {no} has no page in unit_pages"
                    )
        bab_nodes.append(
            _node(
                bab.get("kind", "bab"),
                bab["title"],
                {"bab": bab["locator"]},
                children=[_unit_node(no, kind, body, pages) for no, kind, body in in_range],
            )
        )
    covered = sum(len(node.children) for node in bab_nodes)
    if covered != len(units):
        raise ValueError(
            f"bab map covers {covered} of {len(units)} units — "
            "ranges must partition the canonical text"
        )

    work_locator = dict(work["locator"])
    if edition_pin:
        work_locator["edition"] = edition_pin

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
                children=bab_nodes,
            )
        ],
    )


def parse_sharh(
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
