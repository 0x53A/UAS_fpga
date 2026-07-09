"""Unit test: patch matrix routing, scaling, mixing, saturation."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth.sim import Simulator

from common import SAMPLE_MAX, SAMPLE_MIN, coeff_write
from matrix import PatchMatrix

N = 4


def test_matrix():
    dut = PatchMatrix(N)

    sim = Simulator(dut)
    sim.add_clock(1e-8)

    async def testbench(ctx):
        async def write_coeff(dst, src, value):
            addr, data = coeff_write(N, dst, src, value)
            ctx.set(dut.coeff_addr, addr & 0x7FFF)
            ctx.set(dut.coeff_data, data)
            ctx.set(dut.coeff_we, 1)
            await ctx.tick()
            ctx.set(dut.coeff_we, 0)

        async def run_sample():
            ctx.set(dut.tick, 1)
            await ctx.tick()
            ctx.set(dut.tick, 0)
            for _ in range(20 * N * N):
                await ctx.tick()
                if ctx.get(dut.done):
                    return
            raise AssertionError("matrix never finished")

        # Patch: in0 <- out1 (unity); in1 <- 0.5*out0; in2 <- out0 + out3;
        #        in3 <- 2*out2 (saturation test)
        await write_coeff(0, 1, 1.0)
        await write_coeff(1, 0, 0.5)
        await write_coeff(2, 0, 1.0)
        await write_coeff(2, 3, 1.0)
        await write_coeff(3, 2, 1.9999)

        ctx.set(dut.mod_out[0], 1000)
        ctx.set(dut.mod_out[1], -2000)
        ctx.set(dut.mod_out[2], SAMPLE_MAX)
        ctx.set(dut.mod_out[3], 44)

        await run_sample()

        got = [ctx.get(dut.mod_in[i]) for i in range(N)]
        assert got[0] == -2000, f"identity routing: {got[0]}"
        assert got[1] == 500, f"0.5 scaling: {got[1]}"
        assert got[2] == 1044, f"mixing: {got[2]}"
        assert got[3] == SAMPLE_MAX, f"positive saturation: {got[3]}"

        # Negative saturation and unwritten coefficients read as zero
        ctx.set(dut.mod_out[2], SAMPLE_MIN)
        ctx.set(dut.mod_out[1], 0)
        await run_sample()
        got = [ctx.get(dut.mod_in[i]) for i in range(N)]
        assert got[3] == SAMPLE_MIN, f"negative saturation: {got[3]}"
        assert got[0] == 0, f"zero input: {got[0]}"

        # Reconfigure at runtime: disconnect in1
        await write_coeff(1, 0, 0.0)
        await run_sample()
        assert ctx.get(dut.mod_in[1]) == 0, "runtime disconnect"

        print("PASS")

    sim.add_testbench(testbench)
    with sim.write_vcd("matrix.vcd"):
        sim.run()


if __name__ == "__main__":
    test_matrix()
