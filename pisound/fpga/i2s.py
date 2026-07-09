"""I2S slave transceiver for the PiSound (PCM1804 ADC is the bus master).

The PiSound's PCM1804 generates BCK and LRCLK from an on-board crystal;
the PCM5102A DAC and this module both follow them — see PINOUT.md.
"""

from amaranth import *
from amaranth.lib.cdc import FFSynchronizer
from amaranth.lib.wiring import Component, In, Out


class I2SSlave(Component):
    """Follows external BCLK/LRCLK, shifts audio data in and out.

    BCLK and LRCLK are oversampled in the sync domain, so the sync clock
    must be much faster than BCLK. At 100 MHz there is ample margin for
    48 kHz (BCK 3.072 MHz) and 96 kHz (6.144 MHz); 192 kHz (12.288 MHz)
    is marginal — edge detection lags ~3-4 sync cycles, close to the
    40 ns BCLK half-period.

    Standard I2S timing: LRCLK low = left, data lags the LRCLK edge by
    one BCLK, MSB first. din is sampled on BCLK rising edges; dout
    changes on falling edges.

    Parameters
    ----------
    bit_depth : int
        Bits per channel (default 24). The frame length is dictated by
        the master (32 BCLKs per channel on the PiSound); extra bits are
        ignored on RX and zero-padded on TX.
    """

    def __init__(self, *, bit_depth=24):
        self._bit_depth = bit_depth
        super().__init__({
            "bclk": In(1),
            "lrclk": In(1),
            "din": In(1),
            "dout": Out(1),
            "sample_out_l": In(bit_depth),
            "sample_out_r": In(bit_depth),
            "sample_in_l": Out(bit_depth),
            "sample_in_r": Out(bit_depth),
            "sample_valid": Out(1),
        })

    def elaborate(self, platform):
        m = Module()

        bit_depth = self._bit_depth

        bclk_s = Signal()
        lrclk_s = Signal()
        din_s = Signal()
        m.submodules.sync_bclk = FFSynchronizer(self.bclk, bclk_s)
        m.submodules.sync_lrclk = FFSynchronizer(self.lrclk, lrclk_s)
        m.submodules.sync_din = FFSynchronizer(self.din, din_s)

        bclk_prev = Signal()
        m.d.sync += bclk_prev.eq(bclk_s)
        bclk_rise = bclk_s & ~bclk_prev
        bclk_fall = ~bclk_s & bclk_prev

        # LRCLK as seen at the previous BCLK rising edge
        lrclk_prev = Signal()

        # Rising edges since the LRCLK transition was detected: the edge
        # that detects it is index 0, data bits arrive on edges
        # 1..bit_depth (MSB first). Saturates at bit_depth + 1; stays 0
        # until the first LRCLK edge after reset.
        bit_idx = Signal(range(bit_depth + 2))

        tx_shift = Signal(bit_depth)
        rx_shift = Signal(bit_depth)
        rx_next = Signal(bit_depth)
        rx_l = Signal(bit_depth)
        rx_r = Signal(bit_depth)

        m.d.comb += [
            rx_next.eq(Cat(din_s, rx_shift[:-1])),
            self.sample_in_l.eq(rx_l),
            self.sample_in_r.eq(rx_r),
        ]

        m.d.sync += self.sample_valid.eq(0)

        with m.If(bclk_rise):
            m.d.sync += lrclk_prev.eq(lrclk_s)

            with m.If(lrclk_s != lrclk_prev):
                # First rising edge after the LRCLK transition; the MSB
                # arrives one BCLK later. Load the TX word for the new
                # channel (LRCLK low = left).
                m.d.sync += bit_idx.eq(1)
                with m.If(lrclk_s):
                    m.d.sync += tx_shift.eq(self.sample_out_r)
                with m.Else():
                    m.d.sync += tx_shift.eq(self.sample_out_l)

            with m.Elif((bit_idx != 0) & (bit_idx <= bit_depth)):
                m.d.sync += [
                    rx_shift.eq(rx_next),
                    bit_idx.eq(bit_idx + 1),
                ]
                with m.If(bit_idx == bit_depth):
                    # Last data bit of this channel
                    with m.If(lrclk_s):
                        m.d.sync += [
                            rx_r.eq(rx_next),
                            # L was latched earlier in this frame
                            self.sample_valid.eq(1),
                        ]
                    with m.Else():
                        m.d.sync += rx_l.eq(rx_next)

        with m.If(bclk_fall):
            with m.If((bit_idx != 0) & (bit_idx <= bit_depth)):
                m.d.sync += [
                    self.dout.eq(tx_shift[-1]),
                    tx_shift.eq(tx_shift << 1),
                ]
            with m.Else():
                # Zero padding once the word is out
                m.d.sync += self.dout.eq(0)

        return m
