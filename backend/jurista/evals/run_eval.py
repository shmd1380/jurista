"""CLI: run the golden eval and enforce the v0.1 acceptance gates.

Usage (from backend/):  python3 -m jurista.evals.run_eval --golden evals/golden.yaml

Exit codes: 0 = all gates pass; 1 = a gate failed; 2 = usage/loader error.
The JSON report is printed to stdout (deterministic; no timestamps).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jurista.evals.harness import evaluate, load_fixture, load_golden

__all__ = ["main"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Jurista golden-set evaluation (v0.1)")
    parser.add_argument(
        "--golden",
        default="evals/golden.yaml",
        help="path to golden.yaml (fixture path inside is resolved relative to it)",
    )
    parser.add_argument("--out", default="-", help="report path ('-' = stdout)")
    args = parser.parse_args(argv)

    golden_path = Path(args.golden).resolve()
    golden = load_golden(golden_path)
    fixture_path = golden_path.parent / golden.fixture_path
    fixture = load_fixture(fixture_path)
    report = evaluate(golden, fixture)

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
