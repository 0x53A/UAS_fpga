"""Volume detection
"""

from amaranth import *

from common import AudioModuleBase, Reg


class VolumeDetection(AudioModuleBase):
    REGS = (
        Reg(0, "vol", range(65536), "the detected volume (0..65_535)",
            access="ro"),
    )

    def elaborate(self, platform):
        m = Module()
        vol = self.cfg_registers(m).vol

        m.submodules.volume_detection = Instance(
            "volume_detection",
            i_clk=ClockSignal(),
            i_rst=ResetSignal(),
            i_strobe=self.strobe,
            i_in_sample=self.inp,
            o_vol=vol,
        )
        return m
