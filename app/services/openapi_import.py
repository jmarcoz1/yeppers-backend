from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

import yaml

from app.services.dto import infer_strict_schema

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "options", "head", "trace")


@dataclass(slots=True)
class OpenApiOperation:
    method: str
    path: str
    dto: Any
    schema: dict[str, Any]
    warnings: list[str]
    tags: list[str]
    summary: str | None
    description: str | None
    operation_id: str | None


@dataclass(slots=True)
class ParseResult:
    operations: list[OpenApiOperation]
    warnings: list[str]
    tag_descriptions: dict[str, str]


class LocalRefResolver:
    def __init__(self, document: dict[str, Any]) -> None:
        self.document = document

    def resolve_schema(
        self,
        raw_schema: Any,
        *,
        seen_refs: frozenset[str],
        warnings: list[str],
        context: str,
    ) -> dict[str, Any]:
        if not isinstance(raw_schema, dict):
            warnings.append(f"{context}: schema is not an object")
            return {}

        ref = raw_schema.get("$ref")
        if not ref:
            return deepcopy(raw_schema)

        if not isinstance(ref, str):
            warnings.append(f"{context}: unsupported non-string $ref")
            return {}

        resolved = self._resolve_ref(
            ref,
            seen_refs=seen_refs,
            warnings=warnings,
            context=context,
        )
        overlays = {key: deepcopy(value) for key, value in raw_schema.items() if key != "$ref"}
        merged = deepcopy(resolved)
        merged.update(overlays)
        return merged

    def _resolve_ref(
        self,
        ref: str,
        *,
        seen_refs: frozenset[str],
        warnings: list[str],
        context: str,
    ) -> dict[str, Any]:
        if not ref.startswith("#/"):
            warnings.append(f"{context}: external refs are not supported ({ref})")
            return {}

        if ref in seen_refs:
            warnings.append(f"{context}: cyclic ref detected ({ref})")
            return {}

        current: Any = self.document
        for token in ref[2:].split("/"):
            key = token.replace("~1", "/").replace("~0", "~")
            if not isinstance(current, dict) or key not in current:
                warnings.append(f"{context}: unresolved ref ({ref})")
                return {}
            current = current[key]

        return self.resolve_schema(
            current,
            seen_refs=seen_refs | {ref},
            warnings=warnings,
            context=context,
        )


def normalize_endpoint_path(raw_path: str) -> str:
    normalized = raw_path.strip()
    if not normalized:
        return "/"
    if not normalized.startswith("/"):
        normalized = f"/{normalized}"
    if len(normalized) > 1:
        normalized = normalized.rstrip("/")
    return normalized or "/"


def parse_openapi_operations(document_raw: str) -> ParseResult:
    if not document_raw.strip():
        raise ValueError("OpenAPI document is empty")

    parsed = _load_document(document_raw)
    spec_kind = _detect_spec_kind(parsed)
    paths = parsed.get("paths")
    if not isinstance(paths, dict) or not paths:
        raise ValueError("OpenAPI document must include a non-empty 'paths' object")

    resolver = LocalRefResolver(parsed)
    warnings: list[str] = []
    operations: list[OpenApiOperation] = []

    for raw_path, raw_path_item in paths.items():
        if not isinstance(raw_path, str):
            warnings.append("Skipped a path entry with a non-string key")
            continue

        path = normalize_endpoint_path(raw_path)
        if not isinstance(raw_path_item, dict):
            warnings.append(f"{path}: path item must be an object")
            continue

        for method in HTTP_METHODS:
            raw_operation = raw_path_item.get(method)
            if raw_operation is None:
                continue
            if not isinstance(raw_operation, dict):
                warnings.append(f"{method.upper()} {path}: operation must be an object")
                continue

            context = f"{method.upper()} {path}"
            operation_warnings: list[str] = []
            raw_schema = _extract_response_schema(
                raw_operation,
                spec_kind=spec_kind,
                resolver=resolver,
                warnings=operation_warnings,
                context=context,
            )

            if raw_schema is None:
                operation_warnings.append(f"{context}: no response schema found; imported with empty DTO")
                dto: Any = {}
            else:
                dto = _schema_to_example(
                    raw_schema,
                    resolver=resolver,
                    warnings=operation_warnings,
                    context=context,
                    seen_refs=frozenset(),
                )

            tags = _extract_tags(raw_operation)
            summary = _extract_string_field(raw_operation, "summary")
            description = _extract_string_field(raw_operation, "description")
            operation_id = _extract_string_field(raw_operation, "operationId")

            schema = infer_strict_schema(dto)
            operations.append(
                OpenApiOperation(
                    method=method.upper(),
                    path=path,
                    dto=dto,
                    schema=schema,
                    warnings=operation_warnings,
                    tags=tags,
                    summary=summary,
                    description=description,
                    operation_id=operation_id,
                )
            )
            warnings.extend(operation_warnings)

    if not operations:
        raise ValueError("No importable operations were found in the OpenAPI document")

    tag_descriptions = _extract_tag_descriptions(parsed)

    return ParseResult(
        operations=operations,
        warnings=warnings,
        tag_descriptions=tag_descriptions,
    )


def _load_document(document_raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(document_raw)
    except json.JSONDecodeError:
        try:
            parsed = yaml.safe_load(document_raw)
        except yaml.YAMLError as exc:
            raise ValueError("Document is not valid JSON or YAML") from exc

    if not isinstance(parsed, dict):
        raise ValueError("OpenAPI document must be a JSON/YAML object")

    return parsed


def _detect_spec_kind(document: dict[str, Any]) -> str:
    openapi_version = document.get("openapi")
    if isinstance(openapi_version, str) and openapi_version:
        if not openapi_version.startswith("3"):
            raise ValueError(f"Unsupported OpenAPI version: {openapi_version}")
        return "openapi3"

    swagger_version = document.get("swagger")
    if isinstance(swagger_version, str) and swagger_version:
        if not swagger_version.startswith("2"):
            raise ValueError(f"Unsupported Swagger version: {swagger_version}")
        return "swagger2"

    raise ValueError("Document must declare either openapi (3.x) or swagger (2.x)")


def _extract_response_schema(
    raw_operation: dict[str, Any],
    *,
    spec_kind: str,
    resolver: LocalRefResolver,
    warnings: list[str],
    context: str,
) -> dict[str, Any] | None:
    raw_responses = raw_operation.get("responses")
    if not isinstance(raw_responses, dict) or not raw_responses:
        warnings.append(f"{context}: missing responses object")
        return None

    selected_response = _select_response(raw_responses)
    if selected_response is None:
        warnings.append(f"{context}: could not pick a response entry")
        return None

    response_key, raw_response = selected_response
    if not isinstance(raw_response, dict):
        warnings.append(f"{context}: response {response_key} is not an object")
        return None

    resolved_response = resolver.resolve_schema(
        raw_response,
        seen_refs=frozenset(),
        warnings=warnings,
        context=f"{context} response {response_key}",
    )

    if spec_kind == "openapi3":
        return _extract_openapi3_schema(
            resolved_response,
            warnings=warnings,
            context=f"{context} response {response_key}",
        )

    raw_schema = resolved_response.get("schema")
    if raw_schema is None:
        warnings.append(f"{context}: response {response_key} has no schema")
        return None

    return resolver.resolve_schema(
        raw_schema,
        seen_refs=frozenset(),
        warnings=warnings,
        context=f"{context} response {response_key} schema",
    )


def _extract_openapi3_schema(
    response: dict[str, Any],
    *,
    warnings: list[str],
    context: str,
) -> dict[str, Any] | None:
    raw_content = response.get("content")
    if not isinstance(raw_content, dict) or not raw_content:
        warnings.append(f"{context}: no response content")
        return None

    media_type, media_payload = _select_media_type(raw_content)
    if media_type is None or not isinstance(media_payload, dict):
        warnings.append(f"{context}: no readable media type in response content")
        return None

    raw_schema = media_payload.get("schema")
    if not isinstance(raw_schema, dict):
        warnings.append(f"{context}: media type {media_type} has no schema")
        return None

    return raw_schema


def _select_response(raw_responses: dict[str, Any]) -> tuple[str, Any] | None:
    if "200" in raw_responses:
        return "200", raw_responses["200"]

    numeric_2xx = sorted(
        key
        for key in raw_responses
        if isinstance(key, str) and len(key) == 3 and key.isdigit() and key.startswith("2")
    )
    if numeric_2xx:
        key = numeric_2xx[0]
        return key, raw_responses[key]

    if "default" in raw_responses:
        return "default", raw_responses["default"]

    for key, value in raw_responses.items():
        return str(key), value
    return None


def _select_media_type(content: dict[str, Any]) -> tuple[str | None, Any]:
    if "application/json" in content:
        return "application/json", content["application/json"]

    for media_type, payload in content.items():
        lowered = media_type.lower()
        if lowered.endswith("+json") or "json" in lowered:
            return media_type, payload

    for media_type, payload in content.items():
        return media_type, payload

    return None, None


def _extract_tags(raw_operation: dict[str, Any]) -> list[str]:
    raw_tags = raw_operation.get("tags")
    if not isinstance(raw_tags, list):
        return []
    return [str(tag) for tag in raw_tags if isinstance(tag, str)]


def _extract_string_field(raw_operation: dict[str, Any], field: str) -> str | None:
    value = raw_operation.get(field)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _extract_tag_descriptions(document: dict[str, Any]) -> dict[str, str]:
    raw_tags = document.get("tags")
    if not isinstance(raw_tags, list):
        return {}
    result: dict[str, str] = {}
    for tag_entry in raw_tags:
        if not isinstance(tag_entry, dict):
            continue
        name = tag_entry.get("name")
        desc = tag_entry.get("description")
        if isinstance(name, str) and isinstance(desc, str):
            result[name] = desc
    return result


def _schema_to_example(
    schema: dict[str, Any],
    *,
    resolver: LocalRefResolver,
    warnings: list[str],
    context: str,
    seen_refs: frozenset[str],
) -> Any:
    resolved_schema = resolver.resolve_schema(
        schema,
        seen_refs=seen_refs,
        warnings=warnings,
        context=context,
    )

    if "example" in resolved_schema:
        return deepcopy(resolved_schema["example"])

    if "default" in resolved_schema:
        return deepcopy(resolved_schema["default"])

    enum_values = resolved_schema.get("enum")
    if isinstance(enum_values, list) and enum_values:
        return deepcopy(enum_values[0])

    if "const" in resolved_schema:
        return deepcopy(resolved_schema["const"])

    all_of = resolved_schema.get("allOf")
    if isinstance(all_of, list) and all_of:
        parts = [
            _schema_to_example(
                part,
                resolver=resolver,
                warnings=warnings,
                context=f"{context} allOf",
                seen_refs=seen_refs,
            )
            for part in all_of
        ]
        if all(isinstance(part, dict) for part in parts):
            merged: dict[str, Any] = {}
            for part in parts:
                merged.update(part)
            return merged
        return parts[0]

    one_of = resolved_schema.get("oneOf")
    if isinstance(one_of, list) and one_of:
        warnings.append(f"{context}: oneOf detected; first option selected")
        return _schema_to_example(
            one_of[0],
            resolver=resolver,
            warnings=warnings,
            context=f"{context} oneOf",
            seen_refs=seen_refs,
        )

    any_of = resolved_schema.get("anyOf")
    if isinstance(any_of, list) and any_of:
        warnings.append(f"{context}: anyOf detected; first option selected")
        return _schema_to_example(
            any_of[0],
            resolver=resolver,
            warnings=warnings,
            context=f"{context} anyOf",
            seen_refs=seen_refs,
        )

    schema_type = resolved_schema.get("type")
    if isinstance(schema_type, list):
        non_null_types = [item for item in schema_type if item != "null"]
        schema_type = non_null_types[0] if non_null_types else "null"

    if not schema_type:
        if "properties" in resolved_schema or "additionalProperties" in resolved_schema:
            schema_type = "object"
        elif "items" in resolved_schema:
            schema_type = "array"

    if schema_type == "object":
        properties = resolved_schema.get("properties")
        if isinstance(properties, dict) and properties:
            return {
                key: _schema_to_example(
                    child,
                    resolver=resolver,
                    warnings=warnings,
                    context=f"{context}.{key}",
                    seen_refs=seen_refs,
                )
                for key, child in sorted(properties.items(), key=lambda item: item[0])
            }

        additional = resolved_schema.get("additionalProperties")
        if isinstance(additional, dict):
            return {
                "key": _schema_to_example(
                    additional,
                    resolver=resolver,
                    warnings=warnings,
                    context=f"{context}.additional",
                    seen_refs=seen_refs,
                )
            }

        return {}

    if schema_type == "array":
        items = resolved_schema.get("items")
        if isinstance(items, list) and items:
            return [
                _schema_to_example(
                    items[0],
                    resolver=resolver,
                    warnings=warnings,
                    context=f"{context}[0]",
                    seen_refs=seen_refs,
                )
            ]
        if isinstance(items, dict):
            return [
                _schema_to_example(
                    items,
                    resolver=resolver,
                    warnings=warnings,
                    context=f"{context}[0]",
                    seen_refs=seen_refs,
                )
            ]
        return []

    if schema_type == "integer":
        return 0
    if schema_type == "number":
        return 0.0
    if schema_type == "boolean":
        return False
    if schema_type == "null":
        return None

    if schema_type == "string":
        fmt = resolved_schema.get("format")
        if fmt == "date-time":
            return "2024-01-01T00:00:00Z"
        if fmt == "date":
            return "2024-01-01"
        if fmt == "uuid":
            return "00000000-0000-0000-0000-000000000000"
        if fmt == "email":
            return "user@example.com"
        return "string"

    return {}
