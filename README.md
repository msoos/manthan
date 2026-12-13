# Manthan, with its bugs fixed: the learning only slows it down

Manthan (CAV 2020, ICCAD 2021) reads a QDIMACS formula ∀X ∃Y F(X,Y) and writes Skolem functions
Y = f(X) as Verilog. Its central idea is to learn candidate functions from samples, then repair them
with counterexamples. This fork of [meelgroup/manthan](https://github.com/meelgroup/manthan) (from
`origin/manthan2`, cb1a1e7) fixes every bug we found and checks every output independently.

The results indicate that the learning only slows Manthan down. Starting from constant functions,
with no sampling or learning at all, solves more instances than the papers' method.

## Learning against constant starting functions

`--startfn learn|0|1` sets the starting functions: learned from samples (the default and the
papers' method), or constant 0 or 1 for every variable. Everything after that is the same.

| `--startfn` | solved, verified | PAR2 (s) |
|-------------|------------------|----------|
| learn (the papers' method) | 140 | 5545 |
| 0 | 174 | 5136 |
| 1 | 178 | 5078 |

593 instances, 3600 s, every output checked by `checkSkolem.py`. Trillium job 3102243; all runs
are in [test.md](test.md).

- A constant start solves 66 instances that learning does not. Learning solves 16 that neither
  constant solves.
- In 61 of those 66, the learned functions send the repair loop into a timeout.
- Leaving out the instances where every variable is unate or uniquely defined, so that nothing is
  learned: 67 solved with learning, 101 and 104 with constants.
- Learning is not faster where all three solve either: 9817 s in total, against 6391 s and 10016 s.
- The memory limit was 9 GB per run, and 101 runs failed by exceeding it, nearly all of them with
  constant starts. So the gap is, if anything, larger.
- 11 inputs gave no valid result because of a bug in our own fix (W7 in
  [bugs-found.md](bugs-found.md), caught by the checker), and 20 runs crashed on C16. A rerun with
  both fixed and an 18 GB limit is job 3109490.

## Papers whose results should be retracted

- P. Golia, S. Roy, K. S. Meel. *Manthan: A Data-Driven Approach for Boolean Function Synthesis.*
  CAV 2020.
- P. Golia, F. Slivovsky, S. Roy, K. S. Meel. *Engineering an Efficient Boolean Functional Synthesis
  Engine.* ICCAD 2021.

Their headline method, learning, does worse than not learning at all (above). Run as released
(September 2021, d4fc32e), Manthan also reports success on wrong Skolem functions: faulty
verification queries come back UNSAT and end the repair loop early. It writes circuits that differ
from the ones it verified, and claims success without writing any output. It never checked its
own output independently. The upstream README now concedes implementation bugs and that the
published numbers could not be reproduced.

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
