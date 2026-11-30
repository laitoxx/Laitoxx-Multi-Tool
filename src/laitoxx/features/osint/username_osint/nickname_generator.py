from __future__ import annotations

import re

from .nickname_anarchy import AnarchyVariantsMixin
from .nickname_discovery import NicknameDiscoveryMixin
from .nickname_edits import NicknameEditMixin
from .nickname_names import NameVariantsMixin
from .nickname_phonetics import PhoneticVariantsMixin


class NicknameGenerator(
    NicknameEditMixin, AnarchyVariantsMixin, NameVariantsMixin, PhoneticVariantsMixin, NicknameDiscoveryMixin
):


    LEET_MAP: dict[str, list[str]] = {
        "a": ["4", "@"],
        "b": ["8"],
        "e": ["3"],
        "g": ["9", "6"],
        "i": ["1", "!"],
        "l": ["1", "|"],
        "o": ["0"],
        "s": ["5", "$"],
        "t": ["7", "+"],
        "z": ["2"],
    }

    HOMOGLYPH_MAP: dict[str, list[str]] = {

        "a": ["\u0430"],
        "c": ["\u0441"],
        "e": ["\u0435"],
        "o": ["\u043e"],
        "p": ["\u0440"],
        "x": ["\u0445"],
        "y": ["\u0443"],
        "H": ["\u041d"],
        "M": ["\u041c"],
        "T": ["\u0422"],
        "B": ["\u0412"],
        "K": ["\u041a"],
    }

    COMMON_PREFIXES = [
        "the",
        "real",
        "official",
        "its",
        "im",
        "i_am",
        "iam",
        "x",
        "xx",
        "mr",
        "ms",
        "dr",
        "not",
        "true",
        "just",
        "hey",
        "dark",
        "cool",
        "pro",
        "neo",
        "cyber",
    ]

    COMMON_SUFFIXES = [
        "official",
        "real",
        "hd",
        "tv",
        "yt",
        "gaming",
        "dev",
        "pro",
        "master",
        "boss",
        "king",
        "queen",
        "xo",
        "xx",
        "x",
        "777",
        "666",
        "228",
        "1337",
        "01",
        "69",
        "420",
        "007",
    ]

    SEPARATORS = ["", ".", "-", "_"]

    COMMON_NUMBERS = [
        "0",
        "1",
        "2",
        "3",
        "5",
        "7",
        "11",
        "13",
        "23",
        "42",
        "69",
        "77",
        "88",
        "99",
        "100",
        "101",
        "123",
        "228",
        "313",
        "321",
        "333",
        "404",
        "420",
        "666",
        "777",
        "1337",
    ]

    BIRTH_YEARS = [str(y) for y in range(1985, 2010)]
    BIRTH_YEARS_SHORT = [str(y)[2:] for y in range(1985, 2010)]

    def __init__(self, username: str, max_variants: int = 500):
        self.username = username.strip()
        self.max_variants = max_variants


    def leetspeak_variants(self) -> list[str]:

        results = set()
        lower = self.username.lower()
        for i, ch in enumerate(lower):
            for sub in self.LEET_MAP.get(ch, []):
                variant = lower[:i] + sub + lower[i + 1 :]
                results.add(variant)

        full_leet = lower
        for ch, subs in self.LEET_MAP.items():
            full_leet = full_leet.replace(ch, subs[0])
        if full_leet != lower:
            results.add(full_leet)
        return list(results)


    def homoglyph_variants(self) -> list[str]:

        results = set()
        for i, ch in enumerate(self.username):
            for sub in self.HOMOGLYPH_MAP.get(ch, []):
                variant = self.username[:i] + sub + self.username[i + 1 :]
                results.add(variant)
        return list(results)


    def prefix_suffix_variants(self) -> list[str]:
        results = set()
        base = self.username.lower()
        for sep in self.SEPARATORS:
            for pfx in self.COMMON_PREFIXES:
                results.add(pfx + sep + base)
            for sfx in self.COMMON_SUFFIXES:
                results.add(base + sep + sfx)
        return list(results)


    def separator_variants(self) -> list[str]:

        results = set()

        parts = re.split(r"[._\-]", self.username)
        if len(parts) > 1:
            for sep in self.SEPARATORS:
                results.add(sep.join(parts))

        parts_camel = re.sub(r"([a-z])([A-Z])", r"\1_\2", self.username).lower().split("_")
        if len(parts_camel) > 1:
            for sep in self.SEPARATORS:
                results.add(sep.join(parts_camel))

        parts_num = re.split(r"(\d+)", self.username)
        if len(parts_num) > 1:
            for sep in self.SEPARATORS:
                results.add(sep.join(p for p in parts_num if p))
        results.discard(self.username)
        return list(results)


    def numeric_variants(self) -> list[str]:

        results = set()
        base = self.username.lower()

        base_no_num = re.sub(r"\d+$", "", base)
        trailing_num = re.search(r"(\d+)$", base)

        for num in self.COMMON_NUMBERS + self.BIRTH_YEARS_SHORT + self.BIRTH_YEARS:
            results.add(base_no_num + num)
            results.add(num + base_no_num)


        if trailing_num:
            existing = trailing_num.group(1)
            for num in self.COMMON_NUMBERS:
                if num != existing:
                    results.add(base_no_num + num)

        results.discard(self.username.lower())
        return list(results)
