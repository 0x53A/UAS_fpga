"""DDS sine wave generator with 256-entry LUT."""

import math

from amaranth import *
from amaranth.lib.wiring import Component, In, Out


SINE_TABLE = [
    int(math.sin(2 * math.pi * i / 256) * (2**23 - 1)) & 0xFFFFFF
    for i in range(256)
]


class SineGen(Component):
    """Direct Digital Synthesis sine generator.

    Parameters
    ----------
    phase_bits : int
        Width of the phase accumulator (top 8 bits index the LUT).
    """

    phase_inc: In(24)
    enable: In(1)
    sample_req: In(1)
    sample_l: Out(24)
    sample_r: Out(24)

    def __init__(self, phase_bits=24):
        self._phase_bits = phase_bits
        super().__init__()

    def elaborate(self, platform):
        m = Module()

        lut = Memory(width=24, depth=256, init=SINE_TABLE)
        m.submodules.lut_r = lut_r = lut.read_port(domain="comb")

        phase = Signal(self._phase_bits)

        m.d.comb += lut_r.addr.eq(phase[-8:])

        with m.If(self.sample_req):
            m.d.sync += phase.eq(phase + self.phase_inc)

        with m.If(self.enable):
            m.d.comb += [
                self.sample_l.eq(lut_r.data),
                self.sample_r.eq(lut_r.data),
            ]
        with m.Else():
            m.d.comb += [
                self.sample_l.eq(0),
                self.sample_r.eq(0),
            ]

        return m
