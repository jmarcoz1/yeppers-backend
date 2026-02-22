from app.services.typescript_export import export_typescript


def test_export_typescript_interface_and_zod() -> None:
    schema = {
        "type": "object",
        "properties": {
            "userId": {"type": "integer"},
            "name": {"type": "string"},
        },
        "required": ["userId", "name"],
        "additionalProperties": False,
    }

    interface_out = export_typescript(schema, "interface")
    zod_out = export_typescript(schema, "zod")

    assert "export interface EndpointDto" in interface_out
    assert "userId: number" in interface_out
    assert "export const EndpointDtoSchema" in zod_out
    assert "z.number().int()" in zod_out
