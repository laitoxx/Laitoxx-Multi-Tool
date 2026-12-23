from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import random
import tempfile
from pathlib import Path
from unittest.mock import patch

from laitoxx.features.crypto.hash_tools import rainbow_table_generator as rainbow
from laitoxx.features.osint.contact_lookup import parsing
from laitoxx.features.osint.contact_lookup.catalog import PHONE_SOURCES
from laitoxx.features.osint.contact_lookup.models import Page
from laitoxx.features.osint.contact_lookup.parsers import parse_page
from laitoxx.features.utilities.text_cipher_engine import ciphers
from laitoxx.shared.graph import relationship_suggestions as correlations
from laitoxx.shared.graph.model import Graph, Node


def reference_caesar(text, shift):
    output = []
    for char in text:
        if "A" <= char <= "Z":
            output.append(chr((ord(char) - 65 + shift) % 26 + 65))
        elif "a" <= char <= "z":
            output.append(chr((ord(char) - 97 + shift) % 26 + 97))
        else:
            output.append(char)
    return "".join(output)


def reference_rail(action, text, rails):
    if rails < 2 or rails >= max(2, len(text)):
        return text
    pattern = list(range(rails)) + list(range(rails - 2, 0, -1))
    indices = [pattern[index % len(pattern)] for index in range(len(text))]
    if action == "encode":
        return "".join(text[index] for rail in range(rails) for index, value in enumerate(indices) if value == rail)
    counts = [indices.count(rail) for rail in range(rails)]
    buckets, offset = [], 0
    for count in counts:
        buckets.append(list(text[offset:offset + count]))
        offset += count
    return "".join(buckets[rail].pop(0) for rail in indices)


def cipher_equivalence():
    randomizer = random.Random(77)
    alphabet = "AZaz09 \n\t" + "Привет界" + chr(0x1F642)
    for size in (0, 1, 2, 17, 101, 1200):
        text = "".join(randomizer.choices(alphabet, k=size))
        for shift in (-131, -26, -1, 0, 13, 27, 262):
            assert ciphers.caesar(text, shift) == reference_caesar(text, shift)
        rot18 = "".join(chr((ord(c) - 48 + 5) % 10 + 48) if c.isascii() and c.isdigit() else reference_caesar(c, 13) for c in text)
        assert ciphers.rot18(text) == rot18
        assert ciphers.rot47(text) == "".join(chr(33 + (ord(c) - 33 + 47) % 94) if 33 <= ord(c) <= 126 else c for c in text)
        assert ciphers.atbash(text) == "".join(chr(155 - ord(c)) if "A" <= c <= "Z" else chr(219 - ord(c)) if "a" <= c <= "z" else c for c in text)
        for rails in (-1, 1, 2, 3, 9, size, size + 1):
            for action in ("encode", "decode"):
                assert ciphers.rail_fence(action, text, {"rails": rails}) == reference_rail(action, text, rails)
    print("PASS native substitutions and linear rail-fence preserve Unicode and boundary behavior")


def rainbow_equivalence():
    for algorithm in ("md5", "sha1", "sha256", "sha512", "sha3_256"):
        for salt in (None, "salt", "солЬ"):
            for value in ("", "abc", "Пример"):
                digest = hashlib.new(algorithm, (value + (salt or "")).encode()).digest()
                assert rainbow.hash_function(value, algorithm, salt) == digest.hex()
                assert rainbow.reduce_function(digest.hex(), "ab1Ж", 13, 19) == rainbow._reduce_digest(digest, "ab1Ж", 13, 19)
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory) / "table.csv"
            assert rainbow.generate_rainbow_table("abЖ12", algorithm, 15, 8, 5, path)
            rows = list(csv.reader(path.open()))[1:]
            for i, (start, end) in enumerate(rows):
                charset = "abЖ12"
                seed = hashlib.sha256(f"seed_{i}_{charset}".encode()).digest()
                expected = "".join(charset[seed[j % len(seed)] % len(charset)] for j in range(5))
                assert start == expected
                for step in range(15):
                    value = hashlib.new(algorithm, expected.encode()).digest()
                    mixer = hashlib.sha256(value + step.to_bytes(4, "big")).digest()
                    expected = "".join(charset[mixer[j % 32] % len(charset)] for j in range(5))
                assert end == expected
    with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
        path = Path(directory) / "table.csv"
        for length, count in ((0, 3), (3, 0), (-1, 2)):
            assert rainbow.generate_rainbow_table("ab", "invalid", length, count, 4, path)
            rows = list(csv.reader(path.open()))[1:]
            assert len(rows) == count and all(start == end for start, end in rows)
        with patch.object(rainbow.secrets, "token_hex", return_value="fixed123"):
            assert rainbow.generate_rainbow_table("ab12", "sha256", 10, 2, 5, path, True)
        rows = list(csv.reader(path.open()))
        assert rows[:2] == [["salt", "start_plaintext", "end_plaintext"], ["fixed123", "", ""]]
        for start, end in rows[2:]:
            value = start
            for step in range(10):
                value = rainbow.reduce_function(hashlib.sha256((value + "fixed123").encode()).hexdigest(), "ab12", 5, step)
            assert value == end
    print("PASS raw-digest hash chains reproduce CSV endpoints, salt and empty chains")


def one_html_parse():
    source = next(s for s in PHONE_SOURCES if s.id == "spravkaru")
    url = "https://en.spravkaru.net/mobile/999/0000000/"
    text = '<h1>+79990000000</h1><ul id="mobile_phone_params"><li>Регион: Test region</li><li>Оператор: Test carrier</li></ul>'
    with patch.object(parsing, "soup_for", wraps=parsing.soup_for) as create:
        result = parse_page(source, "+79990000000", url, Page(url, 200, text))
    assert result.status == "found" and create.call_count == 1
    assert result.information == ["Регион: Test region", "Оператор: Test carrier"]
    print("PASS one HTML tree serves challenge, schema and provider parsing")


def ip_request_reuse():
    from laitoxx.features.network import ip_exposure, ip_info

    class Response:
        def json(self):
            return {"ports": [443], "hostnames": [], "cpes": []}

    names = ("_layer_geo", "_layer_ipapi", "_layer_rdns", "_layer_asn", "_layer_certs", "_layer_passive_dns", "_layer_reputation", "_layer_http_banner", "_layer_subnet_hint", "_layer_globalping")
    with contextlib.ExitStack() as stack:
        for name in names:
            stack.enter_context(patch.object(ip_info, name, return_value={}))
        stack.enter_context(patch.object(ip_info.socket, "gethostbyname", return_value="8.8.8.8"))
        request = stack.enter_context(patch.object(ip_info, "_safe_get", return_value=(Response(), None)))
        unwanted = stack.enter_context(patch.object(ip_exposure, "_safe_get", side_effect=AssertionError("duplicate request")))
        stack.enter_context(patch.object(ip_exposure, "_api_key", return_value=""))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        ip_info.get_ip({"ip": "8.8.8.8"})
        assert request.call_count == 1 and unwanted.call_count == 0
    print("PASS IP overview reuses the InternetDB response instead of a second HTTP request")


def correlation_cache():
    graph = Graph()
    graph.nodes = [Node.from_type(f"user{i}@example.org", "Email") for i in range(80)]
    graph.nodes.append(Node.from_type("example.org", "Domain"))
    with patch.object(correlations, "_domain", wraps=correlations._domain) as domain, patch.object(correlations, "_identifier", wraps=correlations._identifier) as identifier:
        suggestions = correlations.suggest_relationships(graph)
    assert len(suggestions) == 80 and all(row.label == "uses domain" for row in suggestions)
    assert domain.call_count == 1 and identifier.call_count == 80
    assert len(correlations.suggest_relationships(graph, limit=7)) == 7
    print("PASS correlation normalization runs once per node and preserves suggestions and caps")


def main():
    cipher_equivalence()
    rainbow_equivalence()
    one_html_parse()
    ip_request_reuse()
    correlation_cache()
    print(json.dumps({"logical": ["rail-fence traversal", "HTML parse reuse", "IP request reuse", "correlation normalization"],
                      "programmatic": ["str.translate", "raw hashlib digest and state copy"]}))


if __name__ == "__main__":
    main()
