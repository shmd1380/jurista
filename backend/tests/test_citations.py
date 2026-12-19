"""Tests for the citation validator gate (rule 4: no chunk, no claim)."""

from jurista.citations import (
    DEFAULT_LAYER_SCHEMES,
    Citation,
    gate_answer,
    parse_citation_markers,
)

SOURCE_ID = "risalah.tahrir-al-wasilah"
REGISTERED = frozenset({SOURCE_ID})

# Test fixture chunks — deliberately neutral sample text, not real rulings.
CHUNKS = {
    (SOURCE_ID, "tahrir-al-wasilah:m12"): "این متن آزمایشی است برای بررسی دروازهٔ ارجاع.",
    (SOURCE_ID, "tahrir-al-wasilah:m13"): "نماز مسافِر شَکسته خوانده می‌شود.",
}


def _lookup(source_id: str, locator: str) -> str | None:
    return CHUNKS.get((source_id, locator))


def _cite(**kwargs) -> Citation:
    base = {
        "citation_id": "S1",
        "source_id": SOURCE_ID,
        "layer": "L6",
        "locator": "tahrir-al-wasilah:m12",
        "snippet": "متن آزمایشی",
    }
    base.update(kwargs)
    return Citation(**base)


def test_valid_citation_allowed():
    report = gate_answer(
        [_cite()], registered_source_ids=REGISTERED, chunk_text_lookup=_lookup
    )
    assert report.allowed
    assert report.mode == "verbatim"
    assert report.violations == ()
    assert report.checked_citations == 1


def test_diacritic_insensitive_containment():
    # chunk carries diacritics + ZWNJ; the snippet is plain — rule 3 makes
    # the match succeed without ever touching display text.
    report = gate_answer(
        [_cite(locator="tahrir-al-wasilah:m13", snippet="مسافر شکسته")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
    )
    assert report.allowed


def test_unknown_source_blocked():
    report = gate_answer(
        [_cite(source_id="risalah.ghost")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
    )
    assert not report.allowed
    assert "unknown-source" in report.violations


def test_invalid_layer_blocked():
    report = gate_answer(
        [_cite(layer="L9")], registered_source_ids=REGISTERED, chunk_text_lookup=_lookup
    )
    assert not report.allowed
    assert "invalid-layer" in report.violations


def test_invalid_locator_blocked():
    report = gate_answer(
        [_cite(locator="m12")], registered_source_ids=REGISTERED, chunk_text_lookup=_lookup
    )
    assert "invalid-locator" in report.violations
    report = gate_answer(
        [_cite(locator="tahrir-al-wasilah: m12")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
    )
    assert "invalid-locator" in report.violations


def test_layer_scheme_segment_counts():
    # L1 hadith-style locators accept 2 or 3 segments (D-09 layers)
    ok = gate_answer(
        [Citation(citation_id="S1", source_id=SOURCE_ID, layer="L1", locator="al-kafi:v14:p251", snippet="")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
        allow_summary_attribution=True,
    )
    assert ok.allowed and ok.mode == "summary"
    bad = gate_answer(
        [Citation(citation_id="S1", source_id=SOURCE_ID, layer="L1", locator="al-kafi", snippet="")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
        allow_summary_attribution=True,
    )
    assert not bad.allowed and "invalid-locator" in bad.violations


def test_summary_blocked_by_default():
    report = gate_answer(
        [_cite(snippet="")], registered_source_ids=REGISTERED, chunk_text_lookup=_lookup
    )
    assert not report.allowed
    assert "summary-attribution-blocked" in report.violations


def test_summary_allowed_per_turn():
    report = gate_answer(
        [_cite(snippet="")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
        allow_summary_attribution=True,
    )
    assert report.allowed
    assert report.mode == "summary"


def test_snippet_not_in_chunk_blocked():
    report = gate_answer(
        [_cite(snippet="این عبارت در هیچ قطعه‌ای نیست")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
    )
    assert not report.allowed
    assert "snippet-not-in-chunk" in report.violations


def test_unverifiable_chunk_blocked():
    # no chunk in the store -> nothing backs the claim
    report = gate_answer(
        [_cite(locator="tahrir-al-wasilah:m999")],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
    )
    assert not report.allowed
    assert "snippet-not-in-chunk" in report.violations


def test_no_citations_blocked_by_default():
    report = gate_answer([], registered_source_ids=REGISTERED, chunk_text_lookup=_lookup)
    assert not report.allowed
    assert "no-citations" in report.violations


def test_no_citations_summary_turn_allowed():
    report = gate_answer(
        [],
        registered_source_ids=REGISTERED,
        chunk_text_lookup=_lookup,
        allow_summary_attribution=True,
    )
    assert report.allowed
    assert report.mode == "summary"


def test_one_bad_citation_blocks_the_answer():
    good = _cite(citation_id="S1")
    bad = _cite(citation_id="S2", source_id="risalah.ghost")
    report = gate_answer(
        [good, bad], registered_source_ids=REGISTERED, chunk_text_lookup=_lookup
    )
    assert not report.allowed
    assert "unknown-source" in report.violations


def test_parse_citation_markers_unique_ordered():
    assert parse_citation_markers("a [S1] b [S2] c [S1] [S10]") == ("[S1]", "[S2]", "[S10]")
    assert parse_citation_markers("no markers here") == ()


def test_default_layer_schemes_cover_all_layers():
    assert set(DEFAULT_LAYER_SCHEMES) == {"L1", "L2", "L3", "L4", "L5", "L6", "L7"}
