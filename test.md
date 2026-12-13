# Trillium runs

All runs: `--startfn learn`, `0` and `1` on the same inputs (`~/inputfiles/synth`, 593 QDIMACS
files), every written output checked with `checkSkolem.py`. "Solved" means the checker said
`s CORRECT`. Job files: pbs-scripts `run-manthan-trillium.slurm`, `creator_manthan.sh`. Results:
`scripts/get-unzip-manthan.sh <jobid>` into `manthan.sqlite3`.

| Job | Kind | Code | Setup | Result |
|-----|------|------|-------|--------|
| 3109490 | full run | master-fixes ebce706 (W7, C16 fixed) | 593 files × 3, 3600 s + 3600 s check, 18 GB, 20 nodes × 40 | submitted 2026-12-13, running |
| 3109458 | smoke (`debugjob run-manthan-smoke.slurm`) | ebce706 | `scripts/test_split.py` and all 23 `bugs-found` reproducers | `SMOKE OK`, 23/23 PASS |
| 3102243 | full run | master-fixes 3a1973f | 593 files × 3, 3600 s + 3600 s check, 9 GB, 10 nodes × 80 | below |
| 3101919 | debugjob | 3a1973f | 80 files × 3, 300 s | 14/22/22 solved, 0 wrong claims, 0 crashes |
| 3101397 | debugjob | df45d96 | 80 files × 3, 300 s | 14/21/22 solved, 0 wrong claims; found C14, C15 |

## 3102243

| startfn | solved | wrong claim | timeout | failed | crash | memout | unchecked | PAR2 |
|---------|--------|-------------|---------|--------|-------|--------|-----------|------|
| learn | 140 | 1 | 438 | 6 | 6 | 0 | 2 | 5545 |
| 0 | 174 | 4 | 337 | 56 | 12 | 7 | 3 | 5136 |
| 1 | 178 | 4 | 356 | 44 | 2 | 7 | 2 | 5078 |

PAR2: wall time if solved, else 7200 s; average over 593.

- A constant start solves 66 instances that learning does not; learning solves 16 that neither
  constant solves. 206 solved by some config.
- Where learning fails and a constant succeeds, learning timed out in the repair loop in 61 of 66
  cases (average 473 s of learning, 350 repairs before the timeout).
- 73–74 solved instances are fully unate or uniquely defined, so the start does not matter.
  Without them: learn 67, 0: 101, 1: 104 (519 instances).
- Solved by all three among those 519 (47): learn 9817 s in total, 0: 6391 s, 1: 10016 s;
  repairs 4298 / 8168 / 5087.
- The 9 wrong claims were W7 (our split), all caught by the checker. 20 crashes were C16. Both
  fixed in ebce706; the 11 inputs with a 2000+-literal clause starting with a negative literal
  give no valid result in this run.
- 101 false failures from the 9 GB limit (87 ABC segfaults reading the error formula at ≥ 7 GB, 14
  open-wbo without an answer), nearly all with `--startfn 0/1`. Hence 18 GB in 3109490.
