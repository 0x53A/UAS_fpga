"""SampleTick NCO: verify the average rate is dead-on and pulses are 1 cycle.

Also smoke-checks that ModularSystem elaborates with an external tick
(sample_div=None), the mode the merged PiSound top uses.
"""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth.back import rtlil
from amaranth.sim import Simulator

from modules.onepole import OnePole
from modules.osc import SineOsc
from system import ModularSystem, SampleTick

CLK = 100e6


def test_rate_arithmetic():
    # 48 kHz from 100 MHz should be within ~1 ppm at width=32.
    t = SampleTick(48000, clk_freq=CLK, width=32)
    err_ppm = abs(t.actual_rate - 48000) / 48000 * 1e6
    assert err_ppm < 1.0, f"{t.actual_rate:.3f} Hz, {err_ppm:.3f} ppm"
    # The old integer divider (/2083) was ~160 ppm off — sanity that we win.
    div_rate = CLK / 2083
    assert abs(div_rate - 48000) / 48000 * 1e6 > 100
    print(f"rate {t.actual_rate:.3f} Hz ({err_ppm:.3f} ppm), inc={t.inc}")


def test_tick_count_and_width():
    t = SampleTick(48000, clk_freq=CLK, width=32)
    dut = t

    sim = Simulator(dut)
    sim.add_clock(1 / CLK)

    N = 200_000  # cycles; expect ~96 ticks (200k * 48k / 100M)

    async def testbench(ctx):
        ticks = 0
        max_run = 0
        run = 0
        for _ in range(N):
            await ctx.tick()
            if ctx.get(dut.tick):
                ticks += 1
                run += 1
                max_run = max(max_run, run)
            else:
                run = 0
        expected = round(N * t.inc / (1 << t.width))
        assert abs(ticks - expected) <= 1, f"{ticks} ticks, expected {expected}"
        assert max_run == 1, f"tick high for {max_run} cycles in a row"
        print(f"PASS: {ticks} ticks in {N} cycles, pulses 1 cycle wide")

    sim.add_testbench(testbench)
    sim.run()


def test_external_tick_elaborates():
    # sample_div=None -> tick is an input; must still build.
    dut = ModularSystem([SineOsc(), OnePole()], sample_div=None)
    rtlil.convert(dut, ports=[dut.tick, dut.cfg_addr, dut.cfg_data, dut.cfg_we])
    # And the classic internal-divider path must still build too.
    d2 = ModularSystem([SineOsc(), OnePole()], sample_div=32)
    rtlil.convert(d2, ports=[d2.cfg_addr, d2.cfg_data, d2.cfg_we])
    print("PASS: ModularSystem elaborates with external and internal tick")


if __name__ == "__main__":
    test_rate_arithmetic()
    test_tick_count_and_width()
    test_external_tick_elaborates()
