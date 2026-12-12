#!/usr/bin/env bash
# Usage: scripts/save_repro.sh out/fuzz-N.log bugs-found/<name>   (copies the failing input + options)
set -eu
cmd=$(tac "$1" | grep -m1 -E '^Seed .*manthan.py' | sed 's/.*manthan.py --verb 1 //')
qd=$(echo "$cmd" | awk '{print $NF}')
mkdir -p "$2"
cp "$qd" "$2/input.qdimacs"
echo "$cmd" | sed -E 's/ -o [^ ]+ [^ ]+$//' > "$2/opts"
