from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = re.compile(r"[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d\u2014]")
DIRECTIVE = re.compile(r"#\s*(?:!|.*coding[:=]|(?:ruff|fmt|isort|pylint|pyright|mypy|type|noqa|nosec|pragma)\s*:)", re.I)


def python_issues(path):
    text = path.read_text(encoding="utf-8")
    issues = []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT and not DIRECTIVE.match(token.string) and not re.match(r"#\s*I\s", token.string):
            issues.append(f"{path.relative_to(ROOT)}:{token.start[0]}: I require a first-person rationale or a tooling directive")
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node)
            if doc and not doc.startswith("I "):
                issues.append(f"{path.relative_to(ROOT)}:{getattr(node, 'lineno', 1)}: I require a first-person contract")
    if path.is_relative_to(ROOT / "src") and path.name != "vector_icons.py":
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and SYMBOLS.search(node.value):
                issues.append(f"{path.relative_to(ROOT)}:{node.lineno}: escaped display glyph or typographic dash")
    if SYMBOLS.search(text):
        issues.append(f"{path.relative_to(ROOT)}: display glyph or typographic dash in source")
    return issues


def main():
    paths = [
        *(ROOT / "src").rglob("*.py"),
        *(ROOT / "scripts").rglob("*.py"),
        *(ROOT / "tests").rglob("*.py"),
        *ROOT.glob("*.py"),
        *ROOT.glob("*.pyw"),
    ]
    # I exclude generated protocol bindings and third-party license text from editorial changes.
    failures = [issue for path in paths if not path.name.endswith("_pb2.py") for issue in python_issues(path)]
    for path in (ROOT / "src/laitoxx/core/translations").glob("*.json"):
        for key, value in json.loads(path.read_text(encoding="utf-8")).items():
            if isinstance(value, str) and SYMBOLS.search(value):
                failures.append(f"{path.relative_to(ROOT)}:{key}: emoji or typographic dash in display text")
    for path in (ROOT / "lua_plugins").glob("*.lua"):
        text = path.read_text(encoding="utf-8")
        if SYMBOLS.search(text):
            failures.append(f"{path.relative_to(ROOT)}: emoji or typographic dash")
        for index, line in enumerate(text.splitlines(), 1):
            if re.match(r"\s*--", line) and not re.match(r"\s*-- I\s", line):
                failures.append(f"{path.relative_to(ROOT)}:{index}: comment without a first-person rationale")
    if failures:
        print("\n".join(failures))
        return 1
    print(f"Source style passed ({len(paths)} Python sources; display catalogs and bundled plugins)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
