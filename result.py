"""Small title classifiers independent of OCR, plus conservative OCR repair."""

import re
from pathlib import Path
from functools import lru_cache
import numpy as np
import cv2


@lru_cache(maxsize=1)
def kernels():
    bank = []
    for num, label, h, w in [(7, "负", 26, 96), (8, "胜", 39, 231)]:
        path = Path(__file__).resolve().parent / "resource" / f"title{num}.bin"
        raw = (
            np.unpackbits(np.frombuffer(path.read_bytes(), np.uint8))[: h * w].reshape(
                h, w
            )
            * 255
        )
        for width in (
            [54, 63, 74, 84, 90, 96, 102, 111, 120, 130, 144]
            if num == 7
            else [125, 138, 150, 166, 182, 196, 208, 218, 225, 231, 240, 252, 270]
        ):
            # Compare against a narrow central search region at each expected scale.
            for aspect in [3.7, 4.6] if num == 7 else [5.9, 6.7]:
                height = round(width / aspect)
                t = cv2.resize(raw, (width, height), interpolation=cv2.INTER_LINEAR)
                bank.append((label, t))
    return bank


def title_plane(small):
    mono = small.min(axis=2)
    peak = int(mono[49:123, 24:296].max())
    if 80 <= peak < 185:
        # During a fade the whole title can be below the white-pixel threshold.
        mono = cv2.convertScaleAbs(mono, alpha=225 / peak)
    return mono


def title_band(mono):
    """Detect rows of large, centered bright letters even over a bright board."""
    band = mono[49:122, 40:280]
    # Require thickness and horizontal extent, rather than whole-frame whiteness.
    white = band > 162
    rows = white.sum(axis=1)
    if np.count_nonzero(rows >= 22) < 9:
        return False
    middle = white[:, 48:192]
    return (np.count_nonzero(middle.sum(axis=0) >= 8) >= 45
            and np.count_nonzero(middle[:, :72]) >= 140
            and np.count_nonzero(middle[:, 72:]) >= 140)


def shape(small):
    mono = title_plane(small) if small.ndim == 3 else small
    band = mono[49:123, 24:296]
    # Even a faded title has to span several rows with bright, neutral lettering.
    if (band > 112).sum() < 240 or band.std() < 14:
        return "", 0.0
    best = {"胜": 0.0, "负": 0.0}
    for label, t in kernels():
        h, w = t.shape
        x = (320 - w) // 2
        roi = mono[48:124, x - 12 : x + w + 12]
        score = cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))[1]
        best[label] = max(best[label], score)
    winner = max(best, key=best.get)
    if abs(best["胜"] - best["负"]) < 0.075:
        return "", 0.0
    return winner, best[winner]


def read_title(items):
    # Group split OCR boxes on the same baseline. Ignore the small text below the title.
    words = []
    for x, y, w, h, raw in items:
        s = re.sub(r"[^A-Z0-9一-鿿]", "", raw.upper())
        if s and h >= 46 and 175 < y + h / 2 < 480 and x + w > 115 and x < 1165:
            words.append((x, y + h / 2, w, h, s))
    hits = set()
    for first in sorted(words):
        group = sorted(
            q for q in words if abs(q[1] - first[1]) < 0.38 * max(first[3], q[3])
        )
        for i, (x, y, w, h, s) in enumerate(group):
            end = x
            token = ""
            for xx, _, ww, hh, part in group[i:]:
                if xx - end > max(h, hh) * 1.5:
                    break
                end = xx + ww
                token += part
                if abs((end + x) / 2 - 640) > 178 or end - x < 98:
                    continue
                if re.fullmatch(r"V[I1L]C[T7][O0D]R[YV]|胜利|勝利|WIN|YOUWIN", token):
                    hits.add("胜")
                if re.fullmatch(
                    r"L[OD0Q]S[E3]|DEFEAT|败北|敗北|失败|失敗|YOULOSE", token
                ):
                    hits.add("负")
                if token in ("DRAW", "平局") and abs((end + x) / 2 - 640) <= 85:
                    hits.add("平")
    return next(iter(hits)) if len(hits) == 1 else ""
