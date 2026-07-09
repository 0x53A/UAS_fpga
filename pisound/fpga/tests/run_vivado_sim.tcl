# Vivado batch-mode simulation script
# Usage: cd pisound/fpga && vivado -mode batch -source tests/run_vivado_sim.tcl
# (build/i2s_slave.v is produced by experiments/gen_verilog.py)

create_project -force tb_sim ./build/tb_sim -part xc7a100tcsg324-1

add_files build/i2s_slave.v
add_files -fileset sim_1 tests/tb_i2s_slave.vhd

set_property top tb_i2s_slave [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]

launch_simulation
# 3 test blocks x 4 frames x 20.48 us + reset -> ~250 us total
run 300 us
close_sim
close_project
