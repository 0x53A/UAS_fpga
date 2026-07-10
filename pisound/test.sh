#!/usr/bin/env bash
# Fast project test runner: generated bindings, firmware build, behavioral
# simulations, and self-contained VHDL testbenches.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Enter the flake dev shell if the Python HDL stack is not already on PATH.
if ! python3 -c 'import amaranth' >/dev/null 2>&1; then
  if [[ "${PISOUND_NO_NIX:-0}" != 1 ]] && command -v nix >/dev/null 2>&1; then
    exec nix develop "$DIR/.." --command env PISOUND_NO_NIX=1 "$DIR/test.sh" "$@"
  fi
  echo "error: python3 cannot import amaranth; enter the dev shell or install dependencies" >&2
  exit 1
fi

mkdir -p fpga/build/test

echo ">> register bindings (gen_patch.py -> firmware/src/regs.rs)"
(cd fpga && python3 gen_patch.py)

echo ">> firmware (cargo -> firmware.hex)"
./firmware/build.sh

echo ">> Amaranth/Python simulations"
(
  cd fpga/build/test
  for test in ../../tests/test_*.py; do
    echo "   python3 ${test#../../}"
    python3 "$test"
  done
)

if command -v ghdl >/dev/null 2>&1; then
  echo ">> VHDL simulations (GHDL)"
  (
    cd fpga/build/test

    ghdl -a --std=08 ../../modules/onepole.vhd ../../tests/tb_onepole.vhd
    ghdl -e --std=08 tb_onepole
    ghdl -r --std=08 tb_onepole

    ghdl -a --std=08 ../../modules/volume_detection.vhd ../../tests/tb_volume_detection.vhd
    ghdl -e --std=08 tb_volume_detection
    ghdl -r --std=08 tb_volume_detection
  )
else
  echo ">> VHDL simulations skipped (ghdl not found)"
fi

echo ">> All tests passed"
