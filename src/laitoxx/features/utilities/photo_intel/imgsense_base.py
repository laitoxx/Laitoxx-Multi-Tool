from __future__ import annotations

import math

import numpy as np
from PIL import Image

_RS = getattr(Image, 'Resampling', Image)
SMALL = 768
CROP = 512
EPS = 1e-09
SQRT_PI_2 = math.sqrt(math.pi / 2)

def _dct_matrix(n=8):
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * i + 1) * k / (2 * n)) * math.sqrt(2 / n)
    m[0] /= math.sqrt(2)
    return m
DCT8 = _dct_matrix()
_IJ = np.add.outer(np.arange(8), np.arange(8))
DCT_HF = _IJ >= 8
DCT_LF = (_IJ >= 1) & (_IJ <= 2)
BENFORD = np.log10(1 + 1 / np.arange(1, 10))
_LBP_MAP = np.zeros(256, dtype=np.int32)
for _c in range(256):
    _bits = [_c >> b & 1 for b in range(8)]
    _tr = sum(_bits[b] != _bits[(b + 1) % 8] for b in range(8))
    _LBP_MAP[_c] = sum(_bits) if _tr <= 2 else 9

def gray(a):
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114

def hp_residual(x):
    p = np.pad(x, 1, mode='reflect')
    h, w = x.shape

    def s(i, j):
        return p[i:i + h, j:j + w]
    return (s(0, 0) + s(0, 2) + s(2, 0) + s(2, 2) - 2 * (s(0, 1) + s(1, 0) + s(1, 2) + s(2, 1)) + 4 * s(1, 1)) / 6.0

def box3(x):
    p = np.pad(x, 1, mode='edge')
    h, w = x.shape
    return sum(p[i:i + h, j:j + w] for i in range(3) for j in range(3)) / 9.0

def blocks(x, k):
    h, w = (x.shape[0] // k, x.shape[1] // k)
    return x[:h * k, :w * k].reshape(h, k, w, k).swapaxes(1, 2).reshape(h * w, k * k)

def entropy(counts):
    c = np.asarray(counts, dtype=np.float64)
    c = c[c > 0]
    if c.size == 0:
        return 0.0
    p = c / c.sum()
    return float(-(p * np.log2(p)).sum())

def corr(a, b):
    a = a.ravel().astype(np.float64)
    b = b.ravel().astype(np.float64)
    a = a - a.mean()
    b = b - b.mean()
    d = math.sqrt(float((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > EPS else 0.0

def moments(x):
    x = x.ravel().astype(np.float64)
    m = x.mean()
    s = x.std()
    if s < EPS:
        return (float(m), 0.0, 0.0, 0.0)
    z = (x - m) / s
    return (float(m), float(s), float((z ** 3).mean()), float(math.log10((z ** 4).mean() + 1)))

def benford_kl(v):
    v = np.abs(v.ravel())
    v = v[v >= 1]
    if v.size < 500:
        return 0.0
    fd = np.clip((v / 10 ** np.floor(np.log10(v))).astype(np.int32), 1, 9)
    p = np.bincount(fd, minlength=10)[1:10] / fd.size
    return float(np.sum(p * np.log((p + EPS) / BENFORD)))

def center_crop(a, size):
    h, w = a.shape[:2]
    ch, cw = (min(size, h) // 8 * 8, min(size, w) // 8 * 8)
    y0 = (h - ch) // 2 // 8 * 8
    x0 = (w - cw) // 2 // 8 * 8
    return a[y0:y0 + ch, x0:x0 + cw]

def radial(shape):
    fy = np.fft.fftfreq(shape[0])[:, None]
    fx = np.fft.fftfreq(shape[1])[None, :]
    return (fy, fx, np.sqrt(fy ** 2 + fx ** 2))

