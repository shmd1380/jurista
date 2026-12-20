"""CLI: run the golden eval and enforce the v0.1 acceptance gates.

Usage (from backend/):  python3 -m jurista.evals.run_eval --golden evals/golden.yaml

The source under test must be registered in sources/registry.yaml (rule 5)
and the fixture's checksum must match the registry's pin (§15 risk 6); the
default registry path is derived from the golden file's repo layout and can
be overridden with --registry.

Exit codes: 0 = all gates pass; 1 = a gate failed; 2 = usage/loader error
(including an unregistered source or checksum mismatch).
The JSON report is printed to stdout (deterministic; no timestamps).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jurista.evals.harness import evaluate, load_fixture, load_golden
from jurista.evals.registry import Registry, load_registry

__all__ = ["main"]


def _registry_path_for(golden_path: Path) -> Path:
    """Repo-root sources/registry.yaml, anchored on the golden file's layout.

    golden.yaml lives at <root>/backend/evals/golden.yaml, so parents[2] is
    the repo root whether the code runs from the tree or from site-packages
    (data files stay in the checkout; ci/run.sh runs from backend/).
    """
    return golden_path.parents[2] / "sources" / "registry.yaml"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Jurista golden-set evaluation (v0.1)")
    parser.add_argument(
        "--golden",
        default="evals/golden.yaml",
        help="path to golden.yaml (fixture path inside is resolved relative to it)",
    )
    parser.add_argument(
        "--registry",
        default=None,
        help="path to sources/registry.yaml (default: repo root derived from --golden)",
    )
    parser.add_argument("--out", default="-", help="report path ('-' = stdout)")
    args = parser.parse_args(argv)

    golden_path = Path(args.golden).resolve()
    golden = load_golden(golden_path)
    if args.registry:
        registry_path = Path(args.registry).resolve()
    else:
        registry_path = _registry_path_for(golden_path)
    registry: Registry
    try:
        registry = load_registry(registry_path)
    except (OSError, TypeError, ValueError) as error:
        print(f"EVAL FAILED: registry load error ({registry_path}): {error}", file=sys.stderr)
        return 2
    if golden.source_id not in registry.source_ids:
        print(
            f"EVAL FAILED: source {golden.source_id} is not registered in "
            f"{registry_path} (rule 5: nothing is evaluated before registration)",
            file=sys.stderr,
        )
        return 2

    fixture_path = golden_path.parent / golden.fixture_path
    fixture = load_fixture(fixture_path)
    registry_pin = registry.checksum_of(golden.source_id)
    if registry_pin is not None and fixture.corpus_sha256 != registry_pin:
        print(
            f"EVAL FAILED: fixture corpus checksum {fixture.corpus_sha256} does not match "
            f"the registry pin {registry_pin} for {golden.source_id} (§15 risk 6)",
            file=sys.stderr,
        )
        return 2
    report = evaluate(golden, fixture, registry=registry)

    payload = report.to_json()
    if args.out == "-":
        print(payload)
    else:
        Path(args.out).write_text(payload + "\n", encoding="utf-8")

    summary = report.totals
    print(
        "eval: pairs={pairs} hits={hits} hit_rate={hit_rate} "
        "gate_passes={gate_passes} negatives_blocked={negatives_blocked}/{negative_cases}".format(
            **summary
        ),
        file=sys.stderr,
    )
    if not report.gates["pass"]:
        failed = []
        if not report.gates["gate_ok"]:
            failed.append(
                f"gate pass-rate {report.gates['gate_pass_rate']} < required "
                f"{report.gates['gate_pass_rate_required']} (rule 4 is absolute)"
            )
        if not report.gates["negative_controls_blocked"]:
            failed.append("negative gate cases not all blocked")
        for tier in report.gates["hit_rate_regression"]:
            out = report.tiers[tier]
            failed.append(
                f"hit-rate regression on {tier}: {out['hit_rate']} < baseline {out['baseline']}"
            )
        print("EVAL FAILED: " + "; ".join(failed), file=sys.stderr)
        return 1
    print("EVAL OK: gate pass-rate 1.0, negatives blocked, no hit-rate regression", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
