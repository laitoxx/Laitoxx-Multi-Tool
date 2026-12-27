from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .magic_language import file_type, language, readable, structured
from .magic_steps import CERTAIN, next_steps

MAX_INPUT = 200_000
MAX_DEPTH = 6
MAX_STATES = 150

LABELS = {
    "binary": "Binary", "hex": "Hex", "char_codes": "Character codes", "jwt": "JWT", "base64": "Base64", "base32": "Base32",
    "ascii85": "Ascii85", "base45": "Base45", "url": "URL encoding", "html": "HTML escape", "unicode_escape": "Unicode escape",
    "quoted_printable": "Quoted-printable", "punycode": "Punycode", "morse": "Morse code", "braille": "Braille", "caesar": "Caesar",
    "atbash": "Atbash", "rot47": "ROT47", "reverse": "Reverse", "keyboard": "Keyboard layout", "charset": "Wrong character set",
    "gzip": "gzip", "zlib": "zlib", "bzip2": "bzip2", "xz": "xz", "utf16": "UTF-16", "xor": "XOR",
}


@dataclass(frozen=True, slots=True)
class DecodedChain:
    steps: tuple[tuple[str, str], ...]
    text: str
    score: float
    file_type: str = ""
    size: int = 0

    @property
    def level(self) -> str:
        return "high" if self.score >= 0.75 else "medium" if self.score >= 0.5 else "low"


def step_name(step: tuple[str, str], labels: dict[str, str] | None = None) -> str:
    name, detail = step
    label = (labels or LABELS).get(name, LABELS[name])
    return f"{label} ({detail})" if detail else label


def _rate(text: str, proof: float, depth: int) -> float:
    meaning = 1.0 if structured(text) else language(text)
    return round(0.5 * min(1.0, proof / CERTAIN) + 0.5 * meaning - 0.01 * depth, 3)


def find_chains(text: str, limit: int = 6) -> list[DecodedChain]:
    # I search breadth-first, therefore the shortest chain for the same output is kept.
    if len(text) > MAX_INPUT:
        raise ValueError(f"The text is longer than {MAX_INPUT} characters")
    start = text.strip().encode("utf-8", "replace")
    queue = deque([(start, (), CERTAIN)])
    seen = {start}
    found: list[DecodedChain] = []
    while queue:
        data, steps, proof = queue.popleft()
        if len(steps) >= MAX_DEPTH:
            continue
        for name, detail, output, evidence in next_steps(data):
            if not output or output in seen or len(seen) >= MAX_STATES:
                continue
            seen.add(output)
            chain = (*steps, (name, detail))
            decoded = readable(output)
            # I do not weaken a chain by a binary intermediate result: the next step has to prove it.
            weight = min(proof, evidence) if decoded is not None else proof
            if decoded is not None:
                if weight < 5:
                    continue
                found.append(DecodedChain(chain, decoded, _rate(decoded, weight, len(chain)), size=len(output)))
            elif kind := file_type(output):
                found.append(DecodedChain(chain, "", 0.9, kind, len(output)))
                continue
            queue.append((output, chain, weight))
    # I hide weak intermediate results that a longer chain has already explained.
    found = [
        item for item in found
        if item.score >= 0.5 or not any(other.score > item.score and other.steps[: len(item.steps)] == item.steps for other in found)
    ]
    found.sort(key=lambda item: (-item.score, len(item.steps)))
    return found[:limit]


def describe(text: str) -> str:
    chains = find_chains(text)
    if not chains:
        return "No decoding was found. The text may be plain or protected with a key."
    blocks = []
    for number, chain in enumerate(chains, 1):
        output = chain.text or f"{chain.file_type} file, {chain.size} bytes"
        blocks.append(f"[{number}] {' > '.join(step_name(step) for step in chain.steps)} ({chain.level})\n{output}")
    return "\n\n".join(blocks)
