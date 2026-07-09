"""Generate the firmware PATCH table and print the cfg register map.

synth.MODULES and the address map (common.py) are the single source of
truth; hand-writing the cfg hex in Rust is error-prone once the port
count changes jb. Run this and paste the output into
../firmware/src/main.rs (the `PATCH` table); the register map below it is
the reference for hand-writing further cfg addresses in firmware.

Default patch: instrument input -> both DAC channels + onboard PWM (dry
stereo passthrough). The SVF / one-pole / osc modules are present and
patchable at runtime but unpatched here.
"""

from amaranth.utils import ceil_log2

from common import coeff_write, module_write
from top import MODULES, N_PORTS, INSTR, OUT_L, OUT_R, PWM

PATCH = [
    ("OUT_L <- INSTR (dry)", coeff_write(N_PORTS, OUT_L, INSTR, 1.0)),
    ("OUT_R <- INSTR (dry)", coeff_write(N_PORTS, OUT_R, INSTR, 1.0)),
    ("PWM   <- INSTR (dry)", coeff_write(N_PORTS, PWM, INSTR, 1.0)),
]


def rust_table():
    lines = ["const PATCH: &[(u16, u32)] = &["]
    for comment, (addr, data) in PATCH:
        lines.append(f"    (0x{addr:04x}, 0x{data:08x}), // {comment}")
    lines.append("];")
    return "\n".join(lines)


def register_map():
    jb = ceil_log2(N_PORTS)
    lines = [
        f"cfg register map ({N_PORTS} ports, jb={jb})",
        "",
        f"matrix coefficient:  0x8000 | dst << {jb} | src   (Q2.16, 65536 = unity)",
        "module register:     module_index << 8 | reg      (see below)",
        "",
    ]
    for idx, (name, cls) in enumerate(MODULES):
        if not cls.REGS:
            lines.append(f"  {idx} {name:6s} {cls.__name__:12s} (no registers)")
            continue
        for r in cls.REGS:
            addr, _ = module_write(idx, r.addr, 0)
            lines.append(f"  {idx} {name:6s} {cls.__name__:12s} "
                         f"0x{addr:04x}  {r.name:5s} {r.doc}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(rust_table())
    print()
    print(register_map())
