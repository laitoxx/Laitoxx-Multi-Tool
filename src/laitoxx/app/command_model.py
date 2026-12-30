from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Cancelled = Callable[[], bool]


class CommandError(ValueError):
    pass


@dataclass(frozen=True)
class Parameter:
    name: str
    description: str
    kind: str = "string"
    required: bool = False
    default: Any = None
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Command:
    name: str
    description: str
    parameters: tuple[Parameter, ...]
    run: Callable[[dict, Cancelled], dict]
    network: bool = True
    report_kind: str = ""
    brief: Callable[[dict], dict] | None = None

    def schema(self) -> dict:
        properties = {}
        for item in self.parameters:
            properties[item.name] = {"type": item.kind, "description": item.description}
            if item.choices:
                properties[item.name]["enum"] = list(item.choices)
            if item.default is not None:
                properties[item.name]["default"] = item.default
        required = [item.name for item in self.parameters if item.required]
        return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    def arguments(self, given: dict) -> dict:
        known = {item.name: item for item in self.parameters}
        if unknown := sorted(set(given) - set(known)):
            raise CommandError(f"Unknown parameters: {', '.join(unknown)}")
        values = {}
        types = {"string": str, "boolean": bool, "integer": int}
        for name, item in known.items():
            value = given.get(name)
            if value is None or value == "" and not item.required:
                value = item.default
            if value is None or isinstance(value, str) and item.required and not value.strip():
                if item.required:
                    raise CommandError(f"The parameter {name} is required")
            elif not isinstance(value, types[item.kind]) or item.kind == "integer" and isinstance(value, bool):
                raise CommandError(f"The parameter {name} must be of type {item.kind}")
            elif item.choices and value not in item.choices:
                raise CommandError(f"The parameter {name} must be one of: {', '.join(item.choices)}")
            values[name] = value
        return values
