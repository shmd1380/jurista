"""Tests for the structure-aware chunker (rule 5, stage 3).

The golden-fixture tree is deliberately neutral sample text, not real
rulings. Key contract points under test: byte-exact reassembly per node
(rule 3), sentence-boundary-only splits, stable deterministic ids,
locator paths that resolve into the tree, and the no-orphan guarantee
for nodes that carry both text and children.
"""

import pytest

from jurista_ingestion import StructureNode
from jurista_ingestion.chunker import canonical_locator, chunk_tree

SOURCE_ID = "risalah.test"


def _node(kind, title, locator=None, text=None, children=None):
    return StructureNode(
        kind=kind,
        title=title,
        locator=locator or {},
        children=children if children is not None else [],
        text=text,
    )


def _fixture_tree():
    return _node(
        "book",
        "رساله آزمایشی",
        locator={"work": "risalah.test"},
        text="مقدمه. این متن آزمایشی است.",
        children=[
            _node(
                "kitab",
                "الطهارة",
                locator={"work": "risalah.test", "kitab": 1},
                text="در طهارت. ",
                children=[
                    _node(
                        "masalah",
                        "مساله ۱۲",
                        locator={"work": "risalah.test", "kitab": 1, "masalah": 12},
                        text="آب مطلق پاک است. آب مضاف پاک نیست. ",
                    ),
                    _node(
                        "masalah",
                        "مساله ۱۳",
                        locator={"work": "risalah.test", "kitab": 1, "masalah": 13},
                        text="نماز مسافِر شَکسته خوانده می‌شود.",
                    ),
                ],
            )
        ],
    )


def _collect_paths(node, ancestors, out):
    path = ancestors + (canonical_locator(node.locator),)
    out.add(path)
    for child in node.children:
        _collect_paths(child, path, out)


def test_chunk_follows_reading_order_with_intro_chunks():
    chunks = chunk_tree(_fixture_tree(), source_id=SOURCE_ID)
    # book intro first, then kitab intro, then mas'alahs in document order
    assert [c.kind for c in chunks] == ["book", "kitab", "masalah", "masalah"]
    assert chunks[0].locator == {"work": "risalah.test"}
    assert chunks[0].locator_path == ()
    assert chunks[2].locator_path == (
        {"work": "risalah.test"},
        {"work": "risalah.test", "kitab": 1},
    )


def test_byte_exact_reassembly_per_node():
    tree = _fixture_tree()
    chunks = chunk_tree(tree, source_id=SOURCE_ID)
    joined: dict[str, str] = {}
    for chunk in chunks:
        joined.setdefault(canonical_locator(chunk.locator), "")
        joined[canonical_locator(chunk.locator)] += chunk.text
    for node in (tree, tree.children[0], tree.children[0].children[0],
                 tree.children[0].children[1]):
        assert joined[canonical_locator(node.locator)] == node.text


def test_locators_resolve_to_tree_paths():
    tree = _fixture_tree()
    paths: set[tuple[str, ...]] = set()
    _collect_paths(tree, (), paths)
    chunks = chunk_tree(tree, source_id=SOURCE_ID)
    for chunk in chunks:
        path = tuple(canonical_locator(loc) for loc in chunk.locator_path)
        path += (canonical_locator(chunk.locator),)
        assert path in paths


def test_ids_stable_across_runs():
    first = chunk_tree(_fixture_tree(), source_id=SOURCE_ID)
    second = chunk_tree(_fixture_tree(), source_id=SOURCE_ID)
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert [c.text for c in first] == [c.text for c in second]


def test_oversized_leaf_splits_at_sentence_boundaries():
    text = "".join(f"جمله شماره {i} آزمایشی است برای دروازه ارجاع. " for i in range(1, 7))
    leaf = _node("masalah", "مساله بزرگ", locator={"work": SOURCE_ID, "masalah": 99}, text=text)
    chunks = chunk_tree(_node("book", "root", locator={"work": SOURCE_ID}, children=[leaf]),
                        source_id=SOURCE_ID, max_chars=100)
    assert len(chunks) == 3  # ~45-char sentences: two per segment
    for chunk in chunks:
        assert len(chunk.text) <= 100
    assert chunks[-1].text.endswith(". ")  # the text's own trailing space
    assert "".join(c.text for c in chunks) == text
    assert [c.segment_index for c in chunks] == [0, 1, 2]


def test_oversized_single_sentence_never_cut_mid_sentence():
    # one sentence with no ender at all: nothing to split on, however small
    # the budget is — the chunker must never cut inside a sentence
    sentence = "این جملهٔ آزمایشی عمداً بسیار طولانی است و از بودجهٔ قطعه فراتر می‌رود"
    leaf = _node("masalah", "یک جمله", locator={"work": SOURCE_ID, "masalah": 100}, text=sentence)
    chunks = chunk_tree(_node("book", "root", locator={"work": SOURCE_ID}, children=[leaf]),
                        source_id=SOURCE_ID, max_chars=50)
    assert len(chunks) == 1
    assert chunks[0].text == sentence
    assert chunks[0].segment_index == 0


def test_rule3_verbatim_diacritics_and_zwnj_survive():
    text = "نَمازِ مسافِر می‌شَکَسته خوانده می‌شود."
    leaf = _node("masalah", "مساله", locator={"work": SOURCE_ID, "masalah": 7}, text=text)
    chunks = chunk_tree(_node("book", "root", locator={"work": SOURCE_ID}, children=[leaf]),
                        source_id=SOURCE_ID)
    assert len(chunks) == 1
    assert chunks[0].text == text  # byte-for-byte, never normalized


def test_whitespace_only_text_is_dropped():
    leaf = _node("kitab", "خالی", locator={"work": SOURCE_ID, "kitab": 2}, text="   ")
    chunks = chunk_tree(_node("book", "root", locator={"work": SOURCE_ID}, children=[leaf]),
                        source_id=SOURCE_ID)
    assert chunks == []


def test_canonical_locator_is_sorted_and_deterministic():
    assert canonical_locator({"b": 1, "a": "x"}) == '{"a":"x","b":1}'
    assert canonical_locator({"a": "x", "b": 1}) == canonical_locator({"b": 1, "a": "x"})


def test_invalid_arguments_rejected():
    tree = _fixture_tree()
    with pytest.raises(ValueError):
        chunk_tree(tree, source_id="")
    with pytest.raises(ValueError):
        chunk_tree(tree, source_id=SOURCE_ID, max_chars=0)
