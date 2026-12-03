"""Roda um motor de OCR sobre amostras do dataset, com cache em results/ocr/<engine>/<id>.json.

Uso:
    python -m src.ocr.run --engine rapidocr_v6 --splits test test_hard --workers 3
    python -m src.ocr.run --engine rapidocr_v6 --splits train --max-per-bank 300
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import random
import time
from pathlib import Path

from .engines import make_engine

DATA = Path("data/synthetic")
OUT = Path("results/ocr")

_E = None


def _init(name, data="data/synthetic"):
    global _E
    _set_data(data)
    _E = make_engine(name)


def _set_data(path):
    global DATA
    DATA = Path(path)


def _do(rec):
    out = OUT / _E.name / f"{rec['id']}.json"
    res = _E.run(str(DATA / rec["image"]))
    res["id"] = rec["id"]
    out.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return rec["id"], res["time"]


def select(splits, max_per_bank=None, seed=0):
    recs = [json.loads(l) for l in (DATA / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    recs = [r for r in recs if r["split"] in splits]
    if max_per_bank:
        rng = random.Random(seed)
        sel = []
        for sp in splits:
            for b in sorted({r["bank"] for r in recs}):
                group = [r for r in recs if r["split"] == sp and r["bank"] == b]
                rng.shuffle(group)
                sel += group[:max_per_bank]
        recs = sel
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--splits", nargs="+", default=["test", "test_hard"])
    ap.add_argument("--max-per-bank", type=int, default=None)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--data", default="data/synthetic")
    a = ap.parse_args()
    _set_data(a.data)
    recs = select(a.splits, a.max_per_bank)
    (OUT / a.engine).mkdir(parents=True, exist_ok=True)
    todo = [r for r in recs if not (OUT / a.engine / f"{r['id']}.json").exists()]
    print(f"{a.engine}: {len(recs)} selecionadas, {len(todo)} a processar", flush=True)
    t0 = time.time()
    with mp.Pool(a.workers, initializer=_init, initargs=(a.engine, a.data)) as pool:
        for k, _ in enumerate(pool.imap_unordered(_do, todo, chunksize=2), 1):
            if k % 50 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)} {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
