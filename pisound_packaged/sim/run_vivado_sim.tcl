# Usage from pisound_packaged/:
#   vivado -mode batch -source sim/run_vivado_sim.tcl

create_project -force tb_sim ./vivado_sim/tb_sim -part xc7a100tcsg324-1

add_files gen/i2s_slave.v
add_files -fileset sim_1 sim/tb_i2s_slave.vhd

set_property top tb_i2s_slave [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]

launch_simulation
run 300 us
close_sim
close_project
