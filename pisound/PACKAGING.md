# Packaging for submission (sketch)

Goal: a self-contained archive that a grader can build with **stock Vivado**
(the vendor default toolchain), without Amaranth, nix, or the openXC7 flow
installed. The Amaranth sources are included for reading/reproducibility, but
the build entry point is the *generated* Verilog + XDC, which we freeze into
the package as first-class sources.

This is a sketch — nothing here is done yet.

## What Vivado needs (and what we already have)

Our normal flow (`./build.sh`: cargo → GHDL → `python3 top.py` → yosys →
nextpnr-xilinx → prjxray) already produces the two files Vivado needs, in
`fpga/build/`:

| Artifact | Role | Vivado-ready? |
|---|---|---|
| `fpga/build/top.v` | full flattened design, Verilog emitted by Amaranth/Yosys | yes — plain Verilog-2001, escaped identifiers are legal |
| `fpga/build/top.xdc` | pin LOCs + IOSTANDARDs | yes, **but has no clock constraint** (see caveats) |
| `fpga/build/i2s_slave.v`, `fpga/build/sine_gen.v` | per-module Verilog from `gen_verilog.py`, for simulation | yes (already used by `run_vivado_sim.tcl` today) |

So packaging is mostly: freeze these out of `fpga/build/` (which is otherwise a
throwaway directory), add a supplemental XDC and a Vivado build script, and
zip it with docs.

## Proposed archive layout

```
pisound-submission/
├── README.md                 # what it is, how to build, expected result
├── PINOUT.md                 # PiSound HAT ↔ Pmod wiring (copied as-is)
├── src/                      # Amaranth/VHDL/Rust sources, for reference
│   ├── top.py                # top-level; regenerates gen/top.v + top.xdc
│   ├── *.py                  # modules, matrix, SoC, resources, tests
│   ├── onepole.vhd
│   └── firmware/             # Rust firmware (built hex is baked into top.v)
├── gen/                      # FROZEN generated artifacts — the Vivado inputs
│   ├── top.v
│   ├── top.xdc               # as emitted by Amaranth ("do not edit")
│   ├── timing.xdc            # hand-written supplement: create_clock (see below)
│   ├── i2s_slave.v
│   └── sine_gen.v
├── sim/
│   ├── tb_i2s_slave.vhd      # VHDL testbench (runs in xsim as-is)
│   ├── tb_onepole.vhd
│   └── run_vivado_sim.tcl    # paths adjusted to gen/
├── vivado/
│   └── build.tcl             # non-project mode build script (see below)
└── prebuilt/
    └── top.bit               # bitstream from our openXC7 flow, for reference
```

Points of the layout:

- `gen/` is committed/zipped **content**, not a build output. The grader never
  runs Python or cargo. A note in the README states these files are generated
  and how to regenerate them (`./build.sh`, `python3 src/fpga/experiments/gen_verilog.py`) for
  anyone who has the toolchain.
- `prebuilt/top.bit` documents that the design is hardware-validated with our
  flow; the Vivado-built bitstream will differ byte-for-byte, which is fine.

## Vivado build script sketch (`vivado/build.tcl`)

Non-project ("batch") mode keeps it to one file and no `.xpr` clutter:

```tcl
# vivado -mode batch -source vivado/build.tcl   (run from archive root)
read_verilog gen/top.v
read_xdc gen/top.xdc
read_xdc gen/timing.xdc
synth_design -top top -part xc7a100tcsg324-1
opt_design
place_design
route_design
report_timing_summary -file vivado_out/timing.rpt
write_bitstream -force vivado_out/top.bit
```

Programming: Vivado Hardware Manager, or `openFPGALoader -b nexys_a7_100 vivado_out/top.bit`.

## Caveats / things to actually do when packaging

1. **Clock constraints.** The Amaranth-emitted `top.xdc` contains only LOC and
   IOSTANDARD properties — no `create_clock`. Our nextpnr flow papers over
   this with `--freq` plus the `extra_xdc` hook, but Vivado would treat the
   design as unconstrained and timing would be vacuous. Add a supplemental
   `gen/timing.xdc` (XDC files are additive, so the generated file stays
   untouched):

   ```tcl
   create_clock -period 10.000 -name clk100 [get_ports clk100_0__io]
   create_clock -period 50.000 -name clk_cpu [get_nets soc.clk_cpu]
   ```

   Note `bclk`/`lrclk` from the PiSound are sampled in the `clk100` domain
   (synchronized in `i2s.py`), so no further clocks need declaring; say so in
   the README before a grader asks.

2. **Freeze, don't symlink.** Copy artifacts out of `fpga/build/` at packaging
   time; `fpga/build/` also contains flow-specific junk (`top.fasm`, `top.frames`,
   `top_routed.json`, `build_top.sh`) that must *not* ship as build inputs —
   at most mention the alternative flow in the README.

3. **Verify once with real Vivado.** Before submission, run `vivado -mode
   batch -source vivado/build.tcl` and the xsim testbench on a machine with
   Vivado (not available in this nix shell) and check: no synthesis errors,
   timing met at 100 MHz, and ideally the resulting bitstream audio-tested on
   the board.

4. **Adjust `run_vivado_sim.tcl` paths** from `build/…` to `gen/…` when
   copying it into `sim/`.

5. **VHDL in the frozen netlist.** `gen/top.v` contains the one-pole as a
   GHDL-generated Verilog netlist. That builds fine in Vivado, but since
   Vivado reads VHDL natively, the README should point at `src/onepole.vhd`
   as the readable source (or the packaging step could swap the netlist for
   `read_vhdl src/onepole.vhd` — nicer for grading, needs a test).

6. **Same pattern generalizes** to `softcore_pico/` if the submission scope
   grows.

## Packaging steps (when we do it)

1. Regenerate everything fresh: `./build.sh`, `python3 experiments/gen_verilog.py` (from `fpga/`).
2. Copy sources/artifacts into the layout above (a small `make package` or
   shell script in `scripts/` would make this reproducible).
3. Write `vivado/build.tcl`, `gen/timing.xdc`, submission `README.md`.
4. Vivado smoke test (build + sim) on a machine that has it.
5. `zip -r pisound-submission.zip pisound-submission/`.
