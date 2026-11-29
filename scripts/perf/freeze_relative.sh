#!/bin/bash
# Freeze a Lab and headless F0 binary from a prepared checkout.
set -euo pipefail
if [[ $# != 2 ]]; then echo "usage: $0 SOURCE_CHECKOUT NEW_OUTPUT_DIR" >&2; exit 2; fi
cd "$1"
out="$2"
mkdir "$out"
out=$(cd "$out" && pwd)
. scripts/pinned-toolchain.sh
export PATH="$(dirname "$RUSTC"):$PATH" CARGO_TARGET_DIR="$HOME/.cache/rustui-target"
export CARGO_PROFILE_RELEASE_DEBUG=line-tables-only CARGO_PROFILE_RELEASE_STRIP=none
git rev-parse HEAD > "$out/revision"
pinned_rustc --version > "$out/compiler"
harness_files=(apps/rustui-lab/src/g0{.rs,/cpu.rs} apps/rustui-lab/benches/relative_f0.rs scripts/perf/relative_cpu.py)
shasum -a 256 "${harness_files[@]}" > "$out/harness.sha256"
for target in lab f0; do
    if [[ $target == lab ]]; then
        command=(build -p rustui-lab --bin rustui-lab)
    else
        command=(test -p rustui-lab --bench relative_f0 --no-run)
    fi
    pinned_cargo "${command[@]}" --release --locked --offline --message-format=json-render-diagnostics > "$out/$target.build"
    python3 - "$target" "$out" <<'PY'
import json, shutil, sys
from pathlib import Path
target, folder = sys.argv[1], Path(sys.argv[2])
records = (json.loads(line) for line in (folder / (target + ".build")).open())
exe, = [row["executable"] for row in records if row.get("executable") and
        row["target"]["name"] == {"lab":"rustui-lab","f0":"relative_f0"}[target]]
dest = folder / target
shutil.copyfile(exe, dest)
dest.chmod(0o555)
PY
done
shasum -a 256 -c "$out/harness.sha256"
(cd "$out" && shasum -a 256 lab f0 > binaries.sha256)
