#!/usr/bin/env python3
"""Fuzz manthan.py on random forall-exists QDIMACS, verifying every output with checkSkolem.py.
Run from the repo root: ./scripts/fuzz_manthan.py [--seed S] [--num N] [--maxtime T]
Many instances may share out/: unique_file() claims names with O_EXCL."""

import optparse
import resource
import shutil
import os
import random
import shlex
import stat
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PY = sys.executable
BRUMMAYER = os.path.join(ROOT, "scripts", "cnf-fuzz-brummayer.py")


def unique_file(fname_begin, fname_end=".qdimacs", max_num_files=20000):
    counter = 1
    while True:
        fname = os.path.join("out", "%s_%d%s" % (fname_begin, counter, fname_end))
        try:
            fd = os.open(fname, os.O_CREAT | os.O_EXCL, stat.S_IREAD | stat.S_IWRITE)
            os.close(fd)
            return fname
        except OSError:
            pass
        counter += 1
        if counter > max_num_files:
            print("Cannot create unique_file, last try was: %s" % fname)
            sys.exit(-1)


def read_cnf(fname):
    nvars, cls = 0, []
    cur = []
    with open(fname) as f:
        for line in f:
            line = line.strip()
            if not line or line[0] == "c":
                continue
            if line.startswith("p cnf"):
                nvars = int(line.split()[2])
                continue
            for t in line.split():
                v = int(t)
                if v == 0:
                    cls.append(cur)
                    cur = []
                else:
                    cur.append(v)
    return nvars, cls


def gen_brummayer(rng, fname):
    seed = rng.randint(0, 10**9)
    args = [PY, BRUMMAYER, "-s", str(seed)]
    if rng.random() < 0.7:
        args += ["-i", "2", "-I", str(rng.randint(3, 8))]
    with open(fname, "w") as f:
        if subprocess.call(args, stdout=f) != 0:
            print("Failed: %s" % shlex.join(args))
            sys.exit(-1)
    nvars, cls = read_cnf(fname)
    if rng.randint(0, 2) == 0:
        n2, cls2 = read_cnf(fname)
        cls += [[l + nvars if l > 0 else l - nvars for l in c] for c in cls2]
        nvars *= 2
    return nvars, cls


def gen_planted(rng):
    """Tseitin of random gates over X, so a Skolem function always exists; plus noise clauses."""
    nx = rng.randint(1, 8)
    ny = rng.randint(1, 25)
    cls = []
    avail = list(range(1, nx + 1))
    for y in range(nx + 1, nx + ny + 1):
        kind = rng.choice(["and", "or", "xor", "eq", "ite", "free", "const"])
        a, b, c = [rng.choice(avail) * rng.choice([1, -1]) for _ in range(3)]
        if kind == "and":
            cls += [[-y, a], [-y, b], [y, -a, -b]]
        elif kind == "or":
            cls += [[y, -a], [y, -b], [-y, a, b]]
        elif kind == "xor":
            cls += [[-y, a, b], [-y, -a, -b], [y, -a, b], [y, a, -b]]
        elif kind == "eq":
            cls += [[-y, a], [y, -a]]
        elif kind == "ite":
            cls += [[-y, -a, b], [y, -a, -b], [-y, a, c], [y, a, -c]]
        elif kind == "const":
            cls += [[rng.choice([y, -y])]]
        if rng.random() < 0.15 and cls:
            cls.pop(rng.randrange(len(cls)))
        avail.append(y)
    for _ in range(rng.randint(0, ny // 2)):
        width = rng.randint(1, 3)
        vs = rng.sample(range(nx + 1, nx + ny + 1), min(width, ny))
        cls.append([v * rng.choice([1, -1]) for v in vs])
    return nx + ny, cls, list(range(1, nx + 1))


def gen_parity(rng):
    """y1 = parity of k X vars, clause per X assignment: every repair fixes one assignment, so one
    variable gets ~2^(k-1) repairs and its function nests deeply. Other Y read y1, so selfsub of y1 is
    refused and the nesting keeps growing."""
    k = rng.randint(8, 9)
    y1 = k + 1
    cls = []
    for a in range(2 ** k):
        bits = [(a >> i) & 1 for i in range(k)]
        cls.append([-(i + 1) if b else (i + 1) for i, b in enumerate(bits)] + [y1 if sum(bits) % 2 else -y1])
    avail = list(range(1, k + 2))
    y = y1
    for _ in range(rng.randint(1, 5)):
        y += 1
        a = y1 * rng.choice([1, -1])
        b = rng.choice(avail) * rng.choice([1, -1])
        if rng.random() < 0.5:
            cls += [[-y, a], [-y, b], [y, -a, -b]]
        else:
            cls += [[-y, a, b], [-y, -a, -b], [y, -a, b], [y, a, -b]]
        avail.append(y)
    return y, cls, list(range(1, k + 1))


def gen_wide(rng):
    """One clause of 2300+ literals, longer than the 20000 chars at which Verilog assigns are split for
    ABC, often starting with a negative literal. Its z vars are pinned to +-x1 (unique, no repairs) and
    one z = x1 and one z = -x1 appear positively, so it always holds. yf, yg need repair."""
    k = rng.randint(1, 3)
    yf, yg = k + 1, k + 2
    n = rng.randint(2300, 3000)
    zs = list(range(k + 3, k + 3 + n))
    cls = [[yf, yg, 1], [-yf, -yg]]
    lits = []
    for i, z in enumerate(zs):
        x = 1 if i == 0 or (i > 1 and rng.random() < 0.5) else -1
        cls += [[z, -x], [-z, x]]
        lits.append(z if i < 2 else z * rng.choice([1, -1]))
    rng.shuffle(lits)
    if rng.random() < 0.7:
        j = next(i for i, l in enumerate(lits) if l < 0)
        lits[0], lits[j] = lits[j], lits[0]
    cls.append(lits)
    return zs[-1], cls, list(range(1, k + 1))


def pick_x(rng, nvars):
    all_vars = list(range(1, nvars + 1))
    if rng.choice([True, False]):
        num = rng.randint(max(1, nvars // 15), max(1, nvars // 5))
        if rng.choice([True, False]):
            num = min(2, nvars)
    else:
        num = rng.randint(max(1, nvars // 4), max(1, nvars // 3))
    if rng.random() < 0.3:
        num = rng.randint(1, 3)
    num = max(1, min(num, nvars - 1))
    return sorted(rng.sample(all_vars, num))


def sparse_ids(seed, nvars):
    # own generator, so existing seeds keep their instances
    r = random.Random(seed * 7919 + 17)
    if r.random() >= 0.25:
        return None
    return dict(zip(range(1, nvars + 1), r.sample(range(1, nvars * r.choice([2, 5, 50]) + 1), nvars)))


def write_qdimacs(fname, nvars, cls, X, rng, ren=None):
    xs = set(X)
    Y = [v for v in range(1, nvars + 1) if v not in xs]
    if ren:
        # ids with gaps: unique extraction's helper names collided when 5*(|X|+|Y|) < 5*maxvar
        X = [ren[v] for v in X]
        Y = [ren[v] for v in Y]
        cls = [[ren[abs(l)] if l > 0 else -ren[abs(l)] for l in c] for c in cls]
        nvars = max(ren.values())
    if rng.random() < 0.2:
        rng.shuffle(Y)
    messy = rng.random() < 0.15
    sep = (lambda: rng.choice([" ", "  ", "\t", " \t"])) if messy else (lambda: " ")

    def line(toks):
        return (rng.choice(["", " "]) if messy else "") + "".join(t + sep() for t in toks[:-1]) + toks[-1] + "\n"

    with open(fname, "w") as f:
        if messy:
            f.write("c\nc fuzz\n")
        f.write("p cnf %d %d\n" % (nvars, len(cls)))
        f.write(line(["a"] + list(map(str, X)) + ["0"]))
        f.write(line(["e"] + list(map(str, Y)) + ["0"]))
        for c in cls:
            f.write(line(list(map(str, c)) + ["0"]))
    return Y


def gen_opts(rng):
    o = ["--seed", str(rng.randint(0, 10**6))]
    for flag in ["--preprocess", "--unique", "--multiclass", "--lexmaxsat", "--apply-unates", "--auto-gini"]:
        if rng.random() < 0.3:
            o += [flag, str(rng.randint(0, 1))]
    if rng.random() < 0.3:
        o += ["--weightedsampling", str(rng.randint(0, 1))]
    if rng.random() < 0.3:
        o += ["--adaptivesample", str(rng.randint(0, 1))]
    if rng.random() < 0.3:
        o += ["--selfsubthres", str(rng.randint(1, 6))]
    if rng.random() < 0.2:
        o += ["--gini", rng.choice(["0.5", "0.05", "0.005", "0.0001"])]
    if rng.random() < 0.2:
        o += ["--hop", str(rng.randint(1, 4)), "--clustersize", str(rng.randint(1, 10))]
    if rng.random() < 0.2:
        o += ["--weightedmaxsat"]
    if rng.random() < 0.15:
        o += ["--maxsamples", str(rng.randint(1, 200))]
    if STARTFN and rng.random() < 0.4:
        o += ["--startfn", rng.choice(["learn", "0", "1"])]
    return o


def bug(msg, seed, fname, cmd, output):
    print("=" * 60)
    print("BUG: " + msg)
    print("File: %s" % fname)
    print("Command: %s" % shlex.join(cmd))
    print("Output tail:")
    print("\n".join(output.splitlines()[-40:]))
    print("REPRODUCE with: ./scripts/fuzz_manthan.py --seed %d --num 1" % seed)
    print("=" * 60)
    sys.stdout.flush()
    sys.exit(1)


MEM_SIGNS = ("MemoryError", "bad_alloc", "out of memory", "Out of memory", "Cannot allocate memory",
             "memory allocation", "signal 6", "signal 9", "signal 11", "exit code -6", "exit code -9",
             "exit code -11", "dumped core", "Killed", "failed to map segment")


def limit_mem():
    lim = MEMLIMIT_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (lim, lim))


# OpenBLAS starts a thread per core; under RLIMIT_AS its buffers fail to allocate and it spins forever
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")


def memout_suspect(msg, seed, fname, cmd, out, stats):
    # under RLIMIT_AS an allocation failure may look like any crash: keep it for triage, not a bug yet
    d = os.path.join("out", "memout-%d" % seed)
    os.makedirs(d, exist_ok=True)
    shutil.copy(fname, os.path.join(d, "input.qdimacs"))
    opts = cmd[cmd.index("--verb") + 2:cmd.index("-o")] if "--verb" in cmd and "-o" in cmd else []
    with open(os.path.join(d, "opts"), "w") as f:
        f.write(shlex.join(opts) + "\n")
    with open(os.path.join(d, "log"), "w") as f:
        f.write(out)
    stats["memout?"] += 1
    print("  MEMOUT? (%s) saved to %s" % (msg, d))


def run(cmd, maxtime, env=None):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT,
                         start_new_session=True, preexec_fn=limit_mem, env=env)
    try:
        out, _ = p.communicate(timeout=maxtime)
        return out, p.returncode, False
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, 9)
        out, _ = p.communicate()
        return out, p.returncode, True


def one(seed, options, stats):
    rng = random.Random(seed)
    fname = unique_file("fuzzTest")
    gen = options.gen or rng.choice(["brummayer", "brummayer", "planted", "parity", "wide"])
    if gen == "planted":
        nvars, cls, X = gen_planted(rng)
    elif gen == "parity":
        nvars, cls, X = gen_parity(rng)
    elif gen == "wide":
        nvars, cls, X = gen_wide(rng)
    else:
        nvars, cls = gen_brummayer(rng, fname)
        if nvars < 2:
            os.unlink(fname)
            return
        X = pick_x(rng, nvars)
    ren = sparse_ids(seed, nvars)
    write_qdimacs(fname, nvars, cls, X, rng, ren)
    out_v = fname[:-len(".qdimacs")] + "_skolem.v"
    opts = gen_opts(rng)
    if gen == "parity":
        # unique extraction would define y1 outright; the selfsub check must come after deep nesting
        opts += ["--unique", "0", "--selfsubthres", str(rng.randint(110, 200))]
        if rng.random() < 0.8:
            opts += ["--startfn", rng.choice(["0", "1"])]
    if gen == "wide":
        # repairs over thousands of z vars would time out; learning tends to guess yf, yg right
        opts += ["--unique", "1"]
        if rng.random() < 0.8:
            opts += ["--startfn", rng.choice(["0", "1"])]
    cmd = [PY, "manthan.py", "--verb", "1"] + opts + ["-o", out_v, fname]
    env = None
    fault = ""
    if rng.random() < options.inject:
        fault = rng.choice(["raise", "exit", "abort"])
        env = dict(os.environ, MANTHAN_UNIQUE_FAULT=fault)
    print("Seed %d gen=%s vars=%d cls=%d |X|=%d%s%s: %s" % (
        seed, gen, nvars, len(cls), len(X), " sparse" if ren else "", " fault=" + fault if fault else "",
        shlex.join(cmd)))
    sys.stdout.flush()
    if os.path.exists(out_v):
        os.unlink(out_v)
    t = time.time()
    out, code, timed_out = run(cmd, options.maxtime, env)
    if timed_out:
        stats["timeout"] += 1
        print("  timeout after %.1fs" % (time.time() - t))
        cleanup(fname, out_v)
        return
    lines = out.splitlines()
    status = None
    for line in lines:
        if line.startswith("c [manthan]") and line.rstrip().endswith((" finished", " failed")):
            status = line.rstrip().split()[-1]
    if status == "failed" and code == 0:
        bug("reported failed but exited 0", seed, fname, cmd, out)
    if status != "finished" and (code < 0 or any(m in out for m in MEM_SIGNS)):
        memout_suspect("status %s, exit %s" % (status, code), seed, fname, cmd, out, stats)
        cleanup(fname, out_v)
        return
    if "Traceback" in out:
        bug("python exception", seed, fname, cmd, out)
    if status is None:
        bug("no final status line (exit code %s)" % code, seed, fname, cmd, out)
    if status == "failed":
        bug("manthan failed", seed, fname, cmd, out)
    if code != 0:
        bug("reported finished but exited %s" % code, seed, fname, cmd, out)
    if not os.path.isfile(out_v):
        bug("reported finished but wrote no %s" % out_v, seed, fname, cmd, out)
    ccmd = [PY, "checkSkolem.py", "--qdimacs", fname, "--skolem", out_v]
    cout, ccode, _ = run(ccmd, options.maxtime * 4)
    if ccode != 0 and not any(v in cout for v in ("s INCORRECT", "s MALFORMED")):
        if any(m in cout for m in MEM_SIGNS) or ccode < 0:
            memout_suspect("checker exit %s" % ccode, seed, fname, ccmd, cout, stats)
            cleanup(fname, out_v)
            return
        bug("checkSkolem.py crashed (exit %d)" % ccode, seed, fname, ccmd, cout)
    if ccode != 0:
        bug("checkSkolem.py exit %d: %s" % (ccode, cout.strip().replace("\n", " | ")), seed, fname, ccmd, out)
    stats["ok"] += 1
    print("  OK in %.1fs (%s)" % (time.time() - t, cout.strip().splitlines()[0]))
    cleanup(fname, out_v)


def cleanup(fname, out_v):
    for f in (fname, out_v):
        if os.path.exists(f):
            os.unlink(f)


STARTFN = False
MEMLIMIT_MB = 2000


def main():
    global STARTFN, MEMLIMIT_MB
    p = optparse.OptionParser()
    p.add_option("--seed", type=int, default=None)
    p.add_option("--num", type=int, default=100000)
    p.add_option("--maxtime", type=int, default=60)
    p.add_option("--startfn", action="store_true", default=False, help="also fuzz --startfn")
    p.add_option("--memlimit", type=int, default=2000, help="address-space limit per run, MB")
    p.add_option("--gen", choices=["brummayer", "planted", "parity", "wide"], help="only this generator")
    p.add_option("--inject", type=float, default=0.1,
                 help="probability of making unique extraction's child fail (MANTHAN_UNIQUE_FAULT)")
    options, _ = p.parse_args()
    MEMLIMIT_MB = options.memlimit
    STARTFN = options.startfn
    os.chdir(ROOT)
    os.makedirs("out", exist_ok=True)
    seed = options.seed if options.seed is not None else random.SystemRandom().randint(0, 2**40)
    stats = {"ok": 0, "timeout": 0, "memout?": 0}
    for i in range(options.num):
        one(seed + i, options, stats)
        print("  stats: %s" % stats)
    print("Done, no bugs: %s" % stats)


if __name__ == "__main__":
    main()
