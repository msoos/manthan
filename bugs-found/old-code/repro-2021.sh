#!/bin/sh
# Run the 2021 manthan (d4fc32e + compat-2021.diff: numpy/pysat/itp API drift, keep final .v) on <dir>, then check.
# Usage: bugs-found/old-code/repro-2021.sh bugs-found/old-code/<dir>    (prints the checker verdict)
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
d=$(cd "$1" && pwd)
wt=${OLD2021:-$root/out/m2021}
if [ ! -d "$wt" ]; then
    git -C "$root" worktree add --detach "$wt" d4fc32e >/dev/null
    git -C "$wt" apply "$here/compat-2021.diff"
fi
name=repro2021_$$
cp "$d/input.qdimacs" "$wt/$name.qdimacs"
cd "$wt"
# its temp files are keyed on the input name, in the system temp dir
export PYTHONPATH="$root/dependencies/unique/build/interpolatingsolver/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
timeout "${TIMEOUT:-300}" "$root/manthan-venv/bin/python" manthan.py $(cat "$d/opts") --verb 1 "$name.qdimacs" > "$d.log" 2>&1 || true
grep -E 'verification check UNSAT|repairs needed|all Y variables|Error' "$d.log" || true
if [ -f "${name}_final.v" ]; then
    "$root/manthan-venv/bin/python" "$root/checkSkolem.py" --qdimacs "$name.qdimacs" --skolem "${name}_final.v" || true
else
    echo "no Skolem function written"
fi
rm -f "$name".* "${name}"_* strash.txt
find "${TMPDIR:-/tmp}" -maxdepth 1 -name "${name}*" -delete
