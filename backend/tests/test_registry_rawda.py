"""Registry contract tests for the classical-fiqh layer (ticket #23, D-19).

The Rawdha al-Bahiyya (Sharh al-Lum'a) is the first L8 source. These tests
mirror test_registry.py's contract for it: §4.3 mandatory metadata, the
checksum pin against the canonical text on disk, the O-2 license guard,
and the cross-file consistency between the registry entry and the fixture's
own structure record (rawda-tahara-wudu-structure.yaml).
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
SOURCE_ID = "fiqh.shahid-thani.rawda-bahiyya"
STRUCTURE_PATH = BACKEND_ROOT / "evals" / "corpus" / "rawda-tahara-wudu-structure.yaml"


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


def test_layer_L8_declared_in_registry_yaml() -> None:
    """D-19: the classical-fiqh layer is declared where the loader reads it."""
    doc = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    layers = {layer["id"]: layer for layer in doc["layers"]}
    assert layers["L8"]["slug"] == "classical_fiqh"
    assert layers["L8"]["citation_scheme"] == "work:volume:page | work:kitab:bab"


def test_rawdha_is_registered(registry: Registry) -> None:
    assert SOURCE_ID in registry.source_ids


def test_entry_layer_and_status(entry) -> None:
    # L8 = classical fiqh (D-19); registration precedes ingestion.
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


def test_author_death_discrepancy_is_carried_verbatim(entry) -> None:
    """965 (most sources) vs ٩٦٦ (digitization catalog) — recorded, not resolved."""
    death = entry.author_death_h
    assert "965" in death
    assert "٩٦٦" in death


def test_checksum_pins_canonical_text_on_disk(entry) -> None:
    assert len(entry.files) == 1
    canonical = REPO_ROOT / entry.files[0]["path"]
    digest = hashlib.sha256(canonical.read_bytes()).hexdigest()
    assert f"sha256:{digest}" == entry.checksum
    # Single-copy discipline: the registered text IS the eval fixture corpus.
    fixture_copy = BACKEND_ROOT / "evals" / "corpus" / "rawda-tahara-wudu-canonical.txt"
    assert canonical.read_bytes() == fixture_copy.read_bytes()


def test_o2_license_guard(entry) -> None:
    """O-2 status must stay explicit until the owner's license review lands.

    When the review resolves O-2, this entry's license string and this test
    change in the same, review-visible commit — never silently.
    """
    license_text = entry.provenance["license"]
    assert "UNVERIFIED" in license_text
    assert "O-2" in license_text
    assert "NOT approved for full-text ingestion" in license_text


def test_fixture_structure_tracks_the_registry(entry, structure) -> None:
    source = structure["source"]
    assert source["source_id"] == SOURCE_ID == entry.source_id
    assert source["canonical_text_sha256"] == entry.checksum
    assert source["edition"]["print_pin"] == entry.edition["print_pin"]
    # the fixture records its own digitization-anomaly exclusion honestly
    assert source["excluded_pages"] == [319]
    assert source["unit_count"] == 11
    babs = structure["structure"]["babs"]
    assert [bab["locator"] for bab in babs] == [
        "bab-al-wudu-mawjibat",
        "bab-wajibat-al-wudu",
        "bab-kayfiyyat-al-wudu",
        "bab-afal-al-wudu",
        "bab-sunan-al-wudu",
    ]
    ranges = [(bab["first_unit"], bab["last_unit"], bab["count"]) for bab in babs]
    assert ranges == [(1, 2, 2), (3, 5, 3), (6, 7, 2), (8, 9, 2), (10, 11, 2)]


def test_matn_cross_check_recorded(entry) -> None:
    """The provenance records the Lum'a cross-check behind the matn phrases."""
    rule = entry.provenance["extraction_rule"]
    assert "Lum'a" in rule
    assert "10034" in rule
