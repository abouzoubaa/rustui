#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repository_root"
. "$repository_root/scripts/pinned-toolchain.sh"
export RUSTC="$(rustup which --toolchain 1.98.0 rustc)"
export RUSTDOC="$(rustup which --toolchain 1.98.0 rustdoc)"
# Cargo subcommands must resolve beside the pinned compiler, not Homebrew.
export PATH="$(dirname "$RUSTC"):$PATH"
"$RUSTC" -vV | head -1 || true

pinned_cargo fmt --check -p rustui -p rustui-core -p rustui-i18n -p rustui-lab -p rustui-macros -p rustui-playground -p rustui-rgpe
pinned_cargo check --workspace --all-targets --locked --offline
pinned_cargo clippy --workspace --all-targets --locked --offline -- -D warnings
pinned_cargo test --workspace --lib --locked --offline

# Isolate the diagnostic allocator and each scripted workload from the normal test suite.
budget_sources="$repository_root/target/headstart/p3a/vendor"
python3 scripts/check_work_budgets.py --prepare-allocator-sources "$budget_sources"
pinned_cargo --config "source.vendored-sources.directory='$budget_sources'" test -p rustui-lab --lib --features p2-counters --no-run --locked --offline --message-format=json-render-diagnostics \
  | python3 scripts/check_work_budgets.py --cargo-artifacts
