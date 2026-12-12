#!/usr/bin/env python3
"""Binary AIGER without symbols (old manthan output) -> Verilog for checkSkolem.py.
Usage: aig2verilog.py in.aig in.qdimacs out.v   (ports follow the a/e prefix order)"""
import sys


def read_aig(path):
    data = open(path, "rb").read()
    nl = data.index(b"\n")
    tag, M, I, L, O, A = data[:nl].split()[:6]
    if tag != b"aig":
        raise SystemExit("not a binary AIGER file")
    M, I, L, O, A = map(int, (M, I, L, O, A))
    if L:
        raise SystemExit("latches not supported")
    pos = nl + 1
    outs = []
    for _ in range(O):
        nl = data.index(b"\n", pos)
        outs.append(int(data[pos:nl]))
        pos = nl + 1

    def delta():
        nonlocal pos
        x, shift = 0, 0
        while True:
            b = data[pos]
            pos += 1
            x |= (b & 0x7F) << shift
            if not b & 0x80:
                return x
            shift += 7

    ands = []
    for k in range(A):
        lhs = 2 * (I + 1 + k)
        r0 = lhs - delta()
        r1 = r0 - delta()
        ands.append((lhs, r0, r1))
    return I, outs, ands


def main():
    aig, qdimacs, out = sys.argv[1:4]
    X, Y = [], []
    for line in open(qdimacs):
        t = line.split()
        if t and t[0] == "a":
            X += [int(v) for v in t[1:-1]]
        elif t and t[0] == "e":
            Y += [int(v) for v in t[1:-1]]
    I, outs, ands = read_aig(aig)
    if I != len(X) or len(outs) != len(Y):
        raise SystemExit("AIG has %d inputs/%d outputs, prefix has %d/%d" % (I, len(outs), len(X), len(Y)))

    def lit(l):
        v = l >> 1
        base = "1'b0" if v == 0 else ("i%d" % X[v - 1] if v <= I else "n%d" % v)
        if l & 1:
            return "1'b1" if v == 0 else "~" + base
        return base

    lines = ["module SkolemFormula (%s);" % ", ".join(["i%d" % x for x in X] + ["o%d" % y for y in Y])]
    lines += ["input i%d;" % x for x in X] + ["output o%d;" % y for y in Y]
    lines += ["wire n%d;" % (lhs >> 1) for lhs, _, _ in ands]
    lines += ["assign n%d = %s & %s;" % (lhs >> 1, lit(r0), lit(r1)) for lhs, r0, r1 in ands]
    lines += ["assign o%d = %s;" % (y, lit(o)) for y, o in zip(Y, outs)]
    lines.append("endmodule")
    open(out, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
