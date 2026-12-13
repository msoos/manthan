# Trillium runs

All runs: `--startfn learn`, `0` and `1` on the same inputs, every written output checked with
`checkSkolem.py`. "Solved" means the checker said `s CORRECT`. Job files: pbs-scripts
`run-manthan-trillium.slurm`, `creator_manthan.sh`. Results: `scripts/get-unzip-manthan.sh <jobid>`
into `manthan.sqlite3`.

`~/inputfiles/synth` has 593 files but only 554 distinct formulas: 39 files are byte-identical
copies of others, e.g. 22 `bobtuint*` files are one formula (see meelgroup/manthan#27). All numbers
below count each formula once: `get_data_manthan.py` skips the copies listed in
[scripts/synth-duplicates.txt](scripts/synth-duplicates.txt). The debug jobs' 80 files hold 75
distinct formulas.

| Job | Kind | Code | Setup | Result |
|-----|------|------|-------|--------|
| 3109490 | full run | master ebce706 (W7, C16 fixed) | 554 formulas × 3, 3600 s + 3600 s check, 18 GB, 20 nodes × 40 | below |
| 3109458 | smoke (`debugjob run-manthan-smoke.slurm`) | ebce706 | `scripts/test_split.py` and all 23 `bugs-found` reproducers | `SMOKE OK`, 23/23 PASS |
| 3102243 | full run | master 3a1973f | 554 formulas × 3, 3600 s + 3600 s check, 9 GB, 10 nodes × 80 | below |
| 3101919 | debugjob | 3a1973f | 75 formulas × 3, 300 s | 14/22/22 solved, 0 wrong claims, 0 crashes |
| 3101397 | debugjob | df45d96 | 75 formulas × 3, 300 s | 14/21/22 solved, 0 wrong claims; found C14, C15 |

## 3109490

| startfn | solved | wrong claim | crash | timeout | out of memory | 5000 repairs | ABC assertion | no verdict | PAR2 |
|---------|--------|-------------|-------|---------|---------------|--------------|---------------|------------|------|
| learn | 147 | 0 | 0 | 396 | 1 | 7 | 2 | 1 | 5346 |
| 0 | 170 | 0 | 0 | 318 | 55 | 7 | 2 | 2 | 5016 |
| 1 | 180 | 0 | 0 | 329 | 34 | 7 | 2 | 2 | 4902 |

PAR2: wall time if solved, else 7200 s; average over 554. Run time 3h03m.

- A constant start solves 53 formulas that learning does not (0: 43, 1: 50); learning solves 17
  that neither constant solves. 200 solved by some config.
- Where learning fails and a constant succeeds, learning timed out in the repair loop in 52 of 53
  cases (average 455 s of learning, 627 repairs before the timeout).
- 75 formulas are fully unate or uniquely defined, so the start does not matter. Without them (479
  formulas, by the learn run's flag): learn 72, 0: 95, 1: 105.
- Solved by all three among those 479 (52): learn 14798 s in total (1189 s of it sampling and
  learning), 0: 9626 s, 1: 12913 s; repairs 6908 / 13086 / 8100.
- Out of memory: ABC reading the error formula at 17–18 GB, or the unique-extraction child
  crashing near the limit. 18 GB solved none of the 100 runs that failed on memory at 9 GB in
  3102243 (0 solved, 13 timeouts, 87 out of memory again): the constant starts' repaired functions
  keep growing.
- 5000 repairs: Manthan's own limit (amba*, factorization14/16, intermediate32/64, min128,
  nxquery_query50).
- ABC assertion: neclaftp2002 and neclaftp4001, all configs. Cause found later: M6 in
  [bugs-found.md](bugs-found.md).
- No verdict: the checker gave no answer on subtraction512 (206 MB output, all configs) and
  subtraction1024 (730 MB, `MemoryError` in the tokenizer; learn did not finish it).
- The 11 inputs W7 broke in 3102243: no config solves any of them, no wrong claims.

## 3102243

| startfn | solved | wrong claim | timeout | failed | crash | memout | unchecked | PAR2 |
|---------|--------|-------------|---------|--------|-------|--------|-----------|------|
| learn | 140 | 1 | 399 | 6 | 6 | 0 | 2 | 5428 |
| 0 | 166 | 4 | 307 | 55 | 12 | 7 | 3 | 5068 |
| 1 | 178 | 4 | 318 | 43 | 2 | 7 | 2 | 4929 |

- A constant start solves 58 formulas that learning does not; learning solves 16 that neither
  constant solves. 198 solved by some config.
- Where learning fails and a constant succeeds, learning timed out in the repair loop in 53 of 58
  cases (average 479 s of learning, 402 repairs before the timeout).
- Without the 74 fully unate or uniquely defined formulas (480): learn 67, 0: 93, 1: 104.
- Solved by all three among those 480 (47): learn 9817 s in total, 0: 6391 s, 1: 10016 s;
  repairs 4298 / 8168 / 5087.
- The 9 wrong claims were W7 (our split), all caught by the checker. 20 crashes were C16. Both
  fixed in ebce706; the 11 inputs with a 2000+-literal clause starting with a negative literal
  give no valid result in this run.
- 100 memory failures at 9 GB (86 ABC segfaults reading the error formula at ≥ 7 GB, 14
  open-wbo without an answer), 99 of them with `--startfn 0/1`. 18 GB in 3109490 solved none of
  them.
