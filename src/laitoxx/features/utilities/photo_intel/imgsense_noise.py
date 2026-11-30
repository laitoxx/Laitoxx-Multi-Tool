from __future__ import annotations

import math

import numpy as np

from .imgsense_base import (
    _LBP_MAP,
    EPS,
    SQRT_PI_2,
    blocks,
    box3,
    corr,
    entropy,
    hp_residual,
    moments,
    radial,
)


def f_color(small, F):
    px = small.reshape(-1, 3)
    n = px.shape[0]
    r, g, b = (px[:, i].astype(np.int32) for i in range(3))
    _, counts = np.unique(r << 16 | g << 8 | b, return_counts=True)
    srt = np.sort(counts)[::-1]
    F['col_unique_ratio'] = len(counts) / n
    F['col_top16_cov'] = float(srt[:16].sum() / n)
    F['col_top256_cov'] = float(srt[:256].sum() / n)
    F['col_exact_gray'] = float(((r == g) & (g == b)).mean())
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    F['col_clip_hi'] = float((mx >= 254).mean())
    F['col_clip_lo'] = float((mn <= 1).mean())
    F['col_pure_bw'] = float(((mn >= 250) | (mx <= 5)).mean())
    delta = (mx - mn).astype(np.float64)
    sat = np.where(mx > 0, delta / np.maximum(mx, 1), 0.0)
    F['sat_mean'] = float(sat.mean())
    F['sat_std'] = float(sat.std())
    F['sat_p95'] = float(np.percentile(sat, 95))
    F['sat_high_frac'] = float(((sat > 0.75) & (mx > 60)).mean())
    d = delta + EPS
    hue = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4))
    hb = np.clip((hue / 6 * 36).astype(np.int32), 0, 35)
    hh = np.bincount(hb, weights=sat, minlength=36)
    F['hue_entropy'] = entropy(hh) / math.log2(36)
    if hh.sum() > EPS:
        F['hue_peakiness'] = float(np.searchsorted(np.cumsum(np.sort(hh)[::-1]) / hh.sum(), 0.8) + 1) / 36
    rg = r - g
    yb = 0.5 * (r + g) - b
    F['colorfulness'] = float((math.hypot(rg.std(), yb.std()) + 0.3 * math.hypot(rg.mean(), yb.mean())) / 100)
    q = r >> 4 << 8 | g >> 4 << 4 | b >> 4
    zc = np.sort(np.bincount(q, minlength=4096))[::-1]
    zc = zc[zc > 0][:300]
    if zc.size >= 10:
        F['col_zipf_slope'] = float(np.polyfit(np.log(np.arange(1, zc.size + 1)), np.log(zc), 1)[0])
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = -0.1687 * r - 0.3313 * g + 0.5 * b
    cr = 0.5 * r - 0.4187 * g - 0.0813 * b
    F['ycc_cb_std'] = float(cb.std() / 128)
    F['ycc_cr_std'] = float(cr.std() / 128)
    F['ycc_corr_y_cb'] = corr(y, cb)
    F['ycc_corr_y_cr'] = corr(y, cr)
    F['ycc_corr_cb_cr'] = corr(cb, cr)
    a = small.astype(np.float32)
    dr, dg, db = (np.diff(a[..., k], axis=1) for k in range(3))
    F['grad_corr_rg'] = corr(dr, dg)
    F['grad_corr_bg'] = corr(db, dg)
    qq = (small >> 5).astype(np.int32)
    code = qq[..., 0] << 6 | qq[..., 1] << 3 | qq[..., 2]
    left = code[:, :-1]
    h1 = entropy(np.bincount(left.ravel(), minlength=512))
    h2 = entropy(np.bincount((left << 9 | code[:, 1:]).ravel(), minlength=512 * 512))
    F['col_bigram_cond_H'] = (h2 - h1) / 9.0
    F['same_neighbor_frac'] = float(np.all(small[:, 1:] == small[:, :-1], axis=2).mean())

def f_texture(cg, F):
    tri = np.zeros(27)
    dirs = {'h': np.diff(cg, axis=1), 'v': np.diff(cg, axis=0).T, 'd': cg[1:, 1:] - cg[:-1, :-1]}
    for name, d in dirs.items():
        s = np.where(d > 1.5, 2, np.where(d < -1.5, 0, 1)).astype(np.int32)
        if name != 'd':
            tri += np.bincount((s[:, :-2] * 9 + s[:, 1:-1] * 3 + s[:, 2:]).ravel(), minlength=27)
        t = np.clip(np.rint(d), -4, 4).astype(np.int32) + 4
        pc = np.bincount((t[:, :-1] * 9 + t[:, 1:]).ravel(), minlength=81)
        uc = np.bincount(t[:, :-1].ravel(), minlength=9)
        F[f'markov_H_{name}'] = (entropy(pc) - entropy(uc)) / math.log2(9)
    F['tri_entropy'] = entropy(tri) / math.log2(27)
    tp = tri / max(tri.sum(), 1)
    F['tri_flat_frac'] = float(tp[13])
    F['tri_monotone_frac'] = float(tp[0] + tp[26])
    F['tri_zigzag_frac'] = float(tp[2 * 9 + 0 * 3 + 2] + tp[0 * 9 + 2 * 3 + 0])
    h, w = cg.shape
    c = cg[1:-1, 1:-1]
    lbp = np.zeros(c.shape, dtype=np.int32)
    for bit, (i, j) in enumerate(((0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0), (1, 0))):
        lbp |= (cg[i:h - 2 + i, j:w - 2 + j] >= c).astype(np.int32) << bit
    lh = np.bincount(_LBP_MAP[lbp].ravel(), minlength=10).astype(np.float64)
    lh /= lh.sum()
    F['lbp_entropy'] = entropy(lh) / math.log2(10)
    F['lbp_flat'] = float(lh[8])
    F['lbp_nonuniform'] = float(lh[9])
    F['lbp_edge'] = float(lh[3:6].sum())
    q = np.clip((cg / 16).astype(np.int32), 0, 15)
    con = hom = ene = cor = 0.0
    ii, jj = np.meshgrid(np.arange(16), np.arange(16), indexing='ij')
    for a, b in ((q[:, :-1], q[:, 1:]), (q[:-1, :], q[1:, :])):
        P = np.bincount((a * 16 + b).ravel(), minlength=256).reshape(16, 16).astype(np.float64)
        P /= P.sum()
        con += float(((ii - jj) ** 2 * P).sum())
        hom += float((P / (1 + np.abs(ii - jj))).sum())
        ene += float((P ** 2).sum())
        mi, mj = ((ii * P).sum(), (jj * P).sum())
        si = math.sqrt(max(((ii - mi) ** 2 * P).sum(), 0))
        sj = math.sqrt(max(((jj - mj) ** 2 * P).sum(), 0))
        cor += float(((ii - mi) * (jj - mj) * P).sum() / (si * sj)) if si * sj > EPS else 1.0
    F['glcm_contrast'] = math.log1p(con / 2)
    F['glcm_homogeneity'] = hom / 2
    F['glcm_energy'] = ene / 2
    F['glcm_correlation'] = cor / 2

def _periodic_peak(ex, p):
    hh, ww = ex.shape
    vals = [ex[i * hh // p, j * ww // p] for i in range(p) for j in range(p) if (i or j) and (not (p > 2 and i % 2 == 0 and (j % 2 == 0)))]
    vals = np.sort(np.asarray(vals))[::-1]
    return float(vals[:3].mean())

def f_noise(cf, cg, F):
    res = hp_residual(cg)
    sm = box3(cg)
    tex = np.abs(np.diff(sm, axis=1))[:-1, :] + np.abs(np.diff(sm, axis=0))[:, :-1]
    rr, ii = (res[:-1, :-1], sm[:-1, :-1])
    mask = tex <= np.percentile(tex, 50)
    R, intensity = (rr[mask], ii[mask])
    sig = float(SQRT_PI_2 * np.abs(R).mean()) if R.size else 0.0
    F['noise_sigma'] = sig
    _, _, sk, ku = moments(R) if R.size > 100 else (0, 0, 0, 0)
    F['res_skew'] = sk
    F['res_kurt'] = ku
    mu, var = ([], [])
    edges = np.linspace(12, 243, 9)
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        sel = (intensity >= lo) & (intensity < hi)
        if sel.sum() > 300:
            mu.append((lo + hi) / 2)
            var.append(float(SQRT_PI_2 * np.abs(R[sel]).mean()) ** 2)
    if len(mu) >= 3 and np.mean(var) > EPS:
        F['noise_level_slope'] = float(np.polyfit(mu, var, 1)[0] * 128 / (np.mean(var) + EPS))
        F['noise_level_cv'] = float(np.std(np.sqrt(var)) / (np.mean(np.sqrt(var)) + EPS))
    rb, ib = (blocks(res, 32), blocks(sm, 32))
    if rb.shape[0] >= 4:
        bmean = ib.mean(axis=1)
        ok = (bmean > 6) & (bmean < 249)
        if ok.any():
            bsig = SQRT_PI_2 * np.abs(rb[ok]).mean(axis=1)
            F['flat_block_frac'] = float((rb[ok].std(axis=1) < 0.1).mean())
            F['noise_block_cv'] = float(bsig.std() / (bsig.mean() + EPS))
            F['noise_block_minmax'] = float(math.log10((np.percentile(bsig, 90) + 0.01) / (np.percentile(bsig, 10) + 0.01)))
    F['res_acf_h'] = corr(res[:, :-1], res[:, 1:])
    F['res_acf_v'] = corr(res[:-1, :], res[1:, :])
    F['res_acf_h2'] = corr(res[:, :-2], res[:, 2:])
    rch = [hp_residual(cf[..., k]) for k in range(3)]
    m2 = mask
    sR, sG, sB = (float(np.abs(x[:-1, :-1][m2]).mean()) + EPS for x in rch)
    F['res_corr_rg'] = corr(rch[0][:-1, :-1][m2], rch[1][:-1, :-1][m2])
    F['res_corr_bg'] = corr(rch[2][:-1, :-1][m2], rch[1][:-1, :-1][m2])
    F['res_ratio_rg'] = math.log(sR / sG)
    F['res_ratio_bg'] = math.log(sB / sG)
    z = res - res.mean()
    Fz = np.fft.fft2(z)
    P = Fz.real ** 2 + Fz.imag ** 2
    Pf = P.ravel()[1:] + EPS
    F['noise_flatness'] = float(np.exp(np.mean(np.log(Pf))) / np.mean(Pf))
    fy, fx, rad = radial(P.shape)
    tot = P.mean() + EPS
    for k, (lo, hi) in enumerate(((0.02, 0.1), (0.1, 0.2), (0.2, 0.3), (0.3, 0.4), (0.4, 0.5), (0.5, 0.71)), 1):
        sel = (rad >= lo) & (rad < hi)
        F[f'res_band{k}'] = float(math.log((P[sel].mean() + EPS) / tot))
    L = 0.5 * np.log(P + 1e-12)
    rbin = np.minimum((rad / 0.7072 * 256).astype(np.int32), 255)
    cnt = np.maximum(np.bincount(rbin.ravel(), minlength=256), 1)
    base = np.bincount(rbin.ravel(), weights=L.ravel(), minlength=256) / cnt
    ex = L - base[rbin]
    hh, ww = L.shape
    axis = (np.abs(fy) < 2.0 / hh) | (np.abs(fx) < 2.0 / ww)
    hf = (rad > 0.125) & ~axis
    F['res_spec_outliers'] = float((ex[hf] > 2.5).mean()) if hf.any() else 0.0
    F['res_axis_excess'] = float(ex[axis & (rad > 0.05)].mean())
    for p in (2, 4, 8, 16):
        F[f'peak_p{p}'] = _periodic_peak(ex, p)
    return res

def f_ngrams(res):
    t = np.where(res > 1.0, 2, np.where(res < -1.0, 0, 1)).astype(np.int32)
    g4 = t[:, :-3] * 27 + t[:, 1:-2] * 9 + t[:, 2:-1] * 3 + t[:, 3:]
    g4v = t[:-3, :] * 27 + t[1:-2, :] * 9 + t[2:-1, :] * 3 + t[3:, :]
    h4 = np.bincount(g4.ravel(), minlength=81) + np.bincount(g4v.ravel(), minlength=81)
    q4 = t[:-1, :-1] * 27 + t[:-1, 1:] * 9 + t[1:, :-1] * 3 + t[1:, 1:]
    hq = np.bincount(q4.ravel(), minlength=81)
    return np.concatenate([h4 / max(h4.sum(), 1), hq / max(hq.sum(), 1)]).astype(np.float32)

