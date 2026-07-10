"""Merged application: PicoRV32 SoC + patch-matrix synth + PiSound I2S I/O.

The PicoRV32 (in soc.py) writes the patch through its 0x5000_0000 cfg
window; the patch matrix (system.py) routes 24-bit audio between modules
once per sample. The sample tick is a free-running NCO (SampleTick) at
~48 kHz, independent of the codec, so the synth runs whether or not the
PiSound is plugged in.

Audio I/O:
  - PiSound instrument input  -> I2SSource  (matrix source, module INSTR)
  - PiSound stereo DAC out     <- I2SSink x2 (modules OUT_L, OUT_R)
  - onboard PWM audio jack     <- PwmOut     (module PWM, alternate output)
  - SineOsc / SVF / one-pole are on the matrix too, patchable at runtime.

The PiSound is OPTIONAL: a codec-activity watchdog forces the input to
silence when no I2S frames arrive (nothing plugged into PMOD JA), so the
onboard PWM path still works standalone. See _Tasks/README.md and PINOUT.md.

Build with ./build.sh (firmware + GHDL + Amaranth). MODULES below is
the single source of truth for matrix port order; gen_patch.py generates
firmware/src/regs.rs (register bindings + console metadata) from it. Firmware
patch presets live in firmware/src/patch.rs. After changing the module list or
register declarations, regenerate (python3 gen_patch.py — build.sh does it
too).
"""

import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
# Shared toolchain helpers (xray_platform, elf_to_hex) live at workspace root.
sys.path.insert(0, str(HERE.parent.parent / "scripts"))

from amaranth import *

from i2s import I2SSlave
from modules.i2s_ports import I2SSink, I2SSource
from modules.onepole import OnePoleVHDL
from modules.osc import SineOsc
from modules.pwm_out import PwmOut
from modules.volume_detection import VolumeDetection
from modules.passthr import Passthrough
from modules.amplify import Amplifier
from modules.crunch import Cruncher
from modules.discretize import Discretizer
from resources import pisound_pmod_ja
from soc import CPU_FREQ_MHZ, PicoSoC
from modules.svf import SVF
from system import ModularSystem, SampleTick

SAMPLE_RATE = 48000

# Matrix port order: index in this table == module index on the cfg bus.
# (name, class, short doc); the doc shows up in the firmware console's
# module listing, so keep it terse.
MODULES = [
    ("INSTR", I2SSource, "PiSound instrument ADC (input)"),
    ("SVF_M", SVF, "state-variable lowpass"),
    ("ONEP", OnePoleVHDL, "one-pole lowpass (VHDL)"),
    ("OUT_L", I2SSink, "PiSound DAC left (output)"),
    ("OUT_R", I2SSink, "PiSound DAC right (output)"),
    ("PWM", PwmOut, "onboard PWM audio jack (output)"),
    ("OSC", SineOsc, "wavetable sine, FM via input"),
    ("VD", VolumeDetection, "volume detection (output)"),
    ("PASS", Passthrough, "passes through the signal unchanged"),
    ("DIG", Discretizer, "distorts the signal by zeroing least significant bits"),
    ("CRN", Cruncher, "emulates guitar amplifier distortion by clipping the input signal"),
    ("AMP", Amplifier, "increases the volume of the signal"),
]
N_PORTS = len(MODULES)
INSTR, SVF_M, ONEP, OUT_L, OUT_R, PWM, OSC, VD, PASS, DIG, CRN, AMP = range(N_PORTS)
assert [n for n, _, _ in MODULES] == \
    ["INSTR", "SVF_M", "ONEP", "OUT_L", "OUT_R", "PWM", "OSC", "VD", "PASS", "DIG", "CRN", "AMP"]

# Codec-idle timeout: ~2^21 / 100 MHz ≈ 21 ms without an I2S frame -> the
# PiSound is treated as absent and the input is silenced.
IDLE_BITS = 21


class Synth(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        # --- SoC (owns CPU, LEDs, switches, UART, cfg bus) --------------
        m.submodules.soc = soc = PicoSoC(HERE / "build" / "firmware.hex")

        # --- audio engine ----------------------------------------------
        modules = [cls() for _, cls, _ in MODULES]
        instr = modules[INSTR]
        out_l = modules[OUT_L]
        out_r = modules[OUT_R]

        m.submodules.system = system = ModularSystem(modules, sample_div=None)
        m.submodules.tick = tick = SampleTick(SAMPLE_RATE)
        m.d.comb += system.tick.eq(tick.tick)

        # cfg bus: CPU <-> matrix/modules
        m.d.comb += [
            system.cfg_addr.eq(soc.cfg_addr),
            system.cfg_data.eq(soc.cfg_data),
            system.cfg_we.eq(soc.cfg_we),
            soc.cfg_rdata.eq(system.cfg_rdata),
        ]

        # --- PiSound I2S on PMOD JA ------------------------------------
        pisound = platform.request("pisound", 0)
        m.submodules.i2s = i2s = I2SSlave()
        m.d.comb += [
            i2s.bclk.eq(pisound.bclk.i),
            i2s.lrclk.eq(pisound.lrclk.i),
            i2s.din.eq(pisound.adc_data.i),
            pisound.dac_data.o.eq(i2s.dout),
            # 48 kHz: OSR0=1, OSR1=0, OSR2=0 (see PINOUT.md)
            pisound.osr0.o.eq(1),
            pisound.osr1.o.eq(0),
            pisound.osr2.o.eq(0),
        ]

        # ADC reset like the kernel driver: hold low while OSR settles,
        # then release (see PINOUT.md).
        reset_hold = Signal(21)
        with m.If(~reset_hold[-1]):
            m.d.sync += reset_hold.eq(reset_hold + 1)
        m.d.comb += pisound.adc_reset.o.eq(reset_hold[-1])

        # Codec-activity watchdog: guarantees silence when the PiSound is
        # unplugged, independent of how the floating pins behave.
        idle_ctr = Signal(IDLE_BITS)
        codec_active = Signal()
        with m.If(i2s.sample_valid):
            m.d.sync += idle_ctr.eq(0)
        with m.Elif(~idle_ctr[-1]):
            m.d.sync += idle_ctr.eq(idle_ctr + 1)
        m.d.comb += codec_active.eq(~idle_ctr[-1])

        # Instrument is the left ADC channel (swap to _r if wired otherwise).
        m.d.comb += instr.sample.eq(
            Mux(codec_active, i2s.sample_in_l.as_signed(), 0))
        # Stereo DAC out from the two sink modules.
        m.d.comb += [
            i2s.sample_out_l.eq(out_l.dac.as_unsigned()),
            i2s.sample_out_r.eq(out_r.dac.as_unsigned()),
        ]

        # --- onboard PWM audio jack ------------------------------------
        audio = platform.request("audio")
        m.d.comb += [
            audio.pwm.o.eq(modules[PWM].pwm),
            audio.sd.o.eq(0),  # PinsN: 0 -> physical high -> amp enabled
        ]

        return m


if __name__ == "__main__":
    from xray_platform import Nexys4DDRBramPlatform

    for f in ["onepole.v", "volume_detection.v", "firmware.hex"]:
        if not (HERE / "build" / f).exists():
            sys.exit(f"build/{f} missing — run ./build.sh")

    class SocPlatform(Nexys4DDRBramPlatform):
        extra_xdc = [
            "create_clock -period %.1f [get_nets soc.clk_cpu]"
            % (1000 / CPU_FREQ_MHZ),
        ]

    platform = SocPlatform(toolchain="Xray")
    platform.add_resources([pisound_pmod_ja])
    platform.add_file("onepole.v", (HERE / "build" / "onepole.v").read_text())
    platform.add_file("volume_detection.v",
                      (HERE / "build" / "volume_detection.v").read_text())
    platform.build(Synth(), do_program=False)
