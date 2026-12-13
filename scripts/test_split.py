#!/usr/bin/env python3
"""Checks that splitting long Verilog assigns for ABC keeps their meaning. Run from the repo root."""

import random
import re
import sys
import time

sys.path.insert(0, ".")
import src.createSkolem as cs

PREC = {"|": 1, "^": 2, "&": 3}


def veval(expr, env):
    # shunting-yard, no recursion: the deep case nests 20000 levels
    vals, ops = [], []

    def apply():
        op = ops.pop()
        if op == "~":
            vals.append(1 - vals.pop())
        else:
            b, a = vals.pop(), vals.pop()
            vals.append(a & b if op == "&" else a ^ b if op == "^" else a | b)

    for tok in re.findall(r"\w+|[~&^|()]", expr):
        if tok in ("(", "~"):
            ops.append(tok)
        elif tok == ")":
            while ops[-1] != "(":
                apply()
            ops.pop()
            while ops and ops[-1] == "~":
                apply()
        elif tok in PREC:
            while ops and ops[-1] in PREC and PREC[ops[-1]] >= PREC[tok]:
                apply()
            ops.append(tok)
        else:
            vals.append(env[tok] if tok in env else int(tok))
            while ops and ops[-1] == "~":
                apply()
    while ops:
        apply()
    return vals[0]


def eval_assigns(text, env):
    w = dict(env)
    for name, rhs in re.findall(r"assign (\w+) = ([^;]*);", text):
        w[name] = veval(rhs, w)
    return w["t"]


def longest_assign(text):
    return max(len(m) for m in re.findall(r"assign [^;]*;", text))


def rexpr(rng, depth):
    if depth == 0 or rng.random() < 0.3:
        return ("~" if rng.random() < 0.5 else "") + "v%d" % rng.randint(1, 8)
    op = rng.choice("|&^")
    paren = lambda t: t if re.fullmatch(r"~?v\d+", t) else "(%s)" % t
    e = (" %s " % op).join(paren(rexpr(rng, depth - 1)) for _ in range(rng.randint(2, 8)))
    return "~(%s)" % e if rng.random() < 0.3 else e


def check(name, e, rng, limit, tries):
    text = "assign t = %s;" % e
    t0 = time.time()
    split = cs.split_long_assigns(text + " " * limit)
    dt = time.time() - t0
    for _ in range(tries):
        env = {"v%d" % i: rng.randint(0, 1) for i in range(1, 10)}
        if veval(e, env) != eval_assigns(split, env):
            print("WRONG %s: %s" % (name, e[:200]))
            return False
    if longest_assign(split) > limit + 50:
        print("TOO LONG %s: %d chars" % (name, longest_assign(split)))
        return False
    if dt > 5:
        print("SLOW %s: %.1fs" % (name, dt))
        return False
    return True


def main():
    rng = random.Random(1)
    ok = True
    cs._SPLIT_LIMIT, cs._GROUP_LIMIT = 60, 20
    bad = sum(not check("random", rexpr(rng, 3), rng, 60, 16) for _ in range(3000))
    print("random: %d of 3000 wrong" % bad)
    ok &= bad == 0

    cs._SPLIT_LIMIT, cs._GROUP_LIMIT = 20000, 5000
    deep = "v1"
    for i in range(20000):
        deep = "(%s) %s (%sv%d)" % (deep, "|&"[i % 2], "~" if i % 3 else "", 2 + i % 7)
    neg_first = " | ".join("~v%d" % (i % 9 + 1) for i in range(4000))
    for name, e in (("deep", deep), ("flat clause, first literal negative", neg_first)):
        r = check(name, e, rng, 20000, 20)
        print("%s: %s" % (name, "ok" if r else "FAIL"))
        ok &= r
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
