"""Fixture-derived parse tests for Fara'id al-Usul (ticket #26).

The committee edition of al-Ansari's Fara'id al-Usul is a single-voice
matn: no matn/sharh interleaving to express, so the whole quotation-scale
opening fixture (التمهید + المقصد الأوّل فی القطع, ghbook reader pages
25-30) rides the sharh parser's page-flow nass path with its own structure
record. Rejection paths are already covered by test_sharh_parser.py.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml

from jurista_ingestion.sharh_parser import parse_canonical_text, parse_sharh

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = REPO_ROOT / "backend" / "evals" / "corpus"
STRUCTURE_PATH = CORPUS_DIR / "faraid-usul-opening-structure.yaml"
CANONICAL_PATH = CORPUS_DIR / "faraid-usul-opening-canonical.txt"
EDITION_PIN = (
    "اعداد لجنه تحقیق تراث الشیخ الاعظم؛ قم: مجمع الفکر الاسلامی؛ "
    "1419ق = 1377؛ 4 جلد؛ فروست مجمع الفکر الاسلامی 24-27؛ شابک ج1 964-5662-02-8"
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
    # work > kitab > 2 babs > 6 page-flow units
    assert parsed_tree.kind == "work"
    assert parsed_tree.title == STRUCTURE_MAP["title"]
    kitab = parsed_tree.children[0]
    assert kitab.kind == "kitab"
    assert kitab.title == "القطع و الظن"
    babs = kitab.children
    assert [bab.locator["bab"] for bab in babs] == [
        "tamhid",
        "maqsad-al-awwal-fi-al-qat",
    ]
    assert [len(bab.children) for bab in babs] == [2, 4]


def test_all_units_are_nass(parsed_tree) -> None:
    units = _unit_leaves(parsed_tree)
    assert len(units) == 6
    assert {unit.kind for unit in units} == {"nass"}


def test_unit_pages_are_the_edition_printed_pages(parsed_tree) -> None:
    pages = [unit.locator["page"] for unit in _unit_leaves(parsed_tree)]
    assert pages == ["25", "26", "27", "28", "29", "30"]


def test_edition_pin_stamped_into_work_locator(parsed_tree) -> None:
    assert parsed_tree.locator["edition"] == EDITION_PIN


def test_opening_head_and_blank_verso(parsed_tree) -> None:
    units = _unit_leaves(parsed_tree)
    # the work's own famous opening line (the matn's first sentence)
    assert "المکلّف إذا التفت إلی حکم شرعیّ" in units[0].text
    # p27 = the bare section-heading page; p28 = its blank verso (empty unit)
    assert units[2].text == "المقصد الأوّل فی القطع"
    assert units[3].text == ""


def test_no_apparatus_leaked(parsed_tree) -> None:
    for unit in _unit_leaves(parsed_tree):
        assert "content_note" not in unit.text
        assert "content_notelink" not in unit.text
        assert "اشارة" not in unit.text and "اشاره" not in unit.text
        assert not re.search(r"ص\s*:\s*\d+\s*$", unit.text)


def test_canonical_units_strictly_increasing() -> None:
    units = parse_canonical_text(CANONICAL_TEXT)
    numbers = [no for no, _kind, _body in units]
    assert numbers == sorted(set(numbers)) == list(range(1, 7))


def test_determinism() -> None:
    tree_a = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)
    tree_b = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)
    assert _tree_digest(tree_a) == _tree_digest(tree_b)
