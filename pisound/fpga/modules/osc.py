"""Wavetable sine oscillator with linear FM via the audio input.

The audio input is added to the phase increment each sample, so patching
any signal into an oscillator (scaled by a matrix coefficient) gives FM;
with a tiny coefficient and an LFO source it gives vibrato.

Config registers: see REGS.
"""

import math

from amaranth import *
from amaranth.lib.memory import Memory

from common import SAMPLE_WIDTH, AudioModuleBase, Reg

TABLE_BITS = 10
PHASE_BITS = 24


def phase_inc(freq_hz, fs_hz):
    return round(freq_hz / fs_hz * 2**PHASE_BITS)


class SineOsc(AudioModuleBase):
    REGS = (
        Reg(0, "inc", unsigned(PHASE_BITS), "phase increment; f = inc/2^24 * fs"),
    )

    def elaborate(self, platform):
        m = Module()

        amp = 2**(SAMPLE_WIDTH - 1) - 1
        table = [round(amp * math.sin(2 * math.pi * k / 2**TABLE_BITS))
                 for k in range(2**TABLE_BITS)]
        m.submodules.table = mem = Memory(
            shape=signed(SAMPLE_WIDTH), depth=2**TABLE_BITS, init=table)
        rd = mem.read_port()

        phase = Signal(PHASE_BITS)
        inc = self.cfg_registers(m).inc

        with m.If(self.strobe):
            m.d.sync += phase.eq(phase + inc + self.inp)

        m.d.comb += [
            rd.en.eq(1),
            rd.addr.eq(phase[PHASE_BITS - TABLE_BITS:]),
            self.out.eq(rd.data),
        ]
        return m
