#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

"$ROOT/firmware/build.sh"
python3 "$ROOT/fpga/top.py"

