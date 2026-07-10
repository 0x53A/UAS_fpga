//! Polled UART driver (115200 8N1, FTDI second channel).

use crate::regs::uart::{RX, STATUS, TX};

const TX_READY: u32 = 1 << 0;
const RX_AVAIL: u32 = 1 << 1;

pub fn putc(byte: u8) {
    while STATUS.read() & TX_READY == 0 {}
    TX.write(byte as u32);
}

pub fn puts(s: &str) {
    for b in s.bytes() {
        putc(b);
    }
}

/// Non-blocking read; None if no byte is waiting.
pub fn try_getc() -> Option<u8> {
    if STATUS.read() & RX_AVAIL == 0 {
        return None;
    }
    Some(RX.read() as u8)
}
