"""Registry + cross-edition agreement tests for the Majma' al-Fikr al-Islami
cross-check edition of al-Rawdha (ticket #25).

The Majma' rendering (ghbook book 6725, الطبعة الحديثة) is the SECOND
independent edition of the same work registered by ticket #23
(fiqh.shahid-thani.rawda-bahiyya). Its wudu-fasl cross-check fixture exists
to evidence the first fixture's digitization fidelity — the owner's "greater
certainty" directive (2026-12-21): compare the ablution chapter across both
sites. The backend tests here mirror test_registry_rawda.py's §4.3 contract
for the new entry and pin the deterministic cross-edition agreement numbers;
the parse-through-the-sharh-parser tests live in ingestion/tests/
test_majma_crosscheck.py.
"""

from __future__ import annotations

import difflib
import hashlib
import re
from pathlib import Path

import pytest
import yaml

from jurista.evals.registry import Registry, load_registry

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"
BACKEND_ROOT = REPO_ROOT / "backend"
CORPUS_DIR = BACKEND_ROOT / "evals" / "corpus"
SOURCE_ID = "fiqh.shahid-thani.rawda-bahiyya.majma-1424"
BASE_SOURCE_ID = "fiqh.shahid-thani.rawda-bahiyya"
STRUCTURE_PATH = CORPUS_DIR / "rawda-wudu-majma-crosscheck-structure.yaml"
ESHIA_CANONICAL = CORPUS_DIR / "rawda-tahara-wudu-canonical.txt"
MAJMA_CANONICAL = CORPUS_DIR / "rawda-wudu-majma-crosscheck-canonical.txt"

# Pinned agreement numbers. Deterministic: both canonical inputs are
# sha-pinned and the normalizer below is a pure function. Recompute (scripts/
# crosscheck_ratio) if either fixture changes — such a change must move the
# registry checksums and these pins in the same review-visible commit.
PINNED_RATIO = 0.863507
RATIO_FLOOR = 0.80
PINNED_LONGEST_RUN = 144
LONGEST_RUN_FLOOR = 100

HARAKAT = re.compile(r"[\u064B-\u065F\u0670\u0610-\u061A\u06D6-\u06ED\u0640]")


def _norm_tokens(path: Path) -> list[str]:
    """Normalization for agreement evidence ONLY — never flows into display
    strings (rule 3). Strips harakat/tatweel, unifies Arabic vs Persian letter
    forms and digit systems, keeps letters/digits only."""
    bodies = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 2)
        bodies.append(parts[2] if len(parts) == 3 else line)
    text = " ".join(bodies)
    text = HARAKAT.sub("", text)
    text = re.sub("[أإآٱ]", "ا", text)
    text = text.replace("\u064A", "\u06CC")  # ي -> ی
    text = text.replace("\u0643", "\u06A9")  # ك -> ک
    text = text.replace("ة", "ه").replace("ى", "ی").replace("ؤ", "و").replace("ئ", "ی")
    for i in range(10):
        text = text.replace(chr(0x0660 + i), str(i)).replace(chr(0x06F0 + i), str(i))
    text = re.sub(r"[^\dA-Za-z\u0621-\u064A\u0671-\u06D3\u06CC\u06A9\s]", " ", text)
    return [t for t in text.split() if t]


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(REGISTRY_PATH)


@pytest.fixture(scope="module")
def structure() -> dict:
    return yaml.safe_load(STRUCTURE_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def entry(registry: Registry):
    for source in registry.sources:
        if source.source_id == SOURCE_ID:
            return source
    raise AssertionError(f"{SOURCE_ID} is not registered")


def test_majma_edition_is_registered(registry: Registry) -> None:
    assert SOURCE_ID in registry.source_ids
    # it is a second edition of the SAME registered work
    assert BASE_SOURCE_ID in registry.source_ids


def test_entry_layer_and_status(entry) -> None:
    assert entry.layer == "L8"
    assert entry.status == "registered"


def test_entry_carries_full_contract(entry) -> None:
    assert any(value.strip() for value in entry.title.values())
    assert entry.author_death_h.strip()
    for key in ("publisher", "year", "hadith_numbering"):
        assert str(entry.edition.get(key, "")).strip(), f"edition.{key} missing"
    for key in ("digitized_from", "license"):
        assert str(entry.provenance.get(key, "")).strip(), f"provenance.{key} missing"
    assert entry.provenance.get("page_urls"), "digitization source URLs missing"
    assert len(entry.provenance["page_urls"]) == 7


def test_author_death_discrepancy_is_carried_verbatim(entry) -> None:
    """965 (most biographical sources) vs ٩٦٦/966 (both digitization catalogs)."""
    death = entry.author_death_h
    assert "965" in death
    assert "٩٦٦" in death
    assert "966" in death


def test_distinct_print_pin_from_the_base_edition(entry, registry: Registry) -> None:
    base = next(s for s in registry.sources if s.source_id == BASE_SOURCE_ID)
    assert entry.edition["print_pin"] != base.edition["print_pin"]
    assert "مجمع الفکر الاسلامی" in entry.edition["print_pin"]
    assert "كلانتر" not in entry.edition["print_pin"]


def test_checksum_pins_canonical_text_on_disk(entry) -> None:
    assert len(entry.files) == 1
    canonical = REPO_ROOT / entry.files[0]["path"]
    digest = hashlib.sha256(canonical.read_bytes()).hexdigest()
    assert f"sha256:{digest}" == entry.checksum
    assert canonical == MAJMA_CANONICAL


def test_o2_license_guard(entry) -> None:
    """O-2 status must stay explicit until the owner's license review lands.

    The owner's publisher-permission report is recorded verbatim, but the
    formal review resolves O-2 in a review-visible commit — never silently.
    """
    license_text = entry.provenance["license"]
    assert "UNVERIFIED" in license_text
    assert "O-2" in license_text
    assert "NOT approved for full-text ingestion" in license_text


def test_publisher_permission_report_is_recorded(entry) -> None:
    """The owner's report stays in the license string (verbatim record)."""
    license_text = entry.provenance["license"]
    assert "Majma' al-Fikr al-Islami" in license_text
    assert "Qa'emiyeh Book Market" in license_text


def test_fixture_structure_tracks_the_registry(entry, structure) -> None:
    source = structure["source"]
    assert source["source_id"] == SOURCE_ID == entry.source_id
    assert source["canonical_text_sha256"] == entry.checksum
    assert source["edition"]["print_pin"] == entry.edition["print_pin"]
    assert source["crosscheck_of"] == BASE_SOURCE_ID
    assert source["unit_count"] == 7
    babs = structure["structure"]["babs"]
    assert [bab["locator"] for bab in babs] == [
        "fasl-al-wudu",
        "bab-wajibat-al-wudu",
        "bab-sunan-al-wudu",
    ]
    ranges = [(bab["first_unit"], bab["last_unit"], bab["count"]) for bab in babs]
    assert ranges == [(1, 1, 1), (2, 4, 3), (5, 7, 3)]
    pages = [pg for bab in babs for _u, pg in sorted(bab["unit_pages"].items())]
    assert pages == ["75", "76", "77", "78", "79", "80", "81"]


def test_trims_are_recorded(structure) -> None:
    trimmed = "\n".join(structure["source"]["trimmed"])
    assert "p75" in trimmed and "المطهّرات" in trimmed
    assert "p81" in trimmed and "الشک" in trimmed


# --- cross-edition agreement (the ticket's evidence core) -------------------------


def _tokens(path: Path) -> list[str]:
    return _norm_tokens(path)


def test_cross_edition_agreement_ratio_pinned() -> None:
    """Two independent تحقیق editions of the same sharh over the overlapping
    wudu span: the normalized token-sequence similarity is pinned."""
    sm = difflib.SequenceMatcher(None, _tokens(ESHIA_CANONICAL), _tokens(MAJMA_CANONICAL), autojunk=False)
    ratio = sm.ratio()
    assert round(ratio, 6) == PINNED_RATIO
    assert ratio >= RATIO_FLOOR


def test_cross_edition_longest_shared_run_pinned() -> None:
    """The longest verbatim shared token run (the wudu-order discussion)."""
    sm = difflib.SequenceMatcher(None, _tokens(ESHIA_CANONICAL), _tokens(MAJMA_CANONICAL), autojunk=False)
    longest = max(sm.get_matching_blocks(), key=lambda m: m.size).size
    assert longest == PINNED_LONGEST_RUN
    assert longest >= LONGEST_RUN_FLOOR


def test_normalizer_self_agreement_is_perfect() -> None:
    """Sanity: identical inputs must agree perfectly under the normalizer."""
    sm = difflib.SequenceMatcher(None, _tokens(ESHIA_CANONICAL), _tokens(ESHIA_CANONICAL), autojunk=False)
    assert sm.ratio() == 1.0
