import json

from app.services.openapi_import import parse_openapi_operations


def test_parse_openapi3_json_operations() -> None:
    document = {
        "openapi": "3.0.3",
        "paths": {
            "/users": {
                "get": {
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "id": {"type": "integer"},
                                            "name": {"type": "string"},
                                        },
                                    }
                                }
                            },
                        }
                    }
                }
            }
        },
    }

    result = parse_openapi_operations(json.dumps(document))

    assert len(result.operations) == 1
    assert result.operations[0].method == "GET"
    assert result.operations[0].path == "/users"
    assert result.operations[0].dto == {"id": 0, "name": "string"}
    assert result.warnings == []


def test_parse_openapi3_yaml_document() -> None:
    yaml_document = """
openapi: 3.0.3
paths:
  /teams:
    get:
      responses:
        "200":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  active:
                    type: boolean
"""

    result = parse_openapi_operations(yaml_document)

    assert len(result.operations) == 1
    assert result.operations[0].dto == {"active": False}


def test_parse_swagger2_document() -> None:
    document = """
swagger: "2.0"
paths:
  /legacy:
    get:
      responses:
        "200":
          description: ok
          schema:
            type: object
            properties:
              enabled:
                type: boolean
"""

    result = parse_openapi_operations(document)

    assert len(result.operations) == 1
    assert result.operations[0].method == "GET"
    assert result.operations[0].path == "/legacy"
    assert result.operations[0].dto == {"enabled": False}
    assert result.warnings == []


def test_ref_resolution_and_external_ref_warning() -> None:
    document = """
openapi: 3.0.3
paths:
  /accounts:
    get:
      responses:
        "200":
          description: ok
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/Account"
  /external:
    get:
      responses:
        "200":
          description: ok
          content:
            application/json:
              schema:
                $ref: "https://example.com/schema.json"
components:
  schemas:
    Account:
      type: object
      properties:
        accountId:
          type: string
"""

    result = parse_openapi_operations(document)

    dto_by_path = {operation.path: operation.dto for operation in result.operations}
    assert dto_by_path["/accounts"] == {"accountId": "string"}
    assert dto_by_path["/external"] == {}
    assert any("external refs are not supported" in warning for warning in result.warnings)


def test_response_selection_prefers_200_then_first_2xx() -> None:
    document = """
openapi: 3.0.3
paths:
  /preferred:
    get:
      responses:
        "201":
          description: created
          content:
            application/json:
              schema:
                type: object
                properties:
                  from201:
                    type: string
        "200":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  from200:
                    type: string
  /fallback:
    get:
      responses:
        "204":
          description: no content
        "202":
          description: accepted
          content:
            application/json:
              schema:
                type: object
                properties:
                  from202:
                    type: string
"""

    result = parse_openapi_operations(document)
    dto_by_path = {operation.path: operation.dto for operation in result.operations}

    assert dto_by_path["/preferred"] == {"from200": "string"}
    assert dto_by_path["/fallback"] == {"from202": "string"}


def test_parse_extracts_tags_and_summary() -> None:
    document = {
        "openapi": "3.0.3",
        "paths": {
            "/users": {
                "get": {
                    "tags": ["users", "management"],
                    "summary": "List all users",
                    "description": "Returns a paginated list of all users in the system.",
                    "operationId": "listUsers",
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"id": {"type": "integer"}},
                                    }
                                }
                            },
                        }
                    },
                }
            }
        },
    }

    result = parse_openapi_operations(json.dumps(document))

    assert len(result.operations) == 1
    op = result.operations[0]
    assert op.tags == ["users", "management"]
    assert op.summary == "List all users"
    assert op.description == "Returns a paginated list of all users in the system."
    assert op.operation_id == "listUsers"


def test_parse_missing_tags_defaults_empty_list() -> None:
    document = {
        "openapi": "3.0.3",
        "paths": {
            "/health": {
                "get": {
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object", "properties": {"status": {"type": "string"}}},
                                }
                            },
                        }
                    }
                }
            }
        },
    }

    result = parse_openapi_operations(json.dumps(document))

    assert result.operations[0].tags == []
    assert result.operations[0].summary is None
    assert result.operations[0].description is None
    assert result.operations[0].operation_id is None


def test_parse_tag_descriptions_extracted() -> None:
    document = {
        "openapi": "3.0.3",
        "tags": [
            {"name": "users", "description": "User management operations"},
            {"name": "orders", "description": "Order processing"},
        ],
        "paths": {
            "/users": {
                "get": {
                    "tags": ["users"],
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object", "properties": {"id": {"type": "integer"}}},
                                }
                            },
                        }
                    },
                }
            }
        },
    }

    result = parse_openapi_operations(json.dumps(document))

    assert result.tag_descriptions == {
        "users": "User management operations",
        "orders": "Order processing",
    }


def test_parse_swagger2_extracts_tags() -> None:
    document = """
swagger: "2.0"
tags:
  - name: legacy
    description: Legacy endpoints
paths:
  /legacy:
    get:
      tags:
        - legacy
      summary: Get legacy data
      responses:
        "200":
          description: ok
          schema:
            type: object
            properties:
              enabled:
                type: boolean
"""

    result = parse_openapi_operations(document)

    assert result.operations[0].tags == ["legacy"]
    assert result.operations[0].summary == "Get legacy data"
    assert result.tag_descriptions == {"legacy": "Legacy endpoints"}


def test_parse_non_list_tags_returns_empty() -> None:
    document = {
        "openapi": "3.0.3",
        "paths": {
            "/items": {
                "get": {
                    "tags": "not-a-list",
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object", "properties": {"id": {"type": "integer"}}},
                                }
                            },
                        }
                    },
                }
            }
        },
    }

    result = parse_openapi_operations(json.dumps(document))

    assert result.operations[0].tags == []


def test_parse_no_top_level_tags_returns_empty_descriptions() -> None:
    document = {
        "openapi": "3.0.3",
        "paths": {
            "/items": {
                "get": {
                    "tags": ["items"],
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object", "properties": {"id": {"type": "integer"}}},
                                }
                            },
                        }
                    },
                }
            }
        },
    }

    result = parse_openapi_operations(json.dumps(document))

    assert result.tag_descriptions == {}
