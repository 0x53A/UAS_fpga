# Compatibility wrapper — delegates to flake.nix devShell.
# Use `nix develop` (preferred) or `nix-shell` to enter.
(builtins.getFlake (toString ./.)).devShells.x86_64-linux.default
