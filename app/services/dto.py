from __future__ import annotations

import json
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from app.core.enums import DtoFormat


def parse_dto_content(raw_content: str, dto_format: DtoFormat) -> Any:
    if dto_format == DtoFormat.JSON:
        return json.loads(raw_content)
    if dto_format == DtoFormat.YAML:
        return yaml.safe_load(raw_content)
    raise ValueError(f"Unsupported DTO format: {dto_format}")


def infer_strict_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        properties = {key: infer_strict_schema(item) for key, item in value.items()}
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties.keys()),
            "additionalProperties": False,
        }
    if isinstance(value, list):
        if not value:
            return {"type": "array", "items": {}}
        return {"type": "array", "items": infer_strict_schema(value[0])}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int) and not isinstance(value, bool):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if value is None:
        return {"type": "null"}
    return {"type": "string"}


def validate_payload(schema: dict[str, Any], payload: Any) -> list[dict[str, Any]]:
    validator = Draft202012Validator(schema)
    mismatches: list[dict[str, Any]] = []

    for error in sorted(validator.iter_errors(payload), key=lambda item: list(item.path)):
        path = "$"
        if error.path:
            path = "$." + ".".join(str(part) for part in error.path)
        mismatches.append(
            {
                "path": path,
                "message": error.message,
                "validator": error.validator,
            }
        )
    return mismatches
