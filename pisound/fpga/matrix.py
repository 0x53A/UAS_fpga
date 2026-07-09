"""Patch matrix: routes and mixes all module outputs to all module inputs.

Conceptually every module input has one scaling unit per module output,
all summed. Physically it is a single time-multiplexed MAC sweeping an
N x N coefficient matrix in BRAM/LUTRAM: coefficient of 0 = no connection.

Timing per sample: on `tick`, all module outputs are latched, then the
MAC computes input i as sat(sum_j coeff[i][j] * out[j] >> COEFF_FRAC).
`done` pulses when all inputs are updated — the system uses it as the
module strobe, so every hop through the matrix costs exactly one sample.

Cycle cost: ~n*(3n+1) clocks per sample (non-pipelined MAC, 3 clocks per
coefficient). At 100 MHz / 48 kHz (2083 clocks per sample) that supports
n <= 25; pipelining the MAC to ~n^2 clocks is the known next step if we
need more ports.
"""

from amaranth import *
from amaranth.lib.memory import Memory
from amaranth.utils import ceil_log2

from common import (
    SAMPLE_WIDTH, COEFF_WIDTH, COEFF_FRAC, ACC_WIDTH, add_saturated,
)


class PatchMatrix(Elaboratable):
    def __init__(self, n_ports):
        assert n_ports >= 2
        self.n = n_ports
        self.jb = ceil_log2(n_ports)

        self.tick = Signal()   # in: one-cycle pulse per sample
        self.done = Signal()   # out: one-cycle pulse, inputs updated

        self.mod_out = [Signal(signed(SAMPLE_WIDTH), name=f"mod_out{k}")
                        for k in range(n_ports)]
        self.mod_in = [Signal(signed(SAMPLE_WIDTH), name=f"mod_in{k}")
                       for k in range(n_ports)]

        # Coefficient write port: addr = {dst_port, src_port}, Q2.16 data
        self.coeff_addr = Signal(2 * self.jb)
        self.coeff_data = Signal(signed(COEFF_WIDTH))
        self.coeff_we = Signal()

    def elaborate(self, platform):
        m = Module()
        n = self.n

        m.submodules.coeff_mem = mem = Memory(
            shape=signed(COEFF_WIDTH), depth=2**(2 * self.jb), init=[])
        wr = mem.write_port()
        rd = mem.read_port()

        m.d.comb += [
            wr.addr.eq(self.coeff_addr),
            wr.data.eq(self.coeff_data),
            wr.en.eq(self.coeff_we),
            rd.en.eq(1),
        ]

        out_vec = Array(Signal(signed(SAMPLE_WIDTH), name=f"latched{k}")
                        for k in range(n))
        mod_in_arr = Array(self.mod_in)

        i = Signal(self.jb)  # destination port (matrix row)
        j = Signal(self.jb)  # source port (matrix column)
        prod = Signal(signed(SAMPLE_WIDTH + COEFF_WIDTH))
        acc = Signal(signed(ACC_WIDTH))

        m.d.comb += rd.addr.eq(Cat(j, i))
        m.d.sync += self.done.eq(0)

        with m.FSM():
            with m.State("IDLE"):
                with m.If(self.tick):
                    m.d.sync += [ov.eq(mo)
                                 for ov, mo in zip(out_vec, self.mod_out)]
                    m.d.sync += [i.eq(0), j.eq(0), acc.eq(0)]
                    m.next = "READ"

            with m.State("READ"):
                # coeff[i][j] address presented, data arrives next cycle
                m.next = "MUL"

            with m.State("MUL"):
                m.d.sync += prod.eq(rd.data * out_vec[j])
                m.next = "ACC"

            with m.State("ACC"):
                m.d.sync += acc.eq(acc + prod)
                with m.If(j == n - 1):
                    m.next = "ROW"
                with m.Else():
                    m.d.sync += j.eq(j + 1)
                    m.next = "READ"

            with m.State("ROW"):
                add_saturated(m, m.d.sync, mod_in_arr[i], acc >> COEFF_FRAC)
                m.d.sync += [acc.eq(0), j.eq(0)]
                with m.If(i == n - 1):
                    m.d.sync += self.done.eq(1)
                    m.next = "IDLE"
                with m.Else():
                    m.d.sync += i.eq(i + 1)
                    m.next = "READ"

        return m
