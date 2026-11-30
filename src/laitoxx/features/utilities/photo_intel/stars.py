from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

WORK_SIDE = 1600


def _sky_region(mask: np.ndarray) -> np.ndarray:
    count, labels, stats, _centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 4)
    keep = np.zeros(count, dtype=bool)
    top_labels = set(np.unique(labels[0])) | set(np.unique(labels[:, 0])) | set(np.unique(labels[:, -1]))
    minimum = mask.size * 0.03
    for index in range(1, count):
        if index in top_labels and stats[index, cv2.CC_STAT_AREA] >= minimum and stats[index, cv2.CC_STAT_TOP] < mask.shape[0] * 0.5:
            keep[index] = True
    return keep[labels]


def _spread(sky: np.ndarray, points: list) -> float:
    height, width = sky.shape
    cells = 6
    usable = filled = 0
    occupied = {(min(cells - 1, int(y / height * cells)), min(cells - 1, int(x / width * cells))) for x, y, *_rest in points}
    for row in range(cells):
        for column in range(cells):
            block = sky[row * height // cells:(row + 1) * height // cells, column * width // cells:(column + 1) * width // cells]
            if block.size and block.mean() > 0.5:
                usable += 1
                filled += (row, column) in occupied
    return filled / usable if usable else 0.0


def _stats(points: list) -> dict:
    if not points:
        return {}
    array = np.array([point[2:] for point in points])
    return {"area": round(float(np.median(array[:, 1])), 1), "saturation": round(float(np.median(array[:, 2])), 3),
            "bright_share": round(float((array[:, 3] > 235).mean()), 3), "contrast": round(float(np.median(array[:, 0])), 1)}


def detect_stars(image: Image.Image) -> dict:
    picture = image.convert("RGB")
    picture.thumbnail((WORK_SIDE, WORK_SIDE), Image.Resampling.BOX)
    rgb = np.asarray(picture, dtype=np.float32)
    gray = rgb.mean(axis=2)
    height, width = gray.shape
    background = cv2.medianBlur(gray.astype(np.uint8), 31).astype(np.float32)
    dark = background < 70
    dark_share = float(dark.mean())
    empty = {"has_stars": False, "maybe": False, "count": 0, "density": 0.0, "dark_share": round(dark_share, 3), "sky_box": None, "points": []}
    if dark_share < 0.12:
        return empty
    smooth = cv2.GaussianBlur(background, (0, 0), 4)
    slope = np.hypot(cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3))
    dark &= slope < 6
    dark = _sky_region(dark)
    if dark.mean() < 0.1:
        return empty
    residual = gray - cv2.GaussianBlur(gray, (0, 0), 3)
    if float((np.abs(residual[dark]) < 0.25).mean()) > 0.5:
        return empty
    local = cv2.medianBlur(np.clip(np.abs(residual), 0, 255).astype(np.uint8), 15).astype(np.float32) * 1.4826 + 0.7
    peaks = (residual > np.maximum(10.0, 7 * local)) & dark
    dilated = cv2.dilate(gray, np.ones((3, 3), np.uint8))
    peaks &= gray >= dilated
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(cv2.dilate(peaks.astype(np.uint8), np.ones((3, 3), np.uint8)), 8)
    points = []
    for index in range(1, count):
        area = stats[index, cv2.CC_STAT_AREA]
        box_w, box_h = stats[index, cv2.CC_STAT_WIDTH], stats[index, cv2.CC_STAT_HEIGHT]
        if area > 40 or max(box_w, box_h) > 2.5 * min(box_w, box_h) + 2:
            continue
        x, y = centroids[index]
        cx, cy = int(x), int(y)
        r, g, b = rgb[cy, cx]
        saturation = (max(r, g, b) - min(r, g, b)) / (max(r, g, b) + 1)
        if saturation > 0.45:
            continue
        points.append((float(x), float(y), float(residual[cy, cx]), float(area), float(saturation), float(gray[cy, cx])))
    dark_megapixels = max(1e-6, dark.sum() / 1e6)
    density = len(points) / dark_megapixels
    spread = _spread(dark, points)
    has_stars = len(points) >= 300 and density >= 250 and spread >= 0.6
    maybe = not has_stars and len(points) >= 80 and spread >= 0.6
    box = None
    if points:
        xs = np.array([point[0] for point in points]) / width
        ys = np.array([point[1] for point in points]) / height
        box = [round(float(np.percentile(xs, 5)), 3), round(float(np.percentile(ys, 5)), 3),
               round(float(np.percentile(xs, 95)), 3), round(float(np.percentile(ys, 95)), 3)]
    brightest = sorted(points, key=lambda point: -point[2])[:60]
    return {
        "has_stars": bool(has_stars),
        "maybe": bool(maybe),
        "count": len(points),
        "density": round(float(density), 1),
        "spread": round(spread, 2),
        "dark_share": round(dark_share, 3),
        "sky_box": box,
        "points": [[round(point[0] / width, 4), round(point[1] / height, 4)] for point in brightest],
        "stats": _stats(points),
    }
