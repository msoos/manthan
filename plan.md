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
- `bugs-in-checker.md`: the upstream checker run on known-answer cases
  (`scripts/test_old_checker.py`).
- Fuzzer runs memory-limited (`--memlimit`); memouts are kept for triage, not counted
  as bugs.

- Trillium: built from rsync (`howto-test-on-trillium.md`), all reproducers PASS there.
  `pbs-scripts/creator_manthan.sh` runs learn/0/1 and checks every output; debug job 3101397
  (80 files, 300 s): 14/21/22 solved and verified, 0 wrong claims, found C14 and C15 (fixed).
- `scripts/get_data_manthan.py`: cluster results into `manthan.sqlite3`.
- Fuzzer re-triggers C14 (parity generator) and C15 (`MANTHAN_UNIQUE_FAULT` injection).

## WIP
- Clean full run 3109490 (ebce706, 18 GB): 147/170/180 solved and verified on the 554 distinct
  formulas (`~/inputfiles/synth` has 593 files, 39 byte-identical copies, see
  `scripts/synth-duplicates.txt` and meelgroup/manthan#27), 0 wrong claims, 0
  crashes. README and `test.md` use it. 18 GB solved none of the 9 GB memory failures: the
  constant starts' repaired functions keep growing.
- No rerun after M6, W8, C18: in 3109490's logs only neclaftp2002/4001 (M6, all three configs) are
  affected; the 11 "open-wbo did not produce o.txt" runs were at 15.8-17 GB of 18 GB (memory, not
  C18). At most 149/172/182. neclaftp2002 with the fix: `s CORRECT` at 1617 s locally.
- Fuzzing done: ~5000 runs, found W8, C17, C18 (and M6 via neclaftp4001), all fixed; last ~2000 clean.
- No old-version wrong-claim counts: to our knowledge the code behind the papers'
  numbers was not released.

## Todo
- `checkSkolem.py` on 200+ MB outputs: subtraction512 (206 MB) gave no verdict within 3600 s,
  subtraction1024 (730 MB) hit `MemoryError` in the tokenizer (the whole token list is kept).
- Remove the 39 duplicate files from `~/inputfiles/synth` on Trillium, or keep skipping them in the parser.
