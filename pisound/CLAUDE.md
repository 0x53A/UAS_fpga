# pisound — modular synth on the Nexys A7

Runtime-reconfigurable "eurorack in an FPGA": audio modules whose inputs and
outputs are patched together at runtime through an N×N mixing matrix, all
driven by a PicoRV32 softcore over UART. See the report in `../report/` for the
project framing; this file records what isn't obvious from the code alone.

## Layout

Mirrors `../softcore_pico/`: build scripts at the project root, sources split
into `firmware/` (Rust) and `fpga/` (all HDL). Inside `fpga/`: the engine and
SoC files sit flat (`common.py`, `matrix.py`, `system.py`, `soc.py`, `uart.py`,
`i2s.py`, `resources.py`, `top.py`, `gen_patch.py`), audio modules live in
`fpga/modules/` (Amaranth and VHDL side by side — deliberately not split by
language; language-agnostic modules are the point of the project), simulations
in `fpga/tests/`, and non-shipping one-offs in `fpga/experiments/`. Relative
paths below are within `fpga/` unless prefixed.

## The module abstraction

Every audio block implements `AudioModuleBase` (`common.py`): a uniform port
convention so the matrix can treat all modules identically.

- `inp` / `out` — signed 24-bit sample (Q1.23), stable for the whole sample period
- `strobe` — one-cycle pulse per sample, fired *after* the matrix has computed
  fresh inputs; modules do their per-sample work on it
- `cfg_addr[8]` / `cfg_data[32]` / `cfg_we` — module-local config register bus

Config registers are declared in a class-level `REGS` tuple of `Reg` entries
(`common.py`) and instantiated with `self.cfg_registers(m)` — the declaration
is the single source of truth for addresses. `python3 gen_patch.py` generates
`firmware/src/regs.rs` from it (plus `soc.py`'s `MMIO_PERIPHERALS` and
`top.MODULES`): typed register bindings and the console metadata table.
Regenerate after changing `REGS`, the module list, or the MMIO map (`build.sh`
does it automatically); it also prints the map.

Inputs ignore `inp`; outputs ignore `out` (or mirror `inp`). Everything else is
a source, a sink, or both.

### Modules currently in `Synth` (`top.py`)

`top.MODULES` is the single source of truth for matrix port order (each entry
also carries the short doc shown by the console's `l` command); `gen_patch.py`
derives `firmware/src/regs.rs` from it:

| Idx | Class | File (in `fpga/modules/`) | Role |
|-----|-------|------|------|
| 0 INSTR | `I2SSource` | `i2s_ports.py` | input: PiSound instrument ADC channel (silenced when codec idle) |
| 1 SVF_M | `SVF` | `svf.py` | effect: Chamberlin state-variable lowpass (cfg: f, q) |
| 2 ONEP | `OnePoleVHDL` | `onepole.py` + `onepole.vhd` | effect: one-pole lowpass, **VHDL** via GHDL netlist (cfg: k) |
| 3 OUT_L | `I2SSink` | `i2s_ports.py` | output: left PiSound DAC channel |
| 4 OUT_R | `I2SSink` | `i2s_ports.py` | output: right PiSound DAC channel |
| 5 PWM | `PwmOut` | `pwm_out.py` | output: onboard Nexys audio jack (10-bit PWM + RC) |
| 6 OSC | `SineOsc` | `osc.py` | source: wavetable sine, linear FM from `inp` (cfg: phase inc) |
| 7 VD | `VolumeDetection` | `volume_detection.py` + `volume_detection.vhd` | output/monitor: detected volume readback |
| 8 PASS | `Passthrough` | `passthrough.py` | effect: dry passthrough |
| 9 DIG | `Discretizer` | `discretize.py` | effect: bit-depth reduction |
| 10 CRN | `Cruncher` | `crunch.py` | effect: clipping-style distortion |
| 11 AMP | `Amplifier` | `amplify.py` | effect: gain stage |

`OnePole` (in `modules/onepole.py`) is a bit-exact Amaranth twin of the VHDL
entity, used only in simulation where the GHDL netlist isn't available.

Provenance note: as of this writing every module is LLM-generated. The report
promises two hand-written exemplars (one VHDL, one Amaranth) — **not yet
written**; don't attribute existing files as hand-authored.

## Routing core

- `PatchMatrix` (`matrix.py`) — the "multiplexer before every input" from the
  project goal, realised as a *single* time-multiplexed MAC sweeping an N×N
  coefficient matrix in BRAM. `input[i] = sat(Σ_j coeff[i][j]·out[j] >> 16)`.
  Coefficients are Q2.16 (65536 = unity); coeff 0 = no connection. Feedback is
  well-defined because **one hop through the matrix costs exactly one sample**.
  Cost ~n·(3n+1) clocks/sample → n ≤ 25 at 100 MHz/48 kHz (non-pipelined).
- `ModularSystem` (`system.py`) — wires modules ↔ matrix, distributes the
  sample tick, and decodes the global cfg bus (see below).
- `SampleTick` (`system.py`) — NCO (phase-accumulator carry) giving a
  free-running, sub-ppm-accurate 48 kHz that is **independent of the codec**, so
  the synth runs whether or not the PiSound is plugged in.

## Config bus and address map

One flat 16-bit-address / 32-bit-data bus reaches everything. Decode
(`common.py`, applied in `system.py`):

- bit 15 = 1 → **matrix coefficient**, low bits = `{dst_port, src_port}`
- bit 15 = 0 → **module register**, `addr[13:8]` = module index, `addr[7:0]` =
  local register

Helpers `coeff_write()` / `module_write()` build these tuples. Each `Reg` has
an `access` mode: `"rw"` (CPU-written config storage, readable back — the
default), `"ro"` (module-driven, e.g. VD's `vol`; the module assigns the
signal returned by `cfg_registers`), `"wo"` (reads 0). Matrix coefficients
and unmapped addresses read 0 (the firmware shadows the matrix instead).

## Clock domains (the important non-obvious part)

Three clocks, and the boundaries between them are deliberate:

1. **`sync` — 100 MHz.** The whole audio engine: matrix, all modules,
   `SampleTick`, `I2SSlave`. Single domain, so module-to-module and
   sample-tick handoffs are plain registers, no CDC.

2. **`cpu` — 20 MHz, PLL-derived** (in `PicoSoC`, `soc.py`). PicoRV32 can't
   close timing at 100 MHz on this open-source flow (~75–80 MHz max), so it
   gets its own domain. The CPU net is named `clk_cpu` and **must** be
   constrained with `create_clock -period 50.0 [get_nets clk_cpu]` (done via
   `xray_platform.extra_xdc` / the `SocPlatform` in `top.py`) or nextpnr
   holds it to 100 MHz and fails.

3. **The PiSound codec's own BCK/LRCLK** — the PCM1804 ADC is the I2S *master*
   and generates these from its own crystal. `I2SSlave` oversamples them in the
   `sync` domain (FF-synchronized edge detection); it does not create a clock
   domain. Because it's async to `SampleTick`, the ADC→matrix handoff is an
   implicit resample (the matrix latches whatever the last received sample was
   at its own tick). This is why there is a small irreducible crystal-vs-crystal
   drift and why a codec-activity watchdog (`top.py`) forces silence when no
   I2S frames arrive.

**cpu ↔ sync crossing:** all CPU cfg traffic goes through `CfgBridge`
(`soc.py`), a toggle-handshake CDC with one transaction (write *or* read) in
flight. The CPU bus *stalls* until the transaction completes in `sync`, so
firmware uses plain stores/loads with no polling; read data is captured on
the sync-side pulse and is stable before `busy` can fall. The build marks
`clk` ↔ `soc.clk_cpu` as false paths in `top.py`'s `extra_xdc`; the handshake,
not single-cycle STA, is the correctness argument for this crossing.

## Softcore + peripherals

- `PicoSoC` (`soc.py`) — PicoRV32 + 32 KiB ROM / 16 KiB RAM (BRAM, ROM init
  from `fpga/build/firmware.hex`) + MMIO (switches, LEDs, buttons, ms-timer, UART, 7-seg digits) +
  the `0x5000_0000` cfg window. CPU/MMIO memory map is documented in the file's
  docstring. A CPU trap lights all 16 LEDs.
- `Uart` (`uart.py`) — polled 8N1 @115200, single RX holding register, sticky
  overrun. This is the PC command channel (FTDI second channel, `/dev/ttyUSB*`).
- `picorv32.v` (`third_party/`) — the only downloaded HDL; everything else is
  written for this project.

Firmware is Rust (`firmware/`, RISC-V target). All hardware addresses live in
`src/regs.rs`, GENERATED by `fpga/gen_patch.py` from the Python description
(checked in; `build.sh` regenerates it) — never edit it by hand. It contains
typed MMIO bindings (`RoReg`/`WoReg`/`RwReg` — access mode enforced by which
methods exist), `CfgReg` for the write-only cfg bus, per-peripheral/module
namespaces (`board`, `timer`, `uart`, `svf_m`, …), matrix geometry
(`N_PORTS`, `JB`, `coeff()`), and the console metadata table. Layering:
`src/uart.rs` is the raw driver, `src/console.rs` the console (line editing,
parsing, all printing, plus the matrix shadow), `src/patch.rs` owns firmware
patch construction, `src/main.rs` owns boot policy + main loop, `src/init.asm`
the startup assembly. At boot, all switches low loads the default dry fanout
(instrument → both DACs + PWM + volume detector); any nonzero switch word
loads a firmware-calculated patch (source/effect chain + shared fanout).
While switches are nonzero, console writes that would modify patch/module
state are rejected so the hardware controls remain authoritative. The console
serves runtime patching when switches are all low: `c DST SRC GAIN`
(matrix
coefficient, raw Q2.16), `m MOD REG VAL` (module register), `r MOD REG`
(module register readback), `l` (list
modules/registers), `p` (list active connections — from a RAM shadow of the
matrix, since cfg-bus reads return 0), `z` (clear matrix), `d` (restore
default patch), `?` (help). Values decimal or `0x` hex; responses `ok`/`err`.
The main loop also reads `vd::VOL` and displays the decimal value on the
board's 7-segment display.

## Build

`./build.sh` (project root) builds firmware, GHDL-netlists the VHDL, then runs
Amaranth → openXC7; `./flash.sh` programs the board. `fpga/top.py` is the
**only** top-level design; it requires `fpga/build/onepole.v` and
`fpga/build/firmware.hex` to exist first (both created by `./build.sh`).
Board resources (PiSound on PMOD JA) live in `fpga/resources.py`. Loose
experiments in `fpga/experiments/` (`i2s_probe.py` — LED-based I2S chain
debugging, `pwm_dac.py`, `sine_gen.py`, `tone_out.py`, `gen_verilog.py`) are
not part of the final system.

Simulation: `fpga/tests/test_*.py` are Amaranth simulations (each is directly
runnable — a `sys.path` shim points at `fpga/` — and writes its `.vcd` to the
cwd); VHDL testbenches are `fpga/tests/tb_*.vhd`.

## Toolchain gotchas

See `../CLAUDE.md` (workspace-level) for the openXC7 pitfalls that bite here:
one 1-bit `Subsignal` per pin (escaped multi-bit port names break the XDC
parser), `-nobram` in the default Xray template, and the missing clock
constraint — all handled by `../scripts/xray_platform.py`'s
`Nexys4DDRBramPlatform` (shared workspace scripts; no local copy).
PiSound wiring and codec control pins are in `PINOUT.md`.
