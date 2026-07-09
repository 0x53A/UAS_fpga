"""Blinky — smoke test for the Nexys 4 DDR board."""

from amaranth import *
from amaranth_boards.nexys4ddr import Nexys4DDRPlatform


class Blinky(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        led = platform.request("led", 0)

        # 100 MHz clock → toggle every 0.5s → 1 Hz blink
        counter = Signal(range(int(100e6 // 2)))
        with m.If(counter == int(100e6 // 2) - 1):
            m.d.sync += counter.eq(0)
            m.d.sync += led.o.eq(~led.o)
        with m.Else():
            m.d.sync += counter.eq(counter + 1)

        return m


if __name__ == "__main__":
    platform = Nexys4DDRPlatform(toolchain="Xray")
    platform.build(Blinky(), do_program=False)
