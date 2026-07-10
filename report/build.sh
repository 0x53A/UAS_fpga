#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

main_file="main.tex"
build_dir="build"
output_pdf="FPGA_Rieger_Report.pdf"

if [[ -f main.bbl ]] && ! grep -q '^\[% \$ biblatex auxiliary file \$ %\]' main.bbl; then
  mv main.bbl main.bbl.legacy
fi

run_latexmk() {
  latexmk \
    -pdf \
    -g \
    -shell-escape \
    -interaction=nonstopmode \
    -halt-on-error \
    -file-line-error \
    -outdir="$build_dir" \
    "$main_file"
}

if command -v latexmk >/dev/null 2>&1; then
  run_latexmk
else
  nix-shell --run "latexmk -pdf -g -shell-escape -interaction=nonstopmode -halt-on-error -file-line-error -outdir='$build_dir' '$main_file'"
fi

cp "$build_dir/${main_file%.tex}.pdf" "$output_pdf"
