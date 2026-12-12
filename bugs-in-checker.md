# Bugs and gaps in Kuldeep's checker

Subject: `checkSkolem.py` as of `origin/manthan2` (cb1a1e7; added as `src/checkSkolem.py` in a65dbdd, moved
to the root in 0d11a0f). The 2021 code (d4fc32e) had no output checker at all.

Every "demonstrated" row comes from `scripts/test_old_checker.py`. It runs the old checker unchanged on cases
with known answers. The old checker got our patched ABC binaries, which only helps it:

    git worktree add /tmp/km2 origin/manthan2
    mkdir -p /tmp/km2/dependencies && ln -s $PWD/dependencies/static_bin /tmp/km2/dependencies/static_bin
    ./scripts/test_old_checker.py --old /tmp/km2 --num 300

Test Verilog is written one statement per line, as Manthan writes it. The old checker rewrites any line holding
both `module … (` and `);` as a port list, so a module written on one line is mangled before ABC sees it.

## Wrong verdicts

| # | Problem | Evidence |
|---|---------|----------|
| K1 | **A wrong Skolem function exits 0.** "SAT (counterexample exists)" is only printed. Exit 1 means "ABC failed", so a script that trusts the exit code counts wrong functions as verified. | demonstrated: `wrong_function`, exit 0 |
| K2 | **Missing, empty or short cex = "correct".** `check_skolem` returns `unsat` when ABC exits 0 without a cex file, with an empty one, or with fewer than \|X\|+2\|Y\| bits (`_parse_cex` → None). It never reads ABC's own SAT/UNSAT verdict. This is the same failure mode as Manthan's W4. | by reading (lines 432–442); not triggered with the current ABC |
| K3 | **The first module in the file is taken as the Skolem function.** If a helper module comes first, the checker verifies the helper, so a wrong function can be judged correct. | demonstrated: `helper_module_first`, wrong function judged correct |
| K4 | **Ports are bound by position, and names are never checked.** The wrapper passes `(v<X>…, o<Y>…)` in prefix order to the module's ports in declaration order. A correct function whose outputs are declared in another order is judged incorrect. A wrong one could pass the same way when the mis-bound functions happen to satisfy F. | demonstrated: `outputs_swapped_names`, correct function judged incorrect |
| K5 | A top module with an output port named `out` takes a different path: it is assumed to be Manthan's intermediate "Y′ = f(X)" checker module and is used as is. Its interface and semantics are not checked. | by reading (`has_out`, lines 384–394); the one test of it errored in ABC |

## Valid inputs rejected (false failures)

| # | Problem | Evidence |
|---|---------|----------|
| K6 | QDIMACS with double spaces: `split(" ")` gives `int('')`, a Python traceback. | demonstrated: `qdimacs_double_space` |
| K7 | QDIMACS separated by tabs. | demonstrated: `qdimacs_tabs` |
| K8 | A bare `c` comment line (only `"c "` is skipped) is parsed as a clause. | demonstrated: `qdimacs_bare_c_comment` |
| K9 | A formula with no clauses gives `assign out = ;` and ABC fails. This is Manthan's M3 again, from the same code. | demonstrated: `qdimacs_no_clauses`; also the only 3 disagreements among 164 brute-force-labelled circuits |
| K10 | Any equation longer than ABC's 64K-char token limit makes ABC fail: a correct function is reported as ERROR. Manthan's own outputs hit this (bug C2). `_wrap_assign` wraps lines, which does not help. | demonstrated: `long_equation_correct` (100K-char equation) |

## Not independent of what it checks

| # | Problem |
|---|---------|
| K11 | It uses the same ABC binary (`file_generation_cex`) and the same error-formula construction as Manthan's own `verify()`. ABC bugs hit both, e.g. the `Ver_ParseLookupSuffix` stack smash on bused Verilog (C1) with the unpatched ABC. |
| K12 | It imports Manthan's own `src.preprocess.parse` and `src.convert_verilog._wrap_assign`, so parsing bugs are shared too. |
| K13 | There is no second opinion: no simulation and no structural checks of its own. Everything structural is left to ABC's reader, so the result only says "ABC failed", never what is wrong. |

## What it does catch

To be fair, these were checked and are **not** bugs:

- **Combinational loops are rejected.** ABC's reader runs `NetworkCheck: Network contains a combinational loop` and fails, so the checker reports ERROR (exit 1). This holds for loops through instances too (`malformed/cycle`, `malformed/self`, `malformed/inst_cycle`).
- **The other malformed circuits from our self-test are rejected, as ERROR.** Covered: double drivers, undeclared nets, a function reading a Y, a missing output, an assigned input, wrong instance arity, an out-of-range bit, missing `endmodule`, a 2-bit constant.
  - The exception is an undriven output: it is reported as "incorrect", which is still a rejection.
  - Two of these (double driver, assigned input) are rejected only because ABC hits an assertion (`Abc_ObjAddFanin`).
- **On well-formed circuits its semantic check is right.** It agreed with brute force on all 161 non-empty planted instances (77 correct, 84 incorrect).

So its main failures are the exit code (K1), the vacuous "no cex = correct" (K2), and verifying the wrong module or wrong port binding (K3, K4). Our `checkSkolem.py` replaces it: it uses no ABC, binds ports by name, checks loops and structure itself, uses CaDiCaL for the SAT check and cross-checks by simulation. Exit codes are 0/1/2 for CORRECT/INCORRECT/MALFORMED.
