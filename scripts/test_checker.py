#!/usr/bin/env python3
"""Self-test for checkSkolem.py: brute-force ground truth on random planted instances and mutations,
plus malformed circuits that must be rejected. Usage: ./scripts/test_checker.py [--num N] [--seed S]"""

import itertools
import optparse
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from fuzz_manthan import gen_planted  # noqa: E402


def lit_expr(l, name):
    return ("~" if l < 0 else "") + name(abs(l))


def planted_verilog(nvars, cls, X, rng, mutate):
    """Rebuild functions from the planted Tseitin gates: each y's defining clauses come first, in order."""
    Y = [v for v in range(1, nvars + 1) if v not in X]
    xs = set(X)
    name = lambda v: ("i%d" % v) if v in xs else ("w%d" % v)
    body = []
    for y in Y:
        # brute force a definition of y over earlier vars from its clauses where y is the max var
        own = [c for c in cls if max(abs(l) for l in c) == y and any(abs(l) == y for l in c)]
        others = sorted({abs(l) for c in own for l in c if abs(l) != y})
        terms = []
        for bits in itertools.product([0, 1], repeat=len(others)):
            a = dict(zip(others, bits))
            a[y] = 1
            sat1 = all(any((a[abs(l)] == 1) == (l > 0) for l in c) for c in own)
            if sat1:
                terms.append(" & ".join([name(v) if b else "~" + name(v) for v, b in zip(others, bits)] or ["1'b1"]))
        expr = " | ".join("(%s)" % t for t in terms) if terms else "1'b0"
        body.append((y, expr))
    if mutate:
        y, expr = rng.choice(body)
        i = body.index((y, expr))
        body[i] = (y, rng.choice(["~(%s)" % expr, "1'b0", "1'b1", rng.choice(["i%d" % x for x in X])]))
    lines = ["module SkolemFormula(%s);" % ", ".join(["i%d" % x for x in X] + ["o%d" % y for y in Y])]
    lines += ["input i%d;" % x for x in X] + ["output o%d;" % y for y in Y] + ["wire w%d;" % y for y in Y]
    lines += ["assign w%d = %s;" % (y, e) for y, e in body] + ["assign o%d = w%d;" % (y, y) for y in Y]
    lines.append("endmodule")
    return "\n".join(lines) + "\n", Y, body


def brute_correct(nvars, cls, X, Y, body):
    xs = set(X)
    for bits in itertools.product([0, 1], repeat=len(X)):
        a = dict(zip(X, bits))
        env = {("i%d" % x): b for x, b in a.items()}
        for y, e in body:
            pe = e.replace("1'b1", "1").replace("1'b0", "0").replace("~", " not ").replace("&", " and ").replace("|", " or ")
            val = eval(pe, {}, dict(env, **{("w%d" % k): v for k, v in a.items() if k not in xs}))
            a[y] = int(bool(val))
        if all(any((a[abs(l)] == 1) == (l > 0) for l in c) for c in cls):
            continue
        for ybits in itertools.product([0, 1], repeat=len(Y)):
            b = dict(zip(X, bits))
            b.update(zip(Y, ybits))
            if all(any((b[abs(l)] == 1) == (l > 0) for l in c) for c in cls):
                return False
    return True


MALFORMED = {
    "cycle": "module S(i1, o2); input i1; output o2; wire a, b; assign a = b & i1; assign b = ~a; assign o2 = a; endmodule",
    "self": "module S(i1, o2); input i1; output o2; assign o2 = o2 | i1; endmodule",
    "double_driver": "module S(i1, o2); input i1; output o2; assign o2 = i1; assign o2 = ~i1; endmodule",
    "undeclared": "module S(i1, o2); input i1; output o2; assign o2 = i1 & zz; endmodule",
    "undriven": "module S(i1, o2); input i1; output o2; wire w; assign o2 = w; endmodule",
    "reads_y": "module S(i1, i2, o2); input i1; input i2; output o2; assign o2 = i2; endmodule",
    "missing_output": "module S(i1); input i1; endmodule",
    "input_assigned": "module S(i1, o2); input i1; output o2; assign i1 = 1'b0; assign o2 = i1; endmodule",
    "inst_cycle": ("module S(i1, o2); input i1; output o2; wire a; M m1(a, o2); M m2(o2, a); endmodule\n"
                   "module M(x, y); input x; output y; assign y = ~x; endmodule"),
    "inst_arity": ("module S(i1, o2); input i1; output o2; M m1(i1); endmodule\n"
                   "module M(x, y); input x; output y; assign y = ~x; endmodule"),
    "bad_bit": "module S(i1, o2); input i1; output o2; wire [3:0] b; assign b[4] = i1; assign o2 = b[4]; endmodule",
    "no_endmodule": "module S(i1, o2); input i1; output o2; assign o2 = i1;",
    "wide_const": "module S(i1, o2); input i1; output o2; assign o2 = 2'b10; endmodule",
}
MALFORMED_QD = "p cnf 2 1\na 1 0\ne 2 0\n1 2 0\n"


def run_check(qd, v):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "checkSkolem.py"), "--qdimacs", qd, "--skolem", v],
                       capture_output=True, text=True)
    return p.returncode, p.stdout


def main():
    op = optparse.OptionParser()
    op.add_option("--num", type=int, default=200)
    op.add_option("--seed", type=int, default=1)
    o, _ = op.parse_args()
    tmp = tempfile.mkdtemp(prefix="test_checker_")
    qd = os.path.join(tmp, "f.qdimacs")
    v = os.path.join(tmp, "f.v")
    with open(qd, "w") as f:
        f.write(MALFORMED_QD)
    for name, text in MALFORMED.items():
        with open(v, "w") as f:
            f.write(text + "\n")
        code, out = run_check(qd, v)
        if code != 2:
            print("FAIL malformed/%s: exit %d\n%s" % (name, code, out))
            sys.exit(1)
    print("malformed: all %d rejected" % len(MALFORMED))
    counts = {True: 0, False: 0}
    for i in range(o.num):
        rng = random.Random(o.seed + i)
        nvars, cls, X = gen_planted(rng)
        if len(X) + 0 > 8 or nvars - len(X) > 14:
            continue
        text, Y, body = planted_verilog(nvars, cls, X, rng, mutate=rng.random() < 0.7)
        with open(qd, "w") as f:
            f.write("p cnf %d %d\na %s 0\ne %s 0\n" % (nvars, len(cls), " ".join(map(str, X)), " ".join(map(str, Y))))
            for c in cls:
                f.write(" ".join(map(str, c)) + " 0\n")
        with open(v, "w") as f:
            f.write(text)
        truth = brute_correct(nvars, cls, X, Y, body)
        code, out = run_check(qd, v)
        if code not in (0, 1) or (code == 0) != truth:
            print("FAIL seed %d: brute force says %s, checker exit %d\n%s" % (o.seed + i, truth, code, out))
            print("files kept in %s" % tmp)
            sys.exit(1)
        counts[truth] += 1
    print("semantic: agreed with brute force on %d correct and %d incorrect circuits" % (counts[True], counts[False]))


if __name__ == "__main__":
    main()
