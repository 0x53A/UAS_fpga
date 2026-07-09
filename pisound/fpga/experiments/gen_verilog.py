"""Generate standalone Verilog for individual modules (for Vivado simulation)."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from amaranth import *
from amaranth.back.verilog import convert

from i2s import I2SSlave
from sine_gen import SineGen


def gen_i2s():
    dut = I2SSlave()
    v = convert(dut, name="i2s_slave", ports=[
        dut.bclk, dut.lrclk, dut.dout, dut.din,
        dut.sample_out_l, dut.sample_out_r,
        dut.sample_in_l, dut.sample_in_r,
        dut.sample_valid,
    ])
    with open("build/i2s_slave.v", "w") as f:
        f.write(v)
    print("wrote build/i2s_slave.v")


def gen_sine():
    dut = SineGen()
    v = convert(dut, name="sine_gen", ports=[
        dut.phase_inc, dut.enable, dut.sample_req,
        dut.sample_l, dut.sample_r,
    ])
    with open("build/sine_gen.v", "w") as f:
        f.write(v)
    print("wrote build/sine_gen.v")


if __name__ == "__main__":
    gen_i2s()
    gen_sine()
