from __future__ import annotations

import numpy as np
from PIL import Image

from .imgsense_base import (
    _RS,
    CROP,
    SMALL,
    center_crop,
    gray,
)
from .imgsense_multiscale import f_multiscale
from .imgsense_noise import f_color, f_ngrams, f_noise, f_texture
from .imgsense_spectrum import f_cfa, f_dct, f_edges, f_global, f_spectrum, f_wavelet

DEFAULTS = {'col_zipf_slope': -1.0, 'hue_peakiness': 0.0, 'noise_level_slope': 0.0, 'noise_level_cv': 0.0, 'flat_block_frac': 0.0, 'noise_block_cv': 0.0, 'noise_block_minmax': 0.0, 'spec_slope': -2.0, 'spec_curvature': 0.0, 'spec_fit_resid': 0.0, 'edge_orient_H': 0.0, 'edge_hv_frac': 0.0, 'edge_mag_kurt': 0.0, 'edge_lap_ratio': 0.0, 'edge_fractal_dim': 0.0, 'sharpness_spread': 0.0, 'vignette_ratio': 1.0, 'chroma_aberr_ratio': 0.0, 'cfa_green': 0.0, 'cfa_rb': 0.0, 'st_coherence_mean': 0.0, 'st_coherence_p90': 0.0, 'st_textured_frac': 0.0}

def to_rgb(im):
    if im.mode in ('RGBA', 'LA', 'PA') or (im.mode == 'P' and 'transparency' in im.info):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[3])
        return bg
    return im.convert('RGB')

def extract(rgb):
    if min(rgb.size) < 64:
        raise ValueError('image is smaller than 64 px')
    full = np.asarray(rgb)
    small_im = rgb.copy()
    small_im.thumbnail((SMALL, SMALL), _RS.BOX)
    small = np.asarray(small_im)
    crop = center_crop(full, CROP)
    cf = crop.astype(np.float32)
    cg = gray(cf)
    sf = small.astype(np.float32)
    sg = gray(sf)
    F = dict(DEFAULTS)
    f_color(small, F)
    f_texture(cg, F)
    res = f_noise(cf, cg, F)
    ng = f_ngrams(res)
    f_spectrum(sg, F)
    f_dct(cg, F)
    f_wavelet(cg, F)
    f_edges(sg, F)
    f_global(sg, sf, crop, F)
    f_cfa(cf, F)
    f_multiscale(cg, F)
    return ({k: float(v) for k, v in F.items()}, ng)

def extract_path(path):
    with Image.open(path) as im:
        rgb = to_rgb(im)
    return extract(rgb)
FEATURE_NAMES = None

def feature_names():
    global FEATURE_NAMES
    if FEATURE_NAMES is None:
        rng = np.random.default_rng(0)
        demo = Image.fromarray((rng.random((128, 128, 3)) * 255).astype(np.uint8))
        FEATURE_NAMES = sorted(extract(demo)[0])
    return FEATURE_NAMES
NGRAM_NAMES = [f'ng4_{i:02d}' for i in range(81)] + [f'ng2x2_{i:02d}' for i in range(81)]

