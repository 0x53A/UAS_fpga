"""
Increase the volume of the signal
"""

from amaranth import *

from common import AudioModuleBase, Reg, add_saturated


class Amplifier(AudioModuleBase):
    REGS = (
        Reg(0, "k", unsigned(12), "Q4.8 multiplication factor"),
    )
    def __init__(self):
        super().__init__()

    def elaborate(self, _platform):
        m = Module()

        k = self.cfg_registers(m).k
        product = Signal(signed(36))
        scaled = Signal(signed(28))

        m.d.comb += [
            product.eq(self.inp * k),
            scaled.eq(product >> 8),
        ]
        add_saturated(m, m.d.comb, self.out, scaled)

        return m
