use crate::console::Console;
use crate::regs::{amp, crn, dig, onep, osc, svf_m};

const UNITY: i32 = 65_536;

const INSTR: u32 = 0;
const SVF_M: u32 = 1;
const ONEP: u32 = 2;
const OUT_L: u32 = 3;
const OUT_R: u32 = 4;
const PWM: u32 = 5;
const OSC: u32 = 6;
const VD: u32 = 7;
const DIG: u32 = 9;
const CRN: u32 = 10;
const AMP: u32 = 11;

pub fn load_default(console: &mut Console) {
    console.zero_matrix();
    fanout(console, INSTR);
}

pub fn load_from_switches(console: &mut Console, switches: u32) {
    console.zero_matrix();
    configure_modules(switches);

    let mut src = if switches & (1 << 5) != 0 { OSC } else { INSTR };

    if switches & (1 << 0) != 0 {
        src = through(console, SVF_M, src);
    }
    if switches & (1 << 1) != 0 {
        src = through(console, ONEP, src);
    }
    if switches & (1 << 2) != 0 {
        src = through(console, DIG, src);
    }
    if switches & (1 << 3) != 0 {
        src = through(console, CRN, src);
    }
    if switches & (1 << 4) != 0 {
        src = through(console, AMP, src);
    }

    fanout(console, src);
}

fn through(console: &mut Console, dst: u32, src: u32) -> u32 {
    console.connect(dst, src, UNITY);
    dst
}

fn fanout(console: &mut Console, src: u32) {
    console.connect(OUT_L, src, UNITY);
    console.connect(OUT_R, src, UNITY);
    console.connect(PWM, src, UNITY);
    console.connect(VD, src, UNITY);
}

fn configure_modules(switches: u32) {
    let svf_bucket = (switches >> 8) & 0x7;
    let svf_f = 0x0400 + svf_bucket * 0x0400;
    let svf_q = if switches & (1 << 11) != 0 {
        0x8000
    } else {
        0x1_0000
    };
    svf_m::F.write(svf_f);
    svf_m::Q.write(svf_q);

    onep::K.write(4 + ((switches >> 12) & 0x3));
    dig::N.write(2 + ((switches >> 14) & 0x3));
    crn::N.write(1 + ((switches >> 6) & 0x3));
    amp::K.write(if switches & (1 << 4) != 0 { 0x0300 } else { 0 });

    // 440 Hz at 48 kHz sample rate: round(440 / 48000 * 2^24).
    osc::INC.write(153_791);
}
