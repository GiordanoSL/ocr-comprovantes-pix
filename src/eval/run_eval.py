"""Avaliação completa: OCR (CER/WER), extração (regras, CRF), classificação do banco, leave-one-bank-out.

Uso:
    python -m src.eval.run_eval --engines oracle rapidocr_v6tiny rapidocr_v6small rapidocr_v5latin tesseract_psm4 \
        --crf-ocr-engine rapidocr_v6tiny
Saída: results/metrics.json, results/tables/*.csv, results/figures/*.png
"""
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix

from src.kie import rules
from src.kie.crf import CRFExtractor, doc_text, make_bank_clf
from src.kie.doc import FIELDS, decode, from_gold, from_ocr
from src.kie.normalize import gold_value
from .metrics import bootstrap_ci, field_score, ocr_errors

DATA = Path("data/synthetic")
OCR_DIR = Path("results/ocr")
RES = Path("results")
BANKS = ["caixa", "nubank", "bradesco"]
TEST_SPLITS = ["test", "test_hard"]


def load_manifest():
    return [json.loads(l) for l in (DATA / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]


def load_ann(rec):
    return json.loads((DATA / rec["annotation"]).read_text(encoding="utf-8"))


def load_ocr(engine, sid):
    p = OCR_DIR / engine / f"{sid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def docs_for(source, recs, anns):
    """Lista (rec, ann, doc, ocr) para os registros com dados disponíveis na fonte."""
    out = []
    for r in recs:
        a = anns[r["id"]]
        if source == "oracle":
            out.append((r, a, from_gold(a), None))
        else:
            o = load_ocr(source, r["id"])
            if o is not None:
                out.append((r, a, from_ocr(o, a), o))
    return out


def score_rows(items, preds, source, model):
    rows = []
    for (r, a, d, _), p in zip(items, preds):
        for f in FIELDS:
            s = field_score(f, gold_value(f, a), p.get(f))
            rows.append({"id": r["id"], "split": r["split"], "bank": r["bank"], "layout": r["layout"],
                         "condition": r["condition"], "source": source, "model": model, "field": f,
                         "exact": s["exact"], "score": s["score"], "status": s["status"],
                         "exact_confusable": s["exact_confusable"]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", nargs="+", default=["oracle", "rapidocr_v6tiny", "rapidocr_v6small", "rapidocr_v5latin", "tesseract_psm4"])
    ap.add_argument("--crf-ocr-engine", default="rapidocr_v6tiny", help="motor cujo OCR do treino alimenta o CRF 'crf_ocr'")
    ap.add_argument("--no-lobo", action="store_true")
    ap.add_argument("--no-deskew", action="store_true", help="ablação: não corrige a inclinação das coordenadas")
    ap.add_argument("--out", default="results", help="pasta de saída das tabelas/figuras")
    a = ap.parse_args()
    global RES
    RES = Path(a.out)
    if a.no_deskew:
        import src.kie.doc as _doc
        _doc.DESKEW = False
    (RES / "tables").mkdir(parents=True, exist_ok=True)
    (RES / "figures").mkdir(parents=True, exist_ok=True)

    man = load_manifest()
    anns = {r["id"]: load_ann(r) for r in man}
    train = [r for r in man if r["split"] == "train"]
    test = [r for r in man if r["split"] in TEST_SPLITS]
    t0 = time.time()

    # ---------------- modelos treinados
    gold_train = docs_for("oracle", train, anns)
    print(f"[treino] CRF gold em {len(gold_train)} docs", flush=True)
    crf_gold = CRFExtractor().fit([d for _, _, d, _ in gold_train])
    models = {"rules": None, "crf_gold": crf_gold}
    ocr_train = docs_for(a.crf_ocr_engine, train, anns)
    if ocr_train:
        print(f"[treino] CRF ocr ({a.crf_ocr_engine}) em {len(ocr_train)} docs", flush=True)
        models["crf_ocr"] = CRFExtractor().fit([d for _, _, d, _ in ocr_train])
    bank_clf = make_bank_clf().fit([doc_text(d) for _, _, d, _ in gold_train], [r["bank"] for r, *_ in gold_train])
    bank_clf_m = make_bank_clf().fit([doc_text(d, True) for _, _, d, _ in gold_train], [r["bank"] for r, *_ in gold_train])
    print(f"[treino] ok {time.time() - t0:.0f}s", flush=True)

    rows, ocr_rows, bank_rows = [], [], []
    for src in a.engines:
        items = docs_for(src, test, anns)
        if not items:
            print(f"[{src}] sem resultados de OCR; pulando")
            continue
        print(f"[{src}] {len(items)} docs de teste", flush=True)
        for mname, m in models.items():
            if mname == "rules":
                preds = [rules.extract(d) for _, _, d, _ in items]
            else:
                labs = m.predict([d for _, _, d, _ in items])
                preds = [decode(d, l) for (_, _, d, _), l in zip(items, labs)]
            rows += score_rows(items, preds, src, mname)
        texts = [doc_text(d) for _, _, d, _ in items]
        pb, pbm = bank_clf.predict(texts), bank_clf_m.predict([doc_text(d, True) for _, _, d, _ in items])
        for (r, *_), x, y in zip(items, pb, pbm):
            bank_rows.append({"id": r["id"], "source": src, "split": r["split"], "condition": r["condition"],
                              "bank": r["bank"], "pred": x, "pred_masked": y})
        if src != "oracle":
            for r, ann, _, o in items:
                e = ocr_errors(ann, o)
                ocr_rows.append({"id": r["id"], "engine": src, "split": r["split"], "bank": r["bank"],
                                 "condition": r["condition"], "time": o["time"], **e})

    # ---------------- leave-one-bank-out (CRF)
    lobo_rows = []
    if not a.no_lobo:
        for src in [s for s in ("oracle", a.crf_ocr_engine) if s in a.engines]:
            tr_items = gold_train if src == "oracle" else ocr_train
            if not tr_items:
                continue
            te_items = docs_for(src, [r for r in test if r["split"] == "test"], anns)
            for held in BANKS:
                print(f"[LOBO] {src} sem {held}", flush=True)
                m = CRFExtractor().fit([d for r, _, d, _ in tr_items if r["bank"] != held])
                sub = [x for x in te_items if x[0]["bank"] == held]
                labs = m.predict([d for _, _, d, _ in sub])
                preds = [decode(d, l) for (_, _, d, _), l in zip(sub, labs)]
                lobo_rows += [dict(x, held_out=held) for x in score_rows(sub, preds, src, "crf_lobo")]
                rb = [rules.extract(d) for _, _, d, _ in sub]
                lobo_rows += [dict(x, held_out=held) for x in score_rows(sub, rb, src, "rules")]

    df = pd.DataFrame(rows)
    df.to_csv(RES / "tables" / "field_scores_long.csv", index=False)
    dfo = pd.DataFrame(ocr_rows)
    dfb = pd.DataFrame(bank_rows)
    dfl = pd.DataFrame(lobo_rows)
    summary = summarize(df, dfo, dfb, dfl)
    (RES / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if not dfo.empty:
        dfo.to_csv(RES / "tables" / "ocr_per_image.csv", index=False)
    if not dfl.empty:
        dfl.to_csv(RES / "tables" / "lobo_long.csv", index=False)
    figures(df, dfo, dfl)
    print(f"ok {time.time() - t0:.0f}s")


def summarize(df, dfo, dfb, dfl):
    out = {}
    # extração: média do score por amostra (média dos 10 campos) com IC por bootstrap
    per_doc = df.groupby(["source", "model", "split", "id"])["score"].mean().reset_index()
    tab = []
    for (s, m, sp), g in per_doc.groupby(["source", "model", "split"]):
        lo, hi = bootstrap_ci(g["score"].values)
        exact_all = df[(df.source == s) & (df.model == m) & (df.split == sp)].groupby("id")["exact"].min().mean()
        tab.append({"source": s, "model": m, "split": sp, "n": len(g), "field_score": g["score"].mean(),
                    "ci95_lo": lo, "ci95_hi": hi, "doc_all_exact": exact_all})
    t = pd.DataFrame(tab)
    t.to_csv(RES / "tables" / "extraction_summary.csv", index=False)
    out["extraction_summary"] = t.to_dict("records")
    pf = df[df.split == "test"].pivot_table(index="field", columns=["source", "model"], values="score", aggfunc="mean")
    pf.to_csv(RES / "tables" / "extraction_per_field_test.csv")
    pc = df.groupby(["source", "model", "condition"])["score"].mean().unstack("condition")
    pc.to_csv(RES / "tables" / "extraction_per_condition.csv")
    out["extraction_per_condition"] = {f"{k[0]}|{k[1]}": v for k, v in pc.to_dict("index").items()}
    pb = df[df.split == "test"].groupby(["source", "model", "bank"])["score"].mean().unstack("bank")
    pb.to_csv(RES / "tables" / "extraction_per_bank_test.csv")
    st = df.groupby(["source", "model", "status"]).size().unstack("status", fill_value=0)
    st.to_csv(RES / "tables" / "extraction_error_types.csv")
    if not dfo.empty:
        g = dfo.groupby(["engine", "condition"]).agg(char_err=("char_err", "sum"), chars=("chars", "sum"),
                                                    word_err=("word_err", "sum"), words=("words", "sum"),
                                                    time=("time", "mean"), n=("id", "count"))
        g["CER"] = g.char_err / g.chars
        g["WER"] = g.word_err / g.words
        g[["CER", "WER", "time", "n"]].to_csv(RES / "tables" / "ocr_cer_wer.csv")
        out["ocr"] = {f"{k[0]}|{k[1]}": v for k, v in g[["CER", "WER", "time", "n"]].to_dict("index").items()}
    if not dfb.empty:
        bk = []
        for s, g in dfb.groupby("source"):
            bk.append({"source": s, "acc": accuracy_score(g.bank, g.pred), "acc_masked": accuracy_score(g.bank, g.pred_masked),
                       "confusion_masked": confusion_matrix(g.bank, g.pred_masked, labels=BANKS).tolist()})
        out["bank_classification"] = bk
        pd.DataFrame(bk).to_csv(RES / "tables" / "bank_classification.csv", index=False)
    if not dfl.empty:
        lo = dfl.groupby(["source", "model", "held_out"])["score"].mean().unstack("held_out")
        lo.to_csv(RES / "tables" / "lobo.csv")
        out["lobo"] = {f"{k[0]}|{k[1]}": v for k, v in lo.to_dict("index").items()}
    return out


def figures(df, dfo, dfl):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    order = ["clean", "shared", "photo", "hard"]
    if not dfo.empty:
        g = dfo.groupby(["engine", "condition"]).agg(ce=("char_err", "sum"), c=("chars", "sum"))
        cer = (g.ce / g.c).unstack("condition").reindex(columns=order)
        ax = cer.T.plot(marker="o", figsize=(6, 3.6))
        ax.set_ylabel("CER"); ax.set_xlabel("condição de captura"); ax.set_title("Erro de caracteres por motor de OCR")
        ax.legend(frameon=False, fontsize=8)
        plt.tight_layout(); plt.savefig(RES / "figures" / "ocr_cer_by_condition.png", dpi=150); plt.close()
    pc = df.groupby(["source", "model", "condition"])["score"].mean().unstack("condition").reindex(columns=order)
    pc.index = [f"{s} · {m}" for s, m in pc.index]
    fig, ax = plt.subplots(figsize=(7, 0.35 * len(pc) + 1.2))
    im = ax.imshow(pc.values, cmap="Greens", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(order)), order); ax.set_yticks(range(len(pc)), pc.index)
    for i in range(pc.shape[0]):
        for j in range(pc.shape[1]):
            v = pc.values[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8, color="white" if v > 0.6 else "black")
    ax.set_title("Score médio de campo (fonte de tokens · extrator)")
    plt.tight_layout(); plt.savefig(RES / "figures" / "extraction_heatmap.png", dpi=150); plt.close()
    pf = df[df.split == "test"].groupby(["field", "source", "model"])["score"].mean().unstack(["source", "model"])
    ax = pf.plot.barh(figsize=(7, 6), width=0.8)
    ax.set_xlabel("score (test)"); ax.set_title("Score por campo"); ax.legend(fontsize=6, frameon=False, loc="lower left")
    plt.tight_layout(); plt.savefig(RES / "figures" / "extraction_per_field.png", dpi=150); plt.close()


if __name__ == "__main__":
    main()
