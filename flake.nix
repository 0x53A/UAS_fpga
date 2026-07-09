{
  description = "UAS FPGA — Nexys 4 DDR (Artix-7 XC7A100T) with Amaranth + open-source toolchain";

  inputs = {
    nixpkgs.url = "nixpkgs/nixos-unstable";
    openxc7.url = "github:openXC7/toolchain-nix";
  };

  outputs = { self, nixpkgs, openxc7 }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      xc7 = openxc7.packages.${system};
      # The openXC7 flake pins its own nixpkgs (with Python 3.12).
      # prjxray/fasm tools use that Python, so we need its site-packages.
      xc7pkgs = import openxc7.inputs.nixpkgs { inherit system; };
    in {
      devShells.${system}.default = pkgs.mkShell {
        buildInputs = [
          # -- Open-source Xilinx 7-series toolchain (openXC7) --
          xc7.nextpnr-xilinx
          xc7.prjxray
          xc7.fasm

          # -- Synthesis --
          pkgs.yosys
          pkgs.ghdl

          # -- HDL framework --
          pkgs.python313Packages.amaranth
          pkgs.python313Packages.amaranth-boards
          pkgs.python313Packages.amaranth-soc

          # -- Programming / flashing --
          pkgs.openfpgaloader

          # -- Simulation & waveforms --
          pkgs.iverilog
          pkgs.gtkwave

          # -- Dev convenience --
          pkgs.python313Packages.ipython
        ];

        shellHook =
          let
            chipdb = xc7.nextpnr-xilinx-chipdb.artix7;
          in ''
            # Amaranth Xray backend uses $DB_DIR and $CHIPDB_DIR in its build scripts.
            # The openXC7 chipdb names files as xc7a100tcsg324.bin (with package),
            # but Amaranth expects xc7a100t.bin (device only). Create a local
            # directory with compatibility symlinks.
            export DB_DIR="${xc7.nextpnr-xilinx}/share/nextpnr/external/prjxray-db"
            _chipdb_compat="$PWD/.chipdb"
            mkdir -p "$_chipdb_compat"
            for f in "${chipdb}"/*.bin; do
              ln -sf "$f" "$_chipdb_compat/"
            done
            # Add device-only symlinks (xc7a100t.bin → xc7a100tcsg324.bin, etc.)
            for f in "${chipdb}"/*.bin; do
              base="$(basename "$f")"
              # Strip package suffix: xc7a100tcsg324.bin → xc7a100t.bin
              dev="$(echo "$base" | sed 's/\(xc7[askz][0-9]*t\)[a-z]*[0-9]*/\1/')"
              [ "$dev" != "$base" ] && [ ! -e "$_chipdb_compat/$dev" ] && \
                ln -sf "$f" "$_chipdb_compat/$dev"
            done
            export CHIPDB_DIR="$_chipdb_compat"

            # Yosys 0.62+ emits $scopeinfo debug cells that nextpnr-xilinx
            # doesn't understand. The wrapper strips them before write_json.
            export YOSYS="$PWD/scripts/yosys-xray-wrapper.sh"

            # prjxray tools (fasm2frames, xc7frames2bit) use the openXC7
            # flake's Python 3.12. They need fasm + prjxray on PYTHONPATH.
            export PYTHONPATH="${xc7.fasm}/lib/python3.12/site-packages:${xc7.prjxray}/usr/share/python3:${xc7pkgs.python312Packages.textx}/lib/python3.12/site-packages:${xc7pkgs.python312Packages.arpeggio}/lib/python3.12/site-packages:${xc7pkgs.python312Packages.pyyaml}/lib/python3.12/site-packages:${xc7pkgs.python312Packages.simplejson}/lib/python3.12/site-packages:${xc7pkgs.python312Packages.intervaltree}/lib/python3.12/site-packages:${xc7pkgs.python312Packages.sortedcontainers}/lib/python3.12/site-packages''${PYTHONPATH:+:$PYTHONPATH}"

            # Additional openXC7 env vars
            export NEXTPNR_XILINX_DIR="${xc7.nextpnr-xilinx}"
            export NEXTPNR_XILINX_PYTHON_DIR="${xc7.nextpnr-xilinx}/share/nextpnr/python/"
            export PRJXRAY_DB_DIR="$DB_DIR"
            export ARTIX7_CHIPDB="${chipdb}"

            echo "=== UAS FPGA Development Shell ==="
            echo "Board:     Nexys 4 DDR (Xilinx Artix-7 XC7A100T)"
            echo "HDL:       Amaranth $(python3 -c 'import amaranth; print(amaranth.__version__)' 2>/dev/null || echo '?')"
            echo "Synthesis: $(yosys -V 2>/dev/null | head -1)"
            echo "P&R:       $(nextpnr-xilinx --version 2>/dev/null || echo 'nextpnr-xilinx')"
            echo "Chipdb:    $CHIPDB_DIR"
            echo ""
          '';
      };
    };
}
