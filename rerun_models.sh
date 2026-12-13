#!/bin/sh
set -eu
mkdir -p recheck
python3 fetch_models.py
for model in 135 360
do
    python3 probe.py "models/$model" "recheck/$model.csv"
    python3 probe.py "models/$model" "recheck/${model}few.csv" --few
done
python3 challenge.py --input recheck --out recheck
python3 verify.py recheck
