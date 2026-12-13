#!/usr/bin/env python3
"""Parse creator_manthan.sh results (out-manthan-<job>-<N>/) into manthan.sqlite3, table `manthan`.
Reads plain or .xz files, no need to unxz. Skips the inputs listed in synth-duplicates.txt. Usage: get_data_manthan.py [--files 'out-manthan-<job>-*/*'] [--recreate | --reparse]"""

import argparse
import glob
import lzma
import multiprocessing
import os
import re
import sqlite3
import subprocess

STAMP = re.compile(r"^c \[(\w+)\] \[([\d.]+)s\] (.*)$")

# last phase reached, in order
PHASES = [
    ("parsing", "parse"),
    ("preprocessing: finding unates", "unates"),
    ("finding uniquely defined functions", "unique"),
    ("generating weighted samples", "sampling"),
    ("generated samples.. learning candidate functions", "learning"),
    ("--startfn", "constants"),
    ("verification check is", "repair"),
]

COLUMNS = [
    ("dirname", "TEXT"), ("fname", "TEXT"), ("job", "INTEGER"), ("cfg", "INTEGER"),
    ("startfn", "TEXT"), ("call", "TEXT"),
    # solved: finished, exit 0, checked CORRECT. wrong_claim: finished but not checked CORRECT
    ("status", "TEXT"), ("solved", "INTEGER"), ("wrong_claim", "INTEGER"), ("verified", "TEXT"),
    ("exit_code", "INTEGER"), ("signal", "INTEGER"), ("wall_t", "REAL"), ("user_t", "REAL"),
    ("mem_mb", "REAL"), ("phase", "TEXT"), ("num_x", "INTEGER"), ("num_y", "INTEGER"),
    ("pos_unates", "INTEGER"), ("neg_unates", "INTEGER"), ("unique_vars", "INTEGER"),
    ("all_unate_unique", "INTEGER"), ("samples", "INTEGER"),
    ("unique_t", "REAL"), ("sample_t", "REAL"), ("learn_t", "REAL"), ("first_verify_t", "REAL"),
    ("repairs", "INTEGER"), ("selfsub", "INTEGER"), ("out_bytes", "INTEGER"), ("error", "TEXT"),
]


def opener(path):
    if os.path.exists(path):
        return open(path, errors="replace")
    if os.path.exists(path + ".xz"):
        return lzma.open(path + ".xz", "rt", errors="replace")
    return None


def read(path):
    f = opener(path)
    if f is None:
        return None
    with f:
        return f.read()


KEEP = re.compile(r"^c \[manthan\]|Error|Exception|bad_alloc|Cannot allocate|\] (finished|failed)\s*$")


def read_log(path):
    # learn logs reach 1+ GB of per-variable chatter: keep only the lines parse_log and classify use
    f = opener(path)
    if f is None:
        return ""
    with f:
        return "".join(line for line in f if KEEP.search(line))


def size(path):
    if os.path.exists(path):
        return os.path.getsize(path)
    if os.path.exists(path + ".xz"):
        out = subprocess.run(["xz", "--robot", "--list", path + ".xz"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if line.startswith("totals"):
                return int(line.split()[4])
    return None


def parse_time(text, r):
    if text is None:
        return
    m = re.search(r'Command being timed: "(.+)"', text)
    if m:
        r["call"] = re.sub(r"^(\./doalarm -t real|timeout -k \d+) \d+ ", "", m.group(1))
        s = re.search(r"--startfn (\S+)", m.group(1))
        r["startfn"] = s.group(1) if s else "learn"
    m = re.search(r"terminated by signal (\d+)", text)
    r["signal"] = int(m.group(1)) if m else 0
    m = re.search(r"Exit status: (\d+)", text)
    r["exit_code"] = int(m.group(1)) if m and not r["signal"] else None
    m = re.search(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([\d:.]+)", text)
    if m:
        t = 0.0
        for part in m.group(1).split(":"):
            t = t * 60 + float(part)
        r["wall_t"] = t
    m = re.search(r"User time \(seconds\): ([\d.]+)", text)
    r["user_t"] = float(m.group(1)) if m else None
    m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", text)
    r["mem_mb"] = int(m.group(1)) / 1000 if m else None


def parse_log(text, r):
    phase = None
    stamps = {}
    repairs = 0
    selfsub = 0
    for line in text.splitlines():
        m = STAMP.match(line)
        if not m:
            continue
        tag, t, msg = m.group(1), float(m.group(2)), m.group(3)
        if tag != "manthan":
            continue
        for key, name in PHASES:
            if msg.startswith(key) and name not in stamps:
                stamps[name] = t
                phase = name
        for col, pat in (("num_x", r"count X variables (\d+)"), ("num_y", r"count Y variables (\d+)"),
                         ("pos_unates", r"count of positive unates (\d+)"),
                         ("neg_unates", r"count of negative unates (\d+)"),
                         ("unique_vars", r"count of uniquely defined variables (\d+)"),
                         ("samples", r"samples generated: (\d+)")):
            mm = re.match(pat, msg)
            if mm:
                r[col] = int(mm.group(1))
        if msg.startswith("verification check is SAT"):
            repairs += 1
        mm = re.match(r"number of repairs needed to converge (\d+)", msg)
        if mm:
            repairs = int(mm.group(1))
        if msg.startswith("selfsub size"):
            selfsub += 1
        if msg.startswith("all Y variables are"):
            r["all_unate_unique"] = 1
        if msg.startswith("error") or msg.startswith("unique extraction failed"):
            r["error"] = msg[:300]
    r["phase"] = phase
    r["repairs"] = repairs
    r["selfsub"] = selfsub
    r["all_unate_unique"] = r.get("all_unate_unique", 0)
    if "unique" in stamps:
        r["unique_t"] = stamps.get("sampling", stamps.get("constants", stamps.get("repair"))) and \
            stamps.get("sampling", stamps.get("constants", stamps.get("repair"))) - stamps["unique"]
    if "sampling" in stamps and "learning" in stamps:
        r["sample_t"] = stamps["learning"] - stamps["sampling"]
    if "learning" in stamps and "repair" in stamps:
        r["learn_t"] = stamps["repair"] - stamps["learning"]
    r["first_verify_t"] = stamps.get("repair")
    tb = re.findall(r"^(\w+(?:Error|Exception)): (.*)$", text, re.M)
    if tb and not r.get("error"):
        r["error"] = ("%s: %s" % tb[-1])[:300]


def classify(r, log):
    finished = bool(re.search(r"\] finished\s*$", log, re.M))
    failed = bool(re.search(r"\] failed\s*$", log, re.M))
    v = r.get("verified")
    if finished:
        r["status"] = "finished"
    elif r["signal"] in (14, 9) or r.get("exit_code") in (124, 137):
        r["status"] = "timeout"
    # open-wbo past the address-space limit dies without writing its answer file
    elif re.search(r"MemoryError|bad_alloc|Cannot allocate memory|open-wbo did not produce", log) or r["signal"] in (6, 11):
        r["status"] = "memout?"
    elif failed:
        r["status"] = "failed"
    else:
        r["status"] = "crash"
    r["solved"] = int(finished and r.get("exit_code") == 0 and v == "CORRECT")
    r["wrong_claim"] = int(finished and v != "CORRECT" and v != "CHECK-UNKNOWN")


def parse_run(dirname, fname):
    base = os.path.join(dirname, fname)
    m = re.match(r"out-manthan-(\d+)-(\d+)$", os.path.basename(dirname))
    r = {"dirname": os.path.basename(dirname), "fname": fname,
         "job": int(m.group(1)) if m else None, "cfg": int(m.group(2)) if m else None}
    parse_time(read(base + ".timeout_manthan"), r)
    log = read_log(base + ".out_manthan")
    parse_log(log, r)
    ver = read(base + ".out_verify")
    if ver is None:
        r["verified"] = None
    else:
        mv = re.search(r"^s (\w+)", ver, re.M)
        r["verified"] = mv.group(1) if mv else "CHECK-UNKNOWN"
    r["out_bytes"] = size(base + ".v")
    classify(r, log)
    return r


def parse_run_star(a):
    return parse_run(*a)


def open_db(path, recreate):
    if recreate and os.path.exists(path):
        os.remove(path)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS manthan (%s)" % ", ".join("%s %s" % c for c in COLUMNS))
    have = {row[1] for row in conn.execute("PRAGMA table_info(manthan)")}
    for name, typ in COLUMNS:
        if name not in have:
            conn.execute("ALTER TABLE manthan ADD COLUMN %s %s" % (name, typ))
    conn.commit()
    return conn


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--files", default="out-manthan-*/*")
    ap.add_argument("--db", default="manthan.sqlite3")
    ap.add_argument("--recreate", action="store_true", help="empty the database first")
    ap.add_argument("--reparse", action="store_true", help="replace the entries of the given directories")
    args = ap.parse_args()

    dups = set()
    with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "synth-duplicates.txt")) as f:
        for line in f:
            if not line.startswith("#"):
                dups.add(line.split("\t")[0])
    runs = set()
    for f in glob.glob(args.files):
        m = re.match(r"(.+)\.(out_manthan|timeout_manthan)(\.xz)?$", os.path.basename(f))
        if m and m.group(1) not in dups:
            runs.add((os.path.dirname(f), m.group(1)))
    if not runs:
        print("No runs matched %s" % args.files)
        exit(1)

    conn = open_db(args.db, args.recreate)
    if args.reparse:
        for d in {os.path.basename(d) for d, _ in runs}:
            conn.execute("DELETE FROM manthan WHERE dirname = ?", (d,))
    conn.executemany("DELETE FROM manthan WHERE fname = ?", [(d,) for d in dups])
    existing = set(conn.execute("SELECT dirname, fname FROM manthan"))
    names = [c for c, _ in COLUMNS]
    sql = "INSERT INTO manthan (%s) VALUES (%s)" % (", ".join(names), ", ".join("?" * len(names)))
    todo = [(d, fname) for d, fname in sorted(runs) if (os.path.basename(d), fname) not in existing]
    new = 0
    with multiprocessing.Pool() as pool:
        for r in pool.imap_unordered(parse_run_star, todo, chunksize=4):
            conn.execute(sql, [r.get(c) for c in names])
            new += 1
    conn.commit()
    print("Parsed %d new runs into %s" % (new, args.db))
    for row in conn.execute("SELECT dirname, fname, verified, out_bytes FROM manthan WHERE wrong_claim = 1"):
        print("ERROR: finished but not verified CORRECT:", row)
    conn.close()


if __name__ == "__main__":
    main()
