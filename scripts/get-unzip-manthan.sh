#!/usr/bin/env bash
# Fetch a Trillium manthan job's results, unxz them, load into manthan.sqlite3. Usage: get-unzip-manthan.sh <jobid>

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

find out-manthan-"${id}"-*/ -type f -name '*.xz' -print0 \
  | xargs -0 -r -P "$(nproc)" -n 1 unxz

./get_data_manthan.py --files "out-manthan-${id}-*/*"
