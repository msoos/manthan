#!/usr/bin/env bash
# Fetch a Trillium manthan job's results and load them into manthan.sqlite3. Usage: get-unzip-manthan.sh <jobid>

set -euo pipefail
set -x

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <id>" >&2
  exit 1
fi

id="$1"

if ! [[ "$id" =~ ^[0-9]+$ ]]; then
  echo "error: '$id' is not a number" >&2
  exit 1
fi

dirs=(out-manthan-"${id}"-*/)
if [[ -d "${dirs[0]}" ]]; then
  echo "out-manthan-${id}-* already present, skipping rsync"
else
  rsync -aP "trillium:/scratch/msoos/outfiles/out-manthan-${id}-*" .
fi

# no unxz: learn logs reach 1+ GB each, get_data_manthan.py reads the .xz files directly
./get_data_manthan.py --files "out-manthan-${id}-*/*"
