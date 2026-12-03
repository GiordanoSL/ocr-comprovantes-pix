"""CLI do gerador de dataset sintético de comprovantes Pix.

Uso:
    python -m src.pixgen.generate --out data/synthetic --n-per-bank 1000 --n-hard-per-bank 100 --workers 4
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import time
from pathlib import Path

import cv2
import numpy as np

from .degrade import degrade
from .fakedata import BANCOS_ALVO, fmt_valor, gerar_transacao
from .render import Renderer
from .templates import render_html, sample_variant
from .templates_v2 import generico, sample_variant_v2
from .fakedata import INSTITUICOES

GENERATOR_VERSION = "2.0.0"  # 2.x: layout genérico procedural (ADR-020)
FIELDS = ["valor", "data_hora", "e2e_id", "pagador_nome", "pagador_doc", "pagador_instituicao",
          "recebedor_nome", "recebedor_doc", "recebedor_instituicao", "chave_pix"]
COND_WEIGHTS = {"clean": 0.3, "shared": 0.4, "photo": 0.3}


# ----------------------------------------------------------------------------- plano de amostras
def plan_samples(n_per_bank: int, n_hard: int, seed: int, banks=BANCOS_ALVO):
    rng = random.Random(seed)
    jobs = []
    for bank in banks:
        splits = ["train"] * int(n_per_bank * 0.7) + ["val"] * int(n_per_bank * 0.1)
        splits += ["test"] * (n_per_bank - len(splits))
        rng.shuffle(splits)
        splits += ["test_hard"] * n_hard
        for i, sp in enumerate(splits):
            cond = "hard" if sp == "test_hard" else rng.choices(list(COND_WEIGHTS), weights=list(COND_WEIGHTS.values()))[0]
            jobs.append({"id": f"{bank}_{sp}_{i:05d}", "bank": bank, "split": sp,
                         "layout": "G" if bank == "generico" else rng.choice("AB"),
                         "cond": cond, "seed": rng.getrandbits(48)})
    return jobs


# ----------------------------------------------------------------------------- anotação
def build_lines(words):
    """Agrupa palavras em segmentos de linha (mesma faixa vertical, sem grande lacuna horizontal)."""
    order = sorted(range(len(words)), key=lambda i: ((words[i]["y0"] + words[i]["y1"]) / 2, words[i]["x0"]))
    lines = []
    for i in order:
        w = words[i]
        cy, hgt = (w["y0"] + w["y1"]) / 2, w["y1"] - w["y0"]
        placed = False
        for ln in lines:
            if abs(ln["cy"] - cy) < 0.5 * max(hgt, ln["h"]):
                last = words[ln["ids"][-1]]
                gap = w["x0"] - last["x1"]
                if -2 <= gap < 1.6 * max(hgt, ln["h"]):
                    ln["ids"].append(i)
                    placed = True
                    break
        if not placed:
            lines.append({"cy": cy, "h": hgt, "ids": [i]})
    lines.sort(key=lambda l: (round(l["cy"] / max(l["h"], 1)), words[l["ids"][0]]["x0"]))
    return [l["ids"] for l in lines]


_V_PREC = {}


def norm_fields(t, layout, words):
    """Valor-texto exibido e valor normalizado de cada campo (ADR-008)."""
    by_fid = {}
    for w in words:
        if w["field"]:
            by_fid.setdefault((w["field"], w["fid"]), []).append(w["text"])
    text = {}
    for (f, fid), toks in sorted(by_fid.items(), key=lambda kv: kv[0][1]):
        text[f] = (text[f] + " " if f in text else "") + " ".join(toks)
    dh = t.data_hora
    prec = "minute" if (t.bank, layout) == ("bradesco", "B") else "second"
    if layout == "G":
        prec = _V_PREC.get("prec", "second")
    norm = {
        "valor": f"{t.valor_centavos / 100:.2f}",
        "data_hora": dh.strftime("%Y-%m-%dT%H:%M" + (":%S" if prec == "second" else "")),
        "e2e_id": t.e2e_id,
    }
    for f in FIELDS:
        if f not in norm:
            norm[f] = text.get(f)
        if f not in text:
            norm[f] = None if f == "chave_pix" else norm[f]
    for f in ("pagador_doc", "recebedor_doc"):
        if norm.get(f):
            norm[f] = norm[f].replace("•", "*")
    return {f: text.get(f) for f in FIELDS}, norm


def annotate(job, words, img_size):
    lines = build_lines(words)
    word_line = {}
    for li, ids in enumerate(lines):
        for i in ids:
            word_line[i] = li
    reading = [i for ids in lines for i in ids]
    seen_fid = set()
    labels = {}
    for i in reading:
        w = words[i]
        if not w["field"]:
            labels[i] = "O"
        else:
            key = (w["field"], w["fid"])
            labels[i] = ("I-" if key in seen_fid else "B-") + w["field"]
            seen_fid.add(key)
    return lines, word_line, reading, labels


# ----------------------------------------------------------------------------- worker
_R = None


def _init_worker():
    global _R
    _R = Renderer()


def _make(args):
    job, out = args
    rng = random.Random(job["seed"])
    pool = "B" if job["split"].startswith("test") else "A"
    if job["bank"] == "generico":
        t = gerar_transacao(rng, rng.choice(list(INSTITUICOES)), pool)
        v = sample_variant_v2(rng, test_fonts=job["split"].startswith("test"))
        html = generico(t, v, rng)
        _V_PREC["prec"] = v["date_prec"]
    else:
        t = gerar_transacao(rng, job["bank"], pool)
        v = sample_variant(rng, job["bank"], job["layout"], test_fonts=job["split"].startswith("test"))
        html = render_html(t, job["layout"], v, rng)
    split_dir = Path(out) / job["split"]
    tmp_png = str(split_dir / "images" / f"{job['id']}_raw.png")
    words, (W, H) = _R.render(html, v["width"], v["dpr"], tmp_png)
    img = cv2.imread(tmp_png, cv2.IMREAD_COLOR)
    os.remove(tmp_png)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    lines, word_line, reading, labels = annotate(job, words, (W, H))
    quads = [[[w["x0"], w["y0"]], [w["x1"], w["y0"]], [w["x1"], w["y1"]], [w["x0"], w["y1"]]] for w in words]
    img2, quads2, ops = degrade(img, quads, job["cond"], job["seed"] & 0xFFFFFFFF)
    h2, w2 = img2.shape[:2]
    ext = "png" if job["cond"] == "clean" else "jpg"
    img_path = split_dir / "images" / f"{job['id']}.{ext}"
    bgr = cv2.cvtColor(img2, cv2.COLOR_RGB2BGR)
    if ext == "png":
        cv2.imwrite(str(img_path), bgr)
    else:
        cv2.imwrite(str(img_path), bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])

    out_words = []
    new_id = {}
    for i in reading:
        q = np.asarray(quads2[i])
        cx, cy = q[:, 0].mean(), q[:, 1].mean()
        if not (0 <= cx < w2 and 0 <= cy < h2):
            continue
        qc = np.clip(q, [0, 0], [w2 - 1, h2 - 1])
        new_id[i] = len(out_words)
        out_words.append({
            "id": new_id[i], "text": words[i]["text"],
            "quad": np.round(qc, 1).tolist(),
            "bbox": [round(float(qc[:, 0].min()), 1), round(float(qc[:, 1].min()), 1),
                     round(float(qc[:, 0].max()), 1), round(float(qc[:, 1].max()), 1)],
            "line_id": word_line[i], "field": words[i]["field"], "label": labels[i],
            "truncated": bool((q != qc).any()),
        })
    out_lines = []
    for li, ids in enumerate(lines):
        kept = [new_id[i] for i in ids if i in new_id]
        if kept:
            out_lines.append({"id": li, "text": " ".join(out_words[k]["text"] for k in kept), "word_ids": kept})
    entities = {}
    for w in out_words:
        if w["field"]:
            entities.setdefault(w["field"], []).append(w["id"])
    fields_text, fields_norm = norm_fields(t, job["layout"], words)

    ann = {
        "id": job["id"], "seed": job["seed"], "generator_version": GENERATOR_VERSION,
        "bank": job["bank"], "layout": job["layout"], "split": job["split"],
        "variant": v, "image": {"path": f"images/{img_path.name}", "width": w2, "height": h2},
        "capture": {"condition": job["cond"], "ops": ops},
        "fields": fields_norm, "fields_text": fields_text,
        "transaction": t.to_dict(),
        "words": out_words, "lines": out_lines,
        "entities": [{"field": f, "word_ids": ids, "text": fields_text.get(f), "value_norm": fields_norm.get(f)}
                     for f, ids in entities.items()],
    }
    with open(split_dir / "annotations" / f"{job['id']}.json", "w", encoding="utf-8") as fh:
        json.dump(ann, fh, ensure_ascii=False)
    return {"id": job["id"], "split": job["split"], "bank": job["bank"], "layout": job["layout"],
            "condition": job["cond"], "image": f"{job['split']}/images/{img_path.name}",
            "annotation": f"{job['split']}/annotations/{job['id']}.json", "n_words": len(out_words)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synthetic")
    ap.add_argument("--n-per-bank", type=int, default=1000)
    ap.add_argument("--n-hard-per-bank", type=int, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--limit", type=int, default=None, help="gera só as N primeiras amostras (debug)")
    ap.add_argument("--generico", action="store_true", help="gera só o layout genérico procedural (v2)")
    a = ap.parse_args()

    jobs = plan_samples(a.n_per_bank, a.n_hard_per_bank, a.seed, banks=("generico",) if a.generico else BANCOS_ALVO)
    if a.limit:
        random.Random(0).shuffle(jobs)
        jobs = jobs[:a.limit]
    for sp in {j["split"] for j in jobs}:
        (Path(a.out) / sp / "images").mkdir(parents=True, exist_ok=True)
        (Path(a.out) / sp / "annotations").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    manifest = []
    with mp.Pool(a.workers, initializer=_init_worker) as pool:
        for k, rec in enumerate(pool.imap_unordered(_make, [(j, a.out) for j in jobs], chunksize=4), 1):
            manifest.append(rec)
            if k % 100 == 0 or k == len(jobs):
                print(f"{k}/{len(jobs)}  {time.time() - t0:.0f}s", flush=True)
    manifest.sort(key=lambda r: r["id"])
    with open(Path(a.out) / "manifest.jsonl", "w", encoding="utf-8") as fh:
        for r in manifest:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(Path(a.out) / "dataset_info.json", "w", encoding="utf-8") as fh:
        json.dump({"generator_version": GENERATOR_VERSION, "seed": a.seed, "n_per_bank": a.n_per_bank,
                   "n_hard_per_bank": a.n_hard_per_bank, "fields": FIELDS, "n_samples": len(manifest)}, fh, indent=2)
    print("ok", len(manifest), "amostras em", a.out)


if __name__ == "__main__":
    main()
