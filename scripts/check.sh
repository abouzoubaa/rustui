#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repository_root"
if [[ $# -eq 1 && "$1" == "--perf" ]]; then
  exec python3 scripts/perf/timing_budgets.py
fi
. "$repository_root/scripts/pinned-toolchain.sh"
# Cargo subcommands must resolve beside the pinned compiler, not Homebrew.
export PATH="$(dirname "$RUSTC"):$PATH"
"$RUSTC" -vV | head -1 || true

pinned_cargo fmt --check -p rustui -p rustui-core -p rustui-i18n -p rustui-lab -p rustui-macros -p rustui-playground -p rustui-rgpe
pinned_cargo check --workspace --all-targets --locked --offline
pinned_cargo clippy --workspace --all-targets --locked --offline -- -D warnings
pinned_cargo test --workspace --lib --locked --offline

# Isolate the diagnostic allocator and each scripted workload from the normal test suite.
budget_fixture="$(mktemp -d "${TMPDIR:-/tmp}/rustui-work-budgets.XXXXXXXX")"
trap 'rm -rf "$budget_fixture"' EXIT
python3 scripts/stage_work_budget_fixture.py "$budget_fixture"
(
  export CARGO_TARGET_DIR="$(python3 -c 'import os; print(os.path.abspath(os.environ.get("CARGO_TARGET_DIR", "target/headstart")))')"
  cd "$budget_fixture"
  pinned_cargo --config "source.vendored-sources.directory='$budget_fixture/budget-vendor'" test -p rustui-lab --lib --features p2-counters --no-run --locked --offline --message-format=json-render-diagnostics
) | python3 scripts/check_work_budgets.py --cargo-artifacts
