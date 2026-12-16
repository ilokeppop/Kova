#!/usr/bin/env sh
# Build and install Kova from the repository root using Cargo.
set -eu
if ! command -v cargo >/dev/null 2>&1; then
  echo "Cargo was not found. Install Rust with https://rustup.rs/ and try again." >&2
  exit 1
fi
cargo install --path "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)" --locked --force
printf '\nInstalled Kova. Try: kova --version\n'
