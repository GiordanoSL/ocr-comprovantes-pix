"""Representação comum de documento (tokens + linhas visuais) a partir do gabarito ou do OCR."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

FIELDS = ["valor", "data_hora", "e2e_id", "pagador_nome", "pagador_doc", "pagador_instituicao",
          "recebedor_nome", "recebedor_doc", "recebedor_instituicao", "chave_pix"]


@dataclass
class Token:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    row: int = -1
    label: str = "O"  # BIO herdado do gabarito (para treino/diagnóstico)

    @property
    def h(self):
        return self.y1 - self.y0

    @property
    def cy(self):
        return (self.y0 + self.y1) / 2


@dataclass
class Doc:
    id: str
    bank: str | None
    width: float
    height: float
    tokens: list[Token]
    rows: list[list[int]] = field(default_factory=list)

    def row_text(self, r):
        return " ".join(self.tokens[i].text for i in self.rows[r])


DESKEW = True  # pode ser desligado para a ablação (run_eval --no-deskew)


def _bbox(q):
    q = np.asarray(q, float)
    return q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()


def skew_angle(quads) -> float:
    """Ângulo dominante (rad) da linha de base, pela borda superior das palavras mais largas."""
    angs, ws = [], []
    for q in quads:
        q = np.asarray(q, float)
        dx, dy = q[1] - q[0]
        h = np.linalg.norm(q[3] - q[0])
        w = np.hypot(dx, dy)
        if w > 2 * h and w > 10:
            angs.append(np.arctan2(dy, dx))
            ws.append(w)
    if not angs:
        return 0.0
    order = np.argsort(angs)
    cw = np.cumsum(np.asarray(ws)[order])
    return float(np.asarray(angs)[order][np.searchsorted(cw, cw[-1] / 2)])  # mediana ponderada


def deskew_quads(quads):
    """Gira os quads por -ângulo dominante, para que as linhas fiquem horizontais."""
    if not DESKEW or not quads:
        return quads, 0.0
    a = skew_angle(quads)
    if abs(a) < np.deg2rad(0.3):
        return quads, a
    c, s_ = np.cos(-a), np.sin(-a)
    R = np.array([[c, -s_], [s_, c]])
    return [(np.asarray(q, float) @ R.T).tolist() for q in quads], a


def build_rows(tokens: list[Token]) -> list[list[int]]:
    """Agrupa tokens em linhas visuais (mesma faixa vertical), ordenadas por y e depois x."""
    order = sorted(range(len(tokens)), key=lambda i: tokens[i].cy)
    rows: list[dict] = []
    for i in order:
        t = tokens[i]
        if rows and abs(rows[-1]["cy"] - t.cy) < 0.45 * max(t.h, rows[-1]["h"]):
            r = rows[-1]
            r["ids"].append(i)
            n = len(r["ids"])
            r["cy"] = (r["cy"] * (n - 1) + t.cy) / n
        else:
            rows.append({"cy": t.cy, "h": t.h, "ids": [i]})
    out = []
    for r in rows:
        ids = sorted(r["ids"], key=lambda i: tokens[i].x0)
        out.append(ids)
    return out


def finalize(doc: Doc) -> Doc:
    """Reordena tokens em ordem de leitura (linha a linha) e preenche row."""
    rows = build_rows(doc.tokens)
    new = []
    new_rows = []
    for r, ids in enumerate(rows):
        cur = []
        for i in ids:
            t = doc.tokens[i]
            t.row = r
            cur.append(len(new))
            new.append(t)
        new_rows.append(cur)
    doc.tokens, doc.rows = new, new_rows
    return doc


def from_gold(ann: dict) -> Doc:
    toks = []
    quads, _ = deskew_quads([w["quad"] for w in ann["words"]])
    for w, q in zip(ann["words"], quads):
        x0, y0, x1, y1 = _bbox(q)
        toks.append(Token(w["text"], x0, y0, x1, y1, label=w["field"] or "O"))
    d = finalize(Doc(ann["id"], ann["bank"], ann["image"]["width"], ann["image"]["height"], toks))
    return _bio(d)


def from_ocr(ocr: dict, ann: dict | None = None) -> Doc:
    toks, raw = [], []
    for w in ocr["words"]:
        x0, y0, x1, y1 = _bbox(w["quad"])
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        toks.append(Token(w["text"], x0, y0, x1, y1))
        raw.append((x0, y0, x1, y1))
    d = Doc(ocr.get("id", ""), ann["bank"] if ann else None, ocr["width"], ocr["height"], toks)
    if ann is not None:
        _align_labels(d, ann)  # alinhamento no referencial original da imagem
    quads, _ = deskew_quads([w["quad"] for w in ocr["words"]
                             if (_bbox(w["quad"])[2] - _bbox(w["quad"])[0]) >= 1 and (_bbox(w["quad"])[3] - _bbox(w["quad"])[1]) >= 1])
    for t, q in zip(d.tokens, quads):
        t.x0, t.y0, t.x1, t.y1 = _bbox(q)
    d = finalize(d)
    return _bio(d)


def _align_labels(doc: Doc, ann: dict):
    """Rótulo do token do OCR = campo da palavra do gabarito com maior interseção (>=30% da área)."""
    gw = [(_bbox(w["quad"]), w["field"]) for w in ann["words"] if w["field"]]
    for t in doc.tokens:
        area = max((t.x1 - t.x0) * (t.y1 - t.y0), 1e-6)
        best, ba = "O", 0.0
        for (x0, y0, x1, y1), f in gw:
            iw = min(t.x1, x1) - max(t.x0, x0)
            ih = min(t.y1, y1) - max(t.y0, y0)
            if iw > 0 and ih > 0 and iw * ih > ba:
                best, ba = f, iw * ih
        t.label = best if ba / area >= 0.3 else "O"


def _bio(doc: Doc) -> Doc:
    prev = "O"
    for t in doc.tokens:
        f = t.label[2:] if t.label[:2] in ("B-", "I-") else t.label
        if f == "O":
            t.label = "O"
        else:
            t.label = ("I-" if prev == f else "B-") + f
        prev = f
    return doc


def _valid(field: str, text: str, ctx: dict) -> int:
    """Pontua um candidato pelas restrições do domínio Pix (ADR-021): 2 = válido e coerente, 1 = válido, 0 = não."""
    import re
    from datetime import datetime, timedelta
    from .normalize import norm_data_hora, norm_doc, norm_e2e, norm_valor
    if field == "e2e_id":
        e = norm_e2e(text)
        if not e or not re.fullmatch(r"E\d{20}[A-Za-z0-9]{11}", e):
            return 0
        dh = ctx.get("data_hora")
        if dh and len(dh) >= 16:
            try:  # horário do ID (UTC) deve ficar até alguns minutos antes do horário de Brasília + 3h
                t_id = datetime.strptime(e[9:21], "%Y%m%d%H%M")
                t_cp = datetime.fromisoformat(dh[:16]) + timedelta(hours=3)
                if 0 <= (t_cp - t_id).total_seconds() / 60 <= 5:
                    return 2
            except ValueError:
                pass
        return 1
    if field in ("pagador_doc", "recebedor_doc"):
        n = len(norm_doc(text) or "")
        return 1 if n in (6, 11, 14) else 0
    if field == "valor":
        return 1 if norm_valor(text) else 0
    if field == "data_hora":
        return 1 if norm_data_hora(text) else 0
    return 1


def decode(doc: Doc, labels: list[str], constrained: bool = False) -> dict:
    """Converte rótulos BIO por token em texto por campo.

    Sem restrições: o maior span (data_hora junta todos). Com restrições (ADR-021): entre os spans
    do campo e os pares de spans vizinhos concatenados, fica o mais bem pontuado pelas regras do Pix
    e, no empate, o de mais caracteres.
    """
    spans: dict[str, list[list[str]]] = {}
    prev = None
    for t, lab in zip(doc.tokens, labels):
        if lab == "O":
            prev = None
            continue
        f = lab[2:]
        if lab.startswith("B-") or prev != f:
            spans.setdefault(f, []).append([])
        spans[f][-1].append(t.text)
        prev = f
    out = {}
    for f in FIELDS:
        ss = spans.get(f)
        if not ss:
            out[f] = None
        elif f == "data_hora":
            out[f] = " ".join(" ".join(s) for s in ss)
        elif not constrained:
            out[f] = " ".join(max(ss, key=len))
    if constrained:
        from .normalize import norm_data_hora
        ctx = {"data_hora": norm_data_hora(out.get("data_hora"))}
        for f in FIELDS:
            ss = spans.get(f)
            if not ss or f == "data_hora":
                continue
            cands = [" ".join(s) for s in ss] + [" ".join(a + b) for a, b in zip(ss, ss[1:])]
            out[f] = max(cands, key=lambda c: (_valid(f, c, ctx), len(c.replace(" ", ""))))
    return out
