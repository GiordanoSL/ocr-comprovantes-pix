#!/usr/bin/env bash
# Roda todos os motores de OCR (resultados em cache em results/ocr/<motor>/)
set -e
PY=.venv/Scripts/python
$PY -m src.ocr.run --engine tesseract_psm4 --splits test test_hard --workers 6
$PY -m src.ocr.run --engine rapidocr_v6tiny --splits test test_hard --workers 5
$PY -m src.ocr.run --engine rapidocr_v6tiny --splits train --max-per-bank 300 --workers 5
$PY -m src.ocr.run --engine rapidocr_v5latin --splits test test_hard --workers 5
$PY -m src.ocr.run --engine rapidocr_v6small --splits test --max-per-bank 100 --workers 5
$PY -m src.ocr.run --engine rapidocr_v6small --splits test_hard --max-per-bank 50 --workers 5
