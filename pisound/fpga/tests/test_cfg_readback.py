"""Cfg-bus readback sim: "rw" registers read back what was written
(sign-extended per their shape), "ro" registers ignore writes, unmapped
and matrix addresses read 0."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth import Module
from amaranth.sim import Simulator

from common import AudioModuleBase, Reg
from modules.svf import SVF
from system import ModularSystem


class RoStub(AudioModuleBase):
    """Minimal module with an "ro" register (VolumeDetection wraps a GHDL
    netlist these days, so it can't stand in here)."""
    REGS = (Reg(0, "vol", range(65536), access="ro"),)

    def elaborate(self, platform):
        m = Module()
        self.cfg_registers(m)
        return m


def test_cfg_readback():
    # module 0: SVF (rw f @0x0000, q @0x0001), module 1: ro stub @0x0100
    dut = ModularSystem([SVF(), RoStub()])

    sim = Simulator(dut)
    sim.add_clock(1e-8)

    async def tb(ctx):
        async def write(addr, data):
            ctx.set(dut.cfg_addr, addr)
            ctx.set(dut.cfg_data, data)
            ctx.set(dut.cfg_we, 1)
            await ctx.tick()
            ctx.set(dut.cfg_we, 0)
            await ctx.tick()

        def read(addr):
            ctx.set(dut.cfg_addr, addr)
            return ctx.get(dut.cfg_rdata)

        await write(0x0000, 0x11111)         # SVF f, positive
        await write(0x0001, 0x2aaaa)         # SVF q, bit 17 set -> negative
        await write(0x0100, 0xdead)          # vol is ro: must be ignored

        assert read(0x0000) == 0x11111, hex(read(0x0000))
        # signed(18): 0x2aaaa sign-extends to 32 bit
        assert read(0x0001) == 0xfffe_aaaa, hex(read(0x0001))
        assert read(0x0100) == 0, hex(read(0x0100))       # ro, not written
        assert read(0x0002) == 0, hex(read(0x0002))       # unmapped reg
        assert read(0x0200) == 0, hex(read(0x0200))       # unmapped module
        assert read(0x8000) == 0, hex(read(0x8000))       # matrix space
        print("PASS")

    sim.add_testbench(tb)
    with sim.write_vcd("cfg_readback.vcd"):
        sim.run()


if __name__ == "__main__":
    test_cfg_readback()
