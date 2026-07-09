"""PicoRV32 SoC for the modular synth.

The CPU cannot close timing at the 100 MHz audio clock (~75-80 MHz max
on this flow), so it runs in its own PLL-derived 20 MHz `cpu` domain.
Config-bus writes cross into the 100 MHz `sync` domain through
CfgBridge, a toggle-handshake CDC; the CPU bus stalls until the write
has landed, so firmware uses plain stores with no polling.

Memory map (CPU view):
    0x0000_0000..0x0000_7fff  ROM, 32 KiB (BRAM, init from firmware hex)
    0x1000_0000..0x1000_3fff  RAM, 16 KiB (BRAM)
    0x4000_0000  SWITCHES  ro  bits 15:0
    0x4000_0004  LEDS      rw  bits 15:0
    0x4000_0008  BUTTONS   ro  bits 4:0 = center, up, left, right, down
    0x4000_000c  MS_TIMER  ro  milliseconds since boot, wraps at 2^32
                              (the rdcycle CSR also exists, but counts
                              cycles and wraps every ~215 s)
    0x4000_0010  UART_STATUS ro  bit0 = TX_READY, bit1 = RX_AVAIL,
                                 bit2 = RX_OVERRUN (sticky until pop)
    0x4000_0014  UART_TX     wo  low byte sent if TX_READY (else lost)
    0x4000_0018  UART_RX     ro  received byte; reading pops it

UART: 115200 8N1 on the board's FTDI (second channel of the JTAG USB
cable, shows up as /dev/ttyUSB*).
    0x5000_0000..0x5003_ffff  cfg window, wo: word index = cfg addr
                              (map in common.py; reads return 0)

The `cpu` clock net is named `clk_cpu`; the board build must constrain
it via `create_clock -period 50.0 [get_nets clk_cpu]` (see
xray_platform.extra_xdc), or nextpnr holds it to the global 100 MHz
target and errors out.
"""

from pathlib import Path

from amaranth import *
from amaranth.lib.memory import Memory

from uart import Uart

ROM_WORDS = 8192   # 32 KiB
RAM_WORDS = 4096   # 16 KiB

ROM_BASE = 0x0000_0000
RAM_BASE = 0x1000_0000
MMIO_BASE = 0x4000_0000
CFG_BASE = 0x5000_0000
CPU_FREQ_MHZ = 20
UART_BAUD = 115200

PICORV32_V = (Path(__file__).resolve().parent
              / "third_party/picorv32/picorv32.v")


def load_firmware_hex(path, rom_words=ROM_WORDS):
    words = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line:
            words.append(int(line, 16))
    if len(words) > rom_words:
        raise ValueError(f"{path}: {len(words)} words, ROM holds {rom_words}")
    return words + [0x00000013] * (rom_words - len(words))


class CfgBridge(Elaboratable):
    """Cfg-bus write CDC, cpu domain -> sync domain.

    Toggle handshake, one write in flight. addr/data are latched in the
    cpu domain on `in_we` and are stable several sync cycles before the
    synchronized toggle produces the `out_we` pulse (standard
    multi-cycle-path formulation). `busy` stays high until the sync
    side's acknowledge toggle has crossed back.
    """

    def __init__(self):
        self.in_addr = Signal(16)   # cpu domain
        self.in_data = Signal(32)
        self.in_we = Signal()       # one-cycle pulse; only legal when ~busy
        self.busy = Signal()

        self.out_addr = Signal(16)  # sync domain
        self.out_data = Signal(32)
        self.out_we = Signal()      # one-cycle pulse

    def elaborate(self, platform):
        m = Module()

        addr_l = Signal(16)
        data_l = Signal(32)
        req_t = Signal()
        with m.If(self.in_we & ~self.busy):
            m.d.cpu += [
                addr_l.eq(self.in_addr),
                data_l.eq(self.in_data),
                req_t.eq(~req_t),
            ]

        req_meta = Signal()
        req_s = Signal()
        req_d = Signal()
        m.d.sync += [
            req_meta.eq(req_t),
            req_s.eq(req_meta),
            req_d.eq(req_s),
        ]
        m.d.comb += [
            self.out_addr.eq(addr_l),
            self.out_data.eq(data_l),
            self.out_we.eq(req_s ^ req_d),
        ]

        ack_meta = Signal()
        ack_s = Signal()
        m.d.cpu += [
            ack_meta.eq(req_s),
            ack_s.eq(ack_meta),
        ]
        m.d.comb += self.busy.eq(req_t ^ ack_s)
        return m


class PicoSoC(Elaboratable):
    """PicoRV32 + ROM/RAM + board MMIO + cfg-bus bridge.

    Creates the `cpu` clock domain (PLL, 100 -> CPU_FREQ_MHZ) and owns
    the board LEDs/switches/buttons. The cfg outputs live in the sync
    domain, ready to feed ModularSystem.
    """

    def __init__(self, firmware_hex):
        self.firmware_hex = Path(firmware_hex)

        self.cfg_addr = Signal(16)  # sync domain
        self.cfg_data = Signal(32)
        self.cfg_we = Signal()

    def elaborate(self, platform):
        m = Module()

        platform.add_file("picorv32.v", PICORV32_V.read_text())

        # --- cpu clock domain -------------------------------------------
        m.domains.cpu = ClockDomain("cpu")
        pll_fb = Signal()
        pll_fb_buf = Signal()
        pll_clk0 = Signal()
        pll_locked = Signal()
        # Named net so the XDC create_clock constraint can find it.
        cpu_clk = Signal(name="clk_cpu")
        m.submodules.pll = Instance(
            "PLLE2_BASE",
            p_CLKIN1_PERIOD=10.0,
            p_DIVCLK_DIVIDE=1,
            p_CLKFBOUT_MULT=8,       # 100 MHz -> 800 MHz VCO
            p_CLKOUT0_DIVIDE=800 // CPU_FREQ_MHZ,
            p_CLKOUT0_DUTY_CYCLE=0.5,
            i_CLKIN1=ClockSignal("sync"),
            i_CLKFBIN=pll_fb_buf,
            i_PWRDWN=0,
            i_RST=ResetSignal("sync"),
            o_CLKFBOUT=pll_fb,
            o_CLKOUT0=pll_clk0,
            o_LOCKED=pll_locked,
        )
        m.submodules.pll_fb_buf = Instance("BUFG", i_I=pll_fb, o_O=pll_fb_buf)
        m.submodules.cpu_clk_buf = Instance("BUFG", i_I=pll_clk0, o_O=cpu_clk)
        m.d.comb += [
            ClockSignal("cpu").eq(cpu_clk),
            ResetSignal("cpu").eq(~pll_locked),
        ]

        # --- board I/O ----------------------------------------------------
        switches = [platform.request("switch", i) for i in range(16)]
        leds = [platform.request("led", i) for i in range(16)]
        buttons = [
            platform.request("button_center"),
            platform.request("button_up"),
            platform.request("button_left"),
            platform.request("button_right"),
            platform.request("button_down"),
        ]

        switch_meta = Signal(16)
        switch_sync = Signal(16)
        button_meta = Signal(5)
        button_sync = Signal(5)
        led_reg = Signal(16)
        m.d.cpu += [
            switch_meta.eq(Cat(*(sw.i for sw in switches))),
            switch_sync.eq(switch_meta),
            button_meta.eq(Cat(*(b.i for b in buttons))),
            button_sync.eq(button_meta),
        ]
        for i, led in enumerate(leds):
            m.d.comb += led.o.eq(led_reg[i])

        # --- UART -------------------------------------------------------
        uart_pins = platform.request("uart")
        m.submodules.uart = uart = DomainRenamer("cpu")(
            Uart(divisor=round(CPU_FREQ_MHZ * 1e6 / UART_BAUD)))
        m.d.comb += [
            uart.rx_pin.eq(uart_pins.rx.i),
            uart_pins.tx.o.eq(uart.tx_pin),
        ]

        # --- ms timer ---------------------------------------------------
        ms_div = Signal(range(CPU_FREQ_MHZ * 1000))
        ms_ctr = Signal(32)
        with m.If(ms_div == CPU_FREQ_MHZ * 1000 - 1):
            m.d.cpu += [ms_div.eq(0), ms_ctr.eq(ms_ctr + 1)]
        with m.Else():
            m.d.cpu += ms_div.eq(ms_div + 1)

        # --- memories -------------------------------------------------
        rom = Memory(shape=32, depth=ROM_WORDS,
                     init=load_firmware_hex(self.firmware_hex))
        ram = Memory(shape=32, depth=RAM_WORDS, init=[0] * RAM_WORDS)
        rom_r = rom.read_port(domain="cpu")
        ram_r = ram.read_port(domain="cpu")
        ram_w = ram.write_port(domain="cpu", granularity=8)
        m.submodules.rom = rom
        m.submodules.ram = ram

        # --- CPU ------------------------------------------------------
        reset_counter = Signal(8)
        resetn = Signal()
        with m.If(reset_counter != 0xff):
            m.d.cpu += reset_counter.eq(reset_counter + 1)
        m.d.comb += resetn.eq(reset_counter == 0xff)

        mem_valid = Signal()
        mem_ready = Signal()
        mem_addr = Signal(32)
        mem_wdata = Signal(32)
        mem_wstrb = Signal(4)
        mem_rdata = Signal(32)
        trap = Signal()

        m.submodules.cpu = Instance(
            "picorv32",
            p_COMPRESSED_ISA=1,
            p_ENABLE_MUL=1,
            p_ENABLE_DIV=1,
            p_TWO_CYCLE_ALU=1,
            p_TWO_CYCLE_COMPARE=1,
            p_ENABLE_COUNTERS=1,
            p_ENABLE_COUNTERS64=0,
            p_PROGADDR_RESET=ROM_BASE,
            p_STACKADDR=RAM_BASE + RAM_WORDS * 4,
            i_clk=ClockSignal("cpu"),
            i_resetn=resetn,
            o_trap=trap,
            o_mem_valid=mem_valid,
            i_mem_ready=mem_ready,
            o_mem_addr=mem_addr,
            o_mem_wdata=mem_wdata,
            o_mem_wstrb=mem_wstrb,
            i_mem_rdata=mem_rdata,
            i_pcpi_wr=0,
            i_pcpi_rd=0,
            i_pcpi_wait=0,
            i_pcpi_ready=0,
            i_irq=0,
        )

        # --- bus adapter ------------------------------------------------
        m.submodules.bridge = bridge = CfgBridge()
        m.d.comb += [
            self.cfg_addr.eq(bridge.out_addr),
            self.cfg_data.eq(bridge.out_data),
            self.cfg_we.eq(bridge.out_we),
        ]

        req_pending = Signal()
        req_addr = Signal(32)
        req_wdata = Signal(32)
        req_wstrb = Signal(4)
        req_is_rom = Signal()
        req_is_ram = Signal()
        req_is_mmio = Signal()
        req_is_cfg = Signal()
        req_mmio_word = Signal(4)

        addr_word = mem_addr[2:]
        rom_sel = (mem_addr >= ROM_BASE) & (mem_addr < ROM_BASE + ROM_WORDS * 4)
        ram_sel = (mem_addr >= RAM_BASE) & (mem_addr < RAM_BASE + RAM_WORDS * 4)
        mmio_sel = (mem_addr >= MMIO_BASE) & (mem_addr < MMIO_BASE + 0x1000)
        cfg_sel = (mem_addr >= CFG_BASE) & (mem_addr < CFG_BASE + 0x4_0000)

        accept = ~req_pending & mem_valid

        m.d.comb += [
            rom_r.addr.eq(addr_word[:13]),
            ram_r.addr.eq(addr_word[:12]),
            ram_w.addr.eq(req_addr[2:14]),
            ram_w.data.eq(req_wdata),
            ram_w.en.eq((req_is_ram & req_pending & mem_ready).replicate(4)
                        & req_wstrb),
            # Fire the CDC on the accept edge; the protocol guarantees
            # the bridge is idle (the previous cfg write only completed
            # once busy fell).
            bridge.in_addr.eq(mem_addr[2:18]),
            bridge.in_data.eq(mem_wdata),
            bridge.in_we.eq(accept & cfg_sel & (mem_wstrb != 0)),
            # Everything acks after one cycle except cfg writes, which
            # stall until the write has landed in the sync domain.
            mem_ready.eq(req_pending & ~(req_is_cfg & bridge.busy)),
        ]

        with m.If(accept):
            m.d.cpu += [
                req_pending.eq(1),
                req_addr.eq(mem_addr),
                req_wdata.eq(mem_wdata),
                req_wstrb.eq(mem_wstrb),
                req_is_rom.eq(rom_sel),
                req_is_ram.eq(ram_sel),
                req_is_mmio.eq(mmio_sel),
                req_is_cfg.eq(cfg_sel),
                req_mmio_word.eq(mem_addr[2:6]),
            ]
        with m.Elif(req_pending & mem_ready):
            m.d.cpu += req_pending.eq(0)

        with m.If(req_pending & req_is_mmio & (req_wstrb != 0)):
            with m.Switch(req_mmio_word):
                with m.Case(0x1):
                    m.d.cpu += led_reg.eq(req_wdata[:16])

        mmio_write = req_pending & req_is_mmio & (req_wstrb != 0)
        mmio_read = req_pending & req_is_mmio & (req_wstrb == 0)
        m.d.comb += [
            uart.tx_data.eq(req_wdata[:8]),
            uart.tx_we.eq(mmio_write & (req_mmio_word == 0x5)),
            # a read of UART_RX pops the holding register
            uart.rx_pop.eq(mmio_read & (req_mmio_word == 0x6)),
        ]

        with m.If(req_is_rom):
            m.d.comb += mem_rdata.eq(rom_r.data)
        with m.Elif(req_is_ram):
            m.d.comb += mem_rdata.eq(ram_r.data)
        with m.Elif(req_is_mmio):
            with m.Switch(req_mmio_word):
                with m.Case(0x0):
                    m.d.comb += mem_rdata.eq(switch_sync)
                with m.Case(0x1):
                    m.d.comb += mem_rdata.eq(led_reg)
                with m.Case(0x2):
                    m.d.comb += mem_rdata.eq(button_sync)
                with m.Case(0x3):
                    m.d.comb += mem_rdata.eq(ms_ctr)
                with m.Case(0x4):
                    m.d.comb += mem_rdata.eq(Cat(
                        uart.tx_ready, uart.rx_avail, uart.rx_overrun))
                with m.Case(0x6):
                    m.d.comb += mem_rdata.eq(uart.rx_data)
                with m.Default():
                    m.d.comb += mem_rdata.eq(0)
        with m.Else():
            m.d.comb += mem_rdata.eq(0)

        # Show a CPU trap by forcing all LEDs on.
        with m.If(trap):
            m.d.cpu += led_reg.eq(0xffff)

        return m
