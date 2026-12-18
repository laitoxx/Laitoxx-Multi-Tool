from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from laitoxx.features.utilities.steganography import crypto
from laitoxx.features.utilities.steganography.api import create_config, decode_text, encode_text
from laitoxx.features.utilities.steganography.bit_codec import (
    _bits_array_to_bytes,
    _bytes_to_bits_array,
    _generate_pixel_indices,
    spread_header_pixels,
)
from laitoxx.features.utilities.steganography.models import (
    HEADER_SIZE,
    Channel,
    EncodingStrategy,
    StegConfig,
    StegHeader,
)
from laitoxx.features.utilities.steganography.payload_container import pack_method_payload, unpack_method_payload

MESSAGE = "Hello, \u043c\u0438\u0440! " * 3


@pytest.fixture
def cover():
    rng = np.random.default_rng(7)
    return Image.fromarray(rng.integers(0, 256, (64, 64, 4), dtype=np.uint8), "RGBA")


@pytest.mark.parametrize("strategy", ["sequential", "interleaved", "spread", "randomized"])
@pytest.mark.parametrize(("channels", "bits"), [("RGB", 1), ("RGBA", 2), ("B", 4)])
def test_text_round_trip(cover, strategy, channels, bits):
    config = create_config(channels=channels, bits=bits, strategy=strategy, seed=1234)
    stego = encode_text(cover, MESSAGE, config)
    assert stego.size == cover.size
    assert decode_text(stego, config) == MESSAGE


def test_default_config_is_detected_from_header(cover):
    stego = encode_text(cover, MESSAGE, create_config())
    assert decode_text(stego) == MESSAGE


def test_spread_layout_keeps_header_readable_before_payload_length_is_known():
    header_pixels = spread_header_pixels(create_config(channels="RGB", bits=1))
    assert header_pixels == 86
    full = _generate_pixel_indices(10_000, header_pixels + 50, EncodingStrategy.SPREAD, None, header_pixels)
    header_only = _generate_pixel_indices(10_000, header_pixels, EncodingStrategy.SPREAD, None, header_pixels)
    assert full[:header_pixels].tolist() == header_only.tolist() == list(range(header_pixels))
    assert len(set(full.tolist())) == len(full)
    assert full[-1] > 9_000


def test_spread_payload_is_detected_without_config(cover):
    stego = encode_text(cover, MESSAGE, create_config(strategy="spread"))
    assert decode_text(stego) == MESSAGE


def test_one_bit_embedding_changes_only_low_bits(cover):
    stego = encode_text(cover, MESSAGE, create_config(channels="RGB", bits=1, compress=False))
    before = np.asarray(cover.convert("RGBA"), dtype=np.int16)
    after = np.asarray(stego.convert("RGBA"), dtype=np.int16)
    assert np.abs(after - before).max() <= 1
    assert np.array_equal(after[..., 3], before[..., 3])


def test_payload_larger_than_capacity_is_rejected():
    tiny = Image.new("RGB", (4, 4))
    with pytest.raises(ValueError, match="too large"):
        encode_text(tiny, "x" * 64, create_config(compress=False))


def test_create_config_clamps_and_defaults():
    config = create_config(channels="unknown", bits=12, strategy="nope", bit_offset=-3)
    assert config.channels == [Channel.R, Channel.G, Channel.B]
    assert config.bits_per_channel == 8
    assert config.bit_offset == 0
    assert config.strategy is EncodingStrategy.INTERLEAVED


@pytest.mark.parametrize("strategy", list(EncodingStrategy))
def test_config_serialization_round_trip(strategy):
    config = StegConfig([Channel.G, Channel.A], 3, 2, False, strategy, 99)
    assert StegConfig.from_bytes(config.to_bytes()) == config


def test_header_round_trip_and_password_magic():
    header = StegHeader(config=StegConfig(seed=5), payload_length=10, original_length=20, crc32=0xDEADBEEF)
    plain = header.to_bytes()
    assert len(plain) == HEADER_SIZE
    assert StegHeader.from_bytes(plain) == header
    keyed = header.to_bytes("pw")
    assert StegHeader.from_bytes(keyed, "pw") == header
    with pytest.raises(ValueError, match="magic"):
        StegHeader.from_bytes(keyed, "other")
    with pytest.raises(ValueError, match="too short"):
        StegHeader.from_bytes(plain[:10])


@pytest.mark.parametrize("bits_per_unit", range(1, 9))
def test_bit_units_round_trip(bits_per_unit):
    data = bytes(range(256))
    units = _bytes_to_bits_array(data, bits_per_unit)
    assert units.max() < 2**bits_per_unit
    assert _bits_array_to_bytes(units, bits_per_unit, len(data) * 8) == data


@pytest.mark.parametrize("method", crypto.get_available_methods())
def test_encryption_round_trip(method):
    packed = crypto.encrypt(b"secret payload", "correct horse", method)
    assert packed != b"secret payload"
    assert crypto.decrypt(packed, "correct horse") == b"secret payload"


def test_authenticated_encryption_rejects_wrong_password():
    if "aes-gcm" not in crypto.get_available_methods():
        pytest.skip("cryptography is unavailable")
    from cryptography.exceptions import InvalidTag

    with pytest.raises(InvalidTag):
        crypto.decrypt(crypto.encrypt(b"data", "right", "aes-gcm"), "wrong")


def test_unknown_encryption_method():
    with pytest.raises(ValueError):
        crypto.encrypt(b"data", "pw", "rot13")


def test_method_envelope_round_trip():
    packed = pack_method_payload("dct", b"payload", encrypted=True)
    assert unpack_method_payload(packed, "DCT") == (b"payload", True)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data[:5], "too short"),
        (lambda data: b"XXXX" + data[4:], "No ST3GG"),
        (lambda data: data[:-1], "Incomplete"),
        (lambda data: data[:-1] + bytes([data[-1] ^ 1]), "checksum"),
    ],
)
def test_method_envelope_rejects_damage(mutate, message):
    with pytest.raises(ValueError, match=message):
        unpack_method_payload(mutate(pack_method_payload("lsb", b"payload")))


def test_method_envelope_rejects_other_method():
    with pytest.raises(ValueError, match="belongs to F5"):
        unpack_method_payload(pack_method_payload("f5", b"payload"), "dct")
