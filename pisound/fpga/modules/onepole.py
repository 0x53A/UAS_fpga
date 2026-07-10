"""One-pole lowpass module — VHDL instance wrapper + behavioral twin.

`OnePoleVHDL` instantiates the entity from onepole.vhd (synthesized to a
Verilog netlist by GHDL, see build.sh) and adds the config register.
`OnePole` is the bit-exact Amaranth twin used in simulation, where the
foreign netlist isn't available.

Config registers: see REGS.
"""

from amaranth import *

from common import SAMPLE_WIDTH, AudioModuleBase, Reg


class OnePoleVHDL(AudioModuleBase):
    REGS = (
        Reg(0, "k", unsigned(4), "shift amount; cutoff ~ fs / (2*pi*2^k)"),
    )
    def elaborate(self, platform):
        m = Module()
        k = self.cfg_registers(m).k

        out_raw = Signal(SAMPLE_WIDTH)
        m.submodules.onepole = Instance(
            "onepole",
            i_clk=ClockSignal(),
            i_rst=ResetSignal(),
            i_strobe=self.strobe,
            i_k=k,
            i_in_sample=self.inp,
            o_out_sample=out_raw,
        )
        m.d.comb += self.out.eq(out_raw)
        return m


class OnePole(AudioModuleBase):
    """Behavioral twin of onepole.vhd, same arithmetic to the bit."""
    REGS = (
        Reg(0, "k", unsigned(4), "shift amount; cutoff ~ fs / (2*pi*2^k)"),
    )

    def elaborate(self, platform):
        m = Module()
        k = self.cfg_registers(m).k

        y = Signal(signed(SAMPLE_WIDTH))
        with m.If(self.strobe):
            m.d.sync += y.eq(y + ((self.inp - y) >> k))
        m.d.comb += self.out.eq(y)
        return m
