from __future__ import annotations

import math
from typing import Any

import numpy as np
from PIL import Image

from .models import HEADER_SIZE, EncodingStrategy, StegConfig


def _create_bit_mask(bits: int, offset: int = 0) -> int:

    return ((1 << bits) - 1) << offset


def _bytes_to_bits_array(data: bytes, bits_per_unit: int = 1) -> np.ndarray:


    byte_array = np.frombuffer(data, dtype=np.uint8)

    bits = np.unpackbits(byte_array)


    if bits_per_unit == 1:
        return bits


    pad_len = (bits_per_unit - len(bits) % bits_per_unit) % bits_per_unit
    if pad_len:
        bits = np.concatenate([bits, np.zeros(pad_len, dtype=np.uint8)])


    bits = bits.reshape(-1, bits_per_unit)

    multipliers = 2 ** np.arange(bits_per_unit - 1, -1, -1, dtype=np.uint8)
    return np.sum(bits * multipliers, axis=1).astype(np.uint8)


def _bits_array_to_bytes(bits: np.ndarray, bits_per_unit: int = 1, total_bits: int = None) -> bytes:

    if bits_per_unit == 1:
        bit_array = bits
    else:

        bit_array = np.zeros(len(bits) * bits_per_unit, dtype=np.uint8)
        for i in range(bits_per_unit):
            shift = bits_per_unit - 1 - i
            bit_array[i::bits_per_unit] = (bits >> shift) & 1


    if total_bits is not None:
        bit_array = bit_array[:total_bits]


    pad_len = (8 - len(bit_array) % 8) % 8
    if pad_len:
        bit_array = np.concatenate([bit_array, np.zeros(pad_len, dtype=np.uint8)])


    return np.packbits(bit_array).tobytes()


def spread_header_pixels(config: StegConfig) -> int:
    header_units = -(-HEADER_SIZE * 8 // config.bits_per_channel)
    return -(-header_units // len(config.channels))


def _generate_pixel_indices(
    num_pixels: int, num_needed: int, strategy: EncodingStrategy, seed: int | None = None, header_pixels: int = 0
) -> np.ndarray:

    if num_needed > num_pixels:
        raise ValueError(f"Not enough pixels: need {num_needed}, have {num_pixels}")

    if strategy == EncodingStrategy.SEQUENTIAL or strategy == EncodingStrategy.INTERLEAVED:

        return np.arange(num_needed, dtype=np.uint32)

    elif strategy == EncodingStrategy.SPREAD:
        # I keep the header contiguous so a decoder can read it before it knows how far the payload is spread.
        head = min(header_pixels, num_needed)
        indices = np.arange(num_needed, dtype=np.uint32)
        tail = num_needed - head
        if tail:
            step = (num_pixels - head) / tail
            indices[head:] = head + np.floor(np.arange(tail) * step).astype(np.uint32)
        return indices

    elif strategy == EncodingStrategy.RANDOMIZED:


        rng = np.random.default_rng(seed or 42)
        start = int(rng.integers(0, num_pixels))
        step = int(rng.integers(1, num_pixels))
        while math.gcd(step, num_pixels) != 1:
            step = 1 if step + 1 >= num_pixels else step + 1
        offsets = np.arange(num_needed, dtype=np.uint64)
        return ((start + offsets * step) % num_pixels).astype(np.uint32)

    return np.arange(num_needed, dtype=np.uint32)


def calculate_capacity(image: Image.Image, config: StegConfig) -> dict[str, Any]:

    width, height = image.size
    total_pixels = width * height

    bits_per_pixel = config.bits_per_pixel
    total_bits = total_pixels * bits_per_pixel
    total_bytes = total_bits // 8


    header_bits = HEADER_SIZE * 8
    usable_bits = total_bits - header_bits
    usable_bytes = usable_bits // 8

    return {
        "dimensions": (width, height),
        "pixels": total_pixels,
        "bits_total": total_bits,
        "bytes_total": total_bytes,
        "header_bytes": HEADER_SIZE,
        "usable_bits": usable_bits,
        "usable_bytes": max(0, usable_bytes),
        "human": _human_readable_size(max(0, usable_bytes)),
        "config": {
            "channels": [c.name for c in config.channels],
            "bits_per_channel": config.bits_per_channel,
            "bits_per_pixel": bits_per_pixel,
            "strategy": config.strategy.value,
        },
    }


def _human_readable_size(size_bytes: int) -> str:

    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} TB"
