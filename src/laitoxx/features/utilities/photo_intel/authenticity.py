from __future__ import annotations

import threading

import numpy as np

from laitoxx.core.settings.paths import RESOURCES_DIR

from .imgsense_features import extract, to_rgb

MODEL_PATH = RESOURCES_DIR / "models" / "imgsense4.npz"
MIN_SIDE = 64
LOW_SIDE = 256
_MODEL: dict | None = None
_LOCK = threading.Lock()


def model() -> dict:
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            with np.load(MODEL_PATH, allow_pickle=False) as data:
                _MODEL = {key: data[key] for key in data.files}
    return _MODEL


def _leaves(m: dict, prefix: str, x: np.ndarray) -> np.ndarray:
    left, right = m[f"{prefix}_left"], m[f"{prefix}_right"]
    feature, threshold = m[f"{prefix}_feat"], m[f"{prefix}_thr"]
    node = m[f"{prefix}_roots"].copy()
    while True:
        child = left[node]
        active = child >= 0
        if not active.any():
            break
        go_left = x[feature[node]] <= threshold[node]
        node = np.where(active, np.where(go_left, child, right[node]), node)
    return m[f"{prefix}_val"][node].astype(np.float64)


def _probabilities(m: dict, prefix: str, x: np.ndarray) -> np.ndarray:
    values = _leaves(m, prefix, np.asarray(x, dtype=np.float64))
    if str(m[f"{prefix}_kind"]) == "hgb":
        raw = m[f"{prefix}_base"] + values.sum(axis=0)
        if f"{prefix}_bias" in m:
            raw = raw + m[f"{prefix}_bias"]
        if raw.size == 1:
            positive = 1 / (1 + np.exp(-raw[0]))
            return np.array([1 - positive, positive])
        exp = np.exp(raw - raw.max())
        return exp / exp.sum()
    return values.mean(axis=0)


def precheck(rgb) -> str:
    width, height = rgb.size
    if min(width, height) < MIN_SIDE:
        return "too_small"
    sample = np.asarray(rgb.resize((min(width, 256), min(height, 256))), dtype=np.float32)
    if sample.std() < 1.5 or len(np.unique(sample.reshape(-1, 3), axis=0)) <= 4:
        return "blank"
    return ""


def classify_image(image) -> dict:
    rgb = to_rgb(image)
    reason = precheck(rgb)
    if reason:
        return {"verdict": "insufficient", "confidence": 0.0, "probs": {}, "generator": [], "why": [],
                "reason": reason, "low_resolution": True, "is_photo": False}
    features, _ngrams = extract(rgb)
    m = model()
    names = [str(name) for name in m["names"]]
    x = np.array([features[name] for name in names], dtype=np.float64)
    classes = [str(name) for name in m["cat_classes"]]
    probabilities = _probabilities(m, "cat", x)
    verdict = classes[int(probabilities.argmax())]
    result = {
        "verdict": verdict,
        "confidence": round(float(probabilities.max()), 3),
        "probs": {name: round(float(value), 3) for name, value in zip(classes, probabilities, strict=True)},
        "generator": [],
        "why": [],
    }
    if probabilities[classes.index("ai")] >= 0.35:
        families = [str(name) for name in m["fam_classes"]]
        family_probabilities = _probabilities(m, "fam", x)
        order = np.argsort(family_probabilities)[::-1][:3]
        result["generator"] = [{"family": families[i], "p": round(float(family_probabilities[i]), 3)} for i in order]
    medians = {name: m[f"med_cat_{name}"] for name in classes}
    scale = np.std(np.stack(list(medians.values())), axis=0) + 1e-6
    others = [name for name in classes if name != verdict]
    gain = (
        np.min([np.abs(x - medians[name]) for name in others], axis=0) - np.abs(x - medians[verdict])
    ) / scale * m["imp_cat"]
    result["why"] = [
        {
            "feature": names[i],
            "value": round(float(x[i]), 4),
            "typical": {name: round(float(medians[name][i]), 4) for name in classes},
        }
        for i in np.argsort(gain)[::-1][:5]
        if gain[i] > 0
    ]
    result["low_resolution"] = min(rgb.size) < LOW_SIDE
    result["is_photo"] = verdict == "photo"
    return result
