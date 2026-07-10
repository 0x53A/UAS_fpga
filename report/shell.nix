{ pkgs ? import <nixpkgs> {} }:

let
  tex = pkgs.texlive.combine {
    inherit (pkgs.texlive)
      scheme-full
      latexmk
      ;
  };
in
pkgs.mkShell {
  packages = [
    tex
    pkgs.inkscape
  ];
}
