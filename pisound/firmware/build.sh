#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT="$ROOT/../fpga/build/firmware.hex"
ELF="$ROOT/target/riscv32imc-unknown-none-elf/release/modular-firmware"

(
  cd "$ROOT"
  cargo build --release --target riscv32imc-unknown-none-elf
)

mkdir -p "$(dirname "$OUT")"
python3 "$ROOT/../../scripts/elf_to_hex.py" "$ELF" "$OUT" 8192
