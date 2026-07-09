#!/usr/bin/env bash
# Program the built bitstream onto the Nexys 4 DDR.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Ensure the toolchain env (from the flake) is present; re-exec under it if not.
if ! command -v openFPGALoader >/dev/null 2>&1; then
  exec nix develop "$DIR/.." --command "$DIR/$(basename "${BASH_SOURCE[0]}")" "$@"
fi

BIT="${1:-fpga/build/top.bit}"

echo ">> Programming $BIT"
openFPGALoader -b nexys_a7_100 "$BIT"
