"""Tests for the sharh parser — pipeline stages 1–2 (ticket #23, D-19).

Fixture-derived: the real corpus (backend/evals/corpus — the registered
fiqh.shahid-thani.rawda-bahiyya slice from ticket #23) drives the main
tests, so the parser is proven against the actual source structure, not
just synthetic maps. Synthetic maps cover the rejection paths.

Contract points under test: determinism (same input → identical tree),
edition-aware locators (the registry entry's edition pin), page-anchored
unit locators (unit_pages digit strings), rule-3 verbatim display strings
(no normalization at parse time), bab partition integrity, and the exact
rejection behavior documented in sharh_parser.py.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from jurista_ingestion.sharh_parser import (
    build_structure_tree,
    parse_canonical_text,
    parse_sharh,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = REPO_ROOT / "backend" / "evals" / "corpus"
STRUCTURE_PATH = CORPUS_DIR / "rawda-tahara-wudu-structure.yaml"
CANONICAL_PATH = CORPUS_DIR / "rawda-tahara-wudu-canonical.txt"
EDITION_PIN = "تحقيق السيد محمد كلانتر؛ الطبعة الأولى-الثانية؛ سنة الطبع ١٣٨٦-١٣٩٨ هـ"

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
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.kind in ("matn", "sharh", "nass"):
            leaves.append(node)
        stack.extend(node.children)
    return leaves


# --- fixture-derived (the real registered source) ---------------------------------


@pytest.fixture(scope="module")
def parsed_tree():
    return parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)


def test_fixture_tree_shape(parsed_tree) -> None:
    # work > kitab > 5 babs > 11 page-flow units, kinds/titles verbatim
    assert parsed_tree.kind == "work"
    assert parsed_tree.title == STRUCTURE_MAP["title"]
    kitab = parsed_tree.children[0]
    assert kitab.kind == "kitab" and kitab.title == STRUCTURE_MAP["kitab"]["title"]
    babs = kitab.children
    assert len(babs) == len(STRUCTURE_MAP["babs"]) == 5
    assert [bab.title for bab in babs] == [bab["title"] for bab in STRUCTURE_MAP["babs"]]
    units = _unit_leaves(parsed_tree)
    assert len(units) == 11
    assert all(unit.kind == "nass" for unit in units)


def test_fixture_determinism_same_input_identical_tree(parsed_tree) -> None:
    again = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)
    assert again == parsed_tree
    assert _tree_digest(again) == _tree_digest(parsed_tree)
    # and the decomposed path agrees too
    rebuilt = build_structure_tree(
        STRUCTURE_MAP, parse_canonical_text(CANONICAL_TEXT), edition_pin=EDITION_PIN
    )
    assert _tree_digest(rebuilt) == _tree_digest(parsed_tree)


def test_locators_are_stable_edition_and_page_aware(parsed_tree) -> None:
    # the edition pin is stamped into the work locator (§4.3 citation chain)
    assert parsed_tree.locator["work"] == STRUCTURE_MAP["locator"]["work"]
    assert parsed_tree.locator["edition"] == EDITION_PIN
    # unit 1 sits under bab-al-wudu-mawjibat and carries its digitized page
    by_number = {node.locator["unit"]: node for node in _unit_leaves(parsed_tree)}
    assert by_number["1"].locator == {"unit": "1", "page": "317"}
    assert by_number["11"].locator == {"unit": "11", "page": "328"}
    # every unit carries a digit-string page anchor
    for node in _unit_leaves(parsed_tree):
        assert node.locator["page"].isdigit()
    # a different pin produces a different (still deterministic) tree
    other = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin="other edition")
    assert other.locator["edition"] == "other edition"
    assert _tree_digest(other) != _tree_digest(parsed_tree)
    # no pin → no edition anchor; the tree must not pretend to be citable
    bare = parse_sharh(STRUCTURE_MAP, CANONICAL_TEXT)
    assert "edition" not in bare.locator


def test_unit_bodies_are_verbatim_rule3(parsed_tree) -> None:
    """Every leaf body is byte-identical to its canonical-text line (rule 3)."""
    parsed = parse_canonical_text(CANONICAL_TEXT)
    by_number = {node.locator["unit"]: node for node in _unit_leaves(parsed_tree)}
    assert set(by_number) == {str(no) for no, _kind, _body in parsed}
    for no, _kind, body in parsed:
        assert by_number[str(no)].text == body


def test_matn_parenthesization_survives_the_parse() -> None:
    """Tashkeel, parens and ZWNJ round-trip byte-for-byte (rule 3)."""
    text = "1\tnass\t(والنوم الغالب) غلبة مستهلكة می‌شود\n"
    no, kind, body = parse_canonical_text(text)[0]
    assert no == 1 and kind == "nass"
    assert body == "(والنوم الغالب) غلبة مستهلكة می‌شود"


def test_parser_never_imports_normalization() -> None:
    """Rule 3 separation is structural: no normalization symbol is imported."""
    source = (REPO_ROOT / "ingestion" / "jurista_ingestion" / "sharh_parser.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(not alias.name.startswith("jurista.normalization") for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith("jurista.normalization")


# --- canonical-text parsing ---------------------------------------------------------


def test_parse_canonical_text_skips_blank_lines() -> None:
    text = "1\tmatn\tnass text\n\n2\tsharh\tsharh body\n"
    assert parse_canonical_text(text) == [(1, "matn", "nass text"), (2, "sharh", "sharh body")]


def test_empty_canonical_text_parses_to_empty() -> None:
    assert parse_canonical_text("") == []
    assert parse_canonical_text("\n\n  \n") == []


def test_missing_tab_rejected() -> None:
    with pytest.raises(ValueError, match="expected 'N<TAB>kind<TAB>body'"):
        parse_canonical_text("1 no tabs here\n")


def test_one_tab_rejected() -> None:
    with pytest.raises(ValueError, match="expected 'N<TAB>kind<TAB>body'"):
        parse_canonical_text("1\tnass body without kind\n")


def test_unknown_kind_rejected() -> None:
    with pytest.raises(ValueError, match="unknown unit kind 'tafsir'"):
        parse_canonical_text("1\ttafsir\tbody\n")


def test_non_integer_number_rejected() -> None:
    with pytest.raises(ValueError, match="not an integer"):
        parse_canonical_text("one\tmatn\tbody\n")


def test_duplicate_number_rejected() -> None:
    with pytest.raises(ValueError, match="duplicated"):
        parse_canonical_text("1\tmatn\tfirst\n1\tsharh\tsecond\n")


def test_out_of_order_number_rejected() -> None:
    with pytest.raises(ValueError, match="out of order"):
        parse_canonical_text("2\tmatn\tsecond\n1\tsharh\tfirst\n")


def test_tab_inside_body_rejected() -> None:
    with pytest.raises(ValueError, match="unexpected tab inside the body"):
        parse_canonical_text("1\tnass\tbody\twith\ttabs\n")


# --- bab partition integrity ---------------------------------------------------------


def _mini_map(**bab_overrides):
    bab = {
        "kind": "bab",
        "title": "الباب الأول",
        "locator": "bab-1",
        "first_unit": 1,
        "last_unit": 2,
        "count": 2,
    }
    bab.update(bab_overrides)
    return {
        "kind": "work",
        "title": "عمل اختباري",
        "locator": {"work": "sharh.test"},
        "kitab": {"kind": "kitab", "title": "كتاب", "locator": {"kitab": "k1"}},
        "babs": [bab],
    }


UNITS = [(1, "matn", "one"), (2, "sharh", "two")]


def test_mini_map_partitions_exactly() -> None:
    tree = build_structure_tree(_mini_map(), UNITS, edition_pin="ط")
    babs = tree.children[0].children
    assert [len(bab.children) for bab in babs] == [2]
    assert babs[0].children[0].title == "متن 1"
    assert babs[0].children[1].title == "شرح 2"
    assert babs[0].children[0].kind == "matn"
    assert babs[0].children[0].locator == {"unit": "1"}


def test_bab_count_mismatch_rejected() -> None:
    with pytest.raises(ValueError, match="bab-1"):
        build_structure_tree(_mini_map(count=3), UNITS)


def test_partition_gap_rejected() -> None:
    # per-bab count matches, but unit 9 lands outside the declared range
    units = UNITS + [(9, "nass", "outside")]
    with pytest.raises(ValueError, match="partition"):
        build_structure_tree(_mini_map(), units)


def test_partition_overlap_rejected() -> None:
    # two overlapping bab ranges both claim unit 2; per-bab counts pass but
    # the covered total (3) exceeds the unit count (2)
    second = {
        "kind": "bab",
        "title": "الباب الثاني",
        "locator": "bab-2",
        "first_unit": 2,
        "last_unit": 2,
        "count": 1,
    }
    tree_map = _mini_map()
    tree_map["babs"].append(second)
    with pytest.raises(ValueError, match="partition"):
        build_structure_tree(tree_map, UNITS)


# --- unit_pages (page-anchored locators) ---------------------------------------------


def test_unit_pages_stamp_locators() -> None:
    tree = build_structure_tree(_mini_map(unit_pages={"1": "10", "2": "11"}), UNITS)
    bab = tree.children[0].children[0]
    assert bab.children[0].locator == {"unit": "1", "page": "10"}
    assert bab.children[1].locator == {"unit": "2", "page": "11"}


def test_unit_pages_missing_key_rejected() -> None:
    with pytest.raises(ValueError, match="unit 2 has no page"):
        build_structure_tree(_mini_map(unit_pages={"1": "10"}), UNITS)


def test_unit_pages_non_digit_value_rejected() -> None:
    with pytest.raises(ValueError, match="must be a digit string"):
        build_structure_tree(_mini_map(unit_pages={"1": "x", "2": "11"}), UNITS)


def test_unit_pages_key_outside_range_rejected() -> None:
    with pytest.raises(ValueError, match="outside its range"):
        build_structure_tree(_mini_map(unit_pages={"1": "10", "2": "11", "9": "99"}), UNITS)


def test_unit_pages_omitted_leaves_bare_unit_locators() -> None:
    tree = build_structure_tree(_mini_map(), UNITS)
    assert tree.children[0].children[0].children[0].locator == {"unit": "1"}
