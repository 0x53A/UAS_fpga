"""CfgBridge CDC sim: writes cross cpu -> sync exactly once, in order;
reads return the sync-side mux value and produce no out_we pulse."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth.sim import Simulator

from soc import CfgBridge


def test_cfg_bridge():
    dut = CfgBridge()

    sim = Simulator(dut)
    sim.add_clock(1e-8, domain="sync")   # 100 MHz
    sim.add_clock(5e-8, domain="cpu")    # 20 MHz

    received = []

    async def sync_side(ctx):
        async for *_, we, addr, data in ctx.tick("sync").sample(
                dut.out_we, dut.out_addr, dut.out_data):
            if we:
                received.append((addr, data))

    async def rdata_mux(ctx):
        # Stand-in for the system's combinational readback mux: a value
        # derived from the address, updated every sync cycle.
        async for *_, addr in ctx.tick("sync").sample(dut.out_addr):
            ctx.set(dut.sync_rdata, 0xabcd_0000 | addr)

    async def cpu_side(ctx):
        writes = [(0x8001, 0x0001_0000), (0x0100, 0xdead_beef),
                  (0x8123, 0x0000_0055)]
        for addr, data in writes:
            assert ctx.get(dut.busy) == 0
            ctx.set(dut.in_addr, addr)
            ctx.set(dut.in_data, data)
            ctx.set(dut.in_we, 1)
            await ctx.tick("cpu")
            ctx.set(dut.in_we, 0)
            # busy must assert immediately and stay until the write landed
            assert ctx.get(dut.busy) == 1
            cycles = 0
            while ctx.get(dut.busy):
                await ctx.tick("cpu")
                cycles += 1
                assert cycles < 20, "busy never released"

        for addr in [0x0100, 0x0700, 0x0000]:
            assert ctx.get(dut.busy) == 0
            ctx.set(dut.in_addr, addr)
            ctx.set(dut.in_re, 1)
            await ctx.tick("cpu")
            ctx.set(dut.in_re, 0)
            assert ctx.get(dut.busy) == 1
            cycles = 0
            while ctx.get(dut.busy):
                await ctx.tick("cpu")
                cycles += 1
                assert cycles < 20, "busy never released"
            got = ctx.get(dut.rdata)
            want = 0xabcd_0000 | addr
            assert got == want, f"read 0x{addr:04x}: 0x{got:08x} != 0x{want:08x}"

        # allow the last pulse to drain
        for _ in range(10):
            await ctx.tick("sync")

        # reads must not have produced out_we pulses
        assert received == writes, f"got {received}, expected {writes}"
        print("PASS")

    sim.add_testbench(cpu_side)
    sim.add_process(rdata_mux)
    sim.add_process(sync_side)
    with sim.write_vcd("cfg_bridge.vcd"):
        sim.run()


if __name__ == "__main__":
    test_cfg_bridge()
