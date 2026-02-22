from __future__ import annotations

from typing import Any


def _schema_to_ts(schema: dict[str, Any], name: str = "EndpointDto") -> str:
    def walk(node: dict[str, Any]) -> str:
        node_type = node.get("type")
        if node_type == "object":
            properties = node.get("properties", {})
            required = set(node.get("required", []))
            lines = ["{"]
            for key, child in properties.items():
                suffix = "" if key in required else "?"
                lines.append(f"  {key}{suffix}: {walk(child)};")
            lines.append("}")
            return "\n".join(lines)
        if node_type == "array":
            items = node.get("items", {})
            return f"{walk(items)}[]"
        if node_type == "integer":
            return "number"
        if node_type == "number":
            return "number"
        if node_type == "boolean":
            return "boolean"
        if node_type == "null":
            return "null"
        return "string"

    return f"export interface {name} {walk(schema)}"


def _schema_to_zod(schema: dict[str, Any], name: str = "EndpointDtoSchema") -> str:
    def walk(node: dict[str, Any]) -> str:
        node_type = node.get("type")
        if node_type == "object":
            properties = node.get("properties", {})
            required = set(node.get("required", []))
            pairs = []
            for key, child in properties.items():
                child_schema = walk(child)
                if key not in required:
                    child_schema = f"{child_schema}.optional()"
                pairs.append(f"{key}: {child_schema}")
            joined = ", ".join(pairs)
            return f"z.object({{{joined}}}).strict()"
        if node_type == "array":
            return f"z.array({walk(node.get('items', {}))})"
        if node_type == "integer":
            return "z.number().int()"
        if node_type == "number":
            return "z.number()"
        if node_type == "boolean":
            return "z.boolean()"
        if node_type == "null":
            return "z.null()"
        return "z.string()"

    return "\n".join([
        'import { z } from "zod";',
        "",
        f"export const {name} = {walk(schema)};",
        f"export type EndpointDto = z.infer<typeof {name}>;",
    ])


def export_typescript(schema: dict[str, Any], kind: str) -> str:
    if kind == "interface":
        return _schema_to_ts(schema)
    if kind == "zod":
        return _schema_to_zod(schema)
    if kind == "both":
        return "\n\n".join([_schema_to_ts(schema), _schema_to_zod(schema)])
    raise ValueError("Invalid export kind")
