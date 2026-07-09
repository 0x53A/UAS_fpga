#!/bin/sh
# Wrapper around yosys that strips $scopeinfo cells before write_json.
# Newer yosys versions emit these debug cells, but nextpnr-xilinx doesn't
# understand them and fails with "no Bels remaining of type '$scopeinfo'".

args=()
for arg in "$@"; do
    args+=("$(echo "$arg" | sed 's/write_json/delete t:$scopeinfo; write_json/g')")
done

exec yosys "${args[@]}"
