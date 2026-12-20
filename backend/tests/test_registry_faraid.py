"""Registry contract tests for Fara'id al-Usul (ticket #26).

The committee edition of al-Ansari's Fara'id al-Usul (Majma' al-Fikr
al-Islami, 1419ق = 1377, لجنه تحقیق تراث الشیخ الاعظم) is the first named
L5 usul source. These tests mirror test_registry.py's contract for it:
§4.3 mandatory metadata, the checksum pin against the canonical text on
disk, the O-2 license guard with the owner's verbatim publisher-permission
report, the L5 works amendment (registry + ARCHITECTURE.md §4.1 stay in
sync per the D-09 mirror rule), and the cross-file consistency between the
registry entry and the fixture's own structure record
(faraid-usul-opening-structure.yaml).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from jurista.evals.registry import Registry, load_registry

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"
BACKEND_ROOT = REPO_ROOT / "backend"
CORPUS_DIR = BACKEND_ROOT / "evals" / "corpus"
SOURCE_ID = "usul.ansari.faraid-al-usul.majma-1419"
STRUCTURE_PATH = CORPUS_DIR / "faraid-usul-opening-structure.yaml"
CANONICAL_PATH = CORPUS_DIR / "faraid-usul-opening-canonical.txt"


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


def test_layer_L5_works_name_faraid() -> None:
    """D-09 mirror rule: the L5 works list is amended in registry AND §4.1."""
    doc = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    layers = {layer["id"]: layer for layer in doc["layers"]}
    assert "Fara'id al-Usul" in layers["L5"]["works"]


def test_architecture_L5_row_names_faraid() -> None:
    arch = (REPO_ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    rows = [line for line in arch.splitlines() if "Usul (methodology)" in line]
    assert rows, "ARCHITECTURE.md §4.1 Usul row missing"
    assert "Fara'id al-Usul" in rows[0]


def test_faraid_is_registered(registry: Registry) -> None:
    assert SOURCE_ID in registry.source_ids


def test_entry_layer_and_status(entry) -> None:
    # L5 = usul al-fiqh; registration precedes ingestion.
    assert entry.layer == "L5"
    assert entry.status == "registered"


def test_entry_carries_full_contract(entry) -> None:
    assert any(value.strip() for value in entry.title.values())
    assert entry.author_death_h.strip()
    for key in ("publisher", "year", "hadith_numbering"):
        assert str(entry.edition.get(key, "")).strip(), f"edition.{key} missing"
    for key in ("digitized_from", "license"):
        assert str(entry.provenance.get(key, "")).strip(), f"provenance.{key} missing"
    assert entry.provenance.get("page_urls"), "digitization source URLs missing"
    assert len(entry.provenance["page_urls"]) == 6


def test_committee_edition_pin_recorded(entry) -> None:
    pin = entry.edition["print_pin"]
    assert "1419ق" in pin
    assert "964-5662-02-8" in pin
    assert "مجمع الفکر الاسلامی" in pin


def test_author_death_1281_carried(entry) -> None:
    assert "1281" in entry.author_death_h
    assert "1214" in entry.author_death_h


def test_checksum_pins_canonical_text_on_disk(entry) -> None:
    assert len(entry.files) == 1
    canonical = REPO_ROOT / entry.files[0]["path"]
    digest = hashlib.sha256(canonical.read_bytes()).hexdigest()
    assert f"sha256:{digest}" == entry.checksum
    assert canonical == CANONICAL_PATH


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
    assert "Qa'emiyeh Book Market" in license_text
    assert "publisher permission" in license_text


def test_fixture_structure_tracks_the_registry(entry, structure) -> None:
    source = structure["source"]
    assert source["source_id"] == SOURCE_ID == entry.source_id
    assert source["canonical_text_sha256"] == entry.checksum
    assert source["edition"]["print_pin"] == entry.edition["print_pin"]
    assert source["unit_count"] == 6
    # the print's own pagination kept verbatim: p27 heading page, p28 blank verso
    assert source["blank_pages"] == [28]
    babs = structure["structure"]["babs"]
    assert [bab["locator"] for bab in babs] == [
        "tamhid",
        "maqsad-al-awwal-fi-al-qat",
    ]
    ranges = [(bab["first_unit"], bab["last_unit"], bab["count"]) for bab in babs]
    assert ranges == [(1, 2, 2), (3, 6, 4)]
    pages = [pg for bab in babs for _u, pg in sorted(bab["unit_pages"].items())]
    assert pages == ["25", "26", "27", "28", "29", "30"]
