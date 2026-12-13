#!/bin/sh
set -eu
python3 -m unittest -v
python3 run.py --out recheck --jobs 4
python3 challenge.py --out recheck
python3 loopback.py --out recheck
python3 verify.py recheck
