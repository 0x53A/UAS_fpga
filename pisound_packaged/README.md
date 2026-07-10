# PiSound Vivado Package

This folder contains the generated, Vivado-ready build inputs for the PiSound
FPGA project. It is intended to sit next to the full source tree:

```text
fpga/
├── pisound/
└── pisound_packaged/
```

No bitstream is included. The generated Verilog and XDC files are text build
inputs only.

## Hardware

- Board: Digilent Nexys A7 100T
- FPGA part: `xc7a100tcsg324-1`
- Audio interface: PiSound HAT wired to PMOD JA as documented in `PINOUT.md`

## Build With Stock Vivado

Run this from `pisound_packaged/`:

```sh
vivado -mode batch -source vivado/build.tcl
```

Expected outputs are generated locally by Vivado:

- `vivado_out/top.bit`
- `vivado_out/timing.rpt`
- `vivado_out/utilization.rpt`

The build script reads:

- `gen/top.v`: generated top-level Verilog
- `gen/onepole.v`: GHDL-generated Verilog for `pisound/fpga/modules/onepole.vhd`
- `gen/volume_detection.v`: GHDL-generated Verilog for `pisound/fpga/modules/volume_detection.vhd`
- `gen/top.xdc`: generated pin constraints
- `gen/timing.xdc`: supplemental Vivado timing constraint for the 100 MHz board clock

`gen/top.xdc` also contains the generated constraint for the internally divided
CPU clock. The PiSound `bclk` and `lrclk` inputs are synchronized and sampled in
the `clk100` domain by the I2S receiver, so they are not declared as separate
Vivado clocks.

## Optional Simulation

Run the I2S receiver Vivado/xsim smoke test from `pisound_packaged/`:

```sh
vivado -mode batch -source sim/run_vivado_sim.tcl
```

## Regenerating These Files

From `pisound/`, the normal project flow regenerates the top-level artifacts:

```sh
./build.sh
```

The simulation helper Verilog files come from:

```sh
cd fpga
python3 experiments/gen_verilog.py
```
