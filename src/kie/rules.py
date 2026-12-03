"""Extrator baseline por regras: âncoras de rótulo + seções + regex (ADR-011a).

Genérico para os três bancos: não usa o banco identificado, só vocabulário de rótulos.
"""
from __future__ import annotations

import re

from .doc import FIELDS, Doc
from .normalize import strip_accents

SEC_REC = ("destino", "recebedor", "quem recebeu", "dados do recebedor", "dados de quem recebeu")
SEC_PAG = ("origem", "pagador", "quem pagou", "dados do pagador", "dados de quem pagou")
SEC_TRANS = ("dados da transacao",)

ANCHORS = {
    "nome": "nome", "cpf": "doc", "cnpj": "doc", "cpf/cnpj": "doc",
    "instituicao": "instituicao", "chave": "chave", "chave pix": "chave",
}
STOP_LABELS = {"nome", "cpf", "cnpj", "cpf/cnpj", "instituicao", "agencia", "conta", "chave", "chave pix",
               "conta origem", "conta destino", "valor", "data", "tipo de transferencia", "id da transacao",
               "agencia | conta", "descricao", "mensagem", "tarifa"}

RE_E2E = re.compile(r"E\d{8}\d{12}[A-Za-z0-9]{11}")
RE_VAL = re.compile(r"(?:R\$\s*)?\d{1,3}(?:\.\d{3})*,\d{2}")
RE_DATE = re.compile(r"\d{2}/\d{2}/\d{4}|\d{1,2}\s+(?:JAN|FEV|MAR|ABR|MAI|JUN|JUL|AGO|SET|OUT|NOV|DEZ)\s+\d{4}", re.I)
RE_TIME = re.compile(r"\d{2}:\d{2}(?::\d{2})?")


def _k(s: str) -> str:
    return re.sub(r"\s+", " ", strip_accents(s).lower().strip(" :;.")).strip()


def _row_tokens(doc: Doc, r: int):
    return [doc.tokens[i] for i in doc.rows[r]]


def _match_anchor(toks, start):
    """Tenta casar um rótulo (até 2 palavras) a partir de toks[start]; devolve (chave, n_tokens)."""
    for n in (2, 1):
        if start + n <= len(toks):
            key = _k(" ".join(t.text for t in toks[start:start + n]))
            if key in ANCHORS:
                if key == "chave" and start + 1 < len(toks) and _k(toks[start + 1].text) == "de":
                    return None, 0  # "Chave de segurança" não é a chave Pix
                return key, n
    return None, 0


def _value_after(doc: Doc, r: int, toks, start: int, n: int):
    """Valor do rótulo: resto da linha à direita (até outro rótulo) ou, se vazio, a linha de baixo na mesma coluna."""
    anchor = toks[start]
    rest = []
    for t in toks[start + n:]:
        if _k(t.text) in STOP_LABELS:
            break
        rest.append(t)
    if rest:
        return " ".join(t.text for t in rest + _continuation(doc, r, rest[0].x0 - anchor.h, 1e18, anchor))
    # coluna: até o próximo token rotulado na mesma linha
    nxt = toks[start + n].x0 if start + n < len(toks) else 1e18
    if r + 1 < len(doc.rows):
        below = [t for t in _row_tokens(doc, r + 1)
                 if t.x0 >= anchor.x0 - anchor.h and t.x0 < nxt - anchor.h * 0.3]
        below_text = _k(" ".join(t.text for t in below))
        if below and below_text not in STOP_LABELS and not any(below_text.startswith(s) for s in STOP_LABELS if len(s) > 4):
            more = _continuation(doc, r + 1, anchor.x0 - anchor.h, nxt - anchor.h * 0.3, anchor)
            return " ".join(t.text for t in below + more)
    return None


def _continuation(doc: Doc, r: int, x_min: float, x_max: float, anchor) -> list:
    """Linhas seguintes que continuam um valor quebrado: mesma coluna, próximas e sem rótulo."""
    out = []
    last = _row_tokens(doc, r)
    while r + 1 < len(doc.rows):
        nxt = _row_tokens(doc, r + 1)
        gap = min(t.y0 for t in nxt) - max(t.y1 for t in last)
        inside = [t for t in nxt if x_min <= t.x0 and t.x1 <= x_max + anchor.h]
        if (gap > 0.6 * anchor.h or len(inside) != len(nxt) or not inside
                or any(_k(t.text) in STOP_LABELS for t in inside)):
            break
        out += inside
        last = nxt
        r += 1
    return out


def extract(doc: Doc) -> dict:
    out = {f: None for f in FIELDS}
    section = None
    full_rows = [doc.row_text(r) for r in range(len(doc.rows))]
    for r, row_text in enumerate(full_rows):
        k = _k(row_text)
        if k in SEC_REC:
            section = "recebedor"
            continue
        if k in SEC_PAG:
            section = "pagador"
            continue
        if k in SEC_TRANS:
            section = "trans"
            continue
        toks = _row_tokens(doc, r)
        i = 0
        while i < len(toks):
            key, n = _match_anchor(toks, i)
            if not key:
                i += 1
                continue
            val = _value_after(doc, r, toks, i, n)
            kind = ANCHORS[key]
            if val:
                if kind == "chave":
                    out["chave_pix"] = out["chave_pix"] or val
                elif section in ("recebedor", "pagador"):
                    f = f"{section}_{kind}"
                    out[f] = out[f] or val
            i += n
        if out["valor"] is None and re.search(r"\bvalor\b", k):
            m = RE_VAL.search(row_text) or (RE_VAL.search(full_rows[r + 1]) if r + 1 < len(full_rows) else None)
            if m:
                out["valor"] = m.group(0)
    # regex globais
    joined = " ".join(full_rows)
    nospace = "".join(full_rows)
    m = RE_E2E.search(nospace.replace(" ", ""))
    if m:
        out["e2e_id"] = m.group(0)
    if out["valor"] is None:
        m = RE_VAL.search(joined)
        out["valor"] = m.group(0) if m else None
    md = RE_DATE.search(joined)
    if md:
        mt = RE_TIME.search(joined[md.end():md.end() + 60]) or RE_TIME.search(joined)
        out["data_hora"] = md.group(0) + (" " + mt.group(0) if mt else "")
    return out
