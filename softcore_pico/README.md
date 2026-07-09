# PicoRV32 soft-core bring-up

This project instantiates a PicoRV32 `RV32IMC` core on the Nexys 4 DDR /
Nexys A7-100T board and runs a raw `no_std` Rust firmware image from FPGA
ROM.

The first firmware mirrors the 16 slide switches into the 16 LEDs through
memory-mapped registers. This proves the full path:

```text
Rust firmware -> PicoRV32 -> MMIO register block -> board LEDs
board switches -> MMIO register block -> Rust firmware
```

## Memory map

```text
0x0000_0000..0x0000_7fff  ROM, 32 KiB, initialized from firmware.hex
0x1000_0000..0x1000_3fff  RAM, 16 KiB

0x4000_0000  SWITCHES     read-only, bits 15:0
0x4000_0004  LEDS         read/write, bits 15:0
0x4000_0008  BUTTONS      read-only, bits 4:0 = center, up, left, right, down
0x4000_0010  7SEG0        read/write, value 0..10
0x4000_0014  7SEG1        read/write, value 0..10
0x4000_0018  7SEG2        read/write, value 0..10
0x4000_001c  7SEG3        read/write, value 0..10
0x4000_0020  7SEG4        read/write, value 0..10
0x4000_0024  7SEG5        read/write, value 0..10
0x4000_0028  7SEG6        read/write, value 0..10
0x4000_002c  7SEG7        read/write, value 0..10
```

For seven-segment digits, firmware writes semantic display values, not raw pin
patterns:

```text
0      all segments off
1..9   show that decimal digit
10     show decimal 0
other  all segments off
```

The HDL owns the digit-to-segment decode, active-low board polarity, and
multiplexed anode scanning. For example, writing `6` to `7SEG0` displays a `6`
on digit 0.

## Build

From the repo dev shell:

```sh
cd softcore_pico
./build.sh
```

The firmware build needs the Rust target:

```sh
rustup target add riscv32imc-unknown-none-elf
```

The FPGA build emits `fpga/build/top.bit`.

Program the board with:

```sh
openFPGALoader -b nexys_a7_100 fpga/build/top.bit
```

## Clocking

The board's 100 MHz oscillator remains the input clock. A Xilinx `PLLE2_BASE`
generates a 20 MHz CPU clock, and the PLL output is routed through a global
`BUFG` before feeding the Amaranth `cpu` clock domain. PicoRV32, ROM, RAM,
MMIO registers, and seven-segment scan state all live in that `cpu` domain.
The generated Xray build script passes `--freq 20` to nextpnr so place-and-route
targets the CPU clock rate.

Switch and button inputs are asynchronous to the CPU clock, so each input vector
is passed through a two-flop synchronizer before software can read it. LED and
seven-segment outputs are driven by registers in the CPU domain.

The openXC7 flow currently emits ROM/RAM without BRAM inference for this design,
so the generated bitstream uses LUT/FF resources rather than block RAM. That is
functional for bring-up, but BRAM inference is the obvious next resource cleanup.

## Notes

PicoRV32 uses its own simple memory interface here, not AXI/Wishbone. The bus
adapter acknowledges every transaction after one clock and decodes ROM, RAM,
and MMIO locally.
