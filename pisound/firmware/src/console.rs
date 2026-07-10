//! Line-based patching console on top of the raw UART driver: line
//! editing with echo, command parsing, and all printed output.
//!
//! Commands (see HELP): `c/m/l/p/z/d/?`, responses `ok`/`err`. The
//! console owns a RAM shadow of the matrix coefficients (the cfg bus is
//! write-only), kept in sync by every coefficient write so `p` can list
//! the current patch.

use crate::patch;
use crate::regs::{MODULES, N_PORTS, board, cfg_read, cfg_write, coeff};
use crate::uart::{putc, puts};

type Matrix = [[i32; N_PORTS as usize]; N_PORTS as usize];

const HELP: &str = "\
pisound console. Values decimal or 0x hex.\r
  c DST SRC GAIN   matrix coeff, Q2.16 (65536 = unity, 0 = disconnect)\r
  m MOD REG VAL    module register write\r
  r MOD REG        module register read (rw/ro regs; wo reads 0)\r
  l                list modules and their cfg registers\r
  p                list active connections (nonzero coeffs)\r
  z                zero all matrix coefficients\r
  d                restore firmware default patch (dry passthrough)\r
  ?                this help\r
";

pub struct Console {
    line: [u8; 64],
    len: usize,
    shadow: Matrix,
}

impl Console {
    /// Initialize console state and print the banner + prompt.
    pub fn start() -> Self {
        let console = Console {
            line: [0; 64],
            len: 0,
            shadow: [[0; N_PORTS as usize]; N_PORTS as usize],
        };
        puts("pisound synth 0.4 — '?' for help\r\n> ");
        console
    }

    /// Feed one received byte: echo, line editing, command dispatch.
    pub fn handle(&mut self, byte: u8) {
        match byte {
            b'\r' | b'\n' => {
                puts("\r\n");
                let mut line = [0u8; 64];
                let len = self.len;
                line[..len].copy_from_slice(&self.line[..len]);
                // line buffer holds only ASCII from the match below
                let cmd = core::str::from_utf8(&line[..len]).unwrap_or("");
                if run_command(cmd, self) {
                    puts("ok\r\n> ");
                } else {
                    puts("err\r\n> ");
                }
                self.len = 0;
            }
            0x08 | 0x7f => {
                // backspace / delete
                if self.len > 0 {
                    self.len -= 1;
                    puts("\x08 \x08");
                }
            }
            0x20..=0x7e => {
                if self.len < self.line.len() {
                    self.line[self.len] = byte;
                    self.len += 1;
                    putc(byte); // echo
                }
            }
            _ => {}
        }
    }
    pub fn zero_matrix(&mut self) {
        for dst in 0..N_PORTS {
            for src in 0..N_PORTS {
                coeff(dst, src).write(0);
            }
        }
        self.shadow = [[0; N_PORTS as usize]; N_PORTS as usize];
    }

    pub fn connect(&mut self, dst: u32, src: u32, gain: i32) {
        coeff(dst, src).write(gain as u32 & 0x3ffff);
        self.shadow[dst as usize][src as usize] = gain;
    }
}

fn put_udec(mut u: u32) {
    let mut buf = [0u8; 10];
    let mut i = buf.len();
    loop {
        i -= 1;
        buf[i] = b'0' + (u % 10) as u8;
        u /= 10;
        if u == 0 {
            break;
        }
    }
    for &b in &buf[i..] {
        putc(b);
    }
}

fn put_dec(v: i32) {
    if v < 0 {
        putc(b'-');
    }
    put_udec(v.unsigned_abs());
}

fn put_hex(v: u32, nibbles: u32) {
    puts("0x");
    for shift in (0..nibbles).rev().map(|n| n * 4) {
        let d = ((v >> shift) & 0xf) as u8;
        putc(if d < 10 { b'0' + d } else { b'a' + d - 10 });
    }
}

/// Parse a decimal or 0x-prefixed hex integer, optionally negative.
fn parse_int(s: &str) -> Option<i64> {
    let (neg, s) = match s.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, s),
    };
    let (radix, digits) = match s.strip_prefix("0x").or_else(|| s.strip_prefix("0X")) {
        Some(rest) => (16, rest),
        None => (10, s),
    };
    if digits.is_empty() {
        return None;
    }
    let mut v: i64 = 0;
    for c in digits.bytes() {
        let d = (c as char).to_digit(radix)? as i64;
        v = v.checked_mul(radix as i64)?.checked_add(d)?;
    }
    Some(if neg { -v } else { v })
}

fn list_modules() {
    puts("modules (cfg addr = module << 8 | reg):\r\n");
    for (idx, module) in MODULES.iter().enumerate() {
        puts("  ");
        put_dec(idx as i32);
        putc(b' ');
        puts(module.name);
        puts("  ");
        puts(module.kind);
        puts("  ");
        puts(module.doc);
        puts("\r\n");
        for reg in module.regs {
            puts("      ");
            put_hex(reg.addr as u32, 4);
            putc(b' ');
            puts(reg.name);
            puts("  ");
            puts(reg.access);
            puts("  ");
            puts(reg.doc);
            puts("\r\n");
        }
    }
}

fn list_connections(shadow: &Matrix) {
    let mut any = false;
    for dst in 0..N_PORTS as usize {
        for src in 0..N_PORTS as usize {
            let gain = shadow[dst][src];
            if gain == 0 {
                continue;
            }
            any = true;
            puts("  ");
            puts(MODULES[dst].name);
            puts(" <- ");
            puts(MODULES[src].name);
            puts("  ");
            put_dec(gain);
            puts("\r\n");
        }
    }
    if !any {
        puts("  (no connections)\r\n");
    }
}

/// Execute one console line. Returns true if it was understood.
fn run_command(line: &str, console: &mut Console) -> bool {
    let mut args = line.split(' ').filter(|s| !s.is_empty());
    let cmd = match args.next() {
        Some(c) => c,
        None => return true, // empty line
    };
    let mut int_args = [0i64; 3];
    let mut n_args = 0;
    for a in args {
        if n_args == int_args.len() {
            return false;
        }
        match parse_int(a) {
            Some(v) => {
                int_args[n_args] = v;
                n_args += 1;
            }
            None => return false,
        }
    }
    match (cmd, n_args) {
        ("?", 0) | ("help", 0) => {
            puts(HELP);
            true
        }
        ("c", 3) => {
            // executing commands that modify connections is only allowed if no switches are set
            if board::SWITCHES.read() != 0 {
                return false;
            }
            let (dst, src, gain) = (int_args[0], int_args[1], int_args[2]);
            if dst < 0 || dst >= N_PORTS as i64 || src < 0 || src >= N_PORTS as i64 {
                return false;
            }
            // Q2.16 coefficient, 18-bit signed
            if gain < -(1 << 17) || gain >= (1 << 17) {
                return false;
            }
            console.connect(dst as u32, src as u32, gain as i32);
            true
        }
        ("m", 3) => {
            // executing commands that modify connections is only allowed if no switches are set
            if board::SWITCHES.read() != 0 {
                return false;
            }
            let (module, reg, val) = (int_args[0], int_args[1], int_args[2]);
            if module < 0 || module >= N_PORTS as i64 || reg < 0 || reg > 0xff {
                return false;
            }
            if val < i32::MIN as i64 || val > u32::MAX as i64 {
                return false;
            }
            cfg_write(((module as u16) << 8) | reg as u16, val as u32);
            true
        }
        ("r", 2) => {
            let (module, reg) = (int_args[0], int_args[1]);
            if module < 0 || module >= N_PORTS as i64 || reg < 0 || reg > 0xff {
                return false;
            }
            let val = cfg_read(((module as u16) << 8) | reg as u16);
            puts("  ");
            put_hex(val, 8);
            puts(" (");
            put_udec(val);
            puts(")\r\n");
            true
        }
        ("l", 0) => {
            list_modules();
            true
        }
        ("p", 0) => {
            list_connections(&console.shadow);
            true
        }
        ("z", 0) => {
            // executing commands that modify connections is only allowed if no switches are set
            if board::SWITCHES.read() != 0 {
                return false;
            }
            console.zero_matrix();
            true
        }
        ("d", 0) => {
            // executing commands that modify connections is only allowed if no switches are set
            if board::SWITCHES.read() != 0 {
                return false;
            }
            patch::load_default(console);
            true
        }
        _ => false,
    }
}
