"""Mosaico de amostras do dataset (uma por banco x layout x condição) para o relatório."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

DATA = Path("data/synthetic")


def main(out="results/figures/dataset_mosaic.png", h=520):
    man = [json.loads(l) for l in (DATA / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    tiles = []
    for bank in ("nubank", "caixa", "bradesco"):
        for layout in "AB":
            for cond in ("clean", "shared", "photo", "hard"):
                r = next((m for m in man if m["bank"] == bank and m["layout"] == layout and m["condition"] == cond), None)
                if r is None:
                    continue
                img = cv2.imread(str(DATA / r["image"]))
                s = h / img.shape[0]
                img = cv2.resize(img, (int(img.shape[1] * s), h), interpolation=cv2.INTER_AREA)
                canvas = np.full((h + 28, 300, 3), 255, np.uint8)
                w = min(img.shape[1], 300)
                canvas[28:, :w] = img[:, :w]
                cv2.putText(canvas, f"{bank}-{layout} {cond}", (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
                tiles.append(canvas)
    rows = [np.hstack(tiles[i:i + 8]) for i in range(0, len(tiles), 8) if len(tiles[i:i + 8]) == 8]
    cv2.imwrite(out, np.vstack(rows))
    print(out)


if __name__ == "__main__":
    main()
