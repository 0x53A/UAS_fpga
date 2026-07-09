# Third-Party Components

This project vendors external source so that `pisound/` builds standalone.

## PicoRV32

- **File:** `fpga/third_party/picorv32/picorv32.v` (single self-contained Verilog
  file, ~3050 lines)
- **Role:** the RISC-V soft CPU core (configured RV32IMC) that runs the
  patch/control firmware.
- **Author / copyright:** Claire Xenia Wolf <claire@yosyshq.com>, © 2015.
- **Upstream:** YosysHQ PicoRV32 — https://github.com/YosysHQ/picorv32
- **License:** ISC (permissive). The full license text is retained verbatim in
  the file header, as the license requires. Reproduced here for convenience:

  > Permission to use, copy, modify, and/or distribute this software for any
  > purpose with or without fee is hereby granted, provided that the above
  > copyright notice and this permission notice appear in all copies.
  >
  > THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES …

The file is used unmodified.

## Everything else

All other HDL (Amaranth Python, the VHDL one-pole filter), the Rust firmware,
the I2S core, and the build tooling under `scripts/` are original work for this
project.
