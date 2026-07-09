"""Board resources for the PiSound HAT on the Nexys 4 DDR.

The PiSound's PCM1804 is the I2S bus master; the FPGA is a slave that
follows its BCK/LRCLK. Full wiring and codec control pins: PINOUT.md.
"""

from amaranth.build import Attrs, Pins, Resource, Subsignal

# PiSound on PMOD JA (see PINOUT.md, "Nexys 4 DDR Connection Notes"):
#   JA1  bclk       ← PiSound pin 12 (BCK, from PCM1804)
#   JA2  lrclk      ← PiSound pin 35 (LRCK, from PCM1804)
#   JA3  adc_data   ← PiSound pin 38 (PCM1804 DOUT)
#   JA4  dac_data   → PiSound pin 40 (PCM5102A DIN)
#   JA7  adc_reset  → PiSound pin 32 (active low)
#   JA8  osr0       → PiSound pin 33 (OSR0)
#   JA9  osr1       → PiSound pin 37 (OSR1)
#   JA10 osr2       → PiSound pin 36 (OSR2)
#
# OSR is three 1-bit subsignals, not a 3-bit bus: nextpnr-xilinx's XDC
# parser does not match the escaped `name\[i]` ports Amaranth emits for
# multi-bit pins, leaving them unconstrained.
pisound_pmod_ja = Resource(
    "pisound", 0,
    Subsignal("bclk", Pins("1", conn=("pmod", 0), dir="i")),
    Subsignal("lrclk", Pins("2", conn=("pmod", 0), dir="i")),
    Subsignal("adc_data", Pins("3", conn=("pmod", 0), dir="i")),
    Subsignal("dac_data", Pins("4", conn=("pmod", 0), dir="o")),
    Subsignal("adc_reset", Pins("7", conn=("pmod", 0), dir="o")),
    Subsignal("osr0", Pins("8", conn=("pmod", 0), dir="o")),
    Subsignal("osr1", Pins("9", conn=("pmod", 0), dir="o")),
    Subsignal("osr2", Pins("10", conn=("pmod", 0), dir="o")),
    Attrs(IOSTANDARD="LVCMOS33"),
)
