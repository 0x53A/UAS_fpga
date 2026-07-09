"""Audio output module: 10-bit PWM for the Nexys onboard audio jack.

PWM carrier = clk / 1024 (97.6 kHz at 100 MHz), filtered by the board's
onboard RC lowpass. The module consumes the top 10 bits of the sample.
Its audio `out` port is unused (tied to zero).
"""

from amaranth import *

from common import SAMPLE_WIDTH, AudioModuleBase

PWM_BITS = 10


class PwmOut(AudioModuleBase):
    def __init__(self):
        super().__init__()
        self.pwm = Signal()  # to the audio output pin

    def elaborate(self, platform):
        m = Module()

        # signed 24 -> unsigned 10-bit duty around midpoint
        duty = Signal(PWM_BITS)
        m.d.comb += duty.eq(
            (self.inp >> (SAMPLE_WIDTH - PWM_BITS)) + 2**(PWM_BITS - 1))

        counter = Signal(PWM_BITS)
        m.d.sync += [
            counter.eq(counter + 1),
            self.pwm.eq(counter < duty),
        ]
        return m
