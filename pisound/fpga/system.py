"""ModularSystem: patch matrix + modules + global config bus.

Per sample: a divider fires `tick`; the matrix latches all module
outputs and computes all module inputs; its `done` pulse strobes every
module. Every hop through the matrix therefore costs exactly one sample,
which makes feedback patches well-defined by construction.

The config bus (addr/data/we) follows the map in common.py and is
designed to hang off a softcore MMIO port later; for now a PresetWriter
plays a fixed write sequence after reset.
"""

from amaranth import *
from amaranth.utils import ceil_log2

from matrix import PatchMatrix


class SampleTick(Elaboratable):
    """NCO sample-rate generator: a one-cycle `tick` at an average rate of
    `sample_rate`, derived from the `clk_freq` sync clock.

    A phase accumulator adds a fixed increment every clock; the carry out
    of the accumulator is the tick. The average rate is

        clk_freq * inc / 2**width,   inc = round(sample_rate/clk_freq * 2**width)

    so the rate error is at most clk_freq / 2**width — sub-ppm at width=32
    (48 kHz from 100 MHz lands within ~0.15 ppm, versus ~160 ppm for the
    nearest integer /2083 divider). This makes the synth's internal rate
    essentially dead-on 48 kHz, leaving only the irreducible crystal-vs-
    crystal drift against the PiSound codec.
    """

    def __init__(self, sample_rate, *, clk_freq=100e6, width=32):
        self.sample_rate = sample_rate
        self.clk_freq = clk_freq
        self.width = width
        self.inc = round(sample_rate / clk_freq * (1 << width))
        assert 0 < self.inc < (1 << width), \
            f"sample_rate {sample_rate} out of range for clk {clk_freq}"
        self.tick = Signal()

    @property
    def actual_rate(self):
        """The exact average tick rate this increment produces (Hz)."""
        return self.clk_freq * self.inc / (1 << self.width)

    def elaborate(self, platform):
        m = Module()
        phase = Signal(self.width)
        # Low `width` bits wrap in `phase`; the carry-out lands in `tick`,
        # giving a clean one-cycle pulse each time the accumulator overflows.
        m.d.sync += Cat(phase, self.tick).eq(phase + self.inc)
        return m


class ModularSystem(Elaboratable):
    def __init__(self, modules, sample_div=None):
        assert len(modules) >= 2
        self.modules = modules
        self.sample_div = sample_div

        # Sample tick. If `sample_div` is given, an internal divider drives
        # `tick`. If it is None, `tick` is an input for the parent to drive
        # from an external source (e.g. `SampleTick` for an accurate 48 kHz).
        self.tick = Signal()

        self.cfg_addr = Signal(16)
        self.cfg_data = Signal(32)
        self.cfg_we = Signal()

        self.matrix = PatchMatrix(len(modules))

    def elaborate(self, platform):
        m = Module()
        matrix = self.matrix
        jb = matrix.jb

        m.submodules.matrix = matrix
        for idx, mod in enumerate(self.modules):
            m.submodules[f"mod{idx}"] = mod

        # Sample tick: internal divider when sample_div is set, otherwise
        # self.tick is driven externally (SampleTick NCO, or in principle
        # the I2S sample_valid). Either way it strobes the matrix.
        if self.sample_div is not None:
            div_ctr = Signal(range(self.sample_div))
            m.d.sync += self.tick.eq(0)
            with m.If(div_ctr == self.sample_div - 1):
                m.d.sync += [div_ctr.eq(0), self.tick.eq(1)]
            with m.Else():
                m.d.sync += div_ctr.eq(div_ctr + 1)
        m.d.comb += matrix.tick.eq(self.tick)

        # Audio connections
        for idx, mod in enumerate(self.modules):
            m.d.comb += [
                matrix.mod_out[idx].eq(mod.out),
                mod.inp.eq(matrix.mod_in[idx]),
                mod.strobe.eq(matrix.done),
            ]

        # Config decode (map documented in common.py)
        m.d.comb += [
            matrix.coeff_addr.eq(self.cfg_addr[:2 * jb]),
            matrix.coeff_data.eq(self.cfg_data),
            matrix.coeff_we.eq(self.cfg_we & self.cfg_addr[15]),
        ]
        for idx, mod in enumerate(self.modules):
            m.d.comb += [
                mod.cfg_addr.eq(self.cfg_addr[:8]),
                mod.cfg_data.eq(self.cfg_data),
                mod.cfg_we.eq(self.cfg_we & ~self.cfg_addr[15]
                              & (self.cfg_addr[8:14] == idx)),
            ]

        return m


class PresetWriter(Elaboratable):
    """Plays a fixed (addr, data) write sequence after reset.

    Stand-in for the softcore: drives the same cfg bus the PicoRV32
    will drive via MMIO later.
    """

    def __init__(self, entries):
        assert len(entries) >= 1
        self.entries = entries
        self.cfg_addr = Signal(16)
        self.cfg_data = Signal(32)
        self.cfg_we = Signal()
        self.done = Signal()

    def elaborate(self, platform):
        m = Module()

        addr_rom = Array(C(a, 16) for a, _ in self.entries)
        data_rom = Array(C(d, 32) for _, d in self.entries)
        idx = Signal(range(len(self.entries) + 1))

        with m.If(idx < len(self.entries)):
            m.d.comb += [
                self.cfg_addr.eq(addr_rom[idx]),
                self.cfg_data.eq(data_rom[idx]),
                self.cfg_we.eq(1),
            ]
            m.d.sync += idx.eq(idx + 1)
        with m.Else():
            m.d.comb += self.done.eq(1)

        return m
