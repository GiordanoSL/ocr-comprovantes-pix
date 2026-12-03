"""CRF linear sobre tokens com features textuais + de layout (ADR-011b), e classificador de banco (ADR-011c)."""
from __future__ import annotations

import re

import sklearn_crfsuite
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .doc import Doc
from .normalize import strip_accents

SECTION_WORDS = {"destino": "rec", "recebedor": "rec", "recebeu": "rec",
                 "origem": "pag", "pagador": "pag", "pagou": "pag", "transacao": "trans"}


def _k(s):
    return strip_accents(s).lower().strip(" :;.,")


def shape(s):
    s = re.sub(r"[A-ZÀ-Ý]", "A", s)
    s = re.sub(r"[a-zà-ÿ]", "a", s)
    s = re.sub(r"\d", "9", s)
    return re.sub(r"(.)\1{2,}", r"\1\1", s)


def _ndig_bucket(n: int) -> str:
    if n == 0:
        return "0"
    for lim, name in ((4, "1-4"), (8, "5-8"), (10, "9-10"), (11, "11"), (13, "12-13"), (14, "14")):
        if n <= lim:
            return name
    return "15+"


def tok_feats(w: str) -> dict:
    k = _k(w)
    nd = sum(ch.isdigit() for ch in w)
    masked = "*" in w or "•" in w
    return {
        # v2 (ADR-020): pistas que não dependem da pontuação do documento
        "ndig": _ndig_bucket(nd), "digits_only": w.isdigit(),
        "cpf_like": nd == 11 or (masked and nd == 6), "cnpj_like": nd == 14,
        "lower": k[:20], "shape": shape(w)[:12], "pre3": k[:3], "suf3": k[-3:], "len": min(len(w), 20) // 3,
        "isupper": w.isupper(), "istitle": w.istitle(), "hasdigit": any(c.isdigit() for c in w),
        "alldigitpunct": bool(re.fullmatch(r"[\d.,/:\-*•|]+", w)), "money": bool(re.fullmatch(r"\d{1,3}(\.\d{3})*,\d{2}", w)),
        "rs": w in ("R$", "RS"), "date": bool(re.search(r"\d{2}/\d{2}/\d{4}", w)), "time": bool(re.fullmatch(r"\d{2}:\d{2}(:\d{2})?", w)),
        "e2e": bool(re.fullmatch(r"E\d{8,}\w*", w)) and len(w) > 15, "mask": "*" in w or "•" in w,
        "cnpj": bool(re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}", w)), "email": "@" in w,
        "phone": bool(re.fullmatch(r"\+?55\d{10,11}", w)), "uuid": bool(re.fullmatch(r"[0-9a-f\-]{30,40}", w)),
        "colon": w.endswith(":"),
    }


def doc_features(doc: Doc) -> list[dict]:
    toks = doc.tokens
    row_first = {}
    row_text = {}
    for r, ids in enumerate(doc.rows):
        row_text[r] = [_k(toks[i].text) for i in ids]
        row_first[r] = row_text[r][0] if ids else ""
    # seção corrente por linha
    sec_of_row, sec = {}, "none"
    for r in range(len(doc.rows)):
        words = row_text[r]
        if 1 <= len(words) <= 4:
            for w in words:
                if w in SECTION_WORDS and not any(c.isdigit() for c in "".join(words)):
                    sec = SECTION_WORDS[w]
        sec_of_row[r] = sec
    W = max(doc.width, 1)
    H = max(doc.height, 1)
    feats = []
    for i, t in enumerate(toks):
        f = {"bias": 1.0}
        f.update(tok_feats(t.text))
        r = t.row
        pos = doc.rows[r].index(i)
        f.update({
            "xbin": int(10 * t.x0 / W), "ybin": int(10 * t.y0 / H), "rx": round(t.x0 / W, 2),
            "pos_in_row": min(pos, 5), "row_len": min(len(doc.rows[r]), 8), "is_first": pos == 0,
            "row_first": row_first[r][:15], "sec": sec_of_row[r],
            "prev_row": " ".join(row_text.get(r - 1, [])[:2])[:25], "prev_row2": " ".join(row_text.get(r - 2, [])[:2])[:25],
            "left_anchor": " ".join(row_text[r][:min(pos, 2)])[:25] if pos > 0 else "<none>",
        })
        # rótulo acima na mesma coluna (layouts com rótulo em cima)
        above = ""
        if r > 0:
            cand = [toks[j] for j in doc.rows[r - 1] if abs(toks[j].x0 - t.x0) < 3 * t.h or (toks[j].x0 <= t.x0 <= toks[j].x1)]
            if cand:
                above = _k(cand[0].text)
        f["above"] = above[:15]
        for d in (-2, -1, 1, 2):
            j = i + d
            if 0 <= j < len(toks):
                tf = tok_feats(toks[j].text)
                f[f"{d}:lower"] = tf["lower"]
                f[f"{d}:shape"] = tf["shape"]
                f[f"{d}:samerow"] = toks[j].row == r
            else:
                f[f"{d}:pad"] = True
        feats.append(f)
    return feats


class CRFExtractor:
    def __init__(self, c1=0.05, c2=0.05, max_iter=150):
        self.crf = sklearn_crfsuite.CRF(algorithm="lbfgs", c1=c1, c2=c2, max_iterations=max_iter,
                                        all_possible_transitions=True)

    def fit(self, docs: list[Doc]):
        X = [doc_features(d) for d in docs]
        y = [[t.label for t in d.tokens] for d in docs]
        self.crf.fit(X, y)
        return self

    def predict(self, docs: list[Doc]) -> list[list[str]]:
        return self.crf.predict([doc_features(d) for d in docs])


BANK_WORDS = re.compile(r"\b(nubank|nu|caixa|bradesco|cef)\b", re.I)


def doc_text(doc: Doc, mask_bank_names=False) -> str:
    s = " \n ".join(doc.row_text(r) for r in range(len(doc.rows)))
    s = strip_accents(s).lower()
    return BANK_WORDS.sub(" ", s) if mask_bank_names else s


def make_bank_clf():
    return make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=2, sublinear_tf=True),
                         LogisticRegression(max_iter=2000, C=4.0))
