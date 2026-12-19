"""Tests for matching-only normalization (rule 3).

These tests pin the contract: pure, idempotent functions whose output
is never derived from — and never replaces — display text.
"""

from jurista.normalization import (
    drop_zero_width,
    keyboard_candidates,
    normalize_for_matching,
    repair_keyboard_layout,
    strip_tashkil,
    unify_digits,
    unify_letters,
)


def test_strip_tashkil():
    assert strip_tashkil("مُحَمَّد") == "محمد"
    assert strip_tashkil("كِتَابٌ") == "كتاب"


def test_unify_letters_alef_family():
    assert unify_letters("أ إ آ ٱ") == "ا ا ا ا"


def test_unify_letters_yeh_kaf_marbuta():
    assert unify_letters("علی") == "علي"      # farsi yeh -> arabic yeh
    assert unify_letters("کتاب") == "كتاب"    # keheh -> arabic kaf
    assert unify_letters("مدرسة") == "مدرسه"  # teh marbuta -> heh
    assert unify_letters("مسئله") == "مسيله"  # yeh-hamza carrier -> yeh


def test_unify_digits():
    assert unify_digits("۱۴۰۴") == "1404"
    assert unify_digits("١٤٠٤") == "1404"
    assert unify_digits("v2") == "v2"


def test_drop_zero_width():
    assert drop_zero_width("خانه‌ها") == "خانهها"
    assert drop_zero_width("می‌روم") == "میروم"


def test_repair_keyboard_layout_verified_pairs():
    # explicitly re-verified ISIRI 9147 pairs: n->د, m->پ, l->م
    assert repair_keyboard_layout("nlm") == "دمپ"
    # realistic miss: سلام typed while the English layout was active
    assert repair_keyboard_layout("sghl") == "سلام"


def test_repair_keyboard_layout_skips_non_latin_tokens():
    assert repair_keyboard_layout("نماز 123") == "نماز 123"
    assert repair_keyboard_layout("sghl 2024") == "سلام 2024"
    # pure-Latin tokens are repaired even beside Persian tokens
    assert repair_keyboard_layout("ka كتاب") == "نش كتاب"
    # a token mixing scripts or punctuation passes through untouched
    assert repair_keyboard_layout("a1 كتاب") == "a1 كتاب"


def test_normalize_pipeline_arabic():
    assert normalize_for_matching("السَّلَامُ عَلَيْكُم ۱۴۴۷") == "السلام عليكم 1447"
    assert normalize_for_matching("القرآن") == "القران"


def test_normalize_pipeline_persian():
    assert normalize_for_matching("خانه‌ها ۱۴۰۴") == "خانهها 1404"


def test_normalize_does_not_mangle_latin():
    # keyboard repair is NOT part of the default pipeline
    assert normalize_for_matching("manual") == "manual"


def test_idempotent():
    sample = "مُحَمَّدٌ ۱۴۰۴"
    assert normalize_for_matching(normalize_for_matching(sample)) == normalize_for_matching(sample)


def test_purity_input_untouched():
    sample = "مُحَمَّدٌ ۱۴۰۴"
    normalize_for_matching(sample)
    assert sample == "مُحَمَّدٌ ۱۴۰۴"


def test_keyboard_candidates_merge_and_dedup():
    assert keyboard_candidates("sghl") == ("sghl", "سلام")
    assert keyboard_candidates("نماز") == ("نماز",)


def test_masala_spelling_limitation_is_documented():
    # v0.1 known limitation: مسأله / مسئله do not unify
    assert normalize_for_matching("مسأله") != normalize_for_matching("مسئله")
