"""Normalização de valores extraídos para comparação com o gabarito (ADR-012)."""
from __future__ import annotations

import re
import unicodedata

MESES = {"JAN": 1, "FEV": 2, "MAR": 3, "ABR": 4, "MAI": 5, "JUN": 6, "JUL": 7, "AGO": 8,
         "SET": 9, "OUT": 10, "NOV": 11, "DEZ": 12}

EXACT_FIELDS = {"valor", "data_hora", "e2e_id", "pagador_doc", "recebedor_doc", "chave_pix"}
FUZZY_FIELDS = {"pagador_nome", "recebedor_nome", "pagador_instituicao", "recebedor_instituicao"}


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm_text(s: str | None) -> str | None:
    if s is None:
        return None
    s = unicodedata.normalize("NFKC", s)
    s = strip_accents(s).upper()
    s = re.sub(r"\s+", " ", s).strip(" :;,.-")
    return s or None


def norm_valor(s: str | None) -> str | None:
    if not s:
        return None
    m = re.search(r"(\d{1,3}(?:[.\s]?\d{3})*|\d+)\s*,\s*(\d{2})", s)
    if not m:
        return None
    inteiro = re.sub(r"[.\s]", "", m.group(1))
    return f"{int(inteiro)}.{m.group(2)}"


def norm_data_hora(s: str | None) -> str | None:
    if not s:
        return None
    t = strip_accents(s).upper()
    d = re.search(r"(\d{2})\s*/\s*(\d{2})\s*/\s*(\d{4})", t)
    if d:
        day, mon, yr = int(d.group(1)), int(d.group(2)), int(d.group(3))
    else:
        d = re.search(r"(\d{1,2})\s+([A-Z]{3})\s+(\d{4})", t)
        if not d or d.group(2) not in MESES:
            return None
        day, mon, yr = int(d.group(1)), MESES[d.group(2)], int(d.group(3))
    h = re.search(r"(\d{2})\s*[:h]\s*(\d{2})(?:\s*:\s*(\d{2}))?", t[d.end():]) or re.search(r"(\d{2}):(\d{2})(?::(\d{2}))?", t)
    out = f"{yr:04d}-{mon:02d}-{day:02d}"
    if h:
        out += f"T{int(h.group(1)):02d}:{h.group(2)}"
        if h.group(3):
            out += f":{h.group(3)}"
    return out


def norm_compact(s: str | None) -> str | None:
    if not s:
        return None
    s = unicodedata.normalize("NFKC", s).replace("•", "*").replace("·", "*")
    s = re.sub(r"\s+", "", s)
    return s or None


# Posições 1..20 do E2E (ISPB + aaaammddhhmm) só admitem dígitos: corrige confusões típicas do OCR.
_DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "|": "1", "i": "1",
                            "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6", "g": "9"})
# Classes de caracteres que a fonte não distingue (só para a métrica de análise, não para o score).
_CONFUSABLE = str.maketrans({"l": "1", "I": "1", "|": "1", "O": "0", "o": "0"})


def norm_e2e(s: str | None) -> str | None:
    s = norm_compact(s)
    if not s:
        return None
    m = re.search(r"[EeЕ][\dOoDQIl|iSsBZzGg]{20}\w{11}", s)
    if m:
        s = m.group(0)
    return "E" + s[1:21].translate(_DIGIT_FIX) + s[21:]


def e2e_confusable_key(s: str | None) -> str | None:
    return s.translate(_CONFUSABLE) if s else None


def norm_doc(s: str | None) -> str | None:
    """Documento comparado pelos dígitos visíveis: a máscara (*, •) não carrega informação (ADR-018)."""
    if not s:
        return None
    d = re.sub(r"\D", "", s)
    return d or None


def norm_chave(s: str | None) -> str | None:
    if s and re.fullmatch(r"[\d.*•·\-/\s']+", s) and not s.strip().startswith("+"):
        return norm_doc(s)  # chave CPF/CNPJ (possivelmente mascarada)
    return norm_compact(s)


def normalize(field: str, s: str | None) -> str | None:
    if field == "valor":
        return norm_valor(s)
    if field == "data_hora":
        return norm_data_hora(s)
    if field == "e2e_id":
        return norm_e2e(s)
    if field in ("pagador_doc", "recebedor_doc"):
        return norm_doc(s)
    if field == "chave_pix":
        return norm_chave(s)
    return norm_text(s)


def gold_value(field: str, ann: dict) -> str | None:
    """Valor de referência normalizado a partir do gabarito."""
    if field == "valor":
        return ann["fields"]["valor"]
    if field == "data_hora":
        return ann["fields"]["data_hora"]
    return normalize(field, ann["fields_text"].get(field))
