#!/usr/bin/env bash
# Jurista CI entry point — the ONLY place CI logic lives.
#
# .github/workflows/ci.yml is deliberately a thin, byte-stable wrapper that
# just runs this script: all lint/test steps belong here so they can evolve
# through ordinary PRs. (The automation GitHub App cannot modify workflow
# files without the owner-only Workflows scope; see issue #8.)
#
# Usage: bash ci/run.sh   (works from any cwd)
set -euo pipefail
cd "$(dirname "$0")/.."

# Failure visibility: tee the whole run into a log and, on failure, surface
# the tail as a SINGLE-LINE check-run annotation (##[error]; multiline
# annotation messages get truncated by the API, so newlines become '~').
# Success changes nothing visible.
LOG="${CI_RUN_LOG:-/tmp/jurista-ci.log}"
exec > >(tee "$LOG") 2>&1
trap 'rc=$?; if [ $rc -ne 0 ]; then printf "##[error]ci/run.sh exit %s | %s\n" "$rc" "$(tail -n 30 "$LOG" | tr "\n" "~" | cut -c1-3500)"; fi' EXIT

echo "==> Python $(python3 --version)"

echo "==> Installing declared dependencies (pyproject [dev] extras)"
python3 -m pip install --quiet --disable-pip-version-check \
  './backend[dev]' './ingestion[dev]'

echo "==> workflow mirror in sync (.github/workflows/ci.yml == ci/github-workflow.yml)"
diff -q .github/workflows/ci.yml ci/github-workflow.yml

echo "==> ruff (backend)"
(cd backend && python3 -m ruff check .)

echo "==> ruff (ingestion)"
(cd ingestion && python3 -m ruff check .)

echo "==> backend tests"
(cd backend && python3 -m pytest tests -q)

echo "==> ingestion tests"
(cd ingestion && python3 -m pytest tests -q)

echo "==> golden eval (harness v0.1, issue #8)"
(cd backend && python3 -m jurista.evals.run_eval --golden evals/golden.yaml >/dev/null)

echo "==> app build (next build, issue #13)"
node --version
npm --version
(cd app && npm install --no-audit --no-fund && npm run build)

echo "==> OK: lint clean, all tests passing, golden eval green, app build green"
