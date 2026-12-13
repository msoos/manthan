# Bugs found in Manthan

Fixed in: **ours** = branch `master` of msoos/manthan (was `master-fixes`); **Kuldeep's** = his commits on `origin/master` / `origin/manthan2`;
**Mate (master-msoos)** = the Jan 2026 linking fixes on `master-msoos`.

Baseline: d4fc32e (2021-09-22, the Manthan2 merge), which `origin/master` and `origin/manthan2` fork from.
Priyanka's later commits (to 738b1cd, 2023-10-05) are a separate line that Kuldeep's work does not contain,
so fixes made only there are not credited; "2023" in Origin means the bug is in 738b1cd too.

Reproducers: `bugs-found/repro.sh bugs-found/<dir>` runs manthan with `<dir>/opts` on `<dir>/input.qdimacs`,
then `checkSkolem.py`; PASS needs exit 0, a `finished` status and a CORRECT verdict. With an `allow-fail` file in
the dir, an honest `failed` also passes: the bug there was a false success claim. All reproducers are
deterministic (fixed seed) unless the entry says otherwise. Bug dirs were found by `scripts/fuzz_manthan.py`.

Bugs in the 2021 code are demonstrated on that code itself: `bugs-found/old-code/repro-2021.sh
bugs-found/old-code/<dir>` runs d4fc32e with `old-code/compat-2021.diff` applied. The diff only adapts it to
today's numpy/pysat/itp APIs and keeps the final `.v`. It prints the checker verdict, which is expected to be
INCORRECT/MALFORMED for these. They were found by `scripts/fuzz_old_manthan.py`, which runs an old checkout
on fuzz instances and verifies every result it claims.

Severity: **WRONG** = wrong Skolem function reported as finished; **MALFORMED** = output not a valid
circuit; **CRASH** = run dies; **FALSE-FAIL** = run reports failure on a solvable instance; **BUILD**.

## Wrong answers

| # | Bug | Sev | Origin | Fixed | Reproducer |
|---|-----|-----|--------|-------|------------|
| W1 | bfss `readCnf` breaks dependency cycles by dropping an AND/OR/XOR definition but keeps `depFound` and leaves its clauses marked Tseitin: the constraint vanishes, unates are unsound (e.g. y17 "positive unate" while F∧y17 is UNSAT for X=0). Also `assert(!checkForCycles())` made cycle breaking vanish under NDEBUG. | WRONG | bfss (pre-2021, used by every version) | ours e675e8c (`dependencies/patches/bfss-readcnf-cycle-break.diff`) | `bfss-cycle-break-drops-constraint{,-1,-4}` |
| W2 | bfss gate detection on tautological / duplicate-literal clauses: `(5 -2 2),(-5 2 -2),(5 2 2),(-5 -2 -2)` is matched as `5 = XOR(2,-2)` = const 1 (really `5 = ¬2`), giving a wrong syntactic unate. | WRONG | bfss (pre-2021) | ours 3e5c9a4 (`bfss-readcnf-tautology.diff`: clauses cleaned on read) | `bfss-tautology-gate-wrong-unate{,-2}` |
| W3 | Self-substitution creates combinational loops: y gets a function over all other Y while some other Y's function already reads y. | WRONG (cyclic) | `origin/manthan2` selfsub flow 3b0fede | ours bb81e89 (refuse selfsub when another Y depends on y, move y to the front of the order) | `selfsub-combinational-loop` |
| W4 | `verify()` decides "UNSAT, no counterexample, done" without ABC saying so. 2021/2023 ignore ABC's exit code and take "`strash.txt` exists and no cex file" as UNSAT. `strash.txt` is written at the start of `strash`, so an ABC crash or OOM kill after that point ends the repair loop with "success". a65dbdd (`origin/manthan2`) checks the exit code, but treats a short or garbled cex as UNSAT (fixed in 67291e5). A missing or empty cex file is still UNSAT in every version. | WRONG (latent) | 2021 d4fc32e; a65dbdd | ours bb81e89: UNSAT only on ABC's explicit `UNSATISFIABLE`; SAT needs a full cex; anything else is an error | from reading; not triggered with the current ABC binary in fuzzing |
| W5 | **2021: faulty repair query gives "UNSAT", the loop exits early, the answer is wrong.** The repaired variable's own `o<y>` stays in its beta, so in the error formula `o_y = old \| (beta & ~o_y)` has no consistent value on the repaired region. That region silently drops out of every later check, and verification ends with "verification check UNSAT". The emitted circuit strips the literal, so it was never verified there. | WRONG | 2021 d4fc32e | Kuldeep 52c88f6 (2026-02-07); adcd402 also drops y from `allowed_Y` | `old-code/2021-self-literal-premature-unsat`: UNSAT after 4 repairs, INCORRECT; with the literal dropped it needs 26 repairs and is CORRECT |
| W6 | **2021: unique variables read Y instead of Y′ in the error formula**, which hides counterexamples: "UNSAT" after 0 repairs, wrong answer. | WRONG | 2021 d4fc32e (only with `--unique`, off by default then) | Kuldeep adcd402 (2026-02-11, `createErrorFormula` rewritten) | `old-code/2021-unique-reads-y-premature-unsat`: 0 repairs, INCORRECT; feeding Y′ instead, verification finds counterexamples |
| W7 | **Our C2 fix negated long clauses.** Splitting an over-20K-char assign for ABC took a leading `~` as negating the whole expression, so `~v1 \| ~v2 \| ... \| v9` became `~(v1 \| ~v2 \| ... \| v9)`. With such a clause (2000+ literals, first literal negative) F is unsatisfiable for ABC, the first verification says UNSAT and any candidate is reported correct. 9 wrong claims on 4 Tentrup LTL instances in Trillium run 3102243, all caught by the checker. | WRONG | ours bb81e89 | ours ebce706: split rewritten (a `~` negates everything only if no top-level operator follows) | `split-negated-long-clause` (FAIL before: `s INCORRECT`, counterexample X=1) |
| W8 | **Self-substitution fallback makes loops that W3's guard misses.** When MaxSAT offers only self-substituted variables, the fallback re-enables their direct repair. A later self-substitution was moved ahead in the variable order while an earlier selfsub module still reads it, so the direct repair of the later one may read the earlier one: y10's module reads y11, then `beta11 = w10`. The run converges and claims success. Manthan's verification cannot see it: the error formula reads every other Y as a free input Y″ (`beta11 = o10`), which equals checking the composed circuit only when the functions are acyclic, and nothing enforces that. | WRONG (cyclic) | `origin/manthan2` fallback af3ebf8 | ours 05559a7: a direct repair of a selfsub variable may not read a Y whose function already reads it | `selfsub-fallback-loop` (FAIL before: `s MALFORMED`, loop w10 → `F10_` → w11 → w10; `allow-fail`: the fixed code stops at the repair limit) |

## Malformed output

| # | Bug | Sev | Origin | Fixed | Reproducer |
|---|-----|-----|--------|-------|------------|
| M1 | Selfsub final output instantiates `FORMULA*` modules that are never emitted, and reads bus wires `i_bus0`/`o_bus0` that are not declared in `SkolemFormula`. | MALFORMED | `origin/manthan2` 3b0fede + bus ports adcd402 | ours bb81e89 | `selfsub-output-missing-modules` |
| M2 | With `--apply-unates 0` the preprocess-only output assigns `o<y> = w<y>` for unates but never declares/drives `w<y>`. | MALFORMED | `origin/manthan2` | ours 134e2f6 | `unate-wire-undeclared` |
| M3 | Formula with 0 clauses: `assign out = ;`, ABC "input string is empty". | FALSE-FAIL | 2021 | ours bb81e89 | `empty-formula-empty-assign` |
| M4 | 2021: stripping the self-literal only removes `& ~o<y>`. When the literal comes first in beta (`( ~o13 & ~o16 & o21 )`) it stays: the output has the loop `w13 → beta13_2 → w13`. The run prints "repairs needed to converge 2", then crashes writing the AIG. The same plain-substring `replace` also hits longer names (`& ~o1` inside `& ~o12`). | MALFORMED | 2021 d4fc32e; substring part also 2023, master-msoos | Kuldeep 52c88f6 (regex, self-literal skipped at construction) | `old-code/2021-self-literal-strip-cycle`; `old-code/2021-self-literal-strip-substring [commit]` (unit-level: verified `( i3 & ~o12 )` for y1 is written as `( i3 2 )`; FAIL on d4fc32e, 738b1cd; PASS from 52c88f6) |
| M5 | 2021: when all Y are unate, or unate/unique, `skolemfunction_preprocess` reassigns the Verilog text variable to the file *path* and writes that path as the file. ABC fails, no AIG is written, and the run prints "found functions for all Y variables" and exits 0. It then `cp`s `<tmp>/<name>_skolem.aig` regardless: a stale AIG from an earlier run of a same-named instance is returned as the answer. Also, `assign = "o%s = 1'b1"` (no `assign`, `=` not `+=`) for positive unates. | WRONG / no output | 2021 d4fc32e | Kuldeep f1e4ffd, 52c88f6, a8ec77b | `old-code/2021-all-unate-no-output`, `old-code/2021-all-unique-no-output` |
| M6 | **Helper wires of unique definitions collide.** `getDefinition` numbers each definition's helper nodes from max(offset, the solver's top variable), and `callUnique` starts the offset at 5·(\|X\|+\|Y\|), below that top whenever variable ids have gaps. Every definition then starts at the same id, and different definitions assign the same `utemp` wire. With all Y unate or unique, Manthan claims success on that output; otherwise ABC aborts reading the error formula (`Abc_ObjAddFanin` assertion: neclaftp2002, neclaftp4001 in all configs of every Trillium run). | MALFORMED / FALSE-FAIL | 2021 (d4fc32e), 2023 | ours 470088e: offset starts above the solver's top variable | `unique-helper-names-collide` (FAIL before: `s MALFORMED`, `utemp257` declared twice) |

## Crashes and false failures

| # | Bug | Sev | Origin | Fixed | Reproducer |
|---|-----|-----|--------|-------|------------|
| C1 | ABC `Ver_ParseLookupSuffix` passes `unsigned*` to `st__lookup`, which writes 8 bytes into a 4-byte variable and overwrites the stack. It happens on every read of one bit of a multi-bit wire (`o_bus0[10]`), and Manthan packs X and Y into 128-bit wires. 4 of 6 bundled benchmarks died. | CRASH | ABC; exposed when X and Y were packed into multi-bit wires, adcd402 | ours e675e8c (`abc-ver-suffix-lookup.diff`) | `abc-ver-suffix-stack-smash` |
| C2 | ABC's Verilog reader takes a whole equation as one token of ≤64K chars: "Ver_StreamGetWord(): The buffer size is exceeded" / "Cannot read the equation for wN". 39 instances in cluster run 876346. The upstream `_wrap_assign` (06aa1a4) only wraps lines, which does not help. | FALSE-FAIL | 2021 | ours bb81e89 (long assigns split into ≤20K-char wires) | `abc-64k-equation-limit` |
| C3 | Decision tree with a single class: `treepaths` IndexError. | CRASH | 2020 (992d9d3) | ours 134e2f6 | `tree-single-class-indexerror` |
| C4 | Unsatisfiable F: sampler returns 0 samples, `learnCandidate` IndexError. Any function is a Skolem function then. | CRASH | 2021 | ours bb81e89 | `unsat-formula-no-samples` |
| C5 | Unsatisfiable F: unate substitution yields an empty clause, run reports `failed`. | FALSE-FAIL | `origin/manthan2` 67aecf1 | ours bb81e89 | `unsat-formula-unate-empty-clause` |
| C6 | QDIMACS rewritten after unate substitution keeps `p cnf` max var from the clauses only; prefix vars beyond it make cmsgen throw `std::out_of_range`, 0 samples, IndexError. | CRASH | `origin/manthan2` 67aecf1 | ours bb81e89 | `qdimacs-header-maxvar-cmsgen-crash` |
| C7 | `DefinabilityChecker` takes `max_variable` from clauses only; an existential in no clause makes the on/off selector ranges overlap (`on(19)=55=off(1)`), avy asserts `m_VarToModelVarId.size() > x` and aborts the whole python process. | CRASH | 2021 (71ff56d) | ours a8e1134, 3e5c9a4 (free existentials skipped) | `unique-selector-overlap-unused-var` |
| C8 | avy/minisat proof validation fails (`ItpMinisat.cc:85 m_pSat->validate()`) and aborts the process. Root cause in avy not fixed. | CRASH | unique/avy | ours 3e5c9a4: unique extraction runs in a forked child, manthan continues without unique defs | `avy-proof-validate-abort` |
| C9 | bfss crashes (`Abc_ObjAddFanin` assertion, `numNonTseitin > 0` assertion) and manthan called `exit()`: exit code 0, no output. A stale `_vardetails` from an earlier run could be read instead. | CRASH / exit 0 | 2021 | ours e675e8c (manthan continues without unates); bfss root causes not fixed | `preprocess-error-exits-0`; the input of `unsat-formula-no-samples` hits the `Abc_ObjAddFanin` assert |
| C10 | bfss writes `<base>.v`, `_var.txt`, `_dep.txt`, `_varstoelim.txt`, `.qdimacs.noUnary` into the CWD and `_vardetails` next to the input: parallel runs on same-named inputs overwrite each other's files. | WRONG/CRASH | 2021 | ours e675e8c (private temp dir) | **process-dependent**, no deterministic reproducer: needs two concurrent runs in the same CWD |
| C11 | Every run exited 0, including `failed` runs: cluster scripts cannot tell failure from success. | FALSE-SUCCESS | 2021 | ours e675e8c | any failing run; `repro.sh` checks the exit code |
| C12 | `--maxrepairitr` limit check removed: the repair loop ignores the limit. | HANG | Kuldeep af3ebf8 | ours e675e8c | — |
| C13 | QDIMACS with tabs, double spaces or indented lines: three separate parsers (`parse`, `convert_verilog`, the sampler CNF via string replace) and the rewritten prefix (`startswith("a")`) split on single spaces, giving a ValueError, KeyError or 0 samples. | CRASH / FALSE-FAIL | 2021; prefix rewrite 67aecf1 | ours 5bae2f4 | `qdimacs-whitespace`, `qdimacs-whitespace-2` |
| C14 | Our selfsub loop guard (`y_dependents`) and our checker parse Verilog recursively. Every repair nests a function two parentheses deeper, so after ~100 repairs of one variable Manthan dies with `RecursionError` (3 runs in Trillium debug job 3101397). | CRASH | ours bb81e89 (guard); checker | ours ae20c7d: parsing runs in a thread with a 1 GB stack | `selfsub-deep-nesting-recursion` (FAIL before: `RecursionError`) |
| C15 | Our forked unique-extraction child caught only MemoryError. When `itp` throws (e.g. `RuntimeError: Caught an unknown exception!` on running out of memory), the child exits normally, Python's exit cleanup deletes the run temp dir the parent still uses, and the parent crashes with `FileNotFoundError` (small-seq-fixpoint-10 in job 3101397). | CRASH | ours 3e5c9a4 | ours ae20c7d: the child always leaves via `os._exit` | `unique-child-exception-deletes-tempdir` (fault injected with `MANTHAN_UNIQUE_FAULT=raise`; the old code has no hook). Natural trigger, **memory-dependent**: small-seq-fixpoint-10 `--startfn 0` under `ulimit -v 1500000` |
| C16 | The same split recursed once per nesting level and rescanned the expression at every level: deeply repaired functions crashed with `RecursionError` (20 runs in run 3102243) and a 193 KB, 20000-deep expression took 274 s. | CRASH | ours bb81e89 | ours ebce706: one linear left-to-right pass, no recursion (0.01 s) | property test in `scripts/test_split.py` |
| C17 | Our `deep()` (C14) asks for a 1 GB thread stack. Under an address-space limit of about 1 GB (`ulimit -v`, the fuzzer's `--memlimit 1000`) the thread cannot start, and the checker and the selfsub guard die with "can't start new thread". | CRASH | ours ae20c7d | ours f20839c: fall back to 256 MB, then 64 MB, else MemoryError | fuzzer with `--memlimit 1000` |
| C18 | **open-wbo's PartMSU3 ignores soft clauses outside its graph partitions.** On a 25-variable fuzz instance all 4 soft clauses (units) lie outside both partitions: the guide tree is empty, `guide_tree.front()` reads an empty deque, open-wbo segfaults or aborts (`free(): invalid pointer`), and Manthan dies with "open-wbo did not produce o.txt". With only some soft clauses outside, PartMSU3 would silently leave them out of the optimisation. | CRASH | open-wbo (sat-group 80f3073) | ours dfddc44: `chooseAlgorithm` falls back to MSU3 unless the partitions hold every soft clause (`dependencies/patches/openwbo-*.diff`) | `openwbo-partmsu3-unpartitioned-soft` (FAIL before: no `o.txt`, traceback) |

## Build / packaging

| # | Bug | Fixed |
|---|-----|-------|
| B1 | `requirements.txt` lists `shutil` (stdlib): `pip install -r` fails. | ours e675e8c; `shutil-in-requirements/repro.sh` |
| B2 | bfss clone recurses into the `scalmc` submodule, whose repo is gone. | ours e675e8c |
| B3 | unique's nested `abc-fork-ufo` submodule URL stale ("not our ref"): needs `git submodule sync --recursive`. | ours e675e8c |
| B4 | bfss build needs `libabc.a` built first and its binary is `bin/unate`, which the script did not look for. | ours e675e8c |
| B5 | Fixed `-j` everywhere in build scripts. | ours e675e8c (`-j$(nproc)`) |

## Fixed before us (from the history review; by reading, not run)

Origin: 2021 = d4fc32e, 2023 = 738b1cd (base of master-msoos).

| Bug | Origin | Fixed by |
|-----|--------|----------|
| Final assign `tcount_100 & … &` lacks its `;` when #clauses is a multiple of 100: ABC fails, run exits 0 | 2021, 2023, master-msoos | Kuldeep 2a5f59e |
| `callRC2` ignores negative model literals: 1→0 flips never reported, may hit `assert(len(ind)>0)` (`--lexmaxsat`) | 2021, 2023, master-msoos | Kuldeep a65dbdd |
| Already-repaired Y get the unflipped polarity in beta: beta misses the counterexample (non-convergence) | 2021, 2023, master-msoos | Kuldeep adcd402 |
| `var_model > 1`: variable 1 reads 0 in every sample | 2021 | Kuldeep dabeb57 |
| `np.int` removed in numpy ≥ 1.24 | 2021 | Kuldeep a65dbdd |
| Empty Y-feature set: float index, IndexError | 2021 | Kuldeep 3b0fede |
| 2023 `repair()`: a core with only the repaired var gives an empty beta, assertion | 2023, master-msoos | Kuldeep 52c88f6 |
| Temp files `<tmp>/<inputname>_*` and `strash.txt`, `o.txt` in CWD: parallel runs of the same instance overwrite each other's files | 2021, 2023 | Kuldeep a65dbdd, fafcd1b; Mate c2990da, 44ecf1d (partly: `_skolem.v`, `_errorformula.v` still per name) |
| open-wbo / picosat / cmsat exit codes unchecked: picosat failing = "Gk SAT" | 2021, 2023 | Mate cba4da2 (all); Kuldeep a65dbdd (partly) |

Introduced on `origin/manthan2` and fixed there before cb1a1e7: `--verb` default None raised TypeError (a65dbdd → dfb6922);
assign moved out of its `if` (06aa1a4 → a5c0681, again 6ae15a0 → 8d7ad34); wrapped assigns broke line-based
`updateSkolem` (06aa1a4/9676331 → ca60e5a); short cex counted as UNSAT (a65dbdd → 67291e5).

Introduced on `origin/manthan2` and still in cb1a1e7 (all fixed above): self-substitution output and loops (M1, W3;
3b0fede, a8ec77b, d599166); unates substituted into the formula that is verified, so unate soundness rests entirely on
bfss (67aecf1) while bfss became the unate engine (a8ec77b; W1, W2); `maxrepairitr` check removed (C12, af3ebf8);
"failed" with exit 0 (C11, 52e71c3); multi-bit wires exposing the ABC stack overwrite (C1, adcd402); prefix/p-line rewrite
(C6, C13, 67aecf1); `_vardetails` next to the input (C10, a8ec77b).

Open, from reading only: `--weightedmaxsat` hard weight `numVar+100` can be below the sum of soft weights.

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
| 3101397 | master df45d96, debugjob, 75 distinct formulas × learn/0/1 | 300s | 14/21/22, all verified | 0 wrong claims; C14, C15 found; neclaftp2002 fails in all 3 configs on an ABC `Abc_ObjAddFanin` assertion reading the error formula (M6); ceiling256's 66 MB output not checked within 300s |
| 3102243 | master 3a1973f, full run, 554 distinct formulas × learn/0/1 | 3600s | 140/166/178, all verified | 9 wrong claims, all caught by the checker: W7. 20 crashes: C16. 14 open-wbo runs out of memory (~8.4 GB peak vs the 9 GB limit) and writes no answer: false failures. Unique extraction's child crashed (signal 6/11, `itp` exception) on several large instances; handled since C15 |
| 3109490 | master ebce706, full run, 554 distinct formulas × learn/0/1 | 3600s, 18GB | 147/170/180, all verified | 0 wrong claims, 0 crashes. Memory failures (ABC reading the error formula at 17–18 GB): 1/55/34; 18GB solved none of the 100 runs that failed on memory at 9GB. neclaftp2002/4001 `Abc_ObjAddFanin` again: M6. Checker gave no verdict on subtraction512 (206 MB output) and subtraction1024 (730 MB, `MemoryError`) |

None of the runs before 3101397 verified their outputs, so their "solved" counts are unchecked (see W1, W2, W4).
