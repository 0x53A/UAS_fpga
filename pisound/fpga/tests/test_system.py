"""System test: osc -> one-pole lowpass patch, configured via the cfg bus.

Uses the Amaranth behavioral twin of the VHDL one-pole (bit-identical
arithmetic); the VHDL itself is checked by tb_onepole.vhd under GHDL.
"""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth.sim import Simulator

from common import coeff_write, module_write
from modules.onepole import OnePole
from modules.osc import SineOsc
from system import ModularSystem

SAMPLE_DIV = 32   # plenty for a 2-port matrix (~16 cycles)
N_SAMPLES = 1024
OSC_PERIOD = 32   # samples; f = fs / 32


def test_system():
    modules = [SineOsc(), OnePole()]
    dut = ModularSystem(modules, sample_div=SAMPLE_DIV)

    sim = Simulator(dut)
    sim.add_clock(1e-8)

    async def testbench(ctx):
        async def cfg(entry):
            addr, data = entry
            ctx.set(dut.cfg_addr, addr)
            ctx.set(dut.cfg_data, data)
            ctx.set(dut.cfg_we, 1)
            await ctx.tick()
            ctx.set(dut.cfg_we, 0)

        # Patch: onepole (module 1) <- osc (module 0), unity gain
        await cfg(module_write(0, SineOsc.reg_addr("inc"),
                               2**24 // OSC_PERIOD))
        await cfg(module_write(1, OnePole.reg_addr("k"), 4))
        await cfg(coeff_write(2, 1, 0, 1.0))

        raw = []
        filt = []
        while len(raw) < N_SAMPLES:
            await ctx.tick()
            if ctx.get(dut.matrix.done):
                raw.append(ctx.get(modules[0].out))
                filt.append(ctx.get(modules[1].out))

        # Frequency: count rising zero crossings in the settled half
        half = N_SAMPLES // 2
        crossings = sum(
            1 for a, b in zip(raw[half:], raw[half + 1:]) if a < 0 <= b)
        expect = half // OSC_PERIOD
        assert abs(crossings - expect) <= 1, \
            f"osc period: {crossings} crossings, expected ~{expect}"

        # Lowpass: tone at ~3.1x cutoff -> amplitude ratio ~0.3
        amp_raw = max(abs(v) for v in raw[half:])
        amp_filt = max(abs(v) for v in filt[half:])
        ratio = amp_filt / amp_raw
        assert amp_raw > 2**22, f"osc amplitude too small: {amp_raw}"
        assert 0.15 < ratio < 0.5, f"lowpass attenuation off: {ratio:.3f}"

        # The filtered tone still has the same period
        crossings_f = sum(
            1 for a, b in zip(filt[half:], filt[half + 1:]) if a < 0 <= b)
        assert abs(crossings_f - expect) <= 1, \
            f"filtered period: {crossings_f} vs ~{expect}"

        print(f"PASS (attenuation {ratio:.3f})")

    sim.add_testbench(testbench)
    with sim.write_vcd("system.vcd"):
        sim.run()


if __name__ == "__main__":
    test_system()
