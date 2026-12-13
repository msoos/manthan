#!/usr/bin/env python3
"""Independent Skolem-function checker: own QDIMACS + Verilog parsing, CaDiCaL via pysat, no ABC.
Usage: checkSkolem.py --qdimacs F.qdimacs --skolem F_skolem.v [--sim N] [--top NAME]
Exit: 0 correct, 1 incorrect, 2 malformed/unsupported input."""

import argparse
import random
import re
import sys
import threading

from pysat.solvers import Solver

CHECKS = """\
Structural checks (any failure: exit 2):
 1. QDIMACS: one 'a' block then one 'e' block (forall-exists), no variable quantified
    twice, every clause variable quantified, every clause 0-terminated, p-line bounds.
 2. Verilog: tokenizes fully (no unknown characters/keywords), every module ends with
    'endmodule', no module defined twice, no instance of an undefined module.
 3. Every signal is declared before use; no signal declared twice in a module;
    bus ranges are constant; bit-selects are in range; constants are 1 bit wide.
 4. No net has two drivers (assign/instance output/port); inputs are never driven
    from inside their own module.
 5. Every net in the cone of an output is driven (no floating wires, no unconnected
    instance inputs that are used).
 6. No combinational loop anywhere in the flattened cone of the outputs, including
    loops through module instances and through bus bits.
 7. Instance connections: positional arity matches, named ports exist and are not
    connected twice, connection widths match port widths.
 8. Top module interface: inputs are only i<x> for universal x (a function may not
    read an existential or anything else), and there is exactly one output o<y> for
    every existential y.
Semantic checks (failure: exit 1):
 9. SAT check: F(X,Y) & Y' = f(X) & ~F(X,Y') must be UNSAT. A SAT answer is
    re-validated by simulating the circuit on the model's X, independently of the
    CNF encoding, before it is reported.
10. Simulation (--sim N, default 64; exhaustive when |X| <= 12): for each X, simulate
    f(X); if F(X,f(X)) is false, ask the SAT solver whether F(X,Y) is satisfiable
    under X; if it is, the functions are wrong. Cross-checks the encoding of 9.
"""


class Malformed(Exception):
    pass


def parse_qdimacs(path):
    blocks = []
    clauses = []
    nvars = ncls = None
    cur = []
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            s = line.strip()
            if not s or s.startswith("c"):
                continue
            if s.startswith("p"):
                parts = s.split()
                if len(parts) != 4 or parts[1] != "cnf":
                    raise Malformed("line %d: bad p-line" % lineno)
                nvars, ncls = int(parts[2]), int(parts[3])
                continue
            if s[0] in "ae":
                if cur:
                    raise Malformed("line %d: quantifier block inside a clause" % lineno)
                toks = s.split()
                if toks[-1] != "0":
                    raise Malformed("line %d: quantifier block not 0-terminated" % lineno)
                vs = [int(t) for t in toks[1:-1]]
                if any(v <= 0 for v in vs):
                    raise Malformed("line %d: non-positive variable in prefix" % lineno)
                if blocks and blocks[-1][0] == s[0]:
                    blocks[-1][1].extend(vs)
                else:
                    blocks.append((s[0], vs))
                continue
            for t in s.split():
                v = int(t)
                if v == 0:
                    clauses.append(cur)
                    cur = []
                else:
                    cur.append(v)
    if cur:
        raise Malformed("last clause is not 0-terminated")
    if [b[0] for b in blocks] != ["a", "e"]:
        raise Malformed("prefix must be exactly one 'a' block then one 'e' block, got %s"
                        % "".join(b[0] for b in blocks))
    X, Y = blocks[0][1], blocks[1][1]
    allq = X + Y
    if len(set(allq)) != len(allq):
        raise Malformed("a variable is quantified twice")
    q = set(allq)
    for c in clauses:
        for l in c:
            if abs(l) not in q:
                raise Malformed("variable %d is not quantified" % abs(l))
    if nvars is not None and allq and max(allq) > nvars:
        raise Malformed("variable above p-line maximum")
    if ncls is not None and ncls != len(clauses):
        print("c [checkSkolem] warning: p-line says %d clauses, found %d" % (ncls, len(clauses)))
    return X, Y, clauses


TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<esc>\\\S+)
  | (?P<num>\d+'[bBhHdD][0-9a-fA-FxXzZ_]+|\d+)
  | (?P<id>[A-Za-z_][A-Za-z0-9_$]*)
  | (?P<op>~\^|\^~|[~!&|^()\[\]:;,.?=])
""", re.VERBOSE | re.DOTALL)

KEYWORDS = {"module", "endmodule", "input", "output", "wire", "assign", "reg", "inout"}


def tokenize(text):
    toks = []
    pos = 0
    line = 1
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise Malformed("line %d: unexpected character %r" % (line, text[pos]))
        kind = m.lastgroup
        val = m.group()
        if kind == "esc":
            kind, val = "id", val[1:]
        if kind not in ("ws", "comment"):
            toks.append((kind, val, line))
        line += val.count("\n") if kind in ("ws", "comment") else 0
        pos = m.end()
    toks.append(("end", "", line))
    return toks


def parse_const(tok, line):
    if "'" not in tok:
        v = int(tok)
        if v not in (0, 1):
            raise Malformed("line %d: only 1-bit constants are supported, got %s" % (line, tok))
        return v
    width, rest = tok.split("'", 1)
    base, digits = rest[0].lower(), rest[1:].replace("_", "")
    if int(width) != 1 or digits not in ("0", "1"):
        raise Malformed("line %d: only 1-bit constants are supported, got %s" % (line, tok))
    return int(digits)


class Module:
    def __init__(self, name, line):
        self.name = name
        self.line = line
        self.ports = []
        self.decl = {}       # name -> (kind, width, lsb)
        self.assigns = []    # (lhs_name, lhs_bit or None, expr, line)
        self.instances = []  # (modname, instname, conns, named, line)


class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, val):
        t = self.next()
        if t[1] != val or t[0] == "id" and val in "()[];,.:=":
            raise Malformed("line %d: expected '%s', got '%s'" % (t[2], val, t[1]))
        return t

    def ident(self):
        t = self.next()
        if t[0] != "id" or t[1] in KEYWORDS:
            raise Malformed("line %d: expected a name, got '%s'" % (t[2], t[1]))
        return t[1]

    def modules(self):
        mods = {}
        while self.peek()[0] != "end":
            t = self.next()
            if t[1] != "module":
                raise Malformed("line %d: expected 'module', got '%s'" % (t[2], t[1]))
            m = self.module(t[2])
            if m.name in mods:
                raise Malformed("line %d: module '%s' defined twice" % (t[2], m.name))
            mods[m.name] = m
        return mods

    def range_opt(self):
        if self.peek()[1] != "[":
            return 1, 0
        self.next()
        msb = self.next()
        self.expect(":")
        lsb = self.next()
        self.expect("]")
        if msb[0] != "num" or lsb[0] != "num" or "'" in msb[1] or "'" in lsb[1]:
            raise Malformed("line %d: non-constant bus range" % msb[2])
        a, b = int(msb[1]), int(lsb[1])
        if a < b:
            raise Malformed("line %d: ascending bus ranges are not supported" % msb[2])
        return a - b + 1, b

    def declare(self, m, kind, name, width, lsb, line):
        old = m.decl.get(name)
        if old is not None:
            # "output x; wire x;" is legal Verilog: a net redeclaration that changes nothing
            if not (kind == "wire" and old[0] in ("input", "output") and old[1:] == (width, lsb)):
                raise Malformed("line %d: '%s' declared twice in module %s" % (line, name, m.name))
            return
        m.decl[name] = (kind, width, lsb)

    def module(self, line):
        m = Module(self.ident(), line)
        if self.peek()[1] == "(":
            self.next()
            while self.peek()[1] != ")":
                if self.peek()[1] in ("input", "output"):
                    kind = self.next()[1]
                    if self.peek()[1] == "wire":
                        self.next()
                    width, lsb = self.range_opt()
                    name = self.ident()
                    self.declare(m, kind, name, width, lsb, line)
                    m.ports.append(name)
                else:
                    m.ports.append(self.ident())
                if self.peek()[1] == ",":
                    self.next()
                elif self.peek()[1] != ")":
                    raise Malformed("line %d: bad port list" % self.peek()[2])
            self.next()
        if len(set(m.ports)) != len(m.ports):
            raise Malformed("line %d: duplicate port in module %s" % (line, m.name))
        self.expect(";")
        while True:
            t = self.peek()
            if t[0] == "end":
                raise Malformed("module %s: missing 'endmodule'" % m.name)
            if t[1] == "endmodule":
                self.next()
                break
            if t[1] in ("input", "output", "wire", "reg", "inout"):
                kind = self.next()[1]
                if kind == "inout":
                    raise Malformed("line %d: inout is not supported" % t[2])
                if kind in ("input", "output") and self.peek()[1] == "wire":
                    self.next()
                kind = "wire" if kind == "reg" else kind
                width, lsb = self.range_opt()
                while True:
                    self.declare(m, kind, self.ident(), width, lsb, t[2])
                    if self.peek()[1] == ",":
                        self.next()
                        continue
                    break
                self.expect(";")
            elif t[1] == "assign":
                self.next()
                while True:
                    name = self.ident()
                    bit = None
                    if self.peek()[1] == "[":
                        self.next()
                        b = self.next()
                        if b[0] != "num" or "'" in b[1]:
                            raise Malformed("line %d: non-constant bit-select" % b[2])
                        bit = int(b[1])
                        self.expect("]")
                    self.expect("=")
                    m.assigns.append((name, bit, self.expr(), t[2]))
                    if self.peek()[1] == ",":
                        self.next()
                        continue
                    break
                self.expect(";")
            elif t[0] == "id" and t[1] not in KEYWORDS:
                modname = self.ident()
                instname = self.ident()
                self.expect("(")
                conns = []
                named = None
                while self.peek()[1] != ")":
                    if self.peek()[1] == ".":
                        if named is False:
                            raise Malformed("line %d: mixed named and positional ports" % t[2])
                        named = True
                        self.next()
                        pname = self.ident()
                        self.expect("(")
                        e = None if self.peek()[1] == ")" else self.expr()
                        self.expect(")")
                        conns.append((pname, e))
                    else:
                        if named:
                            raise Malformed("line %d: mixed named and positional ports" % t[2])
                        named = False
                        conns.append((None, self.expr()))
                    if self.peek()[1] == ",":
                        self.next()
                    elif self.peek()[1] != ")":
                        raise Malformed("line %d: bad instance port list" % self.peek()[2])
                self.next()
                self.expect(";")
                m.instances.append((modname, instname, conns, bool(named), t[2]))
            else:
                raise Malformed("line %d: unexpected '%s' in module %s" % (t[2], t[1], m.name))
        return m

    # precedence, low to high: ?:  |  ^ ~^  &  unary
    def expr(self):
        c = self.expr_or()
        if self.peek()[1] == "?":
            line = self.next()[2]
            a = self.expr()
            self.expect(":")
            b = self.expr()
            return ("ite", c, a, b, line)
        return c

    def expr_or(self):
        e = self.expr_xor()
        while self.peek()[1] == "|":
            self.next()
            e = ("or", e, self.expr_xor())
        return e

    def expr_xor(self):
        e = self.expr_and()
        while self.peek()[1] in ("^", "~^", "^~"):
            op = self.next()[1]
            r = self.expr_and()
            e = ("xor", e, r) if op == "^" else ("not", ("xor", e, r))
        return e

    def expr_and(self):
        e = self.expr_un()
        while self.peek()[1] == "&":
            self.next()
            e = ("and", e, self.expr_un())
        return e

    def expr_un(self):
        t = self.next()
        if t[1] in ("~", "!"):
            return ("not", self.expr_un())
        if t[1] == "(":
            e = self.expr()
            self.expect(")")
            return e
        if t[0] == "num":
            return ("const", parse_const(t[1], t[2]))
        if t[0] == "id" and t[1] not in KEYWORDS:
            if self.peek()[1] == "[":
                self.next()
                b = self.next()
                if b[0] != "num" or "'" in b[1]:
                    raise Malformed("line %d: non-constant bit-select" % b[2])
                self.expect("]")
                return ("ref", t[1], int(b[1]), t[2])
            return ("ref", t[1], None, t[2])
        raise Malformed("line %d: unexpected '%s' in expression" % (t[2], t[1]))


# Flattened netlist: node ids are ints; node = (op, args...)
#   ("in", name) ("const", v) ("not", a) ("and", a, b) ("or", a, b) ("xor", a, b)
#   ("ite", c, t, e) ("net", path)  -- a net whose driver is set later via drivers[id]
class Netlist:
    def __init__(self):
        self.nodes = []
        self.drivers = {}
        self.netname = {}

    def add(self, node):
        self.nodes.append(node)
        return len(self.nodes) - 1

    def new_net(self, path):
        nid = self.add(("net",))
        self.netname[nid] = path
        return nid

    def drive(self, net, src, where):
        if net in self.drivers:
            raise Malformed("%s: net '%s' has more than one driver" % (where, self.netname[net]))
        self.drivers[net] = src


def elaborate(mods, top, Xnames, max_depth=64):
    nl = Netlist()
    top_inputs = {}

    def build(mname, path, depth):
        if depth > max_depth:
            raise Malformed("module instantiation deeper than %d (recursive modules?)" % max_depth)
        m = mods[mname]
        nets = {}
        for name, (kind, width, lsb) in m.decl.items():
            nets[name] = [nl.new_net("%s%s%s" % (path, name, "" if width == 1 else "[%d]" % (lsb + i)))
                          for i in range(width)]
        for p in m.ports:
            if p not in m.decl or m.decl[p][0] not in ("input", "output"):
                raise Malformed("module %s: port '%s' has no input/output declaration" % (mname, p))
        for name, (kind, _, _) in m.decl.items():
            if kind in ("input", "output") and name not in m.ports:
                raise Malformed("module %s: '%s' declared %s but not in the port list" % (mname, name, kind))

        def bits_of(name, bit, line):
            if name not in m.decl:
                raise Malformed("line %d: '%s' is not declared in module %s" % (line, name, mname))
            kind, width, lsb = m.decl[name]
            if bit is None:
                return nets[name]
            if not (lsb <= bit < lsb + width):
                raise Malformed("line %d: bit %d out of range for '%s'" % (line, bit, name))
            return [nets[name][bit - lsb]]

        def lower(e):
            op = e[0]
            if op == "const":
                return nl.add(("const", e[1]))
            if op == "ref":
                b = bits_of(e[1], e[2], e[3])
                if len(b) != 1:
                    raise Malformed("line %d: multi-bit '%s' used in a 1-bit expression" % (e[3], e[1]))
                return b[0]
            if op == "not":
                return nl.add(("not", lower(e[1])))
            if op in ("and", "or", "xor"):
                return nl.add((op, lower(e[1]), lower(e[2])))
            if op == "ite":
                return nl.add(("ite", lower(e[1]), lower(e[2]), lower(e[3])))
            raise AssertionError(op)

        def lower_bits(e):
            if e[0] == "ref":
                return bits_of(e[1], e[2], e[3])
            return [lower(e)]

        for lhs, bit, e, line in m.assigns:
            dst = bits_of(lhs, bit, line)
            if m.decl[lhs][0] == "input":
                raise Malformed("line %d: input '%s' is assigned in module %s" % (line, lhs, mname))
            if len(dst) != 1:
                raise Malformed("line %d: assignment to multi-bit '%s'" % (line, lhs))
            nl.drive(dst[0], lower(e), "line %d" % line)

        for cmod, iname, conns, named, line in m.instances:
            if cmod not in mods:
                raise Malformed("line %d: instance of undefined module '%s'" % (line, cmod))
            child = mods[cmod]
            cnets = build(cmod, "%s%s." % (path, iname), depth + 1)
            if named:
                seen = set()
                pairs = []
                for pname, e in conns:
                    if pname not in child.ports:
                        raise Malformed("line %d: module %s has no port '%s'" % (line, cmod, pname))
                    if pname in seen:
                        raise Malformed("line %d: port '%s' connected twice" % (line, pname))
                    seen.add(pname)
                    pairs.append((pname, e))
            else:
                if len(conns) != len(child.ports):
                    raise Malformed("line %d: instance %s of %s has %d connections, module has %d ports"
                                    % (line, iname, cmod, len(conns), len(child.ports)))
                pairs = [(p, e) for p, (_, e) in zip(child.ports, conns)]
            for pname, e in pairs:
                if e is None:
                    continue
                kind = child.decl[pname][0]
                pbits = cnets[pname]
                if kind == "input":
                    src = lower_bits(e)
                    if len(src) != len(pbits):
                        raise Malformed("line %d: width mismatch on port '%s' of %s" % (line, pname, iname))
                    for d, s in zip(pbits, src):
                        nl.drive(d, s, "line %d" % line)
                else:
                    if e[0] != "ref":
                        raise Malformed("line %d: output port '%s' connected to an expression" % (line, pname))
                    dst = bits_of(e[1], e[2], e[3])
                    if len(dst) != len(pbits):
                        raise Malformed("line %d: width mismatch on port '%s' of %s" % (line, pname, iname))
                    if m.decl[e[1]][0] == "input":
                        raise Malformed("line %d: instance output drives input '%s'" % (line, e[1]))
                    for d, s in zip(dst, pbits):
                        nl.drive(d, s, "line %d" % line)
        return nets

    tnets = build(top, "", 0)
    tm = mods[top]
    outs = {}
    for p in tm.ports:
        kind, width, _ = tm.decl[p]
        if width != 1:
            raise Malformed("top module port '%s' is a bus" % p)
        if kind == "input":
            if p not in Xnames:
                raise Malformed("top module input '%s' is not a universal variable i<x>" % p)
            nl.drive(tnets[p][0], nl.add(("in", p)), "top")
            top_inputs[p] = tnets[p][0]
        else:
            outs[p] = tnets[p][0]
    return nl, outs


def topo_order(nl, roots):
    """Iterative DFS over the cone of roots; raises on undriven nets and combinational loops."""
    WHITE, GREY, BLACK = 0, 1, 2
    color = {}
    order = []

    def children(n):
        node = nl.nodes[n]
        if node[0] == "net":
            if n not in nl.drivers:
                raise Malformed("net '%s' is used but never driven" % nl.netname[n])
            return (nl.drivers[n],)
        if node[0] in ("in", "const"):
            return ()
        return node[1:]

    for r in roots:
        if color.get(r) == BLACK:
            continue
        stack = [(r, iter(children(r)))]
        color[r] = GREY
        path = [r]
        while stack:
            n, it = stack[-1]
            c = next(it, None)
            if c is None:
                stack.pop()
                path.pop()
                color[n] = BLACK
                order.append(n)
                continue
            cc = color.get(c, WHITE)
            if cc == GREY:
                loop = [nl.netname[p] for p in path[path.index(c):] if p in nl.netname]
                raise Malformed("combinational loop through: %s" % " -> ".join(loop[:20]))
            if cc == WHITE:
                color[c] = GREY
                path.append(c)
                stack.append((c, iter(children(c))))
    return order


def simulate(nl, order, xval):
    val = {}
    for n in order:
        node = nl.nodes[n]
        op = node[0]
        if op == "net":
            val[n] = val[nl.drivers[n]]
        elif op == "in":
            val[n] = xval[node[1]]
        elif op == "const":
            val[n] = node[1]
        elif op == "not":
            val[n] = 1 - val[node[1]]
        elif op == "and":
            val[n] = val[node[1]] & val[node[2]]
        elif op == "or":
            val[n] = val[node[1]] | val[node[2]]
        elif op == "xor":
            val[n] = val[node[1]] ^ val[node[2]]
        elif op == "ite":
            val[n] = val[node[2]] if val[node[1]] else val[node[3]]
    return val


def encode(nl, order, xvar_of, newvar):
    lit = {}
    cls = []
    for n in order:
        node = nl.nodes[n]
        op = node[0]
        if op == "net":
            lit[n] = lit[nl.drivers[n]]
        elif op == "in":
            lit[n] = xvar_of[node[1]]
        elif op == "const":
            v = newvar()
            cls.append([v if node[1] else -v])
            lit[n] = v
        elif op == "not":
            lit[n] = -lit[node[1]]
        else:
            v = newvar()
            if op == "and":
                a, b = lit[node[1]], lit[node[2]]
                cls += [[-v, a], [-v, b], [v, -a, -b]]
            elif op == "or":
                a, b = lit[node[1]], lit[node[2]]
                cls += [[v, -a], [v, -b], [-v, a, b]]
            elif op == "xor":
                a, b = lit[node[1]], lit[node[2]]
                cls += [[-v, a, b], [-v, -a, -b], [v, -a, b], [v, a, -b]]
            elif op == "ite":
                c, t, e = lit[node[1]], lit[node[2]], lit[node[3]]
                cls += [[-v, -c, t], [v, -c, -t], [-v, c, e], [v, c, -e]]
            lit[n] = v
    return lit, cls


def eval_cnf(clauses, assign):
    return all(any((assign[abs(l)] == 1) == (l > 0) for l in c) for c in clauses)


def pick_top(mods, requested):
    if requested:
        if requested not in mods:
            raise Malformed("top module '%s' not found" % requested)
        return requested
    if "SkolemFormula" in mods:
        return "SkolemFormula"
    used = {i[0] for m in mods.values() for i in m.instances}
    roots = [n for n in mods if n not in used]
    if len(roots) != 1:
        raise Malformed("cannot determine the top module, candidates: %s" % roots)
    return roots[0]


def check(qdimacs, skolem, sim=64, top=None, seed=0, verbose=False):
    X, Y, clauses = parse_qdimacs(qdimacs)
    with open(skolem) as f:
        text = f.read()
    mods = Parser(tokenize(text)).modules()
    if not mods:
        raise Malformed("no module in %s" % skolem)
    topname = pick_top(mods, top)
    Xnames = {"i%d" % x: x for x in X}
    nl, outs = elaborate(mods, topname, Xnames)
    want = {"o%d" % y for y in Y}
    missing = sorted(want - set(outs))
    if missing:
        raise Malformed("no output for existential(s): %s" % " ".join(missing[:20]))
    extra = sorted(set(outs) - want)
    if extra:
        raise Malformed("top module outputs that are not existentials: %s" % " ".join(extra[:20]))
    roots = [outs["o%d" % y] for y in Y]
    order = topo_order(nl, roots)
    if verbose:
        print("c [checkSkolem] top=%s modules=%d cone nodes=%d" % (topname, len(mods), len(order)))

    nv = max([0] + X + Y)
    counter = [nv]

    def newvar():
        counter[0] += 1
        return counter[0]

    xvar_of = {"i%d" % x: x for x in X}
    lit, gate_cls = encode(nl, order, xvar_of, newvar)
    yp = {y: lit[outs["o%d" % y]] for y in Y}

    s = Solver(name="cadical195", bootstrap_with=clauses)
    for c in gate_cls:
        s.add_clause(c)
    sels = []
    for c in clauses:
        sel = newvar()
        sels.append(sel)
        for l in c:
            v = abs(l)
            pl = yp[v] if v in yp else v
            s.add_clause([-sel, -pl if l > 0 else pl])
    s.add_clause(sels)
    res = s.solve()
    if res:
        model = s.get_model()
        mv = {abs(l): (1 if l > 0 else 0) for l in model}
        xval = {"i%d" % x: mv.get(x, 0) for x in X}
        val = simulate(nl, order, xval)
        a_y = {v: mv.get(v, 0) for v in X + Y}
        a_f = dict(a_y)
        for y in Y:
            a_f[y] = val[outs["o%d" % y]]
        if not eval_cnf(clauses, a_y) or eval_cnf(clauses, a_f):
            raise RuntimeError("checker bug: SAT model does not re-validate by simulation")
        s.delete()
        return False, "counterexample X=%s" % "".join(str(xval["i%d" % x]) for x in X)
    s.delete()

    if sim:
        rng = random.Random(seed)
        if len(X) <= 12:
            xs = [[(k >> i) & 1 for i in range(len(X))] for k in range(1 << len(X))]
        else:
            xs = [[rng.randint(0, 1) for _ in X] for _ in range(sim)]
        fs = Solver(name="cadical195", bootstrap_with=clauses)
        for xv in xs:
            xval = {"i%d" % x: b for x, b in zip(X, xv)}
            val = simulate(nl, order, xval)
            a = {x: b for x, b in zip(X, xv)}
            for y in Y:
                a[y] = val[outs["o%d" % y]]
            if eval_cnf(clauses, a):
                continue
            if fs.solve(assumptions=[x if b else -x for x, b in zip(X, xv)]):
                fs.delete()
                raise RuntimeError("checker bug: SAT check said correct, simulation found X=%s"
                                   % "".join(map(str, xv)))
        fs.delete()
    return True, "ok"


def deep(fn, *args):
    """Run fn on a big-stack thread: parsing and lowering recurse once per nesting level, and
    Manthan's repairs nest every function two parentheses deeper per repair."""
    res = {}

    def run():
        try:
            res["v"] = fn(*args)
        except BaseException as e:
            res["e"] = e
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 2000000))
    # under a small address-space limit (ulimit -v) a 1 GB stack cannot be mapped
    for size in (1 << 30, 1 << 28, 1 << 26):
        threading.stack_size(size)
        t = threading.Thread(target=run)
        try:
            t.start()
            break
        except RuntimeError:
            continue
    else:
        threading.stack_size(0)
        sys.setrecursionlimit(old)
        raise MemoryError("cannot start a big-stack thread")
    t.join()
    threading.stack_size(0)
    sys.setrecursionlimit(old)
    if "e" in res:
        raise res["e"]
    return res["v"]


def main():
    ap = argparse.ArgumentParser(description=CHECKS, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--qdimacs", required=True)
    ap.add_argument("--skolem", required=True)
    ap.add_argument("--sim", type=int, default=64)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--top")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    try:
        ok, msg = deep(check, args.qdimacs, args.skolem, args.sim, args.top, args.seed, args.verbose)
    except (Malformed, OSError, ValueError) as e:
        print("s MALFORMED")
        print("c [checkSkolem] %s" % e)
        sys.exit(2)
    if ok:
        print("s CORRECT")
        sys.exit(0)
    print("s INCORRECT")
    print("c [checkSkolem] %s" % msg)
    sys.exit(1)


if __name__ == "__main__":
    main()
