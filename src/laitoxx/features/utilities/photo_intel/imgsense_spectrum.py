from __future__ import annotations

import math

import numpy as np
from PIL import Image

from .imgsense_base import (
    _IJ,
    _RS,
    DCT8,
    DCT_HF,
    DCT_LF,
    EPS,
    benford_kl,
    blocks,
    corr,
    entropy,
    moments,
    radial,
)


def f_spectrum(sg, F):
    s = min(sg.shape) // 2 * 2
    y0, x0 = ((sg.shape[0] - s) // 2, (sg.shape[1] - s) // 2)
    sq = sg[y0:y0 + s, x0:x0 + s]
    win = np.hanning(s)
    Fz = np.fft.fft2((sq - sq.mean()) * np.outer(win, win))
    P = Fz.real ** 2 + Fz.imag ** 2
    fy, fx, rad = radial(P.shape)
    nb = s // 2
    rbin = np.minimum((rad * s).astype(np.int32), nb)
    prof = np.bincount(rbin.ravel(), weights=P.ravel(), minlength=nb + 1) / np.maximum(np.bincount(rbin.ravel(), minlength=nb + 1), 1)
    k = np.arange(nb + 1)
    sel = (k >= max(2, int(0.02 * s))) & (k <= int(0.4 * s))
    if sel.sum() > 5 and prof[sel].min() > 0:
        lk, lp = (np.log(k[sel]), np.log(prof[sel]))
        coef = np.polyfit(lk, lp, 2)
        F['spec_slope'] = float(np.polyfit(lk, lp, 1)[0])
        F['spec_curvature'] = float(coef[0])
        F['spec_fit_resid'] = float(np.std(lp - np.polyval(coef, lk)))
    tot = P.sum() - P[0, 0] + EPS
    F['spec_hf_ratio'] = float(P[rad > 0.3].sum() / tot)
    F['spec_mid_ratio'] = float(P[(rad > 0.1) & (rad <= 0.3)].sum() / tot)
    ang = np.abs(np.degrees(np.arctan2(fy, fx + 0 * fy))) % 90
    use = rad > 0.02
    on_axis = (ang < 5) | (ang > 85)
    F['spec_axis_frac'] = float(P[use & on_axis].sum() / (P[use].sum() + EPS))
    diag = (ang > 40) & (ang < 50)
    F['spec_diag_frac'] = float(P[use & diag].sum() / (P[use].sum() + EPS))

def f_dct(cg, F):

    def grid_ratio(d):
        n = len(d) - len(d) % 8
        if n < 16:
            return 1.0
        per = d[:n].reshape(-1, 8).mean(axis=0)
        k = int(per.argmax())
        same = [j for j in range(k % 2, 8, 2) if j != k]
        return float(per[k] / (per[same].mean() + EPS))
    F['jpeg_blockiness'] = (grid_ratio(np.abs(np.diff(cg, axis=1)).mean(axis=0)) + grid_ratio(np.abs(np.diff(cg, axis=0)).mean(axis=1))) / 2
    h, w = (cg.shape[0] // 8 * 8, cg.shape[1] // 8 * 8)
    B = cg[:h, :w].reshape(h // 8, 8, w // 8, 8).swapaxes(1, 2).reshape(-1, 8, 8) - 128.0
    C = DCT8 @ B @ DCT8.T
    F['dct_benford_kl'] = benford_kl(C.reshape(-1, 64)[:, 1:])
    hfv = np.abs(C[:, DCT_HF])
    F['dct_hf_zero'] = float((hfv < 0.5).mean())
    F['dct_hf_lf'] = float(math.log((hfv.mean() + EPS) / (np.abs(C[:, DCT_LF]).mean() + EPS)))
    per = []
    for u, v in ((0, 1), (1, 0), (1, 1)):
        hist = np.bincount(np.clip(np.rint(C[:, u, v]).astype(np.int32) + 40, 0, 80), minlength=81).astype(np.float64)
        sp = np.abs(np.fft.rfft(hist - hist.mean()))
        per.append(float(sp[4:].max() / (sp[1:4].mean() + EPS)))
    F['dct_hist_period'] = float(math.log(np.mean(per) + EPS))
    e = np.log(np.abs(C).mean(axis=0).ravel() + EPS)
    zz = _IJ.ravel()
    F['dct_energy_slope'] = float(np.polyfit(zz[1:], e[1:], 1)[0])

def _haar(x):
    h, w = (x.shape[0] // 2 * 2, x.shape[1] // 2 * 2)
    x = x[:h, :w]
    a, b, c, d = (x[0::2, 0::2], x[0::2, 1::2], x[1::2, 0::2], x[1::2, 1::2])
    return ((a + b + c + d) / 2, (a - b + c - d) / 2, (a + b - c - d) / 2, (a - b - c + d) / 2)

def f_wavelet(cg, F):
    ll = cg
    en, details = ([], [])
    for _ in range(3):
        ll, lh, hl, hh = _haar(ll)
        en.append((float((lh ** 2).mean()), float((hl ** 2).mean()), float((hh ** 2).mean())))
        details.append((lh, hl, hh))
    tot = [sum(e) / 3 + EPS for e in en]
    F['wav_decay_12'] = math.log(tot[0] / tot[1])
    F['wav_decay_23'] = math.log(tot[1] / tot[2])
    F['wav_hv_ratio'] = math.log((en[0][0] + EPS) / (en[0][1] + EPS))
    F['wav_diag_ratio'] = math.log((en[0][2] + EPS) / ((en[0][0] + en[0][1]) / 2 + EPS))
    F['wav_hh1_kurt'] = moments(details[0][2])[3]
    F['wav_hh2_kurt'] = moments(details[1][2])[3]
    for lv in (0, 1):
        ch = np.abs(details[lv][2])
        pa = np.abs(details[lv + 1][2])
        h, w = (pa.shape[0] * 2, pa.shape[1] * 2)
        down = ch[:h, :w].reshape(pa.shape[0], 2, pa.shape[1], 2).mean(axis=(1, 3))
        F[f'wav_parent_corr{lv + 1}'] = corr(down, pa)

def f_edges(sg, F):
    p = np.pad(sg, 1, mode='edge')
    gx = p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:] - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:] - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    mag = np.hypot(gx, gy) / 8
    edge = mag > 12
    F['edge_density'] = float(edge.mean())
    if edge.sum() > 100:
        ang = np.degrees(np.arctan2(gy[edge], gx[edge])) % 180
        hist = np.bincount((ang / 15).astype(np.int32) % 12, weights=mag[edge], minlength=12)
        F['edge_orient_H'] = entropy(hist) / math.log2(12)
        hv = (ang < 7.5) | (ang > 172.5) | (np.abs(ang - 90) < 7.5)
        F['edge_hv_frac'] = float(mag[edge][hv].sum() / mag[edge].sum())
        F['edge_mag_kurt'] = moments(mag[edge])[3]
        lap = np.abs(4 * p[1:-1, 1:-1] - p[:-2, 1:-1] - p[2:, 1:-1] - p[1:-1, :-2] - p[1:-1, 2:])
        F['edge_lap_ratio'] = float(lap[edge].mean() / (mag[edge].mean() + EPS))
        sizes, cnts = ([], [])
        for s in (2, 4, 8, 16, 32, 64):
            h, w = (edge.shape[0] // s, edge.shape[1] // s)
            if h < 2 or w < 2:
                break
            n = edge[:h * s, :w * s].reshape(h, s, w, s).any(axis=(1, 3)).sum()
            if n > 0:
                sizes.append(s)
                cnts.append(n)
        if len(sizes) >= 3:
            F['edge_fractal_dim'] = float(-np.polyfit(np.log(sizes), np.log(cnts), 1)[0])
    h, w = mag.shape
    cen = mag[h // 4:3 * h // 4, w // 4:3 * w // 4].sum()
    F['center_bias'] = float(cen / (mag.sum() + EPS) / 0.25)
    t = np.asarray(Image.fromarray(sg.astype(np.float32)).resize((64, 64), _RS.BOX))
    F['mirror_sym'] = corr(t, t[:, ::-1])
    F['grad_benford_kl'] = benford_kl(mag * 8)

def f_global(sg, sf, crop, F):
    m, s, sk, ku = moments(sg)
    F['lum_mean'] = m / 255
    F['lum_std'] = s / 255
    F['lum_skew'] = sk
    F['lum_kurt'] = ku
    p1, p99 = np.percentile(sg, [1, 99])
    F['lum_range'] = float((p99 - p1) / 255)
    F['lum_hist_H'] = entropy(np.bincount(np.clip(sg, 0, 255).astype(np.int32).ravel(), minlength=256)) / 8
    F['lum_dark_frac'] = float((sg < 20).mean())
    F['lum_bright_frac'] = float((sg > 235).mean())
    gaps = []
    for k in range(3):
        h = np.bincount(crop[..., k].ravel(), minlength=256)
        cdf = np.cumsum(h) / h.sum()
        lo, hi = (int(np.searchsorted(cdf, 0.01)), int(np.searchsorted(cdf, 0.99)))
        if hi - lo >= 16:
            gaps.append(float((h[lo:hi + 1] == 0).mean()))
    F['hist_gap_frac'] = float(np.mean(gaps)) if gaps else 0.0
    bs = blocks(sg, 32).std(axis=1)
    F['local_contrast_cv'] = float(bs.std() / (bs.mean() + EPS))
    lap = 4 * sg[1:-1, 1:-1] - sg[:-2, 1:-1] - sg[2:, 1:-1] - sg[1:-1, :-2] - sg[1:-1, 2:]
    lb, gb = (blocks(lap, 32), blocks(sg[1:-1, 1:-1], 32))
    ok = gb.std(axis=1) > 2
    if ok.sum() >= 8:
        v = lb[ok].var(axis=1) + EPS
        F['sharpness_spread'] = float(math.log10(np.percentile(v, 90) / np.percentile(v, 10)))
    hs, ws = (sg.shape[0] // 8, sg.shape[1] // 8)
    if hs and ws:
        grid = sg[:hs * 8, :ws * 8].reshape(8, hs, 8, ws).mean(axis=(1, 3))
        F['vignette_ratio'] = float(grid[[0, 0, 7, 7], [0, 7, 0, 7]].mean() / (grid[3:5, 3:5].mean() + EPS))
    dR, dG, dB = (np.diff(sf[..., i], axis=1) for i in range(3))
    mag = np.abs(dG)
    thr = np.percentile(mag, 95)
    if thr > 4:
        h, w = mag.shape
        yy, xx = np.ogrid[0:h, 0:w]
        rr = np.hypot((yy - h / 2) / (h / 2), (xx - w / 2) / (w / 2)) / math.sqrt(2)
        edge = mag > thr
        mis = np.abs(dR - dB)

        def zone(z):
            z = edge & z
            return mis[z].mean() / (mag[z].mean() + EPS) if z.sum() > 50 else None
        po, ce = (zone(rr > 0.6), zone(rr < 0.35))
        if po is not None and ce is not None and (ce > EPS):
            F['chroma_aberr_ratio'] = float(math.log(po / ce + EPS))

def f_cfa(cf, F):

    def phase_err(ch):
        pred = (ch[:-2, 1:-1] + ch[2:, 1:-1] + ch[1:-1, :-2] + ch[1:-1, 2:]) * 0.25
        e = np.minimum(np.abs(ch[1:-1, 1:-1] - pred), 12.0)
        h, w = (e.shape[0] // 2 * 2, e.shape[1] // 2 * 2)
        e = e[:h, :w]
        return np.array([e[0::2, 0::2].mean(), e[0::2, 1::2].mean(), e[1::2, 0::2].mean(), e[1::2, 1::2].mean()])
    g = phase_err(cf[..., 1])
    if g.sum() > 0.2:
        F['cfa_green'] = abs(math.log((g[0] + g[3] + EPS) / (g[1] + g[2] + EPS)))
    rb = []
    for k in (0, 2):
        ph = phase_err(cf[..., k])
        if ph.sum() > 0.2:
            rb.append(math.log((ph.max() + EPS) / (ph.min() + EPS)))
    F['cfa_rb'] = float(np.mean(rb)) if rb else 0.0
