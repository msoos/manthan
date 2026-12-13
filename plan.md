# Plan: fix Manthan, verify its output, measure what learning buys

Goal: show whether Manthan's learned candidate functions matter, which needs
(1) the known bugs fixed, (2) an independent verifier for its output, and
(3) a cluster run with learned / constant-0 / constant-1 starting functions,
every output verified.

Branch: `master` of msoos/manthan (was `master-fixes`; the old fork master is `master-old`), from Kuldeep's latest (`origin/manthan2`, cb1a1e7).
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

- Trillium: built from rsync (`howto-test-on-trillium.md`), all reproducers PASS there.
  `pbs-scripts/creator_manthan.sh` runs learn/0/1 and checks every output; debug job 3101397
  (80 files, 300 s): 14/21/22 solved and verified, 0 wrong claims, found C14 and C15 (fixed).
- `scripts/get_data_manthan.py`: cluster results into `manthan.sqlite3`.
- Fuzzer re-triggers C14 (parity generator) and C15 (`MANTHAN_UNIQUE_FAULT` injection).

## WIP
- Full run 3102243 (593 files, 3600 s): 140/174/178 solved and verified; 9 wrong claims found
  by the checker = W7 (our split), fixed with C16 in ebce706. Rerun needed for the 11 inputs with
  2000+-literal clauses and the 20 C16 crashes, or the whole run.
- 101 false failures from the 9 GB limit: ABC segfaults reading the error formula (87, all at
  >=7 GB) and open-wbo without an answer (14). Same limit for all configs, but they hit the
  constant starts most (selfsub makes big formulas).

## Todo
- neclaftp2002 and neclaftp4001 (~730 MB, cheap to debug): ABC `Abc_ObjAddFanin` assertion on
  the error formula, all 3 configs (reports failure, not success).
- Full rerun with ebce706: 18 GB per run, 20 nodes x 40 tasks (pbs-scripts b7fbdd6). Re-sync
  `~/manthan` and pbs-scripts on Trillium (no rebuild), then sbatch. Synced; `debugjob
  run-manthan-smoke.slurm` (3109458): split test and 23/23 reproducers PASS on Trillium.
  Submitted as job 3109490; tracked in `test.md`.
- Fuzzing the current code in one `systemd-run` memory cap.
- Larger `fuzz_old_manthan.py` runs on 2021, 2023 (738b1cd) and Kuldeep's
  origin/manthan2: counts of wrong/no-output claims per version.
- `build_dependencies_macos.sh`: apply the bfss patches too.
