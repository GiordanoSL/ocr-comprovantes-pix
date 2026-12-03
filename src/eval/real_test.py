"""Teste em comprovantes reais (amostra anotada à mão, só local).

Etapas:
    python -m src.eval.real_test ocr       # roda os motores em data/real/imagens -> results/ocr_real/<motor>/
    python -m src.eval.real_test predict   # treina/carrega os CRFs e grava data/real/preds.json (contém nomes: local)
    python -m src.eval.real_test score     # compara com data/real/gold.json -> results/real/ (só métricas)

O gabarito (data/real/gold.json) é anotado à mão olhando cada imagem. Campos ausentes no
comprovante ficam null. Nada com nome ou documento é escrito em results/.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import pickle
import sys
import time
from pathlib import Path

import pandas as pd

from src.kie import rules
from src.kie.crf import CRFExtractor, doc_text, make_bank_clf
from src.kie.doc import FIELDS, decode, from_gold, from_ocr
from src.kie.normalize import normalize

from .metrics import bootstrap_ci, field_score

REAL = Path("data/real")
OCR_OUT = Path("results/ocr_real")
RES = Path("results/real")
MODELS = Path("models")
ENGINES = ["rapidocr_v6small", "rapidocr_v5latin", "rapidocr_v6tiny", "tesseract_psm4"]
SYN = Path("data/synthetic")


def manifest():
    return [json.loads(l) for l in (REAL / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


# ----------------------------------------------------------------------------- OCR
_E = None


SET = "real"


def _init(name, setname="real"):
    global _E
    use_set(setname)
    from src.ocr.engines import make_engine
    _E = make_engine(name)


def _do(rec):
    out = OCR_OUT / _E.name / f"{rec['id']}.json"
    r = _E.run(str(REAL / rec["image"]))
    r["id"] = rec["id"]
    out.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    return r["time"]


def run_ocr(workers=3):
    recs = manifest()
    for eng in ENGINES:
        (OCR_OUT / eng).mkdir(parents=True, exist_ok=True)
        todo = [r for r in recs if not (OCR_OUT / eng / f"{r['id']}.json").exists()]
        t0 = time.time()
        if todo:
            with mp.Pool(workers, initializer=_init, initargs=(eng, SET)) as p:
                list(p.imap_unordered(_do, todo))
        print(f"{eng}: {len(todo)} imagens em {time.time() - t0:.0f}s", flush=True)


# ----------------------------------------------------------------------------- modelos
def _syn_train():
    man = [json.loads(l) for l in (SYN / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    tr = [r for r in man if r["split"] == "train"]
    anns = {r["id"]: json.loads((SYN / r["annotation"]).read_text(encoding="utf-8")) for r in tr}
    return tr, anns


def load_models():
    MODELS.mkdir(exist_ok=True)
    p = MODELS / "modelos_extracao.pkl"
    if p.exists():
        return pickle.loads(p.read_bytes())
    tr, anns = _syn_train()
    gold_docs = [from_gold(anns[r["id"]]) for r in tr]
    print("treinando crf_gold", flush=True)
    crf_gold = CRFExtractor().fit(gold_docs)
    ocr_docs = []
    for r in tr:
        o = Path("results/ocr/rapidocr_v6tiny") / f"{r['id']}.json"
        if o.exists():
            ocr_docs.append(from_ocr(json.loads(o.read_text(encoding="utf-8")), anns[r["id"]]))
    print(f"treinando crf_ocr em {len(ocr_docs)} docs", flush=True)
    crf_ocr = CRFExtractor().fit(ocr_docs)
    bank = make_bank_clf().fit([doc_text(d) for d in gold_docs], [r["bank"] for r in tr])
    m = {"crf_gold": crf_gold, "crf_ocr": crf_ocr, "bank": bank}
    p.write_bytes(pickle.dumps(m))
    return m


def predict():
    m = load_models()
    out = {}
    for eng in ENGINES:
        for rec in manifest():
            f = OCR_OUT / eng / f"{rec['id']}.json"
            if not f.exists():
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            d = from_ocr(o, None)
            preds = {"rules": rules.extract(d)}
            for k in ("crf_gold", "crf_ocr"):
                preds[k] = decode(d, m[k].predict([d])[0])
            out.setdefault(rec["id"], {})[eng] = {"preds": preds, "bank": m["bank"].predict([doc_text(d)])[0],
                                                  "time": o["time"], "text": [l["text"] for l in o["lines"]]}
    (REAL / "preds.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("predições em", REAL / "preds.json")


# ----------------------------------------------------------------------------- métricas
def score():
    gold = json.loads((REAL / "gold.json").read_text(encoding="utf-8"))
    preds = json.loads((REAL / "preds.json").read_text(encoding="utf-8"))
    RES.mkdir(parents=True, exist_ok=True)
    rows, bank_rows = [], []
    for sid, g in gold.items():
        for eng, p in preds.get(sid, {}).items():
            bank_rows.append({"id": sid, "engine": eng, "bank": g["bank"], "pred": p["bank"], "time": p["time"]})
            for model, pr in p["preds"].items():
                for f in FIELDS:
                    gv = normalize(f, g["fields"].get(f)) if f not in ("valor", "data_hora") else g["fields"].get(f)
                    s = field_score(f, gv, pr.get(f))
                    rows.append({"id": sid, "engine": eng, "model": model, "field": f, "present": gv is not None,
                                 "exact": s["exact"], "score": s["score"], "status": s["status"],
                                 "exact_confusable": s["exact_confusable"]})
    df = pd.DataFrame(rows)
    df.to_csv(RES / "field_scores_long.csv", index=False)  # só ids de página, campo e acerto
    per_doc = df.groupby(["engine", "model", "id"])["score"].mean().reset_index()
    summ = []
    for (e, m), g in per_doc.groupby(["engine", "model"]):
        lo, hi = bootstrap_ci(g["score"].values)
        sub = df[(df.engine == e) & (df.model == m)]
        pres = sub[sub.present]
        summ.append({"engine": e, "model": m, "n": len(g), "field_score": g["score"].mean(), "ci95_lo": lo, "ci95_hi": hi,
                     "score_present_fields": pres["score"].mean(),
                     "absent_correct": sub[~sub.present]["exact"].mean() if (~sub.present).any() else None,
                     "doc_all_exact": sub.groupby("id")["exact"].min().mean()})
    summ = pd.DataFrame(summ).sort_values("field_score", ascending=False)
    summ.to_csv(RES / "summary.csv", index=False)
    pf = df.pivot_table(index="field", columns=["engine", "model"], values="score", aggfunc="mean")
    pf.to_csv(RES / "per_field.csv")
    st = df.groupby(["engine", "model", "status"]).size().unstack("status", fill_value=0)
    st.to_csv(RES / "error_types.csv")
    db = pd.DataFrame(bank_rows)
    bk = db.groupby("engine").apply(lambda g: pd.Series({"bank_acc": (g.bank == g.pred).mean(), "time_mean_s": g.time.mean()}))
    bk.to_csv(RES / "bank_and_time.csv")
    pres = df[df.present].groupby("field").size() / df.groupby(["engine", "model"]).ngroups
    pres.to_csv(RES / "field_presence.csv", header=["n_docs_with_field"])
    print(summ.round(3).to_string(index=False))
    print(bk.round(3))


def use_set(name: str):
    """Aponta para outro conjunto real: data/<name> e results/ocr_<name> (ex.: real2, real_bb)."""
    global REAL, OCR_OUT, RES, SET
    SET = name
    REAL = Path("data") / name
    OCR_OUT = Path(f"results/ocr_{name}") if name != "real" else Path("results/ocr_real")
    RES = Path("results") / name


if __name__ == "__main__":
    if len(sys.argv) > 2:
        use_set(sys.argv[2])
    {"ocr": run_ocr, "predict": predict, "score": score}[sys.argv[1]]()
