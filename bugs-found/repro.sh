#!/usr/bin/env bash
# Usage: bugs-found/repro.sh bugs-found/<bug-dir>   (from the repo root; passes iff the bug is fixed)
set -u
d=${1%/}
opts=$(cat "$d/opts" 2>/dev/null || true)
[ -f "$d/env" ] && export $(cat "$d/env")
out=$(mktemp --suffix=.v)
timeout "${TIMEOUT:-300}" python manthan.py --verb 1 $opts -o "$out" "$d/input.qdimacs" > "$d.log" 2>&1
code=$?
tail -1 "$d.log"
if [ $code -ne 0 ] || ! grep -q '\] finished$' "$d.log"; then
    # allow-fail: the bug was a false success claim, and the fixed code may honestly give up instead
    if [ -f "$d/allow-fail" ] && grep -q '\] failed$' "$d.log"; then
        echo "PASS (failed honestly, no claim)"; rm -f "$out"; exit 0
    fi
    echo "FAIL: manthan exit $code, log in $d.log"; rm -f "$out"; exit 1
fi
python checkSkolem.py --qdimacs "$d/input.qdimacs" --skolem "$out"
code=$?
rm -f "$out"
[ $code -eq 0 ] && echo "PASS" || { echo "FAIL: checker exit $code"; exit 1; }
