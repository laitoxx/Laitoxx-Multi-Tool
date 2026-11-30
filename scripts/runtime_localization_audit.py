import ast
import json
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def placeholders(text):
    return sorted(field for _, field, _, _ in string.Formatter().parse(text) if field is not None)


def leaves(catalog, prefix=""):
    output = {}
    for key, value in catalog.items():
        key = prefix + key
        if isinstance(value, dict):
            output.update(leaves(value, key + "."))
        else:
            output[key] = value
    return output


def main():
    catalogs = {lang: json.loads((ROOT / f"src/laitoxx/core/translations/{lang}.json").read_text()) for lang in ("en", "ru", "uk", "tr")}
    keys = set(catalogs["en"])
    catalogs = {lang: leaves(catalog) for lang, catalog in catalogs.items()}
    leaf_keys = set(catalogs["en"])
    errors = []
    for lang, catalog in catalogs.items():
        if set(catalog) != leaf_keys:
            errors.append(f"{lang}: missing/extra keys {leaf_keys ^ set(catalog)}")
        for key, value in catalog.items():
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{lang}:{key}: empty translation")
                continue
            if key in catalogs["en"] and placeholders(value) != placeholders(catalogs["en"][key]):
                errors.append(f"{lang}:{key}: mismatched format fields")
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call) or not node.args or not isinstance(node.args[0], ast.Constant):
                continue
            function = node.func
            attribute = isinstance(function, ast.Attribute)
            owner = ast.unparse(function.value) if attribute else ""
            lookup = attribute and function.attr == "get" and owner in {"translator", "self.translator", "default_translator"}
            lookup = lookup or (isinstance(function, ast.Name) and function.id == "_t") or (attribute and function.attr == "_t")
            if lookup and isinstance(node.args[0].value, str) and node.args[0].value not in keys:
                errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: absent key {node.args[0].value}")
    if errors:
        print("\n".join(sorted(set(errors))))
        return 1
    print(f"PASS {len(keys)} translation keys across en/ru/uk/tr, format fields and static GUI lookups")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
