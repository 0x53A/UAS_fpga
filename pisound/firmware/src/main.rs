//! Modular synth firmware: installs the default patch, then serves a
//! line-based UART console for runtime patching (115200 8N1, FTDI second
//! channel). LED0 = heartbeat, LED1 = patch loaded.
//!
//! All hardware addresses live in `regs` (generated from the Python
//! hardware description by fpga/gen_patch.py); the console (command
//! parsing + printing) lives in `console`; `uart` is the raw driver.
//! Each store to the cfg window stalls the CPU bus until the write has
//! crossed into the 100 MHz audio domain, so plain stores are all that
//! is needed.

#![no_std]
#![no_main]

use core::arch::global_asm;
use core::panic::PanicInfo;

mod console;
mod patch;
mod regs;
mod uart;

use regs::{board, seven_seg, timer, vd};

global_asm!(include_str!("init.asm"));

fn now_ms() -> u32 {
    timer::MS.read()
}

fn seven_seg_digit(value: u32) -> u32 {
    if value == 0 { 10 } else { value }
}

fn display_volume(mut value: u32) {
    let digits = [
        seven_seg::DIGIT0,
        seven_seg::DIGIT1,
        seven_seg::DIGIT2,
        seven_seg::DIGIT3,
        seven_seg::DIGIT4,
        seven_seg::DIGIT5,
        seven_seg::DIGIT6,
        seven_seg::DIGIT7,
    ];

    let mut seen_nonzero = false;
    let mut place = 10_000_000;
    for (idx, digit) in digits.iter().enumerate().rev() {
        let d = value / place;
        value %= place;
        place /= 10;

        if d != 0 || seen_nonzero || idx == 0 {
            seen_nonzero = true;
            digit.write(seven_seg_digit(d));
        } else {
            digit.write(0);
        }
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn main() -> ! {
    let mut console = console::Console::start();

    let mut leds: u32 = 0x0002; // LED1: patch loaded
    board::LEDS.write(leds);

    let mut last_blink = now_ms();
    let mut last_display = now_ms();
    let mut last_switches = board::SWITCHES.read();
    if last_switches != 0 {
        patch::load_from_switches(&mut console, last_switches);
    } else {
        patch::load_default(&mut console);
    }

    loop {
        if let Some(byte) = uart::try_getc() {
            console.handle(byte);
        }

        let switches = board::SWITCHES.read();
        if switches != last_switches {
            if switches != 0 {
                patch::load_from_switches(&mut console, switches);
            }
            last_switches = switches;
        }

        // update volume every 50ms (20Hz)
        if now_ms().wrapping_sub(last_display) >= 50 {
            last_display = now_ms();
            display_volume(vd::VOL.read());
        }

        if now_ms().wrapping_sub(last_blink) >= 500 {
            last_blink = now_ms();
            leds ^= 0x0001; // LED0: heartbeat
            board::LEDS.write(leds);
        }
    }
}

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    board::LEDS.write(0xdead);
    loop {}
}
