#!/usr/bin/env bash
set -euo pipefail

: "${DB_DIR:=/usr/share/nextpnr/prjxray-db}"
: "${CHIPDB_DIR:=/usr/share/nextpnr/xilinx-chipdb}"
: "${GHDL:=ghdl}"
: "${YOSYS:=yosys}"
: "${NEXTPNR_XILINX:=nextpnr-xilinx}"
: "${FASM2FRAMES:=fasm2frames}"
: "${XC7FRAMES2BIT:=xc7frames2bit}"

mkdir -p build
cp top.xdc build/top.xdc

cd build

"$GHDL" -a --std=08 ../top.vhd
"$GHDL" --synth --std=08 --out=verilog top > top.v
sed -i \
    -e 's/\\clk100_0__io\\/clk100_0__io/g' \
    -e 's/\\rst_0__io\\/rst_0__io/g' \
    -e 's/\\led_0__io\\/led_0__io/g' \
    top.v
"$YOSYS" -p "read_verilog top.v; synth_xilinx -flatten -abc9 -nobram -arch xc7 -top top; write_json top.json"
"$NEXTPNR_XILINX" --chipdb "$CHIPDB_DIR/xc7a100t.bin" --xdc top.xdc --json top.json --write top_routed.json --fasm top.fasm
"$FASM2FRAMES" --part xc7a100tcsg324-1 --db-root "$DB_DIR/artix7" top.fasm > top.frames
"$XC7FRAMES2BIT" --part_file "$DB_DIR/artix7/xc7a100tcsg324-1/part.yaml" --part_name xc7a100tcsg324-1 --frm_file top.frames --output_file top.bit
