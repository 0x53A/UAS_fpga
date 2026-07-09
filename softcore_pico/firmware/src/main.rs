#![no_std]
#![no_main]

use core::arch::global_asm;
use core::panic::PanicInfo;
use core::ptr::{read_volatile, write_volatile};

global_asm!(
    r#"
    .section .init, "ax"
    .global _start
_start:
    .option push
    .option norelax
    la gp, __global_pointer$
    .option pop
    la sp, _stack_start

    la a0, _sidata
    la a1, _sdata
    la a2, _edata
1:
    bgeu a1, a2, 2f
    lw t0, 0(a0)
    sw t0, 0(a1)
    addi a0, a0, 4
    addi a1, a1, 4
    j 1b
2:
    la a0, _sbss
    la a1, _ebss
3:
    bgeu a0, a1, 4f
    sw zero, 0(a0)
    addi a0, a0, 4
    j 3b
4:
    call main
5:
    j 5b
"#
);

const SWITCHES: *const u32 = 0x4000_0000 as *const u32;
const LEDS: *mut u32 = 0x4000_0004 as *mut u32;
const SEVEN_SEG0: *mut u32 = 0x4000_0010 as *mut u32;

#[unsafe(no_mangle)]
pub extern "C" fn main() -> ! {
    
    for i in 0 .. 8{
        let value = if i == 0 { 10 } else { i as u32 };
        unsafe { write_volatile(SEVEN_SEG0.offset(7 - i), value) };
    }

    loop {
        let switches = unsafe { read_volatile(SWITCHES) } & 0xffff;
        let mut leds = 0;
        for i in 0..16 {
            if (switches & (1 << i)) != 0 {
                leds |= 1 << (15 - i);
            }
        }
        unsafe { write_volatile(LEDS, leds) };
    }
}

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    unsafe { write_volatile(LEDS, 0xdead) };
    loop {}
}
