#!/usr/bin/env bash
# Feeds <commit>'s createSkolemfunction a verified w1 whose beta reads o12; PASS iff the written beta is unchanged.
# Usage (repo root, venv active): bugs-found/old-code/2021-self-literal-strip-substring/repro.sh [commit]
set -eu
c=${1:-d4fc32e}
root=$(pwd)
w=$(mktemp -d)
git -C "$root" archive "$c" src | tar -x -C "$w"
cd "$w"
python -W ignore - <<'EOF'
import os, sys, tempfile
sys.path.insert(0, ".")
import src.createSkolem as cs
try:
    from src.tempfiles import temp_path
except ImportError:
    temp_path = lambda n: os.path.join(tempfile.gettempdir(), n)
name = "strip_%d" % os.getpid()
tmpv = temp_path(name + "_skolem.v")
open(tmpv, "w").write("""module SkolemFormula (i3, o1, o12, out);
input i3;
input o1;
input o12;
output out;
wire w1;
wire w12;
wire beta1_1;
assign beta1_1 = ( i3 & ~o12 );
assign w1 = (( 1'b0 ) | ( beta1_1) );
assign w12 = i3;
endmodule
""")
os.system = lambda cmd: 0  # no ABC; 2021 also unlinks its output right after
unlink = os.unlink
os.unlink = lambda p: None
try:
    cs.createSkolemfunction(name, [3], [1, 12])
except Exception:
    pass
os.unlink = unlink
out = name + "_skolem.v" if os.path.exists(name + "_skolem.v") else tmpv
line = [l for l in open(out) if "assign beta1_1" in l][0].strip()
unlink(tmpv)
print(line)
ok = line == "assign beta1_1 = ( i3 & ~w12 );"
print("PASS" if ok else "FAIL: beta changed after verification")
sys.exit(0 if ok else 1)
EOF
r=$?
cd "$root"; rm -rf "$w"; exit $r
