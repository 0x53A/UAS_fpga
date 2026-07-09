"""PicoRV32 RV32IMC soft-core demo for the Nexys 4 DDR board."""

from pathlib import Path

from amaranth import *
from amaranth.build import Attrs, PinsN, Resource
from amaranth.lib.memory import Memory
from amaranth_boards.nexys4ddr import Nexys4DDRPlatform


ROM_WORDS = 8192   # 32 KiB
RAM_WORDS = 4096   # 16 KiB

ROM_BASE = 0x0000_0000
RAM_BASE = 0x1000_0000
MMIO_BASE = 0x4000_0000
CPU_FREQ_MHZ = 20


def load_firmware_hex(path):
    if not path.exists():
        return [0x00000013] * ROM_WORDS  # nop padding for elaboration-only use

    words = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            words.append(int(line, 16))

    if len(words) > ROM_WORDS:
        raise ValueError(f"{path} contains {len(words)} words, ROM holds {ROM_WORDS}")
    return words + [0x00000013] * (ROM_WORDS - len(words))


class PicoSoc(Elaboratable):
    def __init__(self, firmware_hex):
        self.firmware_hex = Path(firmware_hex)

    def elaborate(self, platform):
        m = Module()

        platform.add_file(
            "picorv32.v",
            Path(__file__).parent.joinpath("third_party/picorv32/picorv32.v").read_text(),
        )
        platform.add_resources([
            Resource(
                "seven_seg_anode", i,
                PinsN(pin, dir="o"),
                Attrs(IOSTANDARD="LVCMOS33"),
            )
            for i, pin in enumerate(["J17", "J18", "T9", "J14", "P14", "T14", "K2", "U13"])
        ])

        m.domains.cpu = ClockDomain("cpu")
        pll_fb = Signal()
        pll_fb_buf = Signal()
        pll_clk0 = Signal()
        pll_locked = Signal()
        cpu_clk = Signal()
        m.submodules.pll = Instance(
            "PLLE2_BASE",
            p_CLKIN1_PERIOD=10.0,
            p_DIVCLK_DIVIDE=1,
            p_CLKFBOUT_MULT=8,      # 100 MHz -> 800 MHz VCO
            p_CLKOUT0_DIVIDE=40,    # 800 MHz / 40 = CPU_FREQ_MHZ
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

        switches = [platform.request("switch", i) for i in range(16)]
        leds = [platform.request("led", i) for i in range(16)]
        buttons = [
            platform.request("button_center"),
            platform.request("button_up"),
            platform.request("button_left"),
            platform.request("button_right"),
            platform.request("button_down"),
        ]
        seg = platform.request("display_7seg")
        anodes = [platform.request("seven_seg_anode", i) for i in range(8)]

        switch_word = Signal(32)
        button_word = Signal(32)
        led_reg = Signal(16)
        seven_seg_regs = Array(Signal(4, name=f"seven_seg_{i}") for i in range(8))
        switch_meta = Signal(16)
        switch_sync = Signal(16)
        button_meta = Signal(5)
        button_sync = Signal(5)

        m.d.comb += [
            switch_word.eq(switch_sync),
            button_word.eq(button_sync),
        ]
        m.d.cpu += [
            switch_meta.eq(Cat(*(sw.i for sw in switches))),
            switch_sync.eq(switch_meta),
            button_meta.eq(Cat(*(button.i for button in buttons))),
            button_sync.eq(button_meta),
        ]
        for i, led in enumerate(leds):
            m.d.comb += led.o.eq(led_reg[i])

        scan_counter = Signal(17)
        scan_digit = Signal(3)
        digit_value = Signal(4)
        segments = Signal(8)

        m.d.cpu += scan_counter.eq(scan_counter + 1)
        m.d.comb += [
            scan_digit.eq(scan_counter[14:17]),
            digit_value.eq(seven_seg_regs[scan_digit]),
        ]

        with m.Switch(digit_value):
            with m.Case(1):
                m.d.comb += segments.eq(0b0000_0110)
            with m.Case(2):
                m.d.comb += segments.eq(0b0101_1011)
            with m.Case(3):
                m.d.comb += segments.eq(0b0100_1111)
            with m.Case(4):
                m.d.comb += segments.eq(0b0110_0110)
            with m.Case(5):
                m.d.comb += segments.eq(0b0110_1101)
            with m.Case(6):
                m.d.comb += segments.eq(0b0111_1101)
            with m.Case(7):
                m.d.comb += segments.eq(0b0000_0111)
            with m.Case(8):
                m.d.comb += segments.eq(0b0111_1111)
            with m.Case(9):
                m.d.comb += segments.eq(0b0110_1111)
            with m.Case(10):
                m.d.comb += segments.eq(0b0011_1111)
            with m.Default():
                m.d.comb += segments.eq(0)

        m.d.comb += [
            seg.a.o.eq(segments[0]),
            seg.b.o.eq(segments[1]),
            seg.c.o.eq(segments[2]),
            seg.d.o.eq(segments[3]),
            seg.e.o.eq(segments[4]),
            seg.f.o.eq(segments[5]),
            seg.g.o.eq(segments[6]),
            seg.dp.o.eq(0),
        ]
        for i, anode in enumerate(anodes):
            m.d.comb += anode.o.eq(scan_digit == i)

        rom = Memory(shape=32, depth=ROM_WORDS, init=load_firmware_hex(self.firmware_hex))
        ram = Memory(shape=32, depth=RAM_WORDS, init=[0] * RAM_WORDS)
        rom_r = rom.read_port(domain="cpu")
        ram_r = ram.read_port(domain="cpu")
        ram_w = ram.write_port(domain="cpu", granularity=8)
        m.submodules.rom = rom
        m.submodules.ram = ram

        reset_counter = Signal(8, reset=0)
        resetn = Signal(reset=0)
        with m.If(reset_counter != 0xff):
            m.d.cpu += reset_counter.eq(reset_counter + 1)
        m.d.comb += resetn.eq(reset_counter == 0xff)

        mem_valid = Signal()
        mem_instr = Signal()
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
            o_mem_instr=mem_instr,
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

        req_pending = Signal()
        req_addr = Signal(32)
        req_wdata = Signal(32)
        req_wstrb = Signal(4)
        req_is_rom = Signal()
        req_is_ram = Signal()
        req_is_mmio = Signal()
        req_mmio_word = Signal(4)

        addr_word = mem_addr[2:]
        rom_sel = (mem_addr >= ROM_BASE) & (mem_addr < ROM_BASE + ROM_WORDS * 4)
        ram_sel = (mem_addr >= RAM_BASE) & (mem_addr < RAM_BASE + RAM_WORDS * 4)
        mmio_sel = (mem_addr >= MMIO_BASE) & (mem_addr < MMIO_BASE + 0x1000)

        m.d.comb += [
            mem_ready.eq(req_pending),
            rom_r.addr.eq(addr_word[:13]),
            ram_r.addr.eq(addr_word[:12]),
            ram_w.addr.eq(req_addr[2:14]),
            ram_w.data.eq(req_wdata),
            ram_w.en.eq((req_is_ram & req_pending).replicate(4) & req_wstrb),
        ]

        with m.If(~req_pending & mem_valid):
            m.d.cpu += [
                req_pending.eq(1),
                req_addr.eq(mem_addr),
                req_wdata.eq(mem_wdata),
                req_wstrb.eq(mem_wstrb),
                req_is_rom.eq(rom_sel),
                req_is_ram.eq(ram_sel),
                req_is_mmio.eq(mmio_sel),
                req_mmio_word.eq(mem_addr[2:6]),
            ]
        with m.Elif(req_pending):
            m.d.cpu += req_pending.eq(0)

        with m.If(req_pending & req_is_mmio & (req_wstrb != 0)):
            with m.Switch(req_mmio_word):
                with m.Case(0x1):
                    m.d.cpu += led_reg.eq(req_wdata[:16])
                with m.Case(0x4, 0x5, 0x6, 0x7, 0x8, 0x9, 0xa, 0xb):
                    m.d.cpu += seven_seg_regs[req_mmio_word - 0x4].eq(req_wdata[:4])

        with m.If(req_is_rom):
            m.d.comb += mem_rdata.eq(rom_r.data)
        with m.Elif(req_is_ram):
            m.d.comb += mem_rdata.eq(ram_r.data)
        with m.Elif(req_is_mmio):
            with m.Switch(req_mmio_word):
                with m.Case(0x0):
                    m.d.comb += mem_rdata.eq(switch_word)
                with m.Case(0x1):
                    m.d.comb += mem_rdata.eq(led_reg)
                with m.Case(0x2):
                    m.d.comb += mem_rdata.eq(button_word)
                with m.Case(0x4, 0x5, 0x6, 0x7, 0x8, 0x9, 0xa, 0xb):
                    m.d.comb += mem_rdata.eq(seven_seg_regs[req_mmio_word - 0x4])
                with m.Default():
                    m.d.comb += mem_rdata.eq(0)
        with m.Else():
            m.d.comb += mem_rdata.eq(0)

        # Show a CPU trap by forcing all LEDs on. Normal firmware owns LEDs.
        with m.If(trap):
            m.d.cpu += led_reg.eq(0xffff)

        return m


if __name__ == "__main__":
    here = Path(__file__).parent
    platform = Nexys4DDRPlatform(toolchain="Xray")
    platform._xray_command_templates = [
        template.replace(
            "--fasm {{name}}.fasm",
            f"--fasm {{{{name}}}}.fasm\n            --freq {CPU_FREQ_MHZ}",
        )
        for template in platform._xray_command_templates
    ]
    platform.build(PicoSoc(here / "firmware.hex"), name="top", build_dir=here / "build", do_program=False)
