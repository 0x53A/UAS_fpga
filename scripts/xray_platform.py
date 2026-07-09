"""Shared openXC7 platform variants.

Fixes two defaults of Amaranth's Xray toolchain template:

1. It hardcodes `synth_xilinx -nobram`, so block RAM is never inferred.
   nextpnr-xilinx handles RAMB36E1 fine (verified 2026-07: placement,
   routing, FASM config features including INIT data all reach the
   bitstream), so the flag is stripped here.

2. It passes no clock constraint to nextpnr-xilinx, which then targets
   its default 12 MHz — timing against the real 100 MHz board clock is
   never checked or optimized for. `--freq 100` is added here.

Designs with additional clock domains (e.g. a PLL-derived CPU clock)
must give each internal clock net its own target, or nextpnr holds it
to the global `--freq` and errors out. nextpnr-xilinx's XDC parser
supports `create_clock -period <ns> [get_nets <name>]`, so:

    class MyPlatform(Nexys4DDRBramPlatform):
        extra_xdc = ["create_clock -period 50.0 [get_nets clk_cpu]"]

(The net name must survive synthesis: use an explicitly named top-level
Signal and check the nextpnr log lists the clock.)

Usage:
    import sys
    sys.path.insert(0, "../scripts")
    from xray_platform import Nexys4DDRBramPlatform

    platform = Nexys4DDRBramPlatform(toolchain="Xray")
"""

from amaranth_boards.nexys4ddr import Nexys4DDRPlatform

TARGET_FREQ_MHZ = 100


def _patch(cmd):
    cmd = cmd.replace(" -nobram", "")
    if "nextpnr-xilinx" in cmd:
        cmd = cmd.replace(
            "--fasm {{name}}.fasm",
            "--fasm {{name}}.fasm --freq %d" % TARGET_FREQ_MHZ)
    return cmd


class Nexys4DDRBramPlatform(Nexys4DDRPlatform):
    """Nexys 4 DDR with BRAM inference and a real timing target."""

    #: Extra XDC lines appended before nextpnr runs (e.g. per-net
    #: create_clock constraints for PLL-derived clock domains).
    extra_xdc = []

    @property
    def _xray_command_templates(self):
        commands = []
        for cmd in Nexys4DDRPlatform._xray_command_templates:
            cmd = _patch(cmd)
            if "nextpnr-xilinx" in cmd:
                # Each template renders to one script line, so the XDC
                # additions must be separate entries, not embedded \n.
                commands += ["echo '%s' >> {{name}}.xdc" % line
                             for line in self.extra_xdc]
            commands.append(cmd)
        return commands
