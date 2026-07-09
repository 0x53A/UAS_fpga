"""Chamberlin state-variable filter (lowpass output).

    low  += f * band
    high  = in - low - q * band
    band += f * high

Config registers: see REGS (both Q2.16, same format as matrix coefficients).

Computed in three FSM steps after each strobe, one multiply per step.
"""

from amaranth import *

from common import (
    SAMPLE_WIDTH, COEFF_WIDTH, COEFF_FRAC, AudioModuleBase, Reg,
    add_saturated,
)


def svf_f(fc_hz, fs_hz):
    import math
    return round(2 * math.sin(math.pi * fc_hz / fs_hz) * (1 << COEFF_FRAC))


class SVF(AudioModuleBase):
    REGS = (
        Reg(0, "f", signed(COEFF_WIDTH), "2*sin(pi*fc/fs), Q2.16"),
        Reg(1, "q", signed(COEFF_WIDTH), "1/Q, Q2.16 (65536 -> Q=1)"),
    )

    def elaborate(self, platform):
        m = Module()

        cfg = self.cfg_registers(m)
        f, q = cfg.f, cfg.q

        low = Signal(signed(SAMPLE_WIDTH))
        band = Signal(signed(SAMPLE_WIDTH))
        high = Signal(signed(SAMPLE_WIDTH + 2))

        m.d.comb += self.out.eq(low)

        with m.FSM():
            with m.State("IDLE"):
                with m.If(self.strobe):
                    m.next = "LOW"
            with m.State("LOW"):
                add_saturated(m, m.d.sync, low,
                              low + ((f * band) >> COEFF_FRAC))
                m.next = "HIGH"
            with m.State("HIGH"):
                m.d.sync += high.eq(
                    self.inp - low - ((q * band) >> COEFF_FRAC))
                m.next = "BAND"
            with m.State("BAND"):
                add_saturated(m, m.d.sync, band,
                              band + ((f * high) >> COEFF_FRAC))
                m.next = "IDLE"

        return m
