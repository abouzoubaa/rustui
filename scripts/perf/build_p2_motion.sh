#!/usr/bin/env bash
# Freeze the Lab, native input helper, AppKit control and screen observer together.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p "$1"
out="$(cd "$1" && pwd)"
. scripts/pinned-toolchain.sh
export CARGO_TARGET_DIR="$HOME/.cache/rustui-target"
export CARGO_PROFILE_RELEASE_DEBUG=line-tables-only CARGO_PROFILE_RELEASE_STRIP=none
helper="$out/libG5Native.dylib"
xcrun clang -Wall -Wextra -Werror -O2 apps/latency-ref/p2_motion_feeder.c -o "$out/p2-motion-feeder"
xcrun clang -DP2_MOTION_DRIVER -fobjc-arc -O2 -dynamiclib apps/latency-ref/native_input.m \
    -framework AppKit -framework QuartzCore -framework CoreGraphics -o "$helper"
xcrun clang -fobjc-arc -O2 apps/latency-ref/p2_appkit_motion.m "$helper" \
    -framework AppKit -framework QuartzCore -o "$out/appkit"
xcrun swiftc -O -parse-as-library -target arm64-apple-macos14.0 \
    apps/latency-ref/p2_motion_pixels.swift -o "$out/pixels"
RUSTUI_P2_BUILD_MOTION_CONTROL=1 pinned_cargo rustc --locked --offline --release -p rustui-lab --features p2-motion-diagnostics \
    --bin rustui-lab -- -C "link-arg=-Wl,-needed_library,$helper"
cp "$CARGO_TARGET_DIR/release/rustui-lab" "$out/lab"
