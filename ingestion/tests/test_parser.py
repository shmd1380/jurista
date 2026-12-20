"""Tests for the risalah parser — pipeline stages 1–2 (issue #2).

Fixture-derived: the real corpus (backend/evals/corpus — the registered
risalah.sistani.minhaj.1445 slice from ticket #1) drives the main tests,
so the parser is proven against the actual source structure, not just
synthetic maps. Synthetic maps cover the rejection paths.

Contract points under test: determinism (same input → identical tree),
edition-aware locators (ticket #1's edition pin), rule-3 verbatim display
strings (no normalization at parse time), fasl partition integrity, and
the exact rejection behavior documented in parser.py.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from jurista_ingestion.parser import (
    build_structure_tree,
    parse_canonical_text,
    parse_risalah,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = REPO_ROOT / "backend" / "evals" / "corpus"
STRUCTURE_PATH = CORPUS_DIR / "structure.yaml"
CANONICAL_PATH = CORPUS_DIR / "minhaj-wudu-canonical.txt"
EDITION_PIN = "الطبعة المصححة 1445 هـ"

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


def _masalah_leaves(tree) -> list:
    leaves: list = []
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.kind == "masalah":
            leaves.append(node)
        stack.extend(node.children)
    return leaves


# --- fixture-derived (the real registered source) ---------------------------------


@pytest.fixture(scope="module")
def parsed_tree():
    return parse_risalah(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)


def test_fixture_tree_shape(parsed_tree) -> None:
    # work > kitab > mabhath > 8 fasls > 95 mas'alahs, kinds/titles verbatim
    assert parsed_tree.kind == "work"
    assert parsed_tree.title == STRUCTURE_MAP["title"]
    kitab = parsed_tree.children[0]
    mabhath = kitab.children[0]
    assert kitab.kind == "kitab" and mabhath.kind == "mabhath"
    assert mabhath.title == STRUCTURE_MAP["mabhath"]["title"]
    assert len(mabhath.children) == len(STRUCTURE_MAP["fasls"]) == 8
    assert len(_masalah_leaves(parsed_tree)) == 95


def test_fixture_determinism_same_input_identical_tree(parsed_tree) -> None:
    again = parse_risalah(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin=EDITION_PIN)
    assert again == parsed_tree
    assert _tree_digest(again) == _tree_digest(parsed_tree)
    # and the decomposed path agrees too
    rebuilt = build_structure_tree(
        STRUCTURE_MAP, parse_canonical_text(CANONICAL_TEXT), edition_pin=EDITION_PIN
    )
    assert _tree_digest(rebuilt) == _tree_digest(parsed_tree)


def test_locators_are_stable_and_edition_aware(parsed_tree) -> None:
    # the edition pin is stamped into the work locator (§4.3 citation chain)
    assert parsed_tree.locator["work"] == STRUCTURE_MAP["locator"]["work"]
    assert parsed_tree.locator["edition"] == EDITION_PIN
    # descendant locators unchanged by the edition stamp: masalah 116 sits
    # under fasl-2 and carries its edition-pinned number deterministically
    by_number = {node.locator["masalah"]: node for node in _masalah_leaves(parsed_tree)}
    assert by_number["116"].locator == {"masalah": "116"}
    # a different pin produces a different (still deterministic) tree
    other = parse_risalah(STRUCTURE_MAP, CANONICAL_TEXT, edition_pin="other edition")
    assert other.locator["edition"] == "other edition"
    assert _tree_digest(other) != _tree_digest(parsed_tree)
    # no pin → no edition anchor; the tree must not pretend to be citable
    bare = parse_risalah(STRUCTURE_MAP, CANONICAL_TEXT)
    assert "edition" not in bare.locator


def test_masalah_bodies_are_verbatim_rule3(parsed_tree) -> None:
    """Every leaf body is byte-identical to its canonical-text line (rule 3)."""
    parsed = parse_canonical_text(CANONICAL_TEXT)
    by_number = {node.locator["masalah"]: node for node in _masalah_leaves(parsed_tree)}
    assert set(by_number) == {str(no) for no, _body in parsed}
    for no, body in parsed:
        assert by_number[str(no)].text == body


def test_diachritics_and_zwnj_survive_the_parse() -> None:
    """A body containing tashkeel/ZWNJ round-trips byte-for-byte (rule 3)."""
    text = "69\tالطَّهُورُ مِنَ الخَبَثِ، والمِياهُ لا تُنَقِّي مي‌شود"
    no, body = parse_canonical_text(text)[0]
    assert no == 69 and body == "الطَّهُورُ مِنَ الخَبَثِ، والمِياهُ لا تُنَقِّي مي‌شود"


def test_parser_never_imports_normalization() -> None:
    """Rule 3 separation is structural: no normalization symbol is imported."""
    source = (REPO_ROOT / "ingestion" / "jurista_ingestion" / "parser.py").read_text(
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
    text = "69\tfirst body\n\n70\tsecond body\n"
    assert parse_canonical_text(text) == [(69, "first body"), (70, "second body")]


def test_empty_canonical_text_parses_to_empty() -> None:
    assert parse_canonical_text("") == []
    assert parse_canonical_text("\n\n  \n") == []


def test_missing_tab_rejected() -> None:
    with pytest.raises(ValueError, match="expected 'N<TAB>body'"):
        parse_canonical_text("69 no tab here\n")


def test_non_integer_number_rejected() -> None:
    with pytest.raises(ValueError, match="not an integer"):
        parse_canonical_text("sixty-nine\tbody\n")


def test_duplicate_number_rejected() -> None:
    with pytest.raises(ValueError, match="duplicated"):
        parse_canonical_text("69\tfirst\n69\tsecond\n")


def test_out_of_order_number_rejected() -> None:
    with pytest.raises(ValueError, match="out of order"):
        parse_canonical_text("70\tsecond\n69\tfirst\n")


# --- fasl partition integrity -------------------------------------------------------


def _mini_map():
    return {
        "kind": "work",
        "title": "عمل اختباري",
        "locator": {"work": "risalah.test"},
        "kitab": {"kind": "kitab", "title": "كتاب", "locator": {"kitab": "k1"}},
        "mabhath": {"kind": "mabhath", "title": "مبحث", "locator": {"mabhath": "m1"}},
        "fasls": [
            {
                "title": "الفصل الأول",
                "locator": "fasl-1",
                "first_masalah": 1,
                "last_masalah": 2,
                "count": 2,
            },
            {
                "title": "الفصل الثاني",
                "locator": "fasl-2",
                "first_masalah": 3,
                "last_masalah": 3,
                "count": 1,
            },
        ],
    }


def test_mini_map_partitions_exactly() -> None:
    masalahs = [(1, "one"), (2, "two"), (3, "three")]
    tree = build_structure_tree(_mini_map(), masalahs, edition_pin="ط")
    fasls = tree.children[0].children[0].children
    assert [len(fasl.children) for fasl in fasls] == [2, 1]
    assert fasls[0].children[0].title == "مسألة 1"


def test_fasl_count_mismatch_rejected() -> None:
    bad = _mini_map()
    bad["fasls"][0]["count"] = 3
    with pytest.raises(ValueError, match="fasl-1"):
        build_structure_tree(bad, [(1, "one"), (2, "two"), (3, "three")])


def test_partition_gap_rejected() -> None:
    # per-fasl counts all match, but mas'alah 99 lands in no fasl range
    masalahs = [(1, "one"), (2, "two"), (3, "three"), (99, "outside")]
    with pytest.raises(ValueError, match="partition"):
        build_structure_tree(_mini_map(), masalahs)
