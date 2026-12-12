# Testing on Trillium

The binaries built here do not run on Trillium: they need glibc 2.38, and `itp` is built for the
local Python. Copy the sources and build there.

## 1. Copy the sources

```bash
cd ~/development/sat_solvers/manthan
rsync -a --exclude-from=scripts/trillium-rsync.exclude ./ trillium:~/manthan/
```

`scripts/trillium-rsync.exclude` leaves out:
- every `.git` (bfss alone has about 700 MB of history);
- build output, binaries and the venv;
- `out/` and leftover files in the repo root;
- `dependencies/manthan-preprocess` and `dependencies/picosat`, which are unused.

That leaves about 105 MB in 8,600 files.

## 2. Build

```bash
ssh trillium
cd ~/manthan
module load StdEnv/2023 gcc/12.3 cmake boost python
python -m venv manthan-venv && source manthan-venv/bin/activate
pip install -r requirements.txt
scripts/build_dependencies_linux.sh
```

- The module names are unverified. If gmp or boost is not found, the script says which;
  `module spider boost` gives the right name.
- The ABC and bfss patches in `dependencies/patches/` apply during the build, and are skipped
  if already applied. No git is needed.
- Jobs must load the same modules as the build. Otherwise boost and libstdc++ may not be found at
  run time, likely the cause of the `file_generation_cex` failures in runs 860498 and 864426.

## 3. Smoke test before submitting

```bash
for d in bugs-found/*/; do [ -f $d/input.qdimacs ] && bugs-found/repro.sh $d; done
```

Every reproducer must print `PASS`.
