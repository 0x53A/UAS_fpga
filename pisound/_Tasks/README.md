# pisound — merged application (SoC + audio modules + I2S I/O)

Goal: one **standalone** university-submission project in `pisound/` that runs
the PicoRV32 SoC + patch-matrix audio engine, with the PiSound as real audio
I/O: **1 mono instrument input, stereo output**. Later: onboard mic input,
onboard PWM out as an alternate output, and the official I2S extension board on
PMOD **JB** (stereo in + stereo out).

## Architecture

```
                 PicoRV32 SoC (20 MHz cpu domain)
                 firmware writes patch via cfg bridge (0x5000_0000)
                          │ cfg bus (CDC → 100 MHz sync)
                          ▼
   ┌──────────────── PatchMatrix (N×N, 24-bit Q1.23) ───────────────┐
   sources │                                                 │ sinks
   ────────┤                                                 ├────────
   I2S_IN  ┤ osc / LFO / SVF / one-pole / … (processing)     ├ I2S_OUT_L
   (instr) │                                                 ├ I2S_OUT_R
   MIC_IN* ┤                                                 ├ PWM_OUT
   JB_IN*  ┤                                                 ├ JB_OUT*
           └─────────────────────────────────────────────────┘
                          │ sample tick
              free-running internal sample_div (independent of PiSound)
```
`*` = later.

## Key design decisions
- **PiSound is OPTIONAL.** The synth must run fully (SoC, matrix, PWM out) with
  nothing plugged into JA. So the sample tick is the **free-running internal
  `sample_div`**, NOT derived from the I2S clock — otherwise an unplugged codec
  (no BCK/LRCK → no `sample_valid`) would freeze the whole engine.
- **I2S in/out are async register handoffs** at the codec rate (both sides in
  the 100 MHz `sync` domain, so just a latch — no CDC). The internal tick is an
  NCO (`SampleTick`), accurate to ~0.15 ppm at 48 kHz (was ~160 ppm with the
  /2083 divider), so the only remaining codec-vs-synth mismatch is the
  irreducible crystal drift. A codec-clocked bit-perfect mode can still be
  added later if wanted.
- **Input = silence when disconnected.** `I2SSource.out` presents `I2SSlave`'s
  latest RX sample, which stays 0 while BCK/LRCK are idle. Add **pull-downs on
  the JA inputs** (bclk/lrclk/adc_data) so a floating connector reads 0 and
  never clocks garbage into the shift register → guaranteed silence.
- **Output when disconnected is harmless** — the DAC registers just never shift
  out without a codec clock.
- **The matrix IS the output mux.** PWM_OUT and the two I2S_OUT channels are
  just sink modules; routing a source to one/both/neither is a patch-coefficient
  choice the firmware makes. A hard A/B switch can be added later if wanted.
- **Stereo out = two sink modules** (I2S_OUT_L, I2S_OUT_R) sharing one
  `I2SSlave`, because `AudioModuleBase` is single-in/single-out by convention.
- **Mono instrument in = one source module** off `sample_in_l`.

## Status / plan
- [x] **Inventory** — two RISC projects found: `softcore_pico/` (standalone
      bring-up, holds canonical `picorv32.v`) and `modular/` (the app: SoC +
      audio modules + Rust firmware, HW-validated 2026-07-08).
- [x] **Vendor into pisound/ (standalone):** `picorv32.v` →
      `third_party/picorv32/`; `xray_platform.py` + `elf_to_hex.py` →
      `scripts/`; all modular `.py`/`.vhd` + firmware source + `build_soc.sh`.
      Repointed all cross-tree paths. Credit in `THIRD_PARTY.md`.
- [x] **I2S port modules** — `i2s_ports.py`: `I2SSource`/`I2SSink`. Verified
      in `test_i2s_ports.py` (source→matrix→sink, silence when idle).
- [x] **Accurate sample tick** — `SampleTick` NCO (~0.15 ppm at 48 kHz);
      `ModularSystem` takes an external tick. `test_sample_tick.py`.
- [x] **Merged top** — `top.py` (formerly `synth.py`): SoC + matrix + `SampleTick` + I2S_IN +
      I2S_OUT_L/R + PWM_OUT on PMOD JA. 7 modules [INSTR, SVF, one-pole,
      OUT_L, OUT_R, PWM, OSC]. **PiSound optional** via codec-activity
      watchdog (forces input to 0 after ~21 ms idle).
- [x] **Merged build** — `./build.sh` (formerly `build_synth.sh`; cargo → GHDL → Amaranth). Builds
      clean; timing PASS (audio clk 135.9 MHz @100, cpu 56.3 MHz @20);
      util 15×RAMB18 / 5×RAMB36 / 5×DSP48E1. → `build/top.bit`.
- [x] **Firmware patch** — default and switch-driven patches now live in
      `firmware/src/patch.rs`; `main.rs` selects the boot patch from the
      switches (all low = dry default, any high = calculated patch).
- [x] **Declarative registers** (2026-07-09) — modules declare config regs in
      a `REGS` tuple (`common.py: Reg`) decoded by `cfg_registers()`;
      `top.MODULES` is the port-order source of truth; `gen_patch.py` prints
      the full register map and generates typed firmware bindings +
      console metadata.
- [x] **Cleanup** (2026-07-09) — one entry point: `synth.py`→`top.py`,
      `build_synth.sh`→`build.sh`; removed the bring-up tops (PWM-demo
      `top.py`, `top_soc.py`, `passthrough.py`) and `build_soc.sh`. PMOD JA
      resource moved to `resources.py`. Removed the superseded workspace
      `../modular/` project (fully vendored here beforehand). De-duplicated
      `scripts/` back to the workspace root `../scripts/` (the standalone
      requirement is dropped — the whole `fpga/` folder gets submitted).
- [x] **Folder layout** (2026-07-09) — mirrors `softcore_pico/`: build scripts
      at root, sources in `firmware/` + `fpga/`. Inside `fpga/`: engine/SoC
      flat, `modules/` (Amaranth + VHDL side by side), `tests/` (with sys.path
      shims, directly runnable), `experiments/`. Build artifacts land in
      `fpga/build/`.
- [x] **Hardware bring-up** — confirmed working 2026-07-09: guitar through
      the JA-wired PiSound audible on the outputs with the default dry
      patch. (Earlier the same day an older PWM-only demo top had been
      flashed by accident — no I2S in that design → silent guitar; fixed
      by rebuilding + reflashing `fpga/top.py`.)

- [x] **UART console** (2026-07-09) — firmware 0.2: line-based console on the
      FTDI UART (115200) for runtime patching: `c DST SRC GAIN` / `m MOD REG
      VAL` / `z` / `d` / `?`. Verified on hardware over /dev/ttyUSB1
      (help, coeff + osc writes ok, bad input rejected, default restored).
- [x] **Introspection + generated register bindings** (2026-07-09) — firmware
      0.3: split out `init.asm` / `uart.rs` / `console.rs` (line editing,
      parsing, printing — main.rs is just boot + loop); new console commands
      `l` (module
      list w/ cfg registers), `r` (module register readback), and `p` (active connections, from a RAM shadow of
      the matrix — the cfg bus is write-only). `gen_patch.py` now generates
      `firmware/src/regs.rs` (typed `RoReg`/`WoReg`/`RwReg`/`CfgReg` bindings,
      peripheral namespaces, console metadata) from
      `soc.py MMIO_PERIPHERALS` + `top.py MODULES`, replacing the hand-written
      addresses + paste workflow; `build.sh` regenerates it. NOT yet verified
      on hardware (builds clean; `l`/`p` output untested on the board).
- [ ] **Cfg-bus readback** (2026-07-10) — firmware 0.4: `Reg` gained an
      `access` field (`rw` default / `ro` module-driven, e.g. VD `vol` /
      `wo`); `cfg_registers` builds the readback mux, `ModularSystem` muxes
      per module, `CfgBridge` carries reads over the same toggle handshake
      (CPU stalls; rdata captured on the sync-side pulse, stable before
      `busy` falls). Matrix coefficients still read 0 (firmware shadow).
      Console gained `r MOD REG`; `l` shows access. Codegen emits
      `CfgRoReg`/`CfgWoReg`/`CfgRwReg`. Sims: test_cfg_bridge (read path),
      new test_cfg_readback. TODO: hardware test once VD drives `vol`.

## Deferred (todo, after the JA path is solid)
- [ ] **JB: official I2S extension board** — stereo in + stereo out on PMOD JB.
      A second `I2SSlave` + two source + two sink modules; needs the JB pin
      resource + its own reset/clock handling. Parked until JA works nicely.
- [ ] **Onboard mic (PDM)** — decimation filter → source module.
- [ ] **Hard A/B output mux** — if patch-matrix routing isn't enough.

## Provenance note (for report)
PicoRV32 by Claire Xenia Wolf / YosysHQ, ISC license — see `THIRD_PARTY.md`.
Vendored from https://github.com/YosysHQ/picorv32, used unmodified.
