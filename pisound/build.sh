#!/usr/bin/env bash
# Full build of the app (fpga/top.py): Rust firmware -> hex, GHDL netlists
# the VHDL one-pole, Amaranth builds the rest into fpga/build/top.bit.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Enter the flake dev shell if the toolchain isn't already on PATH.
if ! command -v nextpnr-xilinx >/dev/null 2>&1; then
  exec nix develop "$DIR/.." --command "$DIR/$(basename "${BASH_SOURCE[0]}")" "$@"
fi

mkdir -p fpga/build

echo ">> register bindings (gen_patch.py -> firmware/src/regs.rs)"
(cd fpga && python3 gen_patch.py)

echo ">> firmware (cargo -> firmware.hex)"
./firmware/build.sh

echo ">> GHDL netlist fpga/modules/onepole.vhd -> fpga/build/onepole.v"
ghdl synth --std=08 --out=verilog fpga/modules/onepole.vhd -e onepole > fpga/build/onepole.v

echo ">> GHDL netlist fpga/modules/volume_detection.vhd -> fpga/build/volume_detection.v"
ghdl synth --std=08 --out=verilog fpga/modules/volume_detection.vhd -e volume_detection > fpga/build/volume_detection.v

echo ">> Amaranth fpga/top.py -> fpga/build/top.bit"
(cd fpga && python3 top.py)

echo ">> Done: $DIR/fpga/build/top.bit"
echo ">> Program with: ./flash.sh"
