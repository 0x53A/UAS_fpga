#!/usr/bin/env python3
import struct
import sys
from pathlib import Path


PT_LOAD = 1


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: elf_to_hex.py input.elf output.hex word_count")

    elf_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    word_count = int(sys.argv[3], 0)
    rom_size = word_count * 4
    image = bytearray(rom_size)

    data = elf_path.read_bytes()
    if data[:4] != b"\x7fELF":
        raise SystemExit(f"{elf_path} is not an ELF file")
    if data[4] != 1 or data[5] != 1:
        raise SystemExit("expected a 32-bit little-endian ELF")

    (
        _e_type,
        _e_machine,
        _e_version,
        _e_entry,
        e_phoff,
        _e_shoff,
        _e_flags,
        _e_ehsize,
        e_phentsize,
        e_phnum,
        _e_shentsize,
        _e_shnum,
        _e_shstrndx,
    ) = struct.unpack_from("<HHIIIIIHHHHHH", data, 16)

    for index in range(e_phnum):
        offset = e_phoff + index * e_phentsize
        (
            p_type,
            p_offset,
            _p_vaddr,
            p_paddr,
            p_filesz,
            _p_memsz,
            _p_flags,
            _p_align,
        ) = struct.unpack_from("<IIIIIIII", data, offset)

        if p_type != PT_LOAD or p_filesz == 0:
            continue
        if p_paddr + p_filesz > rom_size:
            raise SystemExit(
                f"load segment at 0x{p_paddr:08x} with {p_filesz} bytes exceeds ROM size {rom_size}"
            )
        image[p_paddr:p_paddr + p_filesz] = data[p_offset:p_offset + p_filesz]

    words = []
    for offset in range(0, rom_size, 4):
        word = int.from_bytes(image[offset:offset + 4], "little")
        words.append(f"{word:08x}")

    out_path.write_text("\n".join(words) + "\n")


if __name__ == "__main__":
    main()
