"""Compara o CRF antigo, o CRF com pistas novas e o CRF treinado com o gerador v2 (ADR-020).

Uso: python -m src.eval.v2_compare
Pré-requisitos: OCR rapidocr_v6tiny do treino v1 e v2 em results/ocr/, OCR dos conjuntos reais em
results/ocr_real*, e models/modelos_extracao.pkl (o CRF v1, treinado com as pistas antigas).

Saída: results/v2/summary.csv, results/v2/per_field_real2.csv e os modelos novos em models/.
"""
from __future__ import annotations

import json
import pickle
import time
from pathlib import Path

import pandas as pd

from src.kie import rules
from src.kie.crf import CRFExtractor
from src.kie.doc import FIELDS, decode, from_ocr
from src.kie.normalize import gold_value, normalize

from .metrics import bootstrap_ci, field_score

OUT = Path("results/v2")
TRAIN_ENGINE = "rapidocr_v6tiny"
REAL_SETS = {"real": "results/ocr_real", "real2": "results/ocr_real2", "real_bb": "results/ocr_real_bb"}


def _jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def syn(root):
    man = _jl(Path(root) / "manifest.jsonl")
    return man, {r["id"]: json.loads((Path(root) / r["annotation"]).read_text(encoding="utf-8")) for r in man}


def ocr_docs(recs, anns, engine, base="results/ocr"):
    out = []
    for r in recs:
        p = Path(base) / engine / f"{r['id']}.json"
        if p.exists():
            out.append((r["id"], anns[r["id"]], from_ocr(json.loads(p.read_text(encoding="utf-8")), anns[r["id"]])))
    return out


def score(items, preds, gold_fn):
    rows = []
    for (sid, g, _), p in zip(items, preds):
        for f in FIELDS:
            s = field_score(f, gold_fn(f, g), p.get(f))
            rows.append({"id": sid, "field": f, "exact": s["exact"], "score": s["score"], "status": s["status"]})
    return rows


def real_gold(f, g):
    v = g["fields"].get(f)
    return v if f in ("valor", "data_hora") else normalize(f, v)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    man1, ann1 = syn("data/synthetic")
    man2, ann2 = syn("data/synthetic_v2")
    tr1 = ocr_docs([r for r in man1 if r["split"] == "train"], ann1, TRAIN_ENGINE)
    tr2 = ocr_docs([r for r in man2 if r["split"] == "train"], ann2, TRAIN_ENGINE)
    print(f"treino OCR: v1={len(tr1)} docs, v2={len(tr2)} docs", flush=True)

    models = {"rules": None, "crf_v1": pickle.loads(Path("models/modelos_extracao.pkl").read_bytes())["crf_ocr"]}
    for name, docs in (("crf_v1_pistas", tr1), ("crf_v2", tr1 + tr2)):
        p = Path("models") / f"{name}.pkl"
        if p.exists():
            models[name] = pickle.loads(p.read_bytes())
        else:
            print(f"treinando {name} em {len(docs)} docs", flush=True)
            models[name] = CRFExtractor().fit([d for _, _, d in docs])
            p.write_bytes(pickle.dumps(models[name]))
    print(f"modelos prontos {time.time() - t0:.0f}s", flush=True)

    evalsets = []
    for eng in ("rapidocr_v5latin", "rapidocr_v6tiny"):
        evalsets.append(("sint_v1_test", eng, ocr_docs([r for r in man1 if r["split"] == "test"], ann1, eng),
                         lambda f, a: gold_value(f, a)))
    evalsets.append(("sint_v2_test", TRAIN_ENGINE, ocr_docs([r for r in man2 if r["split"] == "test"], ann2, TRAIN_ENGINE),
                     lambda f, a: gold_value(f, a)))
    for name, base in REAL_SETS.items():
        gold = json.loads(Path(f"data/{name}/gold.json").read_text(encoding="utf-8"))
        for eng in ("rapidocr_v5latin", "rapidocr_v6small", "rapidocr_v6tiny", "tesseract_psm4"):
            items = []
            for sid, g in gold.items():
                p = Path(base) / eng / f"{sid}.json"
                if p.exists():
                    items.append((sid, g, from_ocr(json.loads(p.read_text(encoding="utf-8")), None)))
            if items:
                evalsets.append((name, eng, items, real_gold))

    rows = []
    for setname, eng, items, gfn in evalsets:
        docs = [d for _, _, d in items]
        for mname, m in models.items():
            if m is None:
                variants = {mname: [rules.extract(d) for d in docs]}
            else:
                labs = m.predict(docs)
                variants = {mname: [decode(d, l) for d, l in zip(docs, labs)],
                            mname + "_restr": [decode(d, l, constrained=True) for d, l in zip(docs, labs)]}
            for vname, preds in variants.items():
                rows += [dict(r, set=setname, engine=eng, model=vname) for r in score(items, preds, gfn)]
        print(f"  avaliado {setname} / {eng} ({len(items)} docs)", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "field_scores_long.csv", index=False)
    summ = []
    for (s, e, m), g in df.groupby(["set", "engine", "model"]):
        per_doc = g.groupby("id")["score"].mean()
        lo, hi = bootstrap_ci(per_doc.values)
        summ.append({"set": s, "engine": e, "model": m, "n": per_doc.size, "field_score": per_doc.mean(),
                     "ci95_lo": lo, "ci95_hi": hi, "doc_all_exact": g.groupby("id")["exact"].min().mean()})
    summ = pd.DataFrame(summ)
    summ.to_csv(OUT / "summary.csv", index=False)
    piv = summ.pivot_table(index=["set", "engine"], columns="model", values="field_score")
    piv = piv[[c for c in ("rules", "crf_v1", "crf_v1_restr", "crf_v1_pistas", "crf_v1_pistas_restr", "crf_v2", "crf_v2_restr")
               if c in piv.columns]]
    piv.to_csv(OUT / "comparison.csv")
    pf = df[df.set == "real2"].pivot_table(index="field", columns=["engine", "model"], values="exact")
    pf.to_csv(OUT / "per_field_real2.csv")
    pd.set_option("display.width", 220)
    print(piv.round(3).to_string())
    print(f"ok {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
