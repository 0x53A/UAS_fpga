"""
Try to emulate guitar amplifier distortion by clipping the input signal.
"""

from amaranth import *

from common import AudioModuleBase, Reg, add_saturated


class Cruncher(AudioModuleBase):
    REGS = (
        Reg(0, "n", unsigned(4), "clipping drive: 0 passthrough, higher values clip harder"),
    )
    def __init__(self):
        super().__init__()

    def elaborate(self, _platform):
        m = Module()

        k = self.cfg_registers(m).n
        drive = Signal(2)
        boosted = Signal(signed(27))

        m.d.comb += [
            drive.eq(Mux(k > 3, 3, k[:2])),
            boosted.eq(self.inp << drive),
        ]
        add_saturated(m, m.d.comb, self.out, boosted)
        
        return m
