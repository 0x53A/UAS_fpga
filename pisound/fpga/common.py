"""Shared conventions for the modular synth.

Audio path: 24-bit signed samples (Q1.23), one sample per global tick.
Matrix coefficients: 18-bit signed Q2.16 (65536 = unity gain, range ±2).

Every module implements the same port convention (see AudioModuleBase):
    inp      : signed 24   input sample, stable for the whole sample period
    out      : signed 24   output sample, must be stable by the next tick
    strobe   : 1           one-cycle pulse per sample, fired after the matrix
                           has computed fresh inputs
    cfg_addr : 8           module-local config register address
    cfg_data : 32          config write data
    cfg_we   : 1           config write strobe
    cfg_rdata: 32          combinational readback of cfg_addr (0 if unmapped)

Modules declare their config registers in a REGS tuple of `Reg` entries and
instantiate them with `self.cfg_registers(m)`; the declaration is the single
source of truth for addresses (`python3 gen_patch.py` prints the full map).

Global config address map (16-bit addresses):
    bit 15 = 1 : patch matrix coefficient, addr[2*jb-1:0] = {dst_port, src_port}
    bit 15 = 0 : addr[13:8] = module index, addr[7:0] = module register
"""

from dataclasses import dataclass
from types import SimpleNamespace

from amaranth import *
from amaranth.utils import ceil_log2

SAMPLE_WIDTH = 24
SAMPLE_MAX = 2**(SAMPLE_WIDTH - 1) - 1
SAMPLE_MIN = -(2**(SAMPLE_WIDTH - 1))

COEFF_WIDTH = 18
COEFF_FRAC = 16          # Q2.16: 1.0 == 1 << 16
COEFF_UNITY = 1 << COEFF_FRAC

ACC_WIDTH = 48


@dataclass(frozen=True)
class Reg:
    """Declaration of one module-local config register.

    access: "rw" — CPU-written config storage, readable back (default);
            "ro" — driven by the module (via the namespace returned from
                   `cfg_registers`), CPU-readable, cfg writes ignored;
            "wo" — CPU-written config storage, reads back as 0.
    """
    addr: int
    name: str
    shape: object      # amaranth Shape / ShapeLike
    doc: str = ""
    init: int = 0
    access: str = "rw"


class AudioModuleBase(Elaboratable):
    """Port convention shared by all modules (Amaranth and foreign HDL)."""

    REGS = ()   # tuple of Reg; override in modules with config registers

    def __init__(self):
        self.inp = Signal(signed(SAMPLE_WIDTH))
        self.out = Signal(signed(SAMPLE_WIDTH))
        self.strobe = Signal()
        self.cfg_addr = Signal(8)
        self.cfg_data = Signal(32)
        self.cfg_we = Signal()
        self.cfg_rdata = Signal(32)   # combinational readback of cfg_addr

    def cfg_registers(self, m):
        """Instantiate one signal per REGS entry, with write decode for
        "rw"/"wo" registers and a readback mux for "rw"/"ro" ones. An
        "ro" register's signal is driven by the module itself, through
        the returned namespace (keyed by register name).
        """
        regs = {}
        for r in self.REGS:
            assert r.access in ("rw", "ro", "wo"), r
            sig = Signal(r.shape, name=f"cfg_{r.name}", init=r.init)
            if r.access != "ro":
                with m.If(self.cfg_we & (self.cfg_addr == r.addr)):
                    m.d.sync += sig.eq(self.cfg_data)
            regs[r.name] = sig
        readable = [r for r in self.REGS if r.access != "wo"]
        if readable:
            with m.Switch(self.cfg_addr):
                for r in readable:
                    with m.Case(r.addr):
                        m.d.comb += self.cfg_rdata.eq(regs[r.name])
        return SimpleNamespace(**regs)

    @classmethod
    def reg_addr(cls, name):
        """Module-local address of the register declared as `name`."""
        for r in cls.REGS:
            if r.name == name:
                return r.addr
        raise KeyError(f"{cls.__name__} has no register {name!r}")


def coeff_write(n_ports, dst, src, value):
    """Global cfg-bus write that sets matrix coefficient dst <- src.

    `value` is Q2.16; may be a float (converted) or an int (raw).
    """
    jb = ceil_log2(n_ports)
    if isinstance(value, float):
        value = round(value * COEFF_UNITY)
    assert -(2**(COEFF_WIDTH - 1)) <= value < 2**(COEFF_WIDTH - 1)
    return (0x8000 | (dst << jb) | src, value & 0x3FFFF)


def module_write(index, reg, value):
    """Global cfg-bus write to config register `reg` of module `index`."""
    assert 0 <= index < 64 and 0 <= reg < 256
    return ((index << 8) | reg, value & 0xFFFF_FFFF)


def add_saturated(m, domain, target, value):
    """Assign `value` to `target` in `domain`, clamped to 24-bit signed."""
    with m.If(value > SAMPLE_MAX):
        domain += target.eq(SAMPLE_MAX)
    with m.Elif(value < SAMPLE_MIN):
        domain += target.eq(SAMPLE_MIN)
    with m.Else():
        domain += target.eq(value)
