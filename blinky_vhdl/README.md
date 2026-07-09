# VHDL Blinky

Nexys 4 DDR smoke test using VHDL with the same openXC7 backend as the
Amaranth `blinky` example.

```sh
cd blinky_vhdl
./build.sh
openFPGALoader -b nexys_a7_100 build/top.bit
```

The design uses the 100 MHz board clock on `E3`, reset on `C12`, and LED 0 on
`H17`. GHDL elaborates the VHDL into Verilog, then Yosys, nextpnr-xilinx, and
prjxray produce `build/top.bit`.
