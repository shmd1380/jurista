"""Eval harness package — golden set evaluation for the vertical slice.

Public entry point: ``python3 -m jurista.evals.run_eval --golden <path>``.
"""

from jurista.evals.harness import EvalReport, evaluate, load_fixture, load_golden

__all__ = ["EvalReport", "evaluate", "load_fixture", "load_golden"]
