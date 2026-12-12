# Bugs found in Manthan

Fixed in: **ours** = branch `master-fixes`; **Kuldeep's** = his commits on `origin/master` / `origin/manthan2`;
**Mate (master-msoos)** = the Jan 2026 linking fixes on `master-msoos`.

Reproducers: `bugs-found/repro.sh bugs-found/<dir>` runs manthan with `<dir>/opts` on `<dir>/input.qdimacs`,
then `checkSkolem.py`; PASS needs exit 0, a `finished` status and a CORRECT verdict. All reproducers are
deterministic (fixed seed) unless the entry says otherwise. Bug dirs were found by `scripts/fuzz_manthan.py`.

Severity: **WRONG** = wrong Skolem function reported as finished; **MALFORMED** = output not a valid
circuit; **CRASH** = run dies; **FALSE-FAIL** = run reports failure on a solvable instance; **BUILD**.

## Wrong answers

| # | Bug | Sev | Origin | Fixed | Reproducer |
|---|-----|-----|--------|-------|------------|
| W1 | bfss `readCnf` breaks dependency cycles by dropping an AND/OR/XOR definition but keeps `depFound` and leaves its clauses marked Tseitin: the constraint vanishes, unates are unsound (e.g. y17 "positive unate" while F∧y17 is UNSAT for X=0). Also `assert(!checkForCycles())` made cycle breaking vanish under NDEBUG. | WRONG | bfss (pre-2021, used by every version) | ours e675e8c (`dependencies/patches/bfss-readcnf-cycle-break.diff`) | `bfss-cycle-break-drops-constraint{,-1,-4}` |
| W2 | bfss gate detection on tautological / duplicate-literal clauses: `(5 -2 2),(-5 2 -2),(5 2 2),(-5 -2 -2)` is matched as `5 = XOR(2,-2)` = const 1 (really `5 = ¬2`), giving a wrong syntactic unate. | WRONG | bfss (pre-2021) | ours 3e5c9a4 (`bfss-readcnf-tautology.diff`: clauses cleaned on read) | `bfss-tautology-gate-wrong-unate{,-2}` |
| W3 | Self-substitution creates combinational loops: y gets a function over all other Y while some other Y's function already reads y. | WRONG (cyclic) | Kuldeep's selfsub flow 3b0fede | ours bb81e89 (refuse selfsub when another Y depends on y, move y to the front of the order) | `selfsub-combinational-loop` |
| W4 | `verify()` treats "no cex file" (2021: whenever strash succeeded) and "empty or short cex" (Kuldeep's origin/master) as UNSAT, i.e. "no counterexample, done". ABC's `write_cex` prints "Counter-example is not available" and still exits 0, so any SAT answer without a usable model would end the repair loop and report success. | WRONG (latent) | 2021 d4fc32e; kept in Kuldeep's origin/master | ours bb81e89: UNSAT only on ABC's explicit `UNSATISFIABLE`; SAT needs a full cex; else error | none triggered with the current ABC binary in fuzzing; the checker would flag any instance |

## Malformed output

| # | Bug | Sev | Origin | Fixed | Reproducer |
|---|-----|-----|--------|-------|------------|
| M1 | Selfsub final output instantiates `FORMULA*` modules that are never emitted, and reads bus wires `i_bus0`/`o_bus0` that are not declared in `SkolemFormula`. | MALFORMED | Kuldeep 3b0fede + bus ports adcd402 | ours bb81e89 | `selfsub-output-missing-modules` |
| M2 | With `--apply-unates 0` the preprocess-only output assigns `o<y> = w<y>` for unates but never declares/drives `w<y>`. | MALFORMED | Kuldeep | ours 134e2f6 | `unate-wire-undeclared` |
| M3 | Formula with 0 clauses: `assign out = ;`, ABC "input string is empty". | FALSE-FAIL | 2021 | ours bb81e89 | `empty-formula-empty-assign` |

## Crashes and false failures

| # | Bug | Sev | Origin | Fixed | Reproducer |
|---|-----|-----|--------|-------|------------|
| C1 | ABC `Ver_ParseLookupSuffix` passes `unsigned*` to `st__lookup`, which writes 8 bytes: stack smash on bused Verilog. 4 of 6 bundled benchmarks died. | CRASH | ABC; exposed by Kuldeep's bused Verilog adcd402 | ours e675e8c (`abc-ver-suffix-lookup.diff`) | `abc-ver-suffix-stack-smash` |
| C2 | ABC's Verilog reader takes a whole equation as one token of ≤64K chars: "Ver_StreamGetWord(): The buffer size is exceeded" / "Cannot read the equation for wN". 39 instances in cluster run 876346. Kuldeep's `_wrap_assign` (06aa1a4) only wraps lines, which does not help. | FALSE-FAIL | 2021 | ours bb81e89 (long assigns split into ≤20K-char wires) | `abc-64k-equation-limit` |
| C3 | Decision tree with a single class: `treepaths` IndexError. | CRASH | 2020 (992d9d3) | ours 134e2f6 | `tree-single-class-indexerror` |
| C4 | Unsatisfiable F: sampler returns 0 samples, `learnCandidate` IndexError. Any function is a Skolem function then. | CRASH | 2021 | ours bb81e89 | `unsat-formula-no-samples` |
| C5 | Unsatisfiable F: unate substitution yields an empty clause, run reports `failed`. | FALSE-FAIL | Kuldeep 67aecf1 | ours bb81e89 | `unsat-formula-unate-empty-clause` |
| C6 | QDIMACS rewritten after unate substitution keeps `p cnf` max var from the clauses only; prefix vars beyond it make cmsgen throw `std::out_of_range`, 0 samples, IndexError. | CRASH | Kuldeep 67aecf1 | ours bb81e89 | `qdimacs-header-maxvar-cmsgen-crash` |
| C7 | `DefinabilityChecker` takes `max_variable` from clauses only; an existential in no clause makes the on/off selector ranges overlap (`on(19)=55=off(1)`), avy asserts `m_VarToModelVarId.size() > x` and aborts the whole python process. | CRASH | 2021 (71ff56d) | ours a8e1134, 3e5c9a4 (free existentials skipped) | `unique-selector-overlap-unused-var` |
| C8 | avy/minisat proof validation fails (`ItpMinisat.cc:85 m_pSat->validate()`) and aborts the process. Root cause in avy not fixed. | CRASH | unique/avy | ours 3e5c9a4: unique extraction runs in a forked child, manthan continues without unique defs | `avy-proof-validate-abort` |
| C9 | bfss crashes (`Abc_ObjAddFanin` assertion, `numNonTseitin > 0` assertion) and manthan called `exit()`: exit code 0, no output. A stale `_vardetails` from an earlier run could be read instead. | CRASH / exit 0 | 2021 | ours e675e8c (manthan continues without unates); bfss root causes not fixed | `preprocess-error-exits-0`; the input of `unsat-formula-no-samples` hits the `Abc_ObjAddFanin` assert |
| C10 | bfss writes `<base>.v`, `_var.txt`, `_dep.txt`, `_varstoelim.txt`, `.qdimacs.noUnary` into the CWD and `_vardetails` next to the input: parallel runs on same-named inputs overwrite each other's files. | WRONG/CRASH | 2021 | ours e675e8c (private temp dir) | **process-dependent**, no deterministic reproducer: needs two concurrent runs in the same CWD |
| C11 | Every run exited 0, including `failed` runs: cluster scripts cannot tell failure from success. | FALSE-SUCCESS | 2021 | ours e675e8c | any failing run; `repro.sh` checks the exit code |
| C12 | `--maxrepairitr` limit check removed: the repair loop ignores the limit. | HANG | Kuldeep af3ebf8 | ours e675e8c | — |

## Build / packaging

| # | Bug | Fixed |
|---|-----|-------|
| B1 | `requirements.txt` lists `shutil` (stdlib): `pip install -r` fails. | ours e675e8c; `shutil-in-requirements/repro.sh` |
| B2 | bfss clone recurses into the `scalmc` submodule, whose repo is gone. | ours e675e8c |
| B3 | unique's nested `abc-fork-ufo` submodule URL stale ("not our ref"): needs `git submodule sync --recursive`. | ours e675e8c |
| B4 | bfss build needs `libabc.a` built first and its binary is `bin/unate`, which the script did not look for. | ours e675e8c |
| B5 | Fixed `-j` everywhere in build scripts. | ours e675e8c (`-j$(nproc)`) |

## Fixed by Kuldeep (Jan 26 – Feb 16 2026)

PENDING: being filled in from the git history review (`d4fc32e..origin/manthan2`).

## Indicators from cluster logs (tracking only)

Failures in these logs are not bugs on their own: they only point at where bugs may be. One becomes a
bug when it leads to a wrong claim (e.g. "finished" with no or incorrect Skolem functions) or is
reproduced and traced to a defect, at which point it moves to the tables above. Timeouts and
memory-outs are not bugs unless they cause such a claim.

| Run | Code | Limit | Solved | Indicators |
|-----|------|-------|--------|------------|
| 860498 | early master-msoos | 3600s | 94 | 220 "Error in running file generation cex" (dynamic `libabc.so` not loadable; Mate changed the linking in 297135c, 4045f17; all binaries are static now); numpy MemoryError in generateSamples (run stopped with an error, no false claim seen) |
| 864426 | master-msoos | 3600s | 106 | 352 "Error in running file generation cex" (same linking issue) |
| 876346 | master-msoos 80fd81b, static ABC | 7200s | 142 | 348 timeouts; 39 strash failures, traced to C2; 19 "could not synthesize" |

None of these runs verified their outputs, so the "solved" counts are unchecked (see W1, W2, W4).
