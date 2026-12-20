"""Fixture-derived parse tests for the Majma' cross-check edition (ticket #25).

The second edition of al-Rawdha (ghbook book 6725, الطبعة الحديثة) parses
through the same sharh parser (all-nass page-flow path) with its own structure
record — proving the parser absorbs a second edition of the same work with no
mechanism change. Rejection paths are already covered by test_sharh_parser.py.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from jurista_ingestion.sharh_parser import parse_canonical_text, parse_sharh

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = REPO_ROOT / "backend" / "evals" / "corpus"
STRUCTURE_PATH = CORPUS_DIR / "rawda-wudu-majma-crosscheck-structure.yaml"
CANONICAL_PATH = CORPUS_DIR / "rawda-wudu-majma-crosscheck-canonical.txt"
EDITION_PIN = (
    "الطبعة الحديثة؛ قم: مجمع الفکر الاسلامی؛ 1424ق = 1382؛ "
    "فروست مجمع الفکر الاسلامی 40-43؛ شابک (دوره) 964-5662-44-3"
)

STRUCTURE_MAP = yaml.safe_load(STRUCTURE_PATH.read_text(encoding="utf-8"))["structure"]
CANONICAL_TEXT = CANONICAL_PATH.read_text(encoding="utf-8")


def _tree_digest(tree) -> str:
    """Stable serialization for tree-identity assertions."""

    def encode(node) -> dict:
        return {
            "kind": node.kind,
            "title": node.title,
            "locator": node.locator,
            "text": node.text,
            "children": [encode(child) for child in node.children],
        }

    payload = json.dumps(encode(tree), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _unit_leaves(tree) -> list:
    leaves: list = []

    def walk(node) -> None:
        if node.kind in ("matn", "sharh", "nass"):
            leaves.append(node)
        for child in node.children:
            walk(child)

    walk(tree)
    return leaves


@pytest.fixture(scope="module")
def parsed_tree():
    return parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)


def test_fixture_tree_shape(parsed_tree) -> None:
    # work > kitab > 3 babs > 7 page-flow units
    assert parsed_tree.kind == "work"
    assert parsed_tree.title == STRUCTURE_MAP["title"]
    kitab = parsed_tree.children[0]
    assert kitab.kind == "kitab"
    assert kitab.title == "کتاب الطهارة"
    babs = kitab.children
    assert [bab.locator["bab"] for bab in babs] == [
        "fasl-al-wudu",
        "bab-wajibat-al-wudu",
        "bab-sunan-al-wudu",
    ]
    assert [len(bab.children) for bab in babs] == [1, 3, 3]


def test_all_units_are_nass(parsed_tree) -> None:
    units = _unit_leaves(parsed_tree)
    assert len(units) == 7
    assert {unit.kind for unit in units} == {"nass"}


def test_unit_pages_are_the_edition_printed_pages(parsed_tree) -> None:
    pages = [unit.locator["page"] for unit in _unit_leaves(parsed_tree)]
    assert pages == ["75", "76", "77", "78", "79", "80", "81"]


def test_edition_pin_stamped_into_work_locator(parsed_tree) -> None:
    assert parsed_tree.locator["edition"] == EDITION_PIN


def test_fasl_head_and_trimmed_tail(parsed_tree) -> None:
    units = _unit_leaves(parsed_tree)
    # the capture starts at the fasl heading (p75 trimmed) …
    assert units[0].text.startswith("الفصل «الأوّل» «فی الوضوء»")
    # … and stops before the out-of-scope الشک section (p81 trimmed)
    assert all("[الشک فی الطهارة]" not in unit.text for unit in units)


def test_no_apparatus_leaked(parsed_tree) -> None:
    units = _unit_leaves(parsed_tree)
    for unit in units:
        assert "content_note" not in unit.text
        assert "content_notelink" not in unit.text
        assert "اشارة" not in unit.text and "اشاره" not in unit.text
        assert not __import__("re").search(r"ص\s*:\s*\d+\s*$", unit.text)


def test_canonical_units_strictly_increasing() -> None:
    units = parse_canonical_text(CANONICAL_TEXT)
    numbers = [no for no, _kind, _body in units]
    assert numbers == sorted(set(numbers)) == list(range(1, 8))


def test_determinism() -> None:
    tree_a = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)
    tree_b = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)
    assert _tree_digest(tree_a) == _tree_digest(tree_b)
