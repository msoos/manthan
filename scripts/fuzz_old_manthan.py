#!/usr/bin/env python3
"""Run an old manthan checkout (2021 d4fc32e, AIG output) on fuzz instances; verify every claimed result.
Usage: fuzz_old_manthan.py --old DIR [--seed S] [--num N] [--maxtime T] [--memlimit MB]"""
import optparse
import os
import random
import shlex
import shutil
import subprocess
import tempfile
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz_manthan as fm

CLAIMS = ("no more repair needed", "all Y variables are unates", "all Y variables are either unate or unique")


def old_opts(rng):
    o = []
    for flag, p in (("--preprocess", 0.6), ("--unique", 0.6), ("--multiclass", 0.3), ("--lexmaxsat", 0.3),
                    ("--weightedmaxsat", 0.2)):
        if rng.random() < p:
            o.append(flag)
    if rng.random() < 0.3:
        o += ["--adaptivesample", str(rng.choice([0, 1]))]
    if rng.random() < 0.3:
        o += ["--selfsubthres", str(rng.choice([1, 2, 5, 30]))]
    return ["--seed", str(rng.randint(1, 10**6))] + o


def save(kind, seed, fname, opts, out, extra=""):
    d = os.path.join("out", "old-%s-%d" % (kind, seed))
    os.makedirs(d, exist_ok=True)
    shutil.copy(fname, os.path.join(d, "input.qdimacs"))
    with open(os.path.join(d, "opts"), "w") as f:
        f.write(shlex.join(opts) + "\n")
    with open(os.path.join(d, "log"), "w") as f:
        f.write(out + "\n" + extra)
    return d


def one(seed, options, stats, wdir):
    rng = random.Random(seed)
    fname = fm.unique_file("old%d_" % seed)  # never reuse a name: the old code reads <tmp>/<name>_* back
    if rng.random() < 0.33:
        nvars, cls, X = fm.gen_planted(rng)
    else:
        nvars, cls = fm.gen_brummayer(rng, fname)
        if nvars < 2:
            os.unlink(fname)
            return
        X = fm.pick_x(rng, nvars)
    fm.write_qdimacs(fname, nvars, cls, X, rng)
    name = os.path.basename(fname)[:-len(".qdimacs")]
    aig = os.path.join(wdir, name + "_skolem.aig")
    opts = old_opts(rng)
    cmd = [fm.PY, "manthan.py"] + opts + ["--verb", "1", os.path.abspath(fname)]
    p = subprocess.Popen(cmd, cwd=wdir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True, preexec_fn=fm.limit_mem)
    try:
        out, _ = p.communicate(timeout=options.maxtime)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, 9)
        out, _ = p.communicate()
        stats["timeout"] += 1
        return finish(fname, aig, seed, "timeout", stats)
    claimed = any(c in out for c in CLAIMS)
    if not claimed:
        kind = "memout?" if any(m in out for m in fm.MEM_SIGNS) or p.returncode < 0 else "no-claim"
        stats[kind] += 1
        if kind == "no-claim":
            save("noclaim", seed, fname, opts, out)
        return finish(fname, aig, seed, kind, stats)
    if not os.path.isfile(aig):
        stats["claimed-no-output"] += 1
        d = save("nooutput", seed, fname, opts, out)
        return finish(fname, aig, seed, "CLAIMED BUT NO OUTPUT -> " + d, stats)
    v = os.path.join(wdir, name + "_check.v")
    conv = subprocess.run([fm.PY, os.path.join(fm.ROOT, "scripts", "aig2verilog.py"), aig, fname, v],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if conv.returncode != 0:
        stats["malformed"] += 1
        d = save("malformed", seed, fname, opts, out, conv.stdout)
        return finish(fname, aig, seed, "MALFORMED AIG -> " + d, stats)
    chk = subprocess.run([fm.PY, os.path.join(fm.ROOT, "checkSkolem.py"), "--qdimacs", fname, "--skolem", v],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=fm.limit_mem)
    os.unlink(v)
    verdict = chk.stdout.strip().splitlines()[0] if chk.stdout.strip() else "no output"
    if chk.returncode == 0:
        stats["correct"] += 1
        return finish(fname, aig, seed, "correct", stats)
    if "s INCORRECT" in chk.stdout or "s MALFORMED" in chk.stdout:
        k = "wrong" if "INCORRECT" in chk.stdout else "malformed"
        stats[k] += 1
        d = save(k, seed, fname, opts, out, chk.stdout)
        return finish(fname, aig, seed, "%s -> %s" % (verdict, d), stats)
    stats["checker-error"] += 1
    return finish(fname, aig, seed, "checker error: " + verdict, stats)


def finish(fname, aig, seed, msg, stats):
    print("seed %d: %s" % (seed, msg))
    name = os.path.basename(fname)[:-len(".qdimacs")]
    tmp = tempfile.gettempdir()
    for f in [fname, aig] + [os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith(name + "_") or f.startswith(name + ".")]:
        if os.path.isfile(f):
            os.unlink(f)


def main():
    p = optparse.OptionParser()
    p.add_option("--old", help="old manthan checkout")
    p.add_option("--seed", type=int, default=None)
    p.add_option("--num", type=int, default=1000)
    p.add_option("--maxtime", type=int, default=60)
    p.add_option("--memlimit", type=int, default=2000)
    options, _ = p.parse_args()
    fm.MEMLIMIT_MB = options.memlimit
    os.chdir(fm.ROOT)
    os.makedirs("out", exist_ok=True)
    # the old code shares strash.txt etc. through its cwd: one private copy per process
    wdir = os.path.abspath(os.path.join("out", "oldwd-%d" % os.getpid()))
    shutil.rmtree(wdir, ignore_errors=True)
    os.makedirs(wdir)
    for f in os.listdir(options.old):
        if f != ".git":
            os.symlink(os.path.join(os.path.abspath(options.old), f), os.path.join(wdir, f))
    seed = options.seed if options.seed is not None else random.SystemRandom().randint(0, 2**40)
    stats = {k: 0 for k in ("correct", "wrong", "malformed", "claimed-no-output", "no-claim", "timeout",
                            "memout?", "checker-error")}
    for i in range(options.num):
        one(seed + i, options, stats, wdir)
        sys.stdout.flush()
    print("STATS %s" % stats)
    shutil.rmtree(wdir, ignore_errors=True)


if __name__ == "__main__":
    main()
