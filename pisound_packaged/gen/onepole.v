module onepole
  (input  clk,
   input  rst,
   input  strobe,
   input  [3:0] k,
   input  [23:0] in_sample,
   output [23:0] out_sample);
  reg [23:0] y;
  reg [23:0] diff_r;
  reg step2;
  wire [23:0] n7;
  wire [30:0] n8;
  wire [23:0] n9;
  wire [23:0] n10;
  wire [23:0] n11;
  wire n13;
  wire [23:0] n14;
  wire [23:0] n15;
  wire n17;
  wire [23:0] n19;
  wire [23:0] n21;
  wire n23;
  reg [23:0] n28;
  reg [23:0] n29;
  reg n30;
  assign out_sample = y; //(module output)
  /* fpga/modules/onepole.vhd:24:12  */
  always @*
    y = n28; // (isignal)
  initial
    y = 24'b000000000000000000000000;
  /* fpga/modules/onepole.vhd:25:12  */
  always @*
    diff_r = n29; // (isignal)
  initial
    diff_r = 24'b000000000000000000000000;
  /* fpga/modules/onepole.vhd:26:12  */
  always @*
    step2 = n30; // (isignal)
  initial
    step2 = 1'b0;
  /* fpga/modules/onepole.vhd:39:45  */
  assign n7 = in_sample - y;
  /* fpga/modules/onepole.vhd:42:50  */
  assign n8 = {27'b0, k};  //  uext
  /* fpga/modules/onepole.vhd:42:30  */
  assign n9 = $signed(diff_r) >>> n8;
  /* fpga/modules/onepole.vhd:42:28  */
  assign n10 = y + n9;
  /* fpga/modules/onepole.vhd:41:13  */
  assign n11 = step2 ? n10 : y;
  /* fpga/modules/onepole.vhd:41:13  */
  assign n13 = step2 ? 1'b0 : step2;
  /* fpga/modules/onepole.vhd:38:13  */
  assign n14 = strobe ? y : n11;
  /* fpga/modules/onepole.vhd:38:13  */
  assign n15 = strobe ? n7 : diff_r;
  /* fpga/modules/onepole.vhd:38:13  */
  assign n17 = strobe ? 1'b1 : n13;
  /* fpga/modules/onepole.vhd:34:13  */
  assign n19 = rst ? 24'b000000000000000000000000 : n14;
  /* fpga/modules/onepole.vhd:34:13  */
  assign n21 = rst ? 24'b000000000000000000000000 : n15;
  /* fpga/modules/onepole.vhd:34:13  */
  assign n23 = rst ? 1'b0 : n17;
  /* fpga/modules/onepole.vhd:33:9  */
  always @(posedge clk)
    n28 <= n19;
  initial
    n28 = 24'b000000000000000000000000;
  /* fpga/modules/onepole.vhd:33:9  */
  always @(posedge clk)
    n29 <= n21;
  initial
    n29 = 24'b000000000000000000000000;
  /* fpga/modules/onepole.vhd:33:9  */
  always @(posedge clk)
    n30 <= n23;
  initial
    n30 = 1'b0;
endmodule

