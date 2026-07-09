"""Simulate tone output — verify dynamic gain with varying switch counts."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth import *
from amaranth.sim import Simulator

from experiments.sine_gen import SineGen
from experiments.pwm_dac import PwmDac


def make_test_module(n_sources):
    m = Module()
    gens = []
    phase_incs = [89982, 151091, 113319, 134609][:n_sources]

    for i, pi in enumerate(phase_incs):
        gen = SineGen()
        m.submodules[f"s{i}"] = gen
        gens.append(gen)

    sample_counter = Signal(4)
    sample_tick = Signal()
    m.d.sync += sample_counter.eq(sample_counter + 1)
    m.d.comb += sample_tick.eq(sample_counter == 0)

    for i, (gen, pi) in enumerate(zip(gens, phase_incs)):
        m.d.comb += [
            gen.phase_inc.eq(pi),
            gen.enable.eq(1),
            gen.sample_req.eq(sample_tick),
        ]

    active_count = Signal(5)
    m.d.comb += active_count.eq(n_sources)

    mix = Signal(signed(28))
    for i, gen in enumerate(gens):
        raw = Signal(signed(24), name=f"s_{i}")
        mix_next = Signal(signed(28), name=f"mn_{i}")
        m.d.comb += [
            raw.eq(gen.sample_l),
            mix_next.eq(mix + raw),
        ]
        mix = mix_next

    shift_amt = Signal(5)
    with m.Switch(active_count):
        with m.Case(0):
            m.d.comb += shift_amt.eq(20)
        with m.Case(1):
            m.d.comb += shift_amt.eq(16)
        with m.Case(2):
            m.d.comb += shift_amt.eq(17)
        with m.Case(3, 4):
            m.d.comb += shift_amt.eq(18)
        with m.Default():
            m.d.comb += shift_amt.eq(19)

    mixed_8 = Signal(signed(8))
    m.d.comb += mixed_8.eq(mix >> shift_amt)

    m.submodules.pwm = pwm = PwmDac()
    m.d.comb += [
        pwm.sample.eq(mixed_8),
        pwm.sample_valid.eq(sample_tick),
    ]

    return m, sample_tick, mixed_8


def collect_samples(m, sample_tick, mixed_8, n_ticks=16 * 300):
    sim = Simulator(m)
    sim.add_clock(1e-6)
    samples = []

    async def testbench(ctx):
        for _ in range(n_ticks):
            await ctx.tick()
            if ctx.get(sample_tick):
                v = ctx.get(mixed_8)
                if v >= 128:
                    v -= 256
                samples.append(v)

    sim.add_testbench(testbench)
    sim.run()
    return samples


def test_dynamic_gain():
    peaks = {}
    for n in [1, 2, 4]:
        m, tick, out = make_test_module(n)
        samples = collect_samples(m, tick, out)
        peak = max(abs(s) for s in samples)
        peaks[n] = peak
        print(f"  {n} source(s): peak={peak}, range=[{min(samples)}, {max(samples)}]")

    assert peaks[1] > 50, f"Single source too quiet: {peaks[1]}"
    ratio = peaks[4] / peaks[1]
    assert ratio < 3, f"4-source peak is {ratio:.1f}x single — gain not working"
    print(f"  4/1 peak ratio: {ratio:.2f} (should be <3)")
    print("PASS")


if __name__ == "__main__":
    test_dynamic_gain()
