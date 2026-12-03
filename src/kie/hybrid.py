"""Extrator híbrido (ADR-023): CRF v2 decodificado com restrições do Pix + regras como reserva.

Regra única, igual para todos os campos e fixada ANTES do teste cego do Itaú (data/real5):
usa o valor do CRF; se o CRF não encontrou o campo, usa o valor das regras.
"""
from __future__ import annotations

from . import rules
from .doc import FIELDS, Doc, decode


def extract(doc: Doc, crf, labels=None) -> dict:
    labs = labels if labels is not None else crf.predict([doc])[0]
    c = decode(doc, labs, constrained=True)
    r = rules.extract(doc)
    return {f: (c[f] if c[f] else r[f]) for f in FIELDS}
