"""
Distort the signal by zeroing a number of least significant bits.
"""

from amaranth import *

from common import AudioModuleBase, Reg


class Discretizer(AudioModuleBase):
    REGS = (
        Reg(0, "n", unsigned(4), "number of least significant bits to zero from the input"),
    )
    def __init__(self):
        super().__init__()

    def elaborate(self, _platform):
        m = Module()

        k = self.cfg_registers(m).n
        m.d.comb += self.out.eq((self.inp >> k) << k)
        
        return m
