# Manthan, with its bugs fixed

This is a fork of [meelgroup/manthan](https://github.com/meelgroup/manthan) (from `origin/manthan2`,
cb1a1e7) that fixes every bug we found in it. It also adds an independent checker for its output,
a fuzzer, and an option to start from constant functions instead of learned ones.

Manthan reads a QDIMACS formula ∀X ∃Y F(X,Y) and writes Skolem functions Y = f(X) as Verilog.

- [bugs-found.md](bugs-found.md): every bug, where it came from, and who fixed it. Includes the wrong
  answers reported as success, the malformed output and the crashes. Each bug has a reproducer in
  [bugs-found/](bugs-found/).
- [bugs-in-checker.md](bugs-in-checker.md): what the upstream output checker missed or got wrong.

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

`manthan.py` exits 0 only when it finishes with functions written. `--startfn learn|0|1` sets the
starting functions: learned from samples (the default), or constant 0 or 1 for every variable,
with no sampling or learning at all. Everything after that is the same in all three modes.

`checkSkolem.py` uses neither ABC nor any Manthan code. It exits 0 for correct functions, 1 for
incorrect ones and 2 for malformed output. `--help` lists what it checks.

## Testing

```bash
bugs-found/repro.sh bugs-found/<dir>          # one reproducer; prints PASS when the bug is fixed
scripts/fuzz_manthan.py --num 100 --memlimit 1500
scripts/test_checker.py                       # checker against brute force and malformed circuits
```

## Papers whose results should be retracted

Run as released (September 2021, d4fc32e), Manthan reports success on wrong Skolem functions:
faulty verification queries come back UNSAT and end the repair loop early. It also writes circuits
that differ from the ones it verified, and claims success without writing any output. It never
checked its own output independently. See [bugs-found.md](bugs-found.md). The upstream README now
concedes implementation bugs and that the published numbers could not be reproduced.

- P. Golia, S. Roy, K. S. Meel. *Manthan: A Data-Driven Approach for Boolean Function Synthesis.*
  CAV 2020.
- P. Golia, F. Slivovsky, S. Roy, K. S. Meel. *Engineering an Efficient Boolean Functional Synthesis
  Engine.* ICCAD 2021.
