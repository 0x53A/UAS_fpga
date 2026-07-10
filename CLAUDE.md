# UAS FPGA Workspace

## Board
Nexys 4 DDR — Xilinx Artix-7 XC7A100T-1CSG324

## Toolchain
- **HDL**: Amaranth (Python, `amaranth` + `amaranth-boards`)
- **Synthesis**: yosys
- **P&R**: nextpnr-xilinx (via openXC7)
- **Bitstream**: prjxray (fasm2frames + xc7frames2bit)
- **Programming**: openFPGALoader
- **Simulation**: iverilog + gtkwave

Amaranth toolchain backend: `"Xray"` (set via `Nexys4DDRPlatform(toolchain="Xray")`)

## Structure
Each sub-project lives in its own directory:
- `blinky/` — LED blink smoke test
- `pisound/` — runtime-patchable modular synth: mixing matrix + audio modules + PicoRV32 softcore, I2S via Blokas PiSound HAT (see `pisound/CLAUDE.md`, `pisound/PINOUT.md`); also onboard PWM audio
- `scripts/` — shared toolchain helpers (e.g. yosys wrapper, `xray_platform.py`)

## Environment
Enter the dev shell with `nix develop` (or `nix-shell` / direnv).

Key env vars set by the shell:
- `NEXTPNR_XILINX_DIR` — nextpnr-xilinx install prefix
- `PRJXRAY_DB_DIR` — prjxray bitstream database
- `ARTIX7_CHIPDB` — pre-built nextpnr chipdb for Artix-7

## Toolchain gotchas
- nextpnr-xilinx's XDC parser doesn't match the escaped `name\[i]` ports Amaranth
  emits for multi-bit `Pins`, leaving them unconstrained ("PAD has no IOSTANDARD
  property"). Use one 1-bit `Subsignal` per pin instead of multi-bit buses.
- Amaranth's Xray template passes `synth_xilinx -nobram`, so BRAM is never
  inferred by default. The flow actually handles RAMB36E1 (incl. INIT data);
  use `scripts/xray_platform.py` `Nexys4DDRBramPlatform` to enable it.
- The Xray template also passes no clock constraint, so nextpnr-xilinx targets
  its default 12 MHz and never checks real timing. `Nexys4DDRBramPlatform`
  adds `--freq 100`.
- BRAM (incl. INIT data), DSP48E1, and GHDL-netlisted VHDL submodules are all
  hardware-validated (2026-07-08 demo patch; 2026-07-09 the full `pisound/`
  system incl. PiSound I2S audio I/O, guitar passthrough audible).

## Building a design
```sh
cd blinky
python3 blinky.py                        # generates build/ with Verilog, XDC, build script
cd build && sh build_top.sh              # runs yosys → nextpnr-xilinx → bitstream
openFPGALoader -b nexys_a7_100 top.bit   # program the board
```
