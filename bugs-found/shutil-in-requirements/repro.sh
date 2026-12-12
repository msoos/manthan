#!/usr/bin/env bash
# passes iff requirements.txt installs into a fresh venv
d=$(mktemp -d) && python3 -m venv "$d" && "$d/bin/pip" install -q -r requirements.txt && echo PASS || { echo FAIL; exit 1; }
