"""Desenha o gabarito (quads coloridos por campo) sobre a imagem para inspeção visual.

Uso: python -m src.pixgen.visualize data/synthetic/train/annotations/x.json [--out viz.png]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

COLORS = {
    None: (170, 170, 170), "valor": (0, 160, 0), "data_hora": (255, 140, 0), "e2e_id": (200, 0, 200),
    "pagador_nome": (0, 90, 255), "pagador_doc": (0, 170, 255), "pagador_instituicao": (0, 60, 150),
    "recebedor_nome": (230, 0, 0), "recebedor_doc": (255, 90, 90), "recebedor_instituicao": (140, 0, 0),
    "chave_pix": (0, 200, 200),
}


def draw(ann_path: str, out: str | None = None, max_side: int = 1400):
    ann = json.loads(Path(ann_path).read_text(encoding="utf-8"))
    img_path = Path(ann_path).parent.parent / ann["image"]["path"]
    img = cv2.imread(str(img_path))
    for w in ann["words"]:
        c = COLORS.get(w["field"], (0, 0, 0))
        q = np.asarray(w["quad"], dtype=np.int32)
        cv2.polylines(img, [q], True, c[::-1], 2 if w["field"] else 1)
    s = max_side / max(img.shape[:2])
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    out = out or str(Path(ann_path).with_suffix(".viz.png"))
    cv2.imwrite(out, img)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ann", nargs="+")
    ap.add_argument("--outdir", default=None)
    a = ap.parse_args()
    for p in a.ann:
        o = None
        if a.outdir:
            Path(a.outdir).mkdir(parents=True, exist_ok=True)
            o = str(Path(a.outdir) / (Path(p).stem + ".viz.png"))
        print(draw(p, o))
