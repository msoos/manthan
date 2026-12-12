# Plan: fix Manthan, verify its output, measure what learning buys

Goal: show whether Manthan's learned candidate functions matter, which needs
(1) the known bugs fixed, (2) an independent verifier for its output, and
(3) a cluster run with learned / constant-0 / constant-1 starting functions,
every output verified.

Branch: `master-fixes`, from Kuldeep's latest (`origin/manthan2`, cb1a1e7).
Bug list: `bugs-found.md`.

## Done
- Mapped the history: `origin/master` and `origin/manthan2` (Kuldeep, Jan-Feb 2026)
  restart from the 2021 code (d4fc32e), not Priyanka's 2023 refactor that
  `master-msoos` is built on.
- Matched cluster logs in `../arjun/build/data/out-manthan-*` to versions (see
  bugs-found.md, "Cluster logs").
- Build: `scripts/setup.sh` works again on Linux (bfss's scalmc submodule is gone,
  bfss needs its own libabc.a, the unate binary is in bfss/bin, all builds -j$(nproc)).
- `checkSkolem.py` rewritten as an independent checker (no ABC, own parsers,
  CaDiCaL via pysat, simulation cross-check). `./checkSkolem.py --help` lists
  every check.

## WIP
- Fuzzer `scripts/fuzz_manthan.py` (random forall-exists QDIMACS, random options,
  every "finished" output verified with checkSkolem.py, any crash/garbage is a bug).

## Todo
- Fuzz 12-wide on this box (12 physical cores), fix every bug found, add each to
  bugs-found.md with its commit.
- Self-test the checker: mutate correct outputs, the checker must reject them.
- `--startfn learn|0|1`: skip sampling and learning, start every candidate at a
  constant; repair does the rest.
- Make Manthan's own loop fail-safe: an ABC error or UNDECIDED must never become
  "UNSAT, done".
- Spot-check the master-msoos linking issue here (file_generation_cex and friends
  must find libabc / run at all on a clean checkout).
- Cluster: propose edits to `../pbs-scripts/creator_manthan.sh` (3 configs:
  learn/0/1; checkSkolem.py run on every output, result in the log). No full
  runs from this machine.
