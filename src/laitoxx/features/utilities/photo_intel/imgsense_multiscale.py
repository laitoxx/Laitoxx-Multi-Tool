from __future__ import annotations

import math

import numpy as np

from .imgsense_base import EPS, SQRT_PI_2, blocks, box3, corr, entropy, hp_residual


def _down2(x):
    h, w = x.shape[0] // 2 * 2, x.shape[1] // 2 * 2
    return x[:h, :w].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))


def _lowtex_sigma(x):
    res = hp_residual(x)
    sm = box3(x)
    tex = np.abs(np.diff(sm, axis=1))[:-1, :] + np.abs(np.diff(sm, axis=0))[:, :-1]
    r = res[:-1, :-1][tex <= np.percentile(tex, 50)]
    return float(SQRT_PI_2 * np.abs(r).mean()) if r.size else 0.0, res


def f_multiscale(cg, F):
    s1, res1 = _lowtex_sigma(cg)
    half = _down2(cg)
    s2, res2 = _lowtex_sigma(half)
    F["ms_noise_ratio"] = float(math.log((s1 + 0.05) / (s2 + 0.05)))
    F["ms_noise_half"] = s2
    F["ms_acf_half"] = corr(res2[:, :-1], res2[:, 1:])
    d = np.diff(half, axis=1)
    s = np.where(d > 1.5, 2, np.where(d < -1.5, 0, 1)).astype(np.int32)
    F["ms_tri_entropy_half"] = entropy(np.bincount((s[:, :-2] * 9 + s[:, 1:-1] * 3 + s[:, 2:]).ravel(), minlength=27)) / math.log2(27)
    for name, r in (("full", res1), ("half", res2)):
        e = blocks(np.abs(r), 16).mean(axis=1) + 0.02
        F[f"ms_hf_contrast_{name}"] = float(math.log10(np.percentile(e, 90) / np.percentile(e, 10)))
    gx = np.diff(cg, axis=1)[:-1, :]
    gy = np.diff(cg, axis=0)[:, :-1]
    jxx, jyy, jxy = (blocks(v, 8).mean(axis=1) for v in (gx * gx, gy * gy, gx * gy))
    tr = jxx + jyy
    ok = tr > 4.0
    if ok.sum() > 20:
        coh = np.sqrt((jxx[ok] - jyy[ok]) ** 2 + 4 * jxy[ok] ** 2) / (tr[ok] + EPS)
        F["st_coherence_mean"] = float(coh.mean())
        F["st_coherence_p90"] = float(np.percentile(coh, 90))
        F["st_textured_frac"] = float(ok.mean())
