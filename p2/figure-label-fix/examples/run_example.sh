#!/bin/sh
# EXAMPLE run (needs Pillow; OCR steps need tesseract). Usage: sh run_example.sh [outdir]
set -e
HERE=$(cd "$(dirname "$0")" && pwd); R="$HERE/../scripts/relabel.py"; O=${1:-/tmp/relabel_example}; mkdir -p "$O"
python3 "$HERE/make_example_figure.py" "$O/original.png"
python3 "$R" env
python3 "$R" ocr "$O/original.png" --out "$O/ocr.json"
python3 "$R" plan-terms "$O/original.png" --terms "$HERE/example_terms.json" --ocr "$O/ocr.json" --out "$O/edits_zh.json" --mode bilingual
python3 "$R" apply "$O/original.png" --spec "$O/edits_zh.json" --out "$O/figure.png"
python3 "$R" verify "$O/original.png" "$O/figure.png" --spec "$O/edits_zh.json" --out "$O/labels_check.json"
