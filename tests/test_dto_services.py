from app.core.enums import DtoFormat
from app.services.dto import infer_strict_schema, parse_dto_content, validate_payload


def test_parse_json_and_yaml() -> None:
    json_payload = parse_dto_content('{"userId": 10}', DtoFormat.JSON)
    yaml_payload = parse_dto_content('userId: 10', DtoFormat.YAML)

    assert json_payload == {"userId": 10}
    assert yaml_payload == {"userId": 10}


def test_infer_strict_schema_has_additional_properties_false() -> None:
    schema = infer_strict_schema({"user": {"name": "a", "age": 10}})

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert schema["properties"]["user"]["additionalProperties"] is False


def test_validate_payload_reports_missing_key() -> None:
    schema = infer_strict_schema({"userId": 1, "name": "Jane"})
    mismatches = validate_payload(schema, {"name": "Jane"})

    assert mismatches
    assert mismatches[0]["path"] == "$"
