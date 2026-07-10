"""
Passes through the input signal unchanged, mostly for convenience and testing.
"""

from amaranth import *

from common import AudioModuleBase


class Passthrough(AudioModuleBase):
    def __init__(self):
        super().__init__()

    def elaborate(self, _platform):
        m = Module()

        m.d.comb += self.out.eq(self.inp)
        
        return m
