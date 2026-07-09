"""Matrix port modules that bridge the I2S codec to the patch matrix.

`I2SSlave` (i2s.py) is one hardware peripheral shared by all channels; the
top wires its per-channel sample signals to these thin `AudioModuleBase`
wrappers so ADC channels appear as matrix sources and DAC channels as
matrix sinks.

The codec runs off its own BCK/LRCLK; the synth runs off the free-running
`SampleTick`. Both live in the 100 MHz `sync` domain, so the handoff is a
plain register — no CDC. When nothing is plugged into the codec, BCK/LRCLK
are idle (pull-downs on the pins), `sample_in_*` stays 0, and a source
therefore emits silence. See _Tasks/README.md.
"""

from amaranth import *

from common import SAMPLE_WIDTH, AudioModuleBase


class I2SSource(AudioModuleBase):
    """An ADC channel as a matrix source. `inp` is ignored; `out` is the
    latest received sample (signed), or 0 while the codec is idle."""

    def __init__(self):
        super().__init__()
        # Driven by the top from I2SSlave.sample_in_l / _r (signed view).
        self.sample = Signal(signed(SAMPLE_WIDTH))

    def elaborate(self, platform):
        m = Module()
        # sample_in_* is held stable by I2SSlave until the next frame and
        # updates atomically in the sync domain, so a direct read is safe;
        # the matrix latches it at its own tick (the async resample).
        m.d.comb += self.out.eq(self.sample)
        return m


class I2SSink(AudioModuleBase):
    """A DAC channel as a matrix sink. Latches the matrix-computed `inp`
    on `strobe` and holds it for the codec to shift out. `out` mirrors
    `inp` so the value can also be tapped as a source."""

    def __init__(self):
        super().__init__()
        # Read by the top into I2SSlave.sample_out_l / _r (unsigned view).
        self.dac = Signal(signed(SAMPLE_WIDTH))

    def elaborate(self, platform):
        m = Module()
        with m.If(self.strobe):
            m.d.sync += self.dac.eq(self.inp)
        m.d.comb += self.out.eq(self.inp)
        return m
