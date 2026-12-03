"""Métricas: CER/WER por linha casada, acerto de campo (exato / ANLS), bootstrap (ADR-012)."""
from __future__ import annotations

import random

import numpy as np
from rapidfuzz.distance import Levenshtein

from src.kie.normalize import EXACT_FIELDS, e2e_confusable_key, normalize


def _bbox(q):
    q = np.asarray(q)
    return q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()


def _center(q):
    q = np.asarray(q)
    return q[:, 0].mean(), q[:, 1].mean()


def ocr_errors(ann: dict, ocr: dict):
    """CER/WER independentes da ordem de leitura.

    Cada palavra do OCR é atribuída à linha do gabarito cuja caixa (expandida) contém seu centro e
    tem maior sobreposição; a linha prevista é a concatenação dessas palavras ordenadas por x.
    Palavras do OCR fora de qualquer linha contam como inserções.
    """
    gl = []
    for ln in ann["lines"]:
        qs = [ann["words"][i]["quad"] for i in ln["word_ids"]]
        pts = np.asarray([p for q in qs for p in q])
        x0, y0, x1, y1 = pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max()
        hgt = y1 - y0
        gl.append((x0 - hgt * 0.5, y0 - hgt * 0.25, x1 + hgt * 0.5, y1 + hgt * 0.25, ln["text"]))
    assigned = {i: [] for i in range(len(gl))}
    ins_chars = ins_words = 0
    for w in ocr["words"]:
        cx, cy = _center(w["quad"])
        best, bd = None, 1e18
        for i, (x0, y0, x1, y1, _) in enumerate(gl):
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                d = abs(cy - (y0 + y1) / 2)
                if d < bd:
                    best, bd = i, d
        if best is None:
            ins_chars += len(w["text"])
            ins_words += 1
        else:
            assigned[best].append((cx, w["text"]))
    ce = we = nc = nw = 0
    for i, (_, _, _, _, gt) in enumerate(gl):
        pred = " ".join(t for _, t in sorted(assigned[i]))
        ce += Levenshtein.distance(gt, pred)
        nc += len(gt)
        gw, pw = gt.split(), pred.split()
        we += Levenshtein.distance(gw, pw)
        nw += len(gw)
    return {"char_err": ce + ins_chars, "chars": nc, "word_err": we + ins_words, "words": nw}


def anls(gold: str | None, pred: str | None, tau: float = 0.5) -> float:
    if gold is None and pred is None:
        return 1.0
    if gold is None or pred is None:
        return 0.0
    nl = Levenshtein.normalized_distance(gold, pred)
    return 1 - nl if nl < tau else 0.0


def field_score(field: str, gold: str | None, pred_raw: str | None) -> dict:
    pred = normalize(field, pred_raw)
    if field == "data_hora" and gold and pred:
        pred = pred[:len(gold)]  # compara na precisão exibida pelo layout
    exact = float(gold == pred)
    s = exact if field in EXACT_FIELDS else anls(gold, pred)
    conf = float(e2e_confusable_key(gold) == e2e_confusable_key(pred)) if field == "e2e_id" else exact
    return {"exact": exact, "score": s, "pred": pred, "gold": gold, "exact_confusable": conf,
            "status": "ok" if exact else ("missing" if pred is None else ("spurious" if gold is None else "wrong"))}


def bootstrap_ci(values, n=1000, seed=0):
    v = np.asarray(values, float)
    if len(v) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = [v[rng.integers(0, len(v), len(v))].mean() for _ in range(n)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))
