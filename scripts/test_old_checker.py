#!/usr/bin/env python3
"""Run Kuldeep's checkSkolem.py (from an origin/manthan2 checkout) on cases with known answers.
Usage: test_old_checker.py --old DIR [--num N]"""
import optparse
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_checker import MALFORMED, MALFORMED_QD, TARGETED, planted_verilog, brute_correct  # noqa: E402
from fuzz_manthan import gen_planted  # noqa: E402

def old_verdict(old, qd, v):
    p = subprocess.run([sys.executable, "checkSkolem.py", "--qdimacs", qd, "--skolem", v], cwd=old,
                       capture_output=True, text=True)
    out = p.stdout + p.stderr
    if p.returncode == 0 and "check UNSAT" in out:
        return "correct", p.returncode, out
    if p.returncode == 0 and "check SAT" in out:
        return "incorrect", p.returncode, out
    return "error", p.returncode, out


def main():
    op = optparse.OptionParser()
    op.add_option("--old", help="origin/manthan2 checkout with dependencies/static_bin")
    op.add_option("--num", type=int, default=200)
    op.add_option("--seed", type=int, default=1)
    o, _ = op.parse_args()
    tmp = tempfile.mkdtemp(prefix="test_old_checker_")
    qd = os.path.join(tmp, "f.qdimacs")
    v = os.path.join(tmp, "f.v")

    def case(name, qtext, vtext, truth):
        with open(qd, "w") as f:
            f.write(qtext)
        with open(v, "w") as f:
            # one statement per line, as manthan writes it: the old checker mangles one-line modules
            f.write(vtext.replace("; ", ";\n") + "\n")
        got, code, out = old_verdict(o.old, qd, v)
        ok = got == truth or (truth == "malformed" and got == "error")
        last = [l for l in out.splitlines() if l.strip()][-1:] or [""]
        print("%-4s %-28s truth=%-9s old checker=%-9s exit=%d  %s" % (
            "ok" if ok else "MISS", name, truth, got, code, last[0][:90]))
        return ok

    misses = 0
    for name, (qtext, vtext, truth) in TARGETED.items():
        misses += not case(name, qtext, vtext, truth)
    for name, vtext in MALFORMED.items():
        misses += not case("malformed/" + name, MALFORMED_QD, vtext, "malformed")

    agree = {True: 0, False: 0}
    disagree = []
    for i in range(o.num):
        rng = random.Random(o.seed + i)
        nvars, cls, X = gen_planted(rng)
        if len(X) > 8 or nvars - len(X) > 14:
            continue
        text, Y, body = planted_verilog(nvars, cls, X, rng, mutate=rng.random() < 0.7)
        with open(qd, "w") as f:
            f.write("p cnf %d %d\na %s 0\ne %s 0\n" % (nvars, len(cls), " ".join(map(str, X)), " ".join(map(str, Y))))
            for c in cls:
                f.write(" ".join(map(str, c)) + " 0\n")
        with open(v, "w") as f:
            f.write(text)
        truth = brute_correct(nvars, cls, X, Y, body)
        got, _, _ = old_verdict(o.old, qd, v)
        if got == ("correct" if truth else "incorrect"):
            agree[truth] += 1
        else:
            disagree.append((o.seed + i, truth, got))
    print("semantic: agreed on %d correct and %d incorrect circuits, disagreed on %d: %s" % (
        agree[True], agree[False], len(disagree), disagree[:10]))
    print("targeted+malformed misses: %d" % misses)


if __name__ == "__main__":
    main()
