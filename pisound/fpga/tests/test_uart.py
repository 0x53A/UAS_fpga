"""Uart sim: TX->RX loopback round-trips bytes; overrun flags correctly."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth import *
from amaranth.sim import Simulator

from uart import Uart

DIV = 16


def test_uart():
    m = Module()
    m.submodules.uart = uart = Uart(divisor=DIV)
    m.d.comb += uart.rx_pin.eq(uart.tx_pin)

    sim = Simulator(m)
    sim.add_clock(1e-8)

    async def testbench(ctx):
        async def send(byte):
            while not ctx.get(uart.tx_ready):
                await ctx.tick()
            ctx.set(uart.tx_data, byte)
            ctx.set(uart.tx_we, 1)
            await ctx.tick()
            ctx.set(uart.tx_we, 0)

        async def wait_avail():
            for _ in range(20 * DIV):
                await ctx.tick()
                if ctx.get(uart.rx_avail):
                    return
            raise AssertionError("rx_avail never set")

        async def pop():
            data = ctx.get(uart.rx_data)
            ctx.set(uart.rx_pop, 1)
            await ctx.tick()
            ctx.set(uart.rx_pop, 0)
            return data

        # round-trip a few bytes, popping each
        for byte in [0x55, 0x00, 0xff, ord("w")]:
            await send(byte)
            await wait_avail()
            got = await pop()
            assert got == byte, f"sent {byte:#04x}, got {got:#04x}"
            assert not ctx.get(uart.rx_overrun)

        # two bytes without popping: second overwrites, overrun sticks
        await send(0x11)
        await wait_avail()
        while not ctx.get(uart.tx_ready):
            await ctx.tick()
        await send(0x22)
        for _ in range(20 * DIV):
            await ctx.tick()
            if ctx.get(uart.rx_overrun):
                break
        assert ctx.get(uart.rx_overrun), "overrun never flagged"
        got = await pop()
        assert got == 0x22, f"expected latest byte 0x22, got {got:#04x}"
        assert not ctx.get(uart.rx_overrun), "pop must clear overrun"
        assert not ctx.get(uart.rx_avail)

        print("PASS")

    sim.add_testbench(testbench)
    with sim.write_vcd("uart.vcd"):
        sim.run()


if __name__ == "__main__":
    test_uart()
