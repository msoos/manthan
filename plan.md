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
- Bugs fixed and filed with deterministic reproducers (bugs-found.md); about 2,400
  clean fuzz runs on 3e5c9a4.
- 2021 code run directly (`scripts/fuzz_old_manthan.py`, compat diff in
  `bugs-found/old-code/`): wrong answers claimed as converged, caused by
  faulty "UNSAT" verification queries (W5, W6), plus cyclic and missing output (M4, M5).
- `bugs-in-checker.md`: Kuldeep's checker run on known-answer cases
  (`scripts/test_old_checker.py`).
- Fuzzer runs memory-limited (`--memlimit`); memouts are kept for triage, not counted
  as bugs.

## WIP
- Fuzzing the current code: stopped by earlyoom (RLIMIT_AS is per process, so a run's ABC/cmsgen
  children each got their own 1.5 GB). Relaunch inside one `systemd-run --user --scope -p MemoryMax=` cap.

## Todo
- Larger `fuzz_old_manthan.py` runs on 2021, 2023 (738b1cd) and Kuldeep's
  origin/manthan2: counts of wrong/no-output claims per version.
- Spot-check the master-msoos linking issue on a clean checkout.
- `build_dependencies_macos.sh`: apply the bfss patches too.
- Cluster: propose edits to `../pbs-scripts/creator_manthan.sh` (3 configs:
  `--startfn learn/0/1`; `checkSkolem.py` on every output, verdict in the log).
  Not applied without asking; no full runs from this machine.
