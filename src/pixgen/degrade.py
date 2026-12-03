"""Condições de captura: clean, shared, photo, hard (ADR-006).

As caixas de palavra (4 cantos) são transformadas junto com a imagem como keypoints.
"""
from __future__ import annotations

import random

import albumentations as A
import cv2
import numpy as np


def _bg_color(rng):
    return tuple(int(c) for c in rng.choice([(40, 40, 40), (90, 70, 50), (200, 195, 185), (120, 120, 130), (25, 30, 45)]))


def _pipeline(cond: str, rng: random.Random, h: int, w: int):
    ops = []
    if cond == "shared":
        top = int(h * rng.uniform(0, 0.03))
        bot = int(h * rng.uniform(0, 0.03))
        ops += [A.Crop(x_min=0, y_min=top, x_max=w, y_max=h - bot, p=1)]
        s = rng.uniform(0.5, 0.9)
        ops += [A.Resize(height=int((h - top - bot) * s), width=int(w * s), interpolation=cv2.INTER_AREA, p=1),
                A.ImageCompression(quality_range=(45, 85), p=1)]
        if rng.random() < 0.4:  # recompressão dupla (reencaminhamento)
            ops += [A.ImageCompression(quality_range=(50, 80), p=1)]
        return ops
    strong = cond == "hard"
    fill = _bg_color(rng)
    pad = int(max(h, w) * rng.uniform(0.04, 0.12))
    s = rng.uniform(0.45, 0.7) if strong else rng.uniform(0.6, 0.95)
    ops += [
        A.PadIfNeeded(min_height=h + 2 * pad, min_width=w + 2 * pad, border_mode=cv2.BORDER_CONSTANT, fill=fill, p=1),
        A.Perspective(scale=(0.03, 0.08) if strong else (0.01, 0.045), fit_output=True,
                      border_mode=cv2.BORDER_CONSTANT, fill=fill, p=1),
        A.Affine(rotate=(-7, 7) if strong else (-3, 3), fit_output=True,
                 border_mode=cv2.BORDER_CONSTANT, fill=fill, p=1),
        A.Resize(height=int((h + 2 * pad) * s), width=int((w + 2 * pad) * s), interpolation=cv2.INTER_AREA, p=1),
        A.RandomBrightnessContrast(brightness_limit=0.3 if strong else 0.2, contrast_limit=0.3 if strong else 0.2, p=1),
        A.RandomGamma(gamma_limit=(70, 140), p=0.5),
        A.RandomShadow(shadow_roi=(0, 0, 1, 1), num_shadows_limit=(1, 2), shadow_intensity_range=(0.2, 0.5 if strong else 0.35), p=0.6 if strong else 0.3),
        A.OneOf([A.MotionBlur(blur_limit=(3, 9) if strong else (3, 5)), A.GaussianBlur(blur_limit=(3, 7) if strong else (3, 5)),
                 A.Defocus(radius=(2, 4) if strong else (1, 2))], p=0.9 if strong else 0.6),
        A.OneOf([A.ISONoise(intensity=(0.1, 0.5)), A.GaussNoise(std_range=(0.02, 0.07 if strong else 0.04))], p=0.9 if strong else 0.6),
        A.ImageCompression(quality_range=(30, 65) if strong else (55, 90), p=1),
    ]
    return ops


def degrade(img: np.ndarray, quads: list[list[list[float]]], cond: str, seed: int):
    """Aplica a condição e devolve (imagem, quads transformados, descrição das operações)."""
    if cond == "clean":
        return img, quads, []
    rng = random.Random(seed)
    h, w = img.shape[:2]
    ops = _pipeline(cond, rng, h, w)
    comp = A.Compose(ops, keypoint_params=A.KeypointParams(format="xy", remove_invisible=False), seed=seed)
    kps = [pt for q in quads for pt in q]
    out = comp(image=img, keypoints=kps)
    kp = np.asarray(out["keypoints"], dtype=float).reshape(-1, 4, 2)
    desc = [{"name": type(o).__name__} for o in ops]
    return out["image"], kp.tolist(), desc
