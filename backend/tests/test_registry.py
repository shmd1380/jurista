"""Source-registry contract tests (issue #1 — ARCHITECTURE.md §4.3).

The registry is rule 5's gate: nothing enters any index before it carries
the full §4.3 mandatory metadata with a checksum-verified canonical text.
These tests enforce the contract on the real registry file (through the
same loader the eval CLI uses), on synthetic files (validator behavior),
and pin the O-2 license guard: the vertical-slice entry must stay
explicitly UNVERIFIED until the owner's license review lands (§15 risk 2).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from jurista.evals.registry import Registry, load_registry
from jurista.evals.run_eval import main as run_eval_main

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"
BACKEND_ROOT = REPO_ROOT / "backend"
SOURCE_ID = "risalah.sistani.minhaj.1445"


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(REGISTRY_PATH)


@pytest.fixture(scope="module")
def entry(registry: Registry):
    for source in registry.sources:
        if source.source_id == SOURCE_ID:
            return source
    raise AssertionError(f"{SOURCE_ID} is not registered")


def test_vertical_slice_is_registered(registry: Registry) -> None:
    assert SOURCE_ID in registry.source_ids


def test_entry_layer_and_status(entry) -> None:
    # L6 = research evidence only (D-03); registration precedes ingestion.
    assert entry.layer == "L6"
    assert entry.status == "registered"


def test_entry_carries_full_contract(entry) -> None:
    assert any(value.strip() for value in entry.title.values())
    assert entry.author_death_h.strip()
    for key in ("publisher", "year", "hadith_numbering"):
        assert str(entry.edition.get(key, "")).strip(), f"edition.{key} missing"
    for key in ("digitized_from", "license"):
        assert str(entry.provenance.get(key, "")).strip(), f"provenance.{key} missing"
    assert entry.provenance.get("chapter_urls"), "digitization source URLs missing"


def test_checksum_pins_canonical_text_on_disk(entry) -> None:
    assert len(entry.files) == 1
    canonical = REPO_ROOT / entry.files[0]["path"]
    digest = hashlib.sha256(canonical.read_bytes()).hexdigest()
    assert f"sha256:{digest}" == entry.checksum
    # Single-copy discipline: the registered text IS the eval fixture corpus.
    fixture_copy = BACKEND_ROOT / "evals" / "corpus" / "minhaj-wudu-canonical.txt"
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


def test_golden_and_fixture_track_the_registry(registry: Registry, entry) -> None:
    golden = yaml.safe_load(
        (BACKEND_ROOT / "evals" / "golden.yaml").read_text(encoding="utf-8")
    )
    sut = golden["source_under_test"]
    assert sut["source_id"] == SOURCE_ID == entry.source_id
    referenced: set[str] = set()
    for pair in golden["pairs"]:
        referenced |= {c["source_id"] for c in pair["expect"]["citations"]}
    # Every POSITIVE pair cites registered sources only. Negative gate cases
    # are exempt by design: some deliberately cite an UNREGISTERED source to
    # prove the gate blocks it.
    assert referenced <= registry.source_ids
    structure = yaml.safe_load(
        (BACKEND_ROOT / "evals" / "corpus" / "structure.yaml").read_text(encoding="utf-8")
    )
    assert structure["source"]["canonical_text_sha256"] == entry.checksum


def test_eval_cli_runs_against_the_registry() -> None:
    """End-to-end: the eval CLI resolves the repo registry and stays green."""
    assert run_eval_main(["--golden", str(BACKEND_ROOT / "evals" / "golden.yaml")]) == 0


# --- validator behavior (synthetic registries) ------------------------------------


def _sha(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def _entry(**overrides) -> dict:
    entry: dict = {
        "source_id": "risalah.test.work.1445",
        "layer": "L6",
        "title": {"ar": "عمل اختباري"},
        "author_death_h": "living — test author",
        "edition": {"publisher": "دار الاختبار", "year": "1445", "hadith_numbering": "n/a"},
        "provenance": {"digitized_from": "example.org/test", "license": "test license string"},
        "checksum": _sha(b"test corpus\n"),
        "files": [{"path": "corpus/corpus.txt", "format": "txt"}],
        "status": "registered",
    }
    entry.update(overrides)
    return entry


def _write_registry(tmp_path: Path, entry: dict) -> Path:
    """Mirror the real layout: <root>/sources/registry.yaml, <root>/corpus/…."""
    corpus = tmp_path / "corpus" / "corpus.txt"
    corpus.parent.mkdir(parents=True)
    corpus.write_bytes(b"test corpus\n")
    doc = {
        "version": 1,
        "layers": [{"id": "L6", "slug": "modern_risalah"}],
        "entries": [entry],
    }
    sources_dir = tmp_path / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    path = sources_dir / "registry.yaml"
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def test_minimal_valid_entry_loads(tmp_path) -> None:
    registry = load_registry(_write_registry(tmp_path, _entry()))
    assert registry.source_ids == {"risalah.test.work.1445"}


def test_missing_mandatory_field_rejected(tmp_path) -> None:
    bad = _entry()
    del bad["title"]
    with pytest.raises(ValueError, match="title"):
        load_registry(_write_registry(tmp_path, bad))


def test_unknown_layer_rejected(tmp_path) -> None:
    with pytest.raises(ValueError, match="unknown layer"):
        load_registry(_write_registry(tmp_path, _entry(layer="L9")))


def test_bad_checksum_format_rejected(tmp_path) -> None:
    with pytest.raises(ValueError, match="checksum"):
        load_registry(_write_registry(tmp_path, _entry(checksum="deadbeef")))


def test_checksum_drift_rejected(tmp_path) -> None:
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_registry(_write_registry(tmp_path, _entry(checksum=_sha(b"drifted\n"))))


def test_missing_canonical_file_rejected(tmp_path) -> None:
    registry_file = _write_registry(tmp_path, _entry())
    (tmp_path / "corpus" / "corpus.txt").unlink()
    with pytest.raises(ValueError, match="not found"):
        load_registry(registry_file)


def test_duplicate_source_id_rejected(tmp_path) -> None:
    registry_file = _write_registry(tmp_path, _entry())
    doc = yaml.safe_load(registry_file.read_text(encoding="utf-8"))
    doc["entries"].append(_entry())
    registry_file.write_text(
        yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="duplicate source_id"):
        load_registry(registry_file)


def test_unknown_status_rejected(tmp_path) -> None:
    with pytest.raises(ValueError, match="status"):
        load_registry(_write_registry(tmp_path, _entry(status="approved")))


def test_multi_file_entry_rejected(tmp_path) -> None:
    """v0.1 pins one canonical text per entry (checksum scope is explicit)."""
    entry = _entry()
    entry["files"] = [
        {"path": "corpus/corpus.txt", "format": "txt"},
        {"path": "corpus/second.txt", "format": "txt"},
    ]
    registry_file = _write_registry(tmp_path, entry)
    (tmp_path / "corpus" / "second.txt").write_bytes(b"second\n")
    with pytest.raises(ValueError, match="one canonical text per entry"):
        load_registry(registry_file)
