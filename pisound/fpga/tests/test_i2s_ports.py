"""I2S port modules through the matrix, using an external tick.

Mirrors the merged top: I2SSource -> matrix (unity) -> I2SSink, ticked
externally (sample_div=None). Checks that a sample presented on the source
lands on the sink's DAC register one sample later, and that an idle source
(sample 0) yields silence.
"""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth.sim import Simulator

from common import coeff_write
from modules.i2s_ports import I2SSink, I2SSource
from system import ModularSystem

SRC, SINK = 0, 1


def test_source_to_sink():
    src = I2SSource()
    sink = I2SSink()
    dut = ModularSystem([src, sink], sample_div=None)  # external tick

    sim = Simulator(dut)
    sim.add_clock(1e-8)

    async def testbench(ctx):
        # Patch: sink <- source, unity.
        addr, data = coeff_write(2, SINK, SRC, 1.0)
        ctx.set(dut.cfg_addr, addr)
        ctx.set(dut.cfg_data, data)
        ctx.set(dut.cfg_we, 1)
        await ctx.tick()
        ctx.set(dut.cfg_we, 0)

        async def pump_one_sample(sample):
            """Present `sample`, fire one external tick, return sink.dac
            after the matrix strobe has propagated it."""
            ctx.set(src.sample, sample)
            ctx.set(dut.tick, 1)
            await ctx.tick()
            ctx.set(dut.tick, 0)
            # Run until the matrix completes this sample, then one more
            # cycle for the sink to latch on the done strobe.
            for _ in range(64):
                await ctx.tick()
                if ctx.get(dut.matrix.done):
                    await ctx.tick()
                    return ctx.get(sink.dac)
            raise AssertionError("matrix.done never fired")

        # Idle source -> silence.
        assert await pump_one_sample(0) == 0

        # A few representative samples, incl. a negative (two's complement).
        for v in (0x0000FF, 0x123456, -0x000123, -0x400000):
            got = await pump_one_sample(v)
            assert got == v, f"in {v} -> dac {got}, want {v}"

        print("PASS: source -> matrix -> sink, silence when idle")

    sim.add_testbench(testbench)
    sim.run()


if __name__ == "__main__":
    test_source_to_sink()
