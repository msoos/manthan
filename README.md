# Manthan2, with its bugs fixed

Manthan2 (ICCAD 2021), the successor of Manthan (CAV 2020), reads a QDIMACS formula ∀X ∃Y F(X,Y) and
writes Skolem functions Y = f(X) as Verilog. Its central idea is to learn candidate functions from
samples, then repair them with counterexamples. This fork of
[meelgroup/manthan](https://github.com/meelgroup/manthan) (from `origin/manthan2`, cb1a1e7) fixes
every bug we found and checks every output independently.

The results show that on the papers' benchmarks the learning only slows Manthan2 down. Starting from
constant functions, with no sampling or learning at all, solves more formulas than the papers'
method. The benchmark set also has duplicates: of its 609
files only 554 are distinct formulas, see
[meelgroup/manthan#27](https://github.com/meelgroup/manthan/issues/27).

Manthan2 is the ICCAD 2021 version (branch `origin/manthan2`), the basis of this fork and of our
paper. Manthan is the CAV 2020 version.

## Learning Claim vs Trivial Constant Starting Functions

We added a new option, `--startfn learn|0|1`, which sets the starting
functions. Either learned from samples (the default and the papers' main method), or the trivial
constant 0 or 1 function for every variable. Results:

| | solved in 1h | outputs checked |
|-|---------------|-----------------|
| fixed, `--startfn learn` (the papers' method) | **147** | yes |
| fixed, `--startfn 0` | **170** | yes |
| fixed, `--startfn 1` | **180** | yes |
| Manthan, CAV 2020 paper | ~~347~~ claimed | no: due to bugs, reports success on wrong answers |
| Manthan2, ICCAD 2021 paper | ~~501~~ claimed | no: due to bugs, reports success on wrong answers |

Our runs: 554 distinct formulas, 3600 s timeout, 18 GB memory, every output checked by `checkSkolem.py`: no wrong
claims, no crashes. PAR2 is 5346 s with learning, 5016 s and 4902 s with constants. All runs are in
[test.md](test.md).

The papers' counts cannot be trusted. The papers report no independent check of the outputs, and
Manthan2 as released (September 2021, d4fc32e) reports success on wrong or malformed Skolem
functions, due to bugs, as listed below.

### How wrong functions were reported as correct

Manthan2 checks its candidate functions f(X) with one SAT query, the error formula: is there an X
for which some Y satisfies F(X,Y), but Y′ = f(X) does not? If the query is SAT, its counterexample
drives the next repair. If it is UNSAT, there is no counterexample: the repair loop stops and the
run reports the functions as correct.

So any bug that makes this query UNSAT when it should be SAT ends the run with a wrong answer
reported as correct. In Manthan2 as released (September 2021, d4fc32e) three bugs do this:

- W5: the variable being repaired still reads itself in its repair, so the error formula has no
  consistent value on the repaired region, and that region drops out of every later check.
- W6: uniquely defined variables read Y instead of Y′ in the error formula, which hides
  counterexamples.
- W4: if ABC crashes or is killed during the check, the missing counterexample is read as UNSAT.

The error formula is Manthan2's only check of its result, and the papers report no independent
check. A run that ended this way was therefore counted as solved. `checkSkolem.py` shares no code
with Manthan2 or ABC; on the W5 and W6 reproducers it reports the output as INCORRECT.

## Papers affected

> P. Golia, F. Slivovsky, S. Roy, K. S. Meel. *Engineering an Efficient Boolean Functional Synthesis
>  Engine.* ICCAD 2021.

The headline method, learning, does worse than not learning at all. Run as released
(September 2021, d4fc32e), Manthan2 also reports success on wrong Skolem functions: faulty
verification queries come back UNSAT and end the repair loop early, reporting "success"
(see above), leading to incorrect evaluation and incorrect claim about learning.

> P. Golia, S. Roy, K. S. Meel. *Manthan: A Data-Driven Approach for Boolean Function Synthesis.*
>  CAV 2020.

It is further likely that this paper is also affected in a similar way, but the code of
this version of Manthan has not, to our knowledge, been made open-source yet.

## Bugs found

Details, origin and fix of each: [bugs-found.md](bugs-found.md) for Manthan2,
[bugs-in-checker.md](bugs-in-checker.md) for the upstream checker. Reproducers run with
`bugs-found/repro.sh bugs-found/<dir>` (2021 code: `bugs-found/old-code/repro-2021.sh`).
[bugs-found.md](bugs-found.md) also lists the bugs we caught in our own fixes.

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
  a malformed expression. In the loop case the run crashes writing the output. [2021-self-literal-strip-cycle](bugs-found/old-code/2021-self-literal-strip-cycle),
  [2021-self-literal-strip-substring](bugs-found/old-code/2021-self-literal-strip-substring)
- M5: 2021: when every variable is unate or unique, the output file holds a file path instead of
  Verilog. **Reported as success.** [2021-all-unate-no-output](bugs-found/old-code/2021-all-unate-no-output),
  [2021-all-unique-no-output](bugs-found/old-code/2021-all-unique-no-output)
- M6: helper wires of different unique definitions get the same names when variable ids have gaps.
  **Reported as success** when every variable is unate or unique; otherwise ABC aborts and the run fails.
  [unique-helper-names-collide](bugs-found/unique-helper-names-collide)

### Crashes and false failures

We fixed these to give Manthan2 the best possible state to work from. These crashes would
otherwise lower the numbers solved above. However, these types of mistakes are normal coding
errors, and may not have been caught unless a specific QDIMACS was generated. Fixing them
allows us to state the results above with confidence. We do NOT consider these issues that the
authors should have caught. We fixed them purely to make the tool work in its best shape possible.

- C1: ABC's Verilog reader overwrites its stack when it reads one bit of a multi-bit wire
  (`o_bus0[10]`), which Manthan2's output does throughout.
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
- C9: bfss crashes and Manthan2 exits 0 with no output.
  [preprocess-error-exits-0](bugs-found/preprocess-error-exits-0)
- C10: bfss writes fixed file names into the working directory, so parallel runs overwrite each
  other. No deterministic reproducer.
- C11: every run exited 0, failed or not. Any failing run shows it.
- C12: the repair iteration limit was ignored. Found by reading.
- C13: tabs or double spaces in QDIMACS crash three separate parsers.
  [qdimacs-whitespace](bugs-found/qdimacs-whitespace), [qdimacs-whitespace-2](bugs-found/qdimacs-whitespace-2)
- C18: open-wbo's partition-based algorithm crashes when no partition holds a soft clause.
  [openwbo-partmsu3-unpartitioned-soft](bugs-found/openwbo-partmsu3-unpartitioned-soft)

## How to Build

Prerequisites: cmake, gcc, gmp, boost (program_options), zlib.

```bash
python3 -m venv manthan-venv
source manthan-venv/bin/activate
pip install -r requirements.txt
scripts/build_dependencies_linux.sh
```

The build applies our patches to ABC and bfss (`dependencies/patches/`).

## How to Run

```bash
python manthan.py -o out.v input.qdimacs
python checkSkolem.py --qdimacs input.qdimacs --skolem out.v
```

`manthan.py` exits 0 only when it finishes with functions written. `--startfn` is above.

`checkSkolem.py` uses neither ABC nor any Manthan2 code. It exits 0 for correct functions, 1 for
incorrect ones and 2 for malformed output. `--help` lists what it checks.

## How to Test

```bash
bugs-found/repro.sh bugs-found/<dir>          # one reproducer; prints PASS when the bug is fixed
scripts/fuzz_manthan.py --num 100 --memlimit 1500
scripts/test_checker.py                       # checker against brute force and malformed circuits
```

