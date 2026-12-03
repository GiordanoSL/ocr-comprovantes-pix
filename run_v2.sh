#!/usr/bin/env bash
# Gerador v2: OCR do treino/teste genérico, OCR dos conjuntos reais novos e comparação dos CRFs (ADR-020)
set -e
export PYTHONPATH=.
PY=.venv/Scripts/python
$PY -m src.ocr.run --data data/synthetic_v2 --engine rapidocr_v6tiny --splits train --max-per-bank 900 --workers 4
$PY -m src.ocr.run --data data/synthetic_v2 --engine rapidocr_v6tiny --splits test --workers 4
$PY -m src.eval.real_test ocr real2
$PY -m src.eval.real_test ocr real_bb
$PY -u -m src.eval.v2_compare
