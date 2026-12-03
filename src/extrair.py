"""Extrai os campos de UMA imagem de comprovante Pix.

Uso:
    python -m src.extrair caminho/da/imagem.png
    python -m src.extrair imagem.jpg --motor rapidocr_v6tiny --json saida.json

Mostra o banco previsto e os 10 campos por dois extratores: regras e CRF treinado no OCR.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

from src.kie import hybrid, rules
from src.kie.crf import doc_text
from src.kie.doc import FIELDS, decode, from_ocr
from src.kie.normalize import normalize
from src.ocr.engines import make_engine

MODELOS = Path(__file__).resolve().parents[1] / "models" / "modelos_extracao.pkl"


def main():
    ap = argparse.ArgumentParser(description="Extrai os campos de um comprovante Pix")
    ap.add_argument("imagem")
    ap.add_argument("--motor", default="rapidocr_v5latin",
                    help="rapidocr_v5latin (padrão), rapidocr_v6small, rapidocr_v6tiny ou tesseract_psm4")
    ap.add_argument("--json", help="grava o resultado neste arquivo")
    ap.add_argument("--texto", action="store_true", help="mostra também o texto lido, linha a linha")
    a = ap.parse_args()

    img = Path(a.imagem)
    if not img.exists():
        sys.exit(f"Imagem não encontrada: {img}")

    print(f"Lendo o texto com {a.motor}...", flush=True)
    ocr = make_engine(a.motor).run(str(img))
    doc = from_ocr(ocr, None)

    out = {"imagem": str(img), "motor": a.motor, "tempo_leitura_s": round(ocr["time"], 1),
           "regras": rules.extract(doc)}
    if MODELOS.exists():
        m = pickle.loads(MODELOS.read_bytes())
        out["banco"] = m["bank"].predict([doc_text(doc)])[0]
        crf2 = MODELOS.parent / "crf_v2.pkl"
        crf = pickle.loads(crf2.read_bytes()) if crf2.exists() else m["crf_ocr"]
        # CRF v2 (gerador com variação estrutural) decodificado com as restrições do Pix (ADR-020, ADR-021)
        labs = crf.predict([doc])[0]
        out["crf"] = decode(doc, labs, constrained=crf2.exists())
        # proposta final (ADR-023): CRF primeiro, regras como reserva
        out["hibrido"] = hybrid.extract(doc, crf, labs)

    print(f"\nTempo de leitura: {out['tempo_leitura_s']} s")
    if "banco" in out:
        print(f"Banco previsto:   {out['banco']}")
    print(f"\n{'campo':22s} {'regras':34s} {'CRF':34s} combinação (final)")
    print("-" * 125)
    for f in FIELDS:
        r = out["regras"].get(f) or "-"
        c = (out.get("crf") or {}).get(f) or "-"
        h = (out.get("hibrido") or {}).get(f) or "-"
        print(f"{f:22s} {str(r)[:33]:34s} {str(c)[:33]:34s} {str(h)[:33]}")
    norm = {f: normalize(f, (out.get("hibrido") or out["regras"]).get(f)) for f in FIELDS}
    print(f"\nValor normalizado: {norm['valor']}   Data e hora: {norm['data_hora']}   ID: {norm['e2e_id']}")
    if a.texto:
        print("\nTexto lido:")
        for ln in ocr["lines"]:
            print("  ", ln["text"])
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nResultado gravado em {a.json}")


if __name__ == "__main__":
    main()
