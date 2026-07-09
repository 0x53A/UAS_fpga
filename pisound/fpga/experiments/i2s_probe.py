"""I2S probe: bisect the PiSound signal chain on the onboard LEDs.

Same reset/OSR init as the main top (top.py), but instead of audio it
lights LEDs from clock/data activity so you can see where the chain breaks
without a scope. Flash this, watch the LEDs, then read the map below.

  LED0  blinks ~1 Hz  -> BCK is toggling  (PCM1804 ADC clock alive)
  LED1  blinks ~1 Hz  -> LRCK is toggling (frame clock alive)
  LED2  lights + stays -> ADC data line has moved (pluck the guitar)
  LED15 on            -> ADC reset released (should light within ~10 ms)

Interpretation:
  LED15 off            -> FPGA not configured / not running.
  LED15 on, 0+1 dark   -> ADC not clocking: check 5V/3.3V to the ADC, the
                          reset wire (JA7), the crystal, or the BCK/LRCK
                          jumpers (JA1/JA2). This is the "no sound" cause.
  LED0+1 blink, silent -> clocks are fine; problem is downstream: the
                          dac_data wire (JA4), DAC power, your output/
                          listening path, or I2S bit alignment. LED2
                          confirms the adc_data jumper (JA3) is live.
"""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth import *
from amaranth.build import Attrs, Pins, Resource, Subsignal
from amaranth_boards.nexys4ddr import Nexys4DDRPlatform

from resources import pisound_pmod_ja


class Probe(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        ps = platform.request("pisound", 0)
        leds = [platform.request("led", i) for i in range(16)]

        # Identical init to the main top: hold ADC in reset while OSR settles,
        # then release. 48 kHz -> osr0=1, osr1=0, osr2=0.
        reset_hold = Signal(21)
        with m.If(~reset_hold[-1]):
            m.d.sync += reset_hold.eq(reset_hold + 1)
        m.d.comb += [
            ps.adc_reset.o.eq(reset_hold[-1]),
            ps.osr0.o.eq(1),
            ps.osr1.o.eq(0),
            ps.osr2.o.eq(0),
        ]

        # 2-FF synchronizers into the 100 MHz sync domain.
        def sync2(sig):
            a = Signal()
            b = Signal()
            m.d.sync += [a.eq(sig), b.eq(a)]
            return b

        bclk = sync2(ps.bclk.i)
        lrclk = sync2(ps.lrclk.i)
        din = sync2(ps.adc_data.i)

        bclk_d = Signal()
        lrclk_d = Signal()
        din_d = Signal()
        m.d.sync += [bclk_d.eq(bclk), lrclk_d.eq(lrclk), din_d.eq(din)]

        # Count rising edges; top bit toggles ~0.7 Hz when the clock is live.
        # BCK ~3.072 MHz / 2^22, LRCK 48 kHz / 2^16.
        bclk_ctr = Signal(22)
        with m.If(bclk & ~bclk_d):
            m.d.sync += bclk_ctr.eq(bclk_ctr + 1)

        lrclk_ctr = Signal(16)
        with m.If(lrclk & ~lrclk_d):
            m.d.sync += lrclk_ctr.eq(lrclk_ctr + 1)

        # Sticky: latch high once the ADC data line ever changes state.
        din_seen = Signal()
        with m.If(din ^ din_d):
            m.d.sync += din_seen.eq(1)

        for led in leds:
            m.d.comb += led.o.eq(0)
        m.d.comb += [
            leds[0].o.eq(bclk_ctr[-1]),
            leds[1].o.eq(lrclk_ctr[-1]),
            leds[2].o.eq(din_seen),
            leds[15].o.eq(reset_hold[-1]),
        ]

        return m


if __name__ == "__main__":
    platform = Nexys4DDRPlatform(toolchain="Xray")
    platform.add_resources([pisound_pmod_ja])
    platform.build(Probe(), do_program=False)
