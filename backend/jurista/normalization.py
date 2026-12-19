"""Matching-only normalization for Arabic/Persian text (rule 3).

Rule 3 (display fidelity vs. retrieval normalization) is binding here:
everything in this module exists ONLY to make matching tolerant. Its
output is a match key -- never stored as display text, never shown to
the user, never used to rewrite titles, locators, snippets, or answers.

Pipeline (normalize_for_matching):

1. Unicode NFC
2. drop tashkil (harakat/tanwin/shadda/sukun), superscript marks, tatweel
3. unify letter variants (alef/yeh/kaf families, teh marbuta, hamza
   carriers)
4. unify digits (Arabic-Indic U+0660..U+0669 and Persian U+06F0..U+06F9
   -> ASCII)
5. drop zero-width / bidi control characters
6. collapse whitespace runs

Keyboard-layout repair (repair_keyboard_layout) is deliberately kept
OUT of the default pipeline: it is a query-side candidate generator. A
user who types Persian while the English layout is active produces
Latin text whose keys map through ISIRI 9147 to the intended letters;
retrieval can run the query both ways and merge candidates. Applying
it corpus-side would silently mangle genuine Latin words (e.g.
transliterated names), so it is opt-in.

ISIRI 9147 note: the mapping below was verified against the published
standard during bootstrap (n->د, m->پ, l->م re-checked explicitly, then
the full letter table against two layout references).

Known v0.1 limitation (documented, accepted): the two real-world
spellings of mas'alah (مسأله vs مسئله) do not unify, because the hamza
carrier folds onto alef vs yeh respectively.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "drop_zero_width",
    "keyboard_candidates",
    "normalize_for_matching",
    "repair_keyboard_layout",
    "strip_tashkil",
    "unify_digits",
    "unify_letters",
]

# --- character classes -------------------------------------------------------

# tashkil U+064B..U+065F, tatweel U+0640, superscript alef U+0670
_TASHKIL = "".join(chr(c) for c in range(0x064B, 0x0660)) + "\u0640\u0670"

# Arabic-Indic U+0660..U+0669 and Persian/Extended U+06F0..U+06F9
_PERSIAN_DIGITS = "".join(chr(c) for c in range(0x06F0, 0x06FA))
_ARABIC_DIGITS = "".join(chr(c) for c in range(0x0660, 0x066A))
_ASCII_DIGITS = "0123456789"

_LETTER_MAP = {
    # alef family -> bare alef
    "\u0622": "\u0627",  # آ alef with madda
    "\u0623": "\u0627",  # أ alef with hamza above
    "\u0625": "\u0627",  # إ alef with hamza below
    "\u0671": "\u0627",  # ٱ alef wasla
    # yeh family -> Arabic yeh U+064A
    "\u0649": "\u064a",  # ى alef maksura
    "\u06cc": "\u064a",  # ی farsi yeh
    "\u0626": "\u064a",  # ئ yeh with hamza
    # kaf family -> Arabic yeh U+064A
    "\u06a9": "\u0643",  # ک keheh
    # teh marbuta -> heh
    "\u0629": "\u0647",  # ة
    # hamza carriers
    "\u0624": "\u0648",  # ؤ waw with hamza
    "\u0621": "",        # ء standalone hamza: dropped
}

# zero-width and bidi control characters
_ZERO_WIDTH = (
    "\u200b\u200c\u200d\u200e\u200f\u2066\u2067\u2068\u2069\ufeff"
)

# ISIRI 9147 Latin key -> Persian letter. Verified against the published
# standard during bootstrap; n->د, m->پ, l->م were re-checked explicitly,
# then the full letter table against two layout references.
_ISIRI_9147 = {
    "q": "\u0636",  # ض
    "w": "\u0635",  # ص
    "e": "\u062b",  # ث
    "r": "\u0642",  # ق
    "t": "\u0641",  # ف
    "y": "\u063a",  # غ
    "u": "\u0639",  # ع
    "i": "\u0647",  # ه
    "o": "\u062e",  # خ
    "p": "\u062d",  # ح
    "a": "\u0634",  # ش
    "s": "\u0633",  # س
    "d": "\u06cc",  # ی
    "f": "\u0628",  # ب
    "g": "\u0644",  # ل
    "h": "\u0627",  # ا
    "j": "\u062a",  # ت
    "k": "\u0646",  # ن
    "l": "\u0645",  # م
    "z": "\u0638",  # ظ
    "x": "\u0637",  # ط
    "c": "\u0632",  # ز
    "v": "\u0631",  # ر
    "b": "\u0630",  # ذ
    "n": "\u062f",  # د
    "m": "\u067e",  # پ
}

_TOKEN_SPLIT = re.compile(r"(\s+)")


# --- pipeline stages ---------------------------------------------------------

def strip_tashkil(text: str) -> str:
    """Remove harakat/tanwin/shadda/sukun, superscript marks, tatweel."""
    return text.translate(str.maketrans("", "", _TASHKIL))


def unify_letters(text: str) -> str:
    """Fold letter variants onto one primary form (matching only)."""
    return text.translate(str.maketrans(_LETTER_MAP))


def unify_digits(text: str) -> str:
    """Fold Persian/Arabic-Indic digits to ASCII (matching only)."""
    return text.translate(
        str.maketrans(_PERSIAN_DIGITS + _ARABIC_DIGITS,
                      _ASCII_DIGITS + _ASCII_DIGITS)
    )


def drop_zero_width(text: str) -> str:
    """Remove ZWNJ/ZWJ/bidi controls (matching only)."""
    return text.translate(str.maketrans("", "", _ZERO_WIDTH))


def repair_keyboard_layout(text: str) -> str:
    """ISIRI 9147 query-side repair: pure-Latin tokens -> intended Persian.

    A token is repaired only when it consists solely of Latin letters,
    so mixed-script tokens, digits and punctuation pass through
    untouched.
    """
    parts = _TOKEN_SPLIT.split(text)
    out = []
    for part in parts:
        if part.isascii() and part.isalpha():
            out.append("".join(_ISIRI_9147.get(ch.lower(), ch) for ch in part))
        else:
            out.append(part)
    return "".join(out)


def normalize_for_matching(text: str) -> str:
    """Full matching pipeline (rule 3: matching-only)."""
    out = unicodedata.normalize("NFC", text)
    out = drop_zero_width(out)
    out = strip_tashkil(out)
    out = unify_letters(out)
    out = unify_digits(out)
    return " ".join(out.split())


def keyboard_candidates(text: str) -> tuple[str, ...]:
    """Query-side candidates: plain normalized form + keyboard-repaired form.

    Used by retrieval to answer a query typed with the wrong keyboard
    layout active; deduplicates when both forms agree.
    """
    plain = normalize_for_matching(text)
    repaired = normalize_for_matching(repair_keyboard_layout(text))
    if repaired == plain:
        return (plain,)
    return (plain, repaired)
