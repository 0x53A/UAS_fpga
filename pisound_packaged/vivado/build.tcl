# Usage from pisound_packaged/:
#   vivado -mode batch -source vivado/build.tcl

file mkdir vivado_out

read_verilog gen/onepole.v
read_verilog gen/volume_detection.v
read_verilog gen/top.v

read_xdc gen/top.xdc
read_xdc gen/timing.xdc

synth_design -top top -part xc7a100tcsg324-1
opt_design
place_design
route_design

report_timing_summary -file vivado_out/timing.rpt
report_utilization -file vivado_out/utilization.rpt
write_bitstream -force vivado_out/top.bit
