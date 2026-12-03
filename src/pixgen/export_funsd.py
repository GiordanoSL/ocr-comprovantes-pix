"""Exporta as anotações para um formato tipo FUNSD (entidades com palavras e caixas).

Uso: python -m src.pixgen.export_funsd --data data/synthetic --out data/funsd
Cada palavra vira parte de uma entidade: campos-alvo viram entidades com rótulo do campo; as
demais linhas viram entidades "other". Não há links rótulo→valor nesta versão.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def convert(ann: dict) -> dict:
    form, eid = [], 0
    by_line = {}
    for w in ann["words"]:
        key = ("f", w["field"]) if w["field"] else ("l", w["line_id"])
        by_line.setdefault(key, []).append(w)
    for (kind, k), ws in by_line.items():
        xs = [p for w in ws for p in (w["bbox"][0], w["bbox"][2])]
        ys = [p for w in ws for p in (w["bbox"][1], w["bbox"][3])]
        form.append({"id": eid, "label": k if kind == "f" else "other",
                     "text": " ".join(w["text"] for w in ws),
                     "box": [min(xs), min(ys), max(xs), max(ys)],
                     "words": [{"text": w["text"], "box": w["bbox"]} for w in ws], "linking": []})
        eid += 1
    return {"form": form, "image": ann["image"]["path"], "bank": ann["bank"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/synthetic")
    ap.add_argument("--out", default="data/funsd")
    a = ap.parse_args()
    n = 0
    for p in Path(a.data).glob("*/annotations/*.json"):
        ann = json.loads(p.read_text(encoding="utf-8"))
        o = Path(a.out) / ann["split"]
        o.mkdir(parents=True, exist_ok=True)
        (o / p.name).write_text(json.dumps(convert(ann), ensure_ascii=False), encoding="utf-8")
        n += 1
    print("exportadas", n)


if __name__ == "__main__":
    main()
