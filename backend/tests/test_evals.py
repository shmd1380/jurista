"""Golden eval harness tests (issue #8 part B).

These tests run the REAL rule-4 gate and the REAL ingestion chunker over the
committed fixture corpus. They enforce the v0.1 acceptance gates so a plain
pytest run already catches corpus drift or gate violations; the CLI
(``python3 -m jurista.evals.run_eval``) re-enforces the same gates in CI.
"""

from pathlib import Path

import pytest

from jurista.evals.harness import evaluate, load_fixture, load_golden

BACKEND_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = BACKEND_ROOT / "evals" / "golden.yaml"


@pytest.fixture(scope="module")
def golden():
    return load_golden(GOLDEN_PATH)


@pytest.fixture(scope="module")
def fixture(golden):
    return load_fixture(GOLDEN_PATH.parent / golden.fixture_path)


def test_fixture_integrity(fixture) -> None:
    assert fixture.masalah_count == 95
    assert fixture.corpus_sha256.startswith("sha256:")
    assert len(fixture.citable_text) == fixture.masalah_count
    assert all(text.strip() for text in fixture.citable_text.values())


def test_golden_set_shape(golden) -> None:
    assert 10 <= len(golden.pairs) <= 20  # ticket #8: 10-20 hand-verified pairs
    assert {pair.tier for pair in golden.pairs} == set(golden.tiers)
    assert len(golden.negatives) >= 3


def test_golden_tier_counts(golden) -> None:
    counts: dict[str, int] = {}
    for pair in golden.pairs:
        counts[pair.tier] = counts.get(pair.tier, 0) + 1
    assert counts == {"exact_quote": 5, "concept": 6, "adversarial": 4}


def test_every_pair_locator_resolves(fixture, golden) -> None:
    for pair in golden.pairs:
        for locator in pair.expect_locators:
            assert locator in fixture.citable_text, f"{pair.id}: unresolvable locator {locator}"
            assert fixture.citable_text[locator].strip(), f"{pair.id}: empty chunk for {locator}"


def test_gate_passes_all_golden_citations(fixture, golden) -> None:
    """Rule 4 is absolute: every golden citation must clear the real gate."""
    report = evaluate(golden, fixture)
    assert report.gates["gate_ok"], report.gates
    assert report.gates["gate_pass_rate"] == 1.0


def test_negative_gate_cases_blocked(fixture, golden) -> None:
    report = evaluate(golden, fixture)
    assert report.gates["negative_controls_blocked"]
    blocked_ids = {n["id"] for n in report.negatives if n["blocked"]}
    assert blocked_ids == {case.id for case in golden.negatives}


def test_report_is_deterministic(fixture, golden) -> None:
    """Same inputs -> byte-identical report (ticket #8 acceptance)."""
    first = evaluate(golden, fixture).to_json()
    second = evaluate(golden, fixture).to_json()
    assert first == second
