from __future__ import annotations

import re
import string

from laitoxx.features.crypto.password_generator import _build_pool, _generate_one, password_generator_tool


def _passwords(output: str, length: int) -> list[str]:
    return re.findall(rf"^[ \t]+(\S{{{length}}})$", output, re.M)


def test_pool_combines_selected_sets():
    assert _build_pool(True, False, True, False, "", "") == string.ascii_uppercase + string.digits
    assert _build_pool(False, False, False, False, "", "") == ""


def test_custom_characters_are_deduplicated_and_filtered():
    assert _build_pool(True, True, True, True, "aabbcc", "b") == "ac"


def test_exclusions_apply_to_presets():
    pool = _build_pool(True, True, True, False, "", "O0lI1")
    assert not set("O0lI1") & set(pool)
    assert len(pool) == 62 - 5


def test_generate_one_uses_only_pool():
    value = _generate_one("xyz", 64)
    assert len(value) == 64
    assert set(value) <= set("xyz")


def test_tool_prints_requested_passwords(console):
    password_generator_tool({"length": 12, "count": 3, "custom_chars": "ab"})
    output = console()
    passwords = _passwords(output, 12)
    assert len(passwords) == 3
    assert all(set(value) <= {"a", "b"} for value in passwords)
    assert "3 password(s) generated." in output


def test_tool_clamps_count(console):
    password_generator_tool({"length": 4, "count": 500})
    assert "100 password(s) generated." in console()


def test_tool_rejects_empty_pool_and_length(console):
    password_generator_tool({"custom_chars": "ab", "exclude_chars": "ab"})
    assert "Character pool is empty" in console()
    password_generator_tool({"length": 0})
    assert "Length must be at least 1" in console()
