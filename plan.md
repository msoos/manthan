# Plan: fix Manthan, verify its output, measure what learning buys

Goal: show whether Manthan's learned candidate functions matter, which needs
(1) the known bugs fixed, (2) an independent verifier for its output, and
(3) a cluster run with learned / constant-0 / constant-1 starting functions,
every output verified.

Branch: `master-fixes`, from Kuldeep's latest (`origin/manthan2`, cb1a1e7).
Bug list: `bugs-found.md`; reproducers in `bugs-found/`, run with `bugs-found/repro.sh <dir>`.

## Done
- Mapped the history: `origin/master` and `origin/manthan2` (Kuldeep, Jan-Feb 2026)
  restart from the 2021 code (d4fc32e), not Priyanka's 2023 refactor that
  `master-msoos` is built on.
- Matched cluster logs in `../arjun/build/data/out-manthan-*` to versions.
- Build works again on Linux; all dependencies static; ABC and bfss patched
  (`dependencies/patches/`).
- `checkSkolem.py`: independent checker (own parsers, no ABC, loop detection,
  CaDiCaL via pysat, simulation cross-check); `--help` lists the 10 checks.
  Self-test `scripts/test_checker.py`: 13 malformed circuits rejected, agrees with
  brute force on 164 correct/incorrect circuits.
- Fuzzer `scripts/fuzz_manthan.py` (arjun-style generators, O_EXCL unique files,
  random options, every output verified), 12-wide.
- `--startfn learn|0|1`.
- Manthan fails safe: only ABC's explicit UNSATISFIABLE ends the repair loop;
  exit code is nonzero unless `finished`.
- 26 bugs fixed, 4 of them wrong answers (bfss unates x2, selfsub loops,
  cex-missing-means-UNSAT); every fuzz-found bug has a deterministic reproducer.

## WIP
- Fuzzing the current code (3e5c9a4) 12-wide; fix and file whatever comes up.
- bugs-found.md: section on bugs fixed in Kuldeep's own commits (history review).

## Todo
- Run Kuldeep's unmodified origin/master and origin/manthan2 on the bundled
  benchmarks and some fuzz instances, verify every "finished" output with
  checkSkolem.py: direct evidence of how many of their answers are wrong.
- Spot-check the master-msoos linking issue on a clean checkout.
- `build_dependencies_macos.sh`: apply the bfss patches too.
- Cluster: propose edits to `../pbs-scripts/creator_manthan.sh` (3 configs:
  `--startfn learn/0/1`; `checkSkolem.py` on every output, verdict in the log).
  Not applied without asking; no full runs from this machine.
