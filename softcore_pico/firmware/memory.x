MEMORY
{
  ROM (rx)  : ORIGIN = 0x00000000, LENGTH = 32K
  RAM (rwx) : ORIGIN = 0x10000000, LENGTH = 16K
}

_stack_start = ORIGIN(RAM) + LENGTH(RAM);

SECTIONS
{
  .text : ALIGN(4)
  {
    KEEP(*(.init));
    *(.text .text.*);
    *(.rodata .rodata.*);
  } > ROM

  .data : ALIGN(4)
  {
    _sdata = .;
    *(.sdata .sdata.*);
    *(.data .data.*);
    _edata = .;
  } > RAM AT > ROM

  _sidata = LOADADDR(.data);

  .bss (NOLOAD) : ALIGN(4)
  {
    _sbss = .;
    *(.sbss .sbss.*);
    *(.bss .bss.*);
    *(COMMON);
    _ebss = .;
  } > RAM

  /DISCARD/ :
  {
    *(.eh_frame .eh_frame.*);
    *(.riscv.attributes);
    *(.comment);
  }
}

