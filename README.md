# Manthan, with its bugs fixed: the learning only slows it down

Manthan (CAV 2020, ICCAD 2021) reads a QDIMACS formula ∀X ∃Y F(X,Y) and writes Skolem functions
Y = f(X) as Verilog. Its central idea is to learn candidate functions from samples, then repair them
with counterexamples. This fork of [meelgroup/manthan](https://github.com/meelgroup/manthan) (from
`origin/manthan2`, cb1a1e7) fixes every bug we found and checks every output independently.

The results show that on the papers' benchmarks the learning only slows Manthan down. Starting from
constant functions, with no sampling or learning at all, solves more formulas than the papers'
method. Not only the code is wrong: the benchmark set has duplicates too (below). Of its 609
files only 554 are distinct formulas
([meelgroup/manthan#27](https://github.com/meelgroup/manthan/issues/27)), so every number here
counts each formula once, out of 554.

## Learning against constant starting functions

`--startfn learn|0|1` sets the starting functions: learned from samples (the default and the
papers' method), or constant 0 or 1 for every variable. Everything after that is the same.

| `--startfn` | solved, verified | PAR2 (s) |
|-------------|------------------|----------|
| learn (the papers' method) | 147 | 5346 |
| 0 | 170 | 5016 |
| 1 | 180 | 4902 |

554 distinct formulas, 3600 s, 18 GB, every output checked by `checkSkolem.py`: no wrong claims, no
crashes. Trillium job 3109490; all runs are in [test.md](test.md).

- A constant start solves 53 formulas that learning does not. Learning solves 17 that neither
  constant solves.
- In 52 of those 53, the learned functions send the repair loop into a timeout.
- Leaving out the formulas where every variable is unate or uniquely defined, so that nothing is
  learned: 72 solved with learning, 95 and 105 with constants.
- Learning is not faster where all three solve either: 14798 s in total, against 9626 s and
  12913 s.
- The constant starts lose 55 and 34 runs to memory (ABC reading the error formula at 18 GB),
  learning 1. Doubling the limit from 9 GB solved none of these: the repaired functions keep
  growing.
- The earlier run 3102243 (9 GB, before the W7 and C16 fixes) gave the same picture: 140 against
  166 and 178.

## The benchmark set has duplicates

The papers' benchmark set ([Zenodo record 3892859](https://zenodo.org/record/3892859), linked from the
upstream README) has 609 QDIMACS files, but 55 of them are byte-identical copies of others: only 554
distinct formulas ([meelgroup/manthan#27](https://github.com/meelgroup/manthan/issues/27)). One
formula appears 22 times under different names (`bobtuint04neg_all_bit_differing_from_cycle` and 21
others), another 8 times. A tool that solves such a formula is credited with it once per copy, so
the published counts are not counts of distinct problems. The set was evidently never checked for
this.

Our copy (593 files) also holds 554 distinct formulas.
[scripts/synth-duplicates.txt](scripts/synth-duplicates.txt) lists the copies, and every number here
counts each formula once.

## Papers whose results should be retracted

- P. Golia, S. Roy, K. S. Meel. *Manthan: A Data-Driven Approach for Boolean Function Synthesis.*
  CAV 2020.
- P. Golia, F. Slivovsky, S. Roy, K. S. Meel. *Engineering an Efficient Boolean Functional Synthesis
  Engine.* ICCAD 2021.

Their headline method, learning, does worse than not learning at all (above). Run as released
(September 2021, d4fc32e), Manthan also reports success on wrong Skolem functions: faulty
verification queries come back UNSAT and end the repair loop early. It writes circuits that differ
from the ones it verified, and claims success without writing any output. It never checked its
own output independently. Their benchmark set counts some formulas many times. The upstream README
now concedes implementation bugs and that the published numbers could not be reproduced.

## All bugs

Details, origin and fix of each: [bugs-found.md](bugs-found.md) for Manthan,
[bugs-in-checker.md](bugs-in-checker.md) for the upstream checker. Reproducers run with
`bugs-found/repro.sh bugs-found/<dir>` (2021 code: `bugs-found/old-code/repro-2021.sh`). "Ours"
marks bugs in our own fixes.

### Wrong answers reported as success

- W1: bfss breaks a dependency cycle by dropping a gate definition but keeps its clauses marked as
  definitions, so the constraint vanishes and unates come out wrong.
  [bfss-cycle-break-drops-constraint](bugs-found/bfss-cycle-break-drops-constraint)
- W2: bfss reads tautological clauses as an XOR gate, giving a wrong unate.
  [bfss-tautology-gate-wrong-unate](bugs-found/bfss-tautology-gate-wrong-unate)
- W3: self-substitution gives y a function over all other Y while another Y already reads y: a
  combinational loop. [selfsub-combinational-loop](bugs-found/selfsub-combinational-loop)
- W4: verification decides "UNSAT, done" without ABC saying so; an ABC crash counts as success. Found
  by reading.
- W5: 2021: the repaired variable stays in its own repair term, so a repair query wrongly comes back
  UNSAT and the loop ends early.
  [2021-self-literal-premature-unsat](bugs-found/old-code/2021-self-literal-premature-unsat)
- W6: 2021: uniquely defined variables read Y instead of Y′ in the error formula, hiding
  counterexamples. [2021-unique-reads-y-premature-unsat](bugs-found/old-code/2021-unique-reads-y-premature-unsat)
- W7 (ours): splitting long lines for ABC negated clauses that start with a negative literal.
  [split-negated-long-clause](bugs-found/split-negated-long-clause)
- W8: a fallback re-enables direct repair of self-substituted variables, which makes loops that W3's
  guard misses. [selfsub-fallback-loop](bugs-found/selfsub-fallback-loop)

### Malformed output (4 of 6 reported as success)

- M1: self-substitution output uses modules and wires it never writes. **Reported as success.**
  [selfsub-output-missing-modules](bugs-found/selfsub-output-missing-modules)
- M2: with `--apply-unates 0`, unate outputs read wires that are never driven. **Reported as success.**
  [unate-wire-undeclared](bugs-found/unate-wire-undeclared)
- M3: a formula with no clauses gives `assign out = ;`. The run fails.
  [empty-formula-empty-assign](bugs-found/empty-formula-empty-assign)
- M4: 2021: stripping the repaired variable from its repair term misses some cases, leaving a loop or
  garbage. In the loop case the run crashes writing the output. [2021-self-literal-strip-cycle](bugs-found/old-code/2021-self-literal-strip-cycle),
  [2021-self-literal-strip-substring](bugs-found/old-code/2021-self-literal-strip-substring)
- M5: 2021: when every variable is unate or unique, the output file holds a file path instead of
  Verilog. **Reported as success.** [2021-all-unate-no-output](bugs-found/old-code/2021-all-unate-no-output),
  [2021-all-unique-no-output](bugs-found/old-code/2021-all-unique-no-output)
- M6: helper wires of different unique definitions get the same names when variable ids have gaps.
  **Reported as success** when every variable is unate or unique; otherwise ABC aborts and the run fails.
  [unique-helper-names-collide](bugs-found/unique-helper-names-collide)

### Crashes and false failures

- C1: ABC's Verilog reader smashes its stack on bused Verilog.
  [abc-ver-suffix-stack-smash](bugs-found/abc-ver-suffix-stack-smash)
- C2: ABC's Verilog reader cannot read an equation over 64K characters.
  [abc-64k-equation-limit](bugs-found/abc-64k-equation-limit)
- C3: a decision tree with a single class crashes the learner.
  [tree-single-class-indexerror](bugs-found/tree-single-class-indexerror)
- C4: an unsatisfiable formula gives 0 samples and a crash.
  [unsat-formula-no-samples](bugs-found/unsat-formula-no-samples)
- C5: an unsatisfiable formula gets an empty clause from unate substitution and fails.
  [unsat-formula-unate-empty-clause](bugs-found/unsat-formula-unate-empty-clause)
- C6: the rewritten QDIMACS header undercounts variables and crashes the sampler.
  [qdimacs-header-maxvar-cmsgen-crash](bugs-found/qdimacs-header-maxvar-cmsgen-crash)
- C7: an existential in no clause makes selector variables overlap, and avy aborts.
  [unique-selector-overlap-unused-var](bugs-found/unique-selector-overlap-unused-var)
- C8: avy's proof validation fails and aborts the process.
  [avy-proof-validate-abort](bugs-found/avy-proof-validate-abort)
- C9: bfss crashes and Manthan exits 0 with no output.
  [preprocess-error-exits-0](bugs-found/preprocess-error-exits-0)
- C10: bfss writes fixed file names into the working directory, so parallel runs overwrite each
  other. No deterministic reproducer.
- C11: every run exited 0, failed or not. Any failing run shows it.
- C12: the repair iteration limit was ignored. Found by reading.
- C13: tabs or double spaces in QDIMACS crash three separate parsers.
  [qdimacs-whitespace](bugs-found/qdimacs-whitespace), [qdimacs-whitespace-2](bugs-found/qdimacs-whitespace-2)
- C14 (ours): the self-substitution loop guard parsed Verilog recursively and hit Python's recursion
  limit. [selfsub-deep-nesting-recursion](bugs-found/selfsub-deep-nesting-recursion)
- C15 (ours): an exception in the unique-extraction child deleted the parent's temp dir.
  [unique-child-exception-deletes-tempdir](bugs-found/unique-child-exception-deletes-tempdir)
- C16 (ours): splitting long lines recursed per nesting level and took quadratic time.
  `scripts/test_split.py`
- C17 (ours): the big-stack thread could not start under a small memory limit. Fuzzer with
  `--memlimit 1000`.

### Build

- B1: `requirements.txt` lists the standard library's `shutil`, so `pip install` fails.
  [shutil-in-requirements](bugs-found/shutil-in-requirements)
- B2: the bfss clone pulls a submodule whose repository is gone.
- B3: a nested submodule URL in unique is stale.
- B4: the bfss build needs ABC's library first and looks for the wrong binary name.
- B5: the build scripts used a fixed small `-j`.

### The upstream checker

Every "demonstrated" case is in the `TARGETED` table of
[scripts/test_checker.py](scripts/test_checker.py); `scripts/test_old_checker.py` runs the old checker
on them, with known answers.

- K1: a missing, empty or short counterexample file counts as "correct". Found by reading.
- K2: the first module in the file is taken as the Skolem function, so a wrong function can pass.
  Demonstrated: `helper_module_first`.
- K3: ports are bound by position, not name, so a correct function can be judged wrong.
  Demonstrated: `outputs_swapped_names`.
- K4: a top module with an output `out` is used as is, unchecked. Found by reading.
- K5: QDIMACS with double spaces crashes it. Demonstrated: `qdimacs_double_space`.
- K6: QDIMACS with tabs crashes it. Demonstrated: `qdimacs_tabs`.
- K7: a bare `c` comment line is parsed as a clause. Demonstrated: `qdimacs_bare_c_comment`.
- K8: a formula with no clauses fails (M3 again). Demonstrated: `qdimacs_no_clauses`.
- K9: an equation over 64K characters makes ABC fail on a correct function. Demonstrated:
  `long_equation_correct`.
- K10: it uses the same ABC binary and error formula as Manthan's own verification, so ABC bugs hit
  both.
- K11: it imports Manthan's own parsers, so their bugs are shared too.
- K12: it has no second opinion of its own, no simulation and no structural checks.

## Build

Prerequisites: cmake, gcc, gmp, boost (program_options), zlib.

```bash
python3 -m venv manthan-venv
source manthan-venv/bin/activate
pip install -r requirements.txt
scripts/build_dependencies_linux.sh
```

The build applies our patches to ABC and bfss (`dependencies/patches/`).

## Run

```bash
python manthan.py -o out.v input.qdimacs
python checkSkolem.py --qdimacs input.qdimacs --skolem out.v
```

`manthan.py` exits 0 only when it finishes with functions written. `--startfn` is above.

`checkSkolem.py` uses neither ABC nor any Manthan code. It exits 0 for correct functions, 1 for
incorrect ones and 2 for malformed output. `--help` lists what it checks.

## Testing

```bash
bugs-found/repro.sh bugs-found/<dir>          # one reproducer; prints PASS when the bug is fixed
scripts/fuzz_manthan.py --num 100 --memlimit 1500
scripts/test_checker.py                       # checker against brute force and malformed circuits
```

[howto-test-on-trillium.md](howto-test-on-trillium.md) covers cluster runs.
