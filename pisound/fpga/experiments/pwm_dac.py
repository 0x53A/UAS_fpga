"""PWM DAC for the Nexys 4 DDR onboard audio output."""

from amaranth import *
from amaranth.lib.wiring import Component, In, Out


class PwmDac(Component):
    sample: In(signed(8))
    sample_valid: In(1)
    pwm_out: Out(1)

    def elaborate(self, platform):
        m = Module()

        # 8-bit counter → PWM freq = 100 MHz / 256 ≈ 390 kHz
        counter = Signal(8)
        level = Signal(8)

        with m.If(self.sample_valid):
            m.d.sync += level.eq(self.sample + 128)

        m.d.sync += counter.eq(counter + 1)
        m.d.comb += self.pwm_out.eq(counter < level)

        return m
