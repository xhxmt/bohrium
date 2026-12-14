#!/bin/sh
# Minimal end-to-end example (EXAMPLE data, not a formal case). Usage: sh run_example.sh [outdir]
set -e
HERE=$(cd "$(dirname "$0")" && pwd); K="$HERE/../scripts/dakit.py"; O=${1:-/tmp/dakit_example}; mkdir -p "$O"
export DAKIT_LOG="$O/reproduce.sh"
python3 "$K" inventory --root "$HERE" --out "$O/inventory.json"
python3 "$K" profile "$HERE/lab_measurements.csv" --key sample_id --out "$O/profile.json"
python3 "$K" clean "$HERE/lab_measurements.csv" --rules "$HERE/rules.json" --outdir "$O/cleaned"
python3 "$K" compare "$O/cleaned/cleaned.csv" --value nitrate --group group --out "$O/nitrate_by_group.json"
python3 "$K" plot "$O/cleaned/cleaned.csv" --kind box --y nitrate --group group --ylabel "Nitrate (mg/L)" --xlabel "Group" --out-prefix "$O/nitrate_by_group"
python3 "$K" chartcheck "$O/nitrate_by_group_spec.json"
echo "example outputs in $O"
