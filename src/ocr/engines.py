"""Wrappers de OCR com saída comum (ADR-010).

Saída de `run(path)`:
    {"engine": str, "time": float, "width": int, "height": int,
     "words": [{"text", "quad": [[x,y]*4], "conf", "line_id"}],
     "lines": [{"text", "quad", "word_ids"}]}
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TESSDATA = ROOT / "models" / "tessdata"
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def _quad_from_box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


class RapidEngine:
    """RapidOCR (PaddleOCR via ONNX Runtime)."""

    def __init__(self, variant: str = "v6tiny", threads: int = 2):
        from rapidocr import LangDet, LangRec, ModelType, OCRVersion, RapidOCR
        self.name = f"rapidocr_{variant}"
        params = {"Global.log_level": "error",
                  "EngineConfig.onnxruntime.intra_op_num_threads": threads,
                  "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                  # limita o LADO MAIOR (padrão limita o menor, o que explode o custo em prints altos)
                  "Det.limit_type": "max", "Det.limit_side_len": 1280}
        if variant == "v6tiny":
            params.update({"Det.model_type": ModelType.TINY, "Rec.model_type": ModelType.TINY})
        elif variant == "v6small":
            pass  # padrão do RapidOCR 3.10: PP-OCRv6 small (multilíngue)
        elif variant == "v5latin":
            params.update({"Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE,
                           "Det.lang_type": LangDet.CH, "Rec.lang_type": LangRec.LATIN,
                           "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE})
        else:
            raise ValueError(variant)
        self._eng = RapidOCR(params=params)

    def run(self, path: str) -> dict:
        img = cv2.imread(path)
        h, w = img.shape[:2]
        t0 = time.perf_counter()
        r = self._eng(img, return_word_box=True)
        dt = time.perf_counter() - t0
        words, lines = [], []
        if r.txts:
            word_res = r.word_results or [()] * len(r.txts)
            for li, (txt, box) in enumerate(zip(r.txts, r.boxes)):
                ids = []
                wr = word_res[li] if li < len(word_res) else ()
                if not wr:  # sem caixas por palavra: divide a linha por espaço proporcionalmente
                    wr = _split_line(txt, np.asarray(box, float))
                for wt, wc, wq in wr:
                    if not str(wt).strip():
                        continue
                    ids.append(len(words))
                    words.append({"text": str(wt), "quad": np.asarray(wq, float).round(1).tolist(),
                                  "conf": float(wc), "line_id": li})
                lines.append({"text": txt, "quad": np.asarray(box, float).round(1).tolist(), "word_ids": ids})
        return {"engine": self.name, "time": dt, "width": w, "height": h, "words": words, "lines": lines}


def _split_line(txt, box):
    toks = txt.split()
    if not toks:
        return []
    x0, x1 = box[:, 0].min(), box[:, 0].max()
    y0, y1 = box[:, 1].min(), box[:, 1].max()
    total = sum(len(t) for t in toks) + len(toks) - 1
    out, cur = [], 0
    for t in toks:
        a = x0 + (x1 - x0) * cur / total
        b = x0 + (x1 - x0) * (cur + len(t)) / total
        out.append((t, 1.0, _quad_from_box(a, y0, b, y1)))
        cur += len(t) + 1
    return out


class TesseractEngine:
    """Tesseract 5 LSTM com modelo `por` do tessdata_best."""

    def __init__(self, psm: int = 4, threads: int = 1):
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        os.environ["OMP_THREAD_LIMIT"] = str(threads)
        os.environ["TESSDATA_PREFIX"] = str(TESSDATA)
        self._pt = pytesseract
        self.psm = psm
        self.name = f"tesseract_psm{psm}"

    def run(self, path: str) -> dict:
        img = cv2.imread(path)
        h, w = img.shape[:2]
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        cfg = f"--psm {self.psm} --oem 1"
        t0 = time.perf_counter()
        d = self._pt.image_to_data(rgb, lang="por", config=cfg, output_type=self._pt.Output.DICT)
        dt = time.perf_counter() - t0
        words, lines, key2line = [], [], {}
        for i, txt in enumerate(d["text"]):
            if not txt or not txt.strip() or float(d["conf"][i]) < 0:
                continue
            key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
            if key not in key2line:
                key2line[key] = len(lines)
                lines.append({"text": "", "word_ids": [], "box": [1e9, 1e9, -1, -1]})
            li = key2line[key]
            x, y, bw, bh = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            lines[li]["word_ids"].append(len(words))
            b = lines[li]["box"]
            lines[li]["box"] = [min(b[0], x), min(b[1], y), max(b[2], x + bw), max(b[3], y + bh)]
            words.append({"text": txt, "quad": _quad_from_box(x, y, x + bw, y + bh),
                          "conf": float(d["conf"][i]) / 100, "line_id": li})
        for ln in lines:
            ln["text"] = " ".join(words[k]["text"] for k in ln["word_ids"])
            ln["quad"] = _quad_from_box(*ln.pop("box"))
        return {"engine": self.name, "time": dt, "width": w, "height": h, "words": words, "lines": lines}


def make_engine(name: str):
    if name.startswith("rapidocr_"):
        return RapidEngine(name.split("_", 1)[1])
    if name.startswith("tesseract"):
        return TesseractEngine(psm=int(name.split("psm")[-1]) if "psm" in name else 4)
    raise ValueError(name)


ENGINES = ["rapidocr_v6tiny", "rapidocr_v6small", "rapidocr_v5latin", "tesseract_psm4"]
