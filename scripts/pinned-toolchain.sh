# Source after changing to the repository root. Cargo otherwise finds rustc
# from PATH, which can differ from rustup's pinned toolchain on developer Macs.
if [ -n "${repo_root:-}" ]; then
  _pinned_root="$repo_root"
elif [ -n "${repository_root:-}" ]; then
  _pinned_root="$repository_root"
else
  _pinned_root="$(pwd)"
fi

_pinned_channel=$(sed -n 's/^[[:space:]]*channel[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$_pinned_root/rust-toolchain.toml" | sed -n '1p')
if [ -z "$_pinned_channel" ]; then
  printf '%s\n' "error: missing channel in $_pinned_root/rust-toolchain.toml" >&2
  return 1 2>/dev/null || exit 1
fi

# Validate before any build or machine-readable Cargo output. Keep the
# diagnostics on stderr so callers can still capture JSON on stdout.
_pinned_tool() {
  _pinned_path=$(rustup which "$1" --toolchain "$_pinned_channel") &&
    [ -x "$_pinned_path" ] &&
    _pinned_version=$("$_pinned_path" --version) || {
      printf 'error: cannot resolve executable %s for Rust %s\n' "$1" "$_pinned_channel" >&2
      return 1
    }
  printf '%s -> %s (%s)\n' "$1" "$_pinned_path" "$_pinned_version" >&2
  case "$_pinned_version " in
    "$1 $_pinned_channel "*) ;;
    *) printf 'error: expected %s %s, got %s\n' "$1" "$_pinned_channel" "$_pinned_version" >&2; return 1 ;;
  esac
  printf '%s\n' "$_pinned_path"
}

_pinned_setup() {
  RUSTC=$(_pinned_tool rustc) || return 1
  RUSTDOC=$(_pinned_tool rustdoc) || return 1
  CARGO=$(_pinned_tool cargo) || return 1
  _pinned_bin=${RUSTC%/*}
  case "$PATH:" in
    "$_pinned_bin:"*) ;;
    *) PATH="$_pinned_bin:$PATH" ;;
  esac
  RUSTUP_TOOLCHAIN=$_pinned_channel
  export RUSTC RUSTDOC CARGO PATH RUSTUP_TOOLCHAIN
  for _pinned_exe in "$RUSTC" "$RUSTDOC" "$CARGO"; do
    _pinned_name=${_pinned_exe##*/}
    if [ "$(command -v "$_pinned_name")" != "$_pinned_exe" ]; then
      printf 'error: %s on PATH is outside pinned directory %s\n' "$_pinned_name" "$_pinned_bin" >&2
      return 1
    fi
  done
}
_pinned_setup || { return 1 2>/dev/null || exit 1; }

pinned_rustup() {
  rustup run "$_pinned_channel" "$@"
}

pinned_cargo() {
  if [ -f "$_pinned_root/scripts/invalidate_patched_vendor_cache.py" ]; then
    python3 "$_pinned_root/scripts/invalidate_patched_vendor_cache.py" --root "$_pinned_root" -- "$@" || return $?
  fi
  "$CARGO" "$@"
}

pinned_rustc() {
  "$RUSTC" "$@"
}
