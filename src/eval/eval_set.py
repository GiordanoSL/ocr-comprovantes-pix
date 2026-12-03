"""Avalia um conjunto real (data/<nome>/gold.json + results/ocr_<nome>/) com regras e CRFs.

Uso: python -m src.eval.eval_set real4
Saída: results/<nome>/v2_summary.csv e v2_per_field.csv (só métricas, sem dados).
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import pandas as pd

from src.kie import hybrid, rules
from src.kie.doc import decode, from_ocr

from .metrics import bootstrap_ci
from .v2_compare import real_gold, score


def main(name):
    gold = json.loads(Path(f"data/{name}/gold.json").read_text(encoding="utf-8"))
    models = {"crf_v1": pickle.loads(Path("models/modelos_extracao.pkl").read_bytes())["crf_ocr"],
              "crf_v2": pickle.loads(Path("models/crf_v2.pkl").read_bytes())}
    rows = []
    for eng in ("rapidocr_v5latin", "rapidocr_v6small", "rapidocr_v6tiny", "tesseract_psm4"):
        items = [(sid, g, from_ocr(json.loads(p.read_text(encoding="utf-8")), None))
                 for sid, g in gold.items() if (p := Path(f"results/ocr_{name}/{eng}/{sid}.json")).exists()]
        if not items:
            continue
        docs = [d for _, _, d in items]
        variants = {"rules": [rules.extract(d) for d in docs]}
        for m, crf in models.items():
            labs = crf.predict(docs)
            variants[m] = [decode(d, l) for d, l in zip(docs, labs)]
            variants[m + "_restr"] = [decode(d, l, constrained=True) for d, l in zip(docs, labs)]
            if m == "crf_v2":
                variants["hibrido"] = [hybrid.extract(d, crf, l) for d, l in zip(docs, labs)]
        for v, preds in variants.items():
            rows += [dict(r, engine=eng, model=v) for r in score(items, preds, real_gold)]
    df = pd.DataFrame(rows)
    out = Path("results") / name
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "v2_field_scores_long.csv", index=False)
    summ = []
    for (e, m), g in df.groupby(["engine", "model"]):
        per = g.groupby("id")["score"].mean()
        lo, hi = bootstrap_ci(per.values)
        summ.append({"engine": e, "model": m, "n": per.size, "field_score": per.mean(), "ci95_lo": lo, "ci95_hi": hi,
                     "doc_all_exact": g.groupby("id")["exact"].min().mean()})
    summ = pd.DataFrame(summ)
    summ.to_csv(out / "v2_summary.csv", index=False)
    df.pivot_table(index="field", columns=["engine", "model"], values="exact").to_csv(out / "v2_per_field.csv")
    pd.set_option("display.width", 220)
    cols = ["rules", "crf_v1", "crf_v1_restr", "crf_v2", "crf_v2_restr", "hibrido"]
    print(summ.pivot_table(index="engine", columns="model", values="field_score")[cols].round(3))
    print(summ.pivot_table(index="engine", columns="model", values="doc_all_exact")[cols].round(3))
    x = df[df.engine == "rapidocr_v5latin"].pivot_table(index="field", columns="model", values="exact")[cols]
    print(x.round(2))


if __name__ == "__main__":
    main(sys.argv[1])
