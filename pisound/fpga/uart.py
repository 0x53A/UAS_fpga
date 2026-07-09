"""Minimal polled UART, 8N1.

Byte-level interface in the `sync` domain (wrap in DomainRenamer for
other domains). No FIFO: a single RX holding register with a sticky
overrun flag — at 115200 baud a byte lasts ~87 us, far longer than any
polling loop.

TX: assert tx_we with tx_data while tx_ready; the byte is lost if
tx_ready is low (firmware polls first).
RX: rx_avail flags a received byte in rx_data; pulse rx_pop to release
it. A byte completing while rx_avail is still set overwrites rx_data
and sets rx_overrun (cleared on pop).
"""

from amaranth import *


class Uart(Elaboratable):
    def __init__(self, divisor):
        assert divisor >= 4
        self.divisor = divisor

        self.rx_pin = Signal(init=1)   # raw pin, synchronized internally
        self.tx_pin = Signal(init=1)

        self.tx_data = Signal(8)
        self.tx_we = Signal()
        self.tx_ready = Signal()

        self.rx_data = Signal(8)
        self.rx_avail = Signal()
        self.rx_pop = Signal()
        self.rx_overrun = Signal()

    def elaborate(self, platform):
        m = Module()
        div = self.divisor

        # --- TX -------------------------------------------------------
        tx_shift = Signal(10, init=0x3ff)  # {stop, data[7:0], start}
        tx_bits = Signal(range(11))
        tx_ctr = Signal(range(div))

        m.d.comb += self.tx_ready.eq(tx_bits == 0)
        m.d.comb += self.tx_pin.eq(tx_shift[0])

        with m.If(self.tx_we & self.tx_ready):
            m.d.sync += [
                tx_shift.eq(Cat(C(0, 1), self.tx_data, C(1, 1))),
                tx_bits.eq(10),
                tx_ctr.eq(div - 1),
            ]
        with m.Elif(tx_bits != 0):
            with m.If(tx_ctr == 0):
                m.d.sync += [
                    tx_shift.eq(Cat(tx_shift[1:], C(1, 1))),
                    tx_bits.eq(tx_bits - 1),
                    tx_ctr.eq(div - 1),
                ]
            with m.Else():
                m.d.sync += tx_ctr.eq(tx_ctr - 1)

        # --- RX -------------------------------------------------------
        rx_meta = Signal(init=1)
        rx = Signal(init=1)
        m.d.sync += [rx_meta.eq(self.rx_pin), rx.eq(rx_meta)]

        rx_shift = Signal(8)
        rx_ctr = Signal(range(div + div // 2))
        rx_bits = Signal(range(9))

        with m.FSM(name="rx_fsm"):
            with m.State("IDLE"):
                with m.If(~rx):  # start bit edge
                    m.d.sync += rx_ctr.eq(div // 2 - 1)
                    m.next = "START"
            with m.State("START"):
                with m.If(rx_ctr == 0):
                    with m.If(~rx):  # still low mid-start: genuine
                        m.d.sync += [rx_ctr.eq(div - 1), rx_bits.eq(8)]
                        m.next = "DATA"
                    with m.Else():   # glitch
                        m.next = "IDLE"
                with m.Else():
                    m.d.sync += rx_ctr.eq(rx_ctr - 1)
            with m.State("DATA"):
                with m.If(rx_ctr == 0):
                    m.d.sync += [
                        rx_shift.eq(Cat(rx_shift[1:], rx)),
                        rx_bits.eq(rx_bits - 1),
                        rx_ctr.eq(div - 1),
                    ]
                    with m.If(rx_bits == 1):
                        m.next = "STOP"
                with m.Else():
                    m.d.sync += rx_ctr.eq(rx_ctr - 1)
            with m.State("STOP"):
                with m.If(rx_ctr == 0):
                    with m.If(rx):  # valid stop bit
                        m.d.sync += [
                            self.rx_data.eq(rx_shift),
                            self.rx_overrun.eq(self.rx_avail),
                            self.rx_avail.eq(1),
                        ]
                    # framing error: drop the byte silently
                    m.next = "IDLE"
                with m.Else():
                    m.d.sync += rx_ctr.eq(rx_ctr - 1)

        with m.If(self.rx_pop):
            m.d.sync += [self.rx_avail.eq(0), self.rx_overrun.eq(0)]

        return m
