from __future__ import annotations

import numpy as np
from PIL import Image


def describe_scene(image: Image.Image) -> dict | None:
    if min(image.size) < 160:
        return None
    picture = image.convert("RGB")
    picture.thumbnail((384, 384))
    rgb = np.asarray(picture, dtype=np.float32) / 255.0
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    maximum = rgb.max(axis=2)
    minimum = rgb.min(axis=2)
    saturation = np.where(maximum > 0, (maximum - minimum) / np.maximum(maximum, 1e-6), 0)
    height = rgb.shape[0]
    top = slice(0, max(1, height // 3))
    bottom = slice(height // 2, height)
    sky = (blue[top] > red[top] * 1.08) & (blue[top] > green[top] * 0.98) & (luminance[top] > 0.35) & (saturation[top] > 0.12)
    bright_low_saturation = (luminance[bottom] > 0.78) & (saturation[bottom] < 0.10)
    night_sky = (luminance[top] < 0.12)
    return {
        "mean_luminance": round(float(luminance.mean()), 3),
        "dark_share": round(float((luminance < 0.12).mean()), 3),
        "bright_share": round(float((luminance > 0.75).mean()), 3),
        "blue_sky_share": round(float(sky.mean()), 3),
        "night_sky_share": round(float(night_sky.mean()), 3),
        "snow_like_share": round(float(bright_low_saturation.mean()), 3),
        "looks_daylight": bool(luminance.mean() > 0.38 and sky.mean() > 0.12),
        "looks_night": bool(luminance.mean() < 0.22 and night_sky.mean() > 0.5),
    }
