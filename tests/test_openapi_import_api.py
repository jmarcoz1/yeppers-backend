import uuid

from sqlmodel import select

from app.core.enums import CompletionState
from app.models.entities import EndpointCompletion


def _register(client, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-pass-123", "full_name": email.split("@")[0]},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _bootstrap_project(client) -> tuple[dict[str, str], str, str]:
    owner_tokens = _register(client, "owner+import@test.dev")
    owner_headers = _auth_headers(owner_tokens["access_token"])

    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Import Project", "description": "OpenAPI import flow"},
        headers=owner_headers,
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]

    microservice_response = client.post(
        f"/api/v1/projects/{project_id}/microservices",
        json={"name": "users", "description": "users service"},
        headers=owner_headers,
    )
    assert microservice_response.status_code == 201, microservice_response.text
    microservice_id = microservice_response.json()["id"]

    return owner_tokens, project_id, microservice_id


def test_import_openapi_creates_completed_endpoint_with_version_and_completion(client) -> None:
    owner_tokens, _project_id, microservice_id = _bootstrap_project(client)
    owner_headers = _auth_headers(owner_tokens["access_token"])

    import_payload = {
        "document": """
openapi: 3.0.3
paths:
  /users:
    get:
      responses:
        \"200\":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  userId:
                    type: integer
                  active:
                    type: boolean
"""
    }

    import_response = client.post(
        f"/api/v1/microservices/{microservice_id}/import-openapi",
        headers=owner_headers,
        json=import_payload,
    )
    assert import_response.status_code == 200, import_response.text
    body = import_response.json()
    assert body["created_count"] == 1
    assert body["updated_count"] == 0
    assert body["unchanged_count"] == 0

    endpoints_response = client.get(f"/api/v1/microservices/{microservice_id}/endpoints", headers=owner_headers)
    assert endpoints_response.status_code == 200, endpoints_response.text
    endpoints = endpoints_response.json()
    assert len(endpoints) == 1

    endpoint = endpoints[0]
    endpoint_id = endpoint["id"]
    assert endpoint["status"] == "completed"
    assert endpoint["current_version_id"] is not None
    assert endpoint["current_dto"] == {"active": False, "userId": 0}

    completion_response = client.get(f"/api/v1/endpoints/{endpoint_id}/my-completion", headers=owner_headers)
    assert completion_response.status_code == 200, completion_response.text
    completion = completion_response.json()
    assert completion["state"] == "done"
    assert completion["version_id"] == endpoint["current_version_id"]

    versions_response = client.get(f"/api/v1/endpoints/{endpoint_id}/versions", headers=owner_headers)
    assert versions_response.status_code == 200, versions_response.text
    versions = versions_response.json()
    assert len(versions) == 1


def test_import_openapi_updates_existing_endpoint_preserves_assignee_and_marks_stale(client, db_session) -> None:
    owner_tokens = _register(client, "owner+stale@test.dev")
    member_tokens = _register(client, "member+stale@test.dev")

    owner_headers = _auth_headers(owner_tokens["access_token"])
    member_headers = _auth_headers(member_tokens["access_token"])

    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Import stale", "description": "stale checks"},
        headers=owner_headers,
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]

    invite_response = client.post(
        f"/api/v1/projects/{project_id}/invites",
        json={"role": "member"},
        headers=owner_headers,
    )
    assert invite_response.status_code == 201, invite_response.text

    consume_response = client.post(
        "/api/v1/invites/consume",
        json={"token_or_code": invite_response.json()["code"]},
        headers=member_headers,
    )
    assert consume_response.status_code == 200, consume_response.text

    microservice_response = client.post(
        f"/api/v1/projects/{project_id}/microservices",
        json={"name": "billing", "description": "billing service"},
        headers=owner_headers,
    )
    assert microservice_response.status_code == 201, microservice_response.text
    microservice_id = microservice_response.json()["id"]

    endpoint_response = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/billing/invoices", "assignee_id": member_tokens["user"]["id"]},
        headers=owner_headers,
    )
    assert endpoint_response.status_code == 201, endpoint_response.text
    endpoint = endpoint_response.json()
    endpoint_id = endpoint["id"]

    # Member marks completion done before import changes DTO.
    complete_response = client.post(
        f"/api/v1/endpoints/{endpoint_id}/complete",
        json={},
        headers=member_headers,
    )
    assert complete_response.status_code == 200, complete_response.text

    import_response = client.post(
        f"/api/v1/microservices/{microservice_id}/import-openapi",
        headers=owner_headers,
        json={
            "document": """
openapi: 3.0.3
paths:
  /billing/invoices:
    get:
      responses:
        \"200\":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  invoiceId:
                    type: string
                  total:
                    type: number
"""
        },
    )
    assert import_response.status_code == 200, import_response.text
    assert import_response.json()["updated_count"] == 1

    endpoint_after = client.get(f"/api/v1/endpoints/{endpoint_id}", headers=owner_headers)
    assert endpoint_after.status_code == 200, endpoint_after.text
    endpoint_payload = endpoint_after.json()
    assert endpoint_payload["assignee_id"] == member_tokens["user"]["id"]
    assert endpoint_payload["status"] == "completed"
    assert endpoint_payload["current_dto"] == {"invoiceId": "string", "total": 0.0}

    member_completion = db_session.exec(
        select(EndpointCompletion).where(
            EndpointCompletion.endpoint_id == uuid.UUID(endpoint_id),
            EndpointCompletion.user_id == uuid.UUID(member_tokens["user"]["id"]),
        )
    ).first()
    assert member_completion is not None
    assert member_completion.state == CompletionState.STALE


def test_import_openapi_keeps_endpoints_missing_from_document(client) -> None:
    owner_tokens, _project_id, microservice_id = _bootstrap_project(client)
    owner_headers = _auth_headers(owner_tokens["access_token"])

    first = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/first"},
        headers=owner_headers,
    )
    second = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/second"},
        headers=owner_headers,
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    import_response = client.post(
        f"/api/v1/microservices/{microservice_id}/import-openapi",
        headers=owner_headers,
        json={
            "document": """
openapi: 3.0.3
paths:
  /first:
    get:
      responses:
        \"200\":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  value:
                    type: string
"""
        },
    )
    assert import_response.status_code == 200, import_response.text

    endpoints_response = client.get(f"/api/v1/microservices/{microservice_id}/endpoints", headers=owner_headers)
    assert endpoints_response.status_code == 200, endpoints_response.text
    endpoints = {f"{item['method']} {item['path']}": item for item in endpoints_response.json()}

    assert "GET /first" in endpoints
    assert "GET /second" in endpoints
    assert endpoints["GET /second"]["status"] == "pending"


def test_import_openapi_reports_duplicate_operations_warning(client) -> None:
    owner_tokens, _project_id, microservice_id = _bootstrap_project(client)
    owner_headers = _auth_headers(owner_tokens["access_token"])

    import_response = client.post(
        f"/api/v1/microservices/{microservice_id}/import-openapi",
        headers=owner_headers,
        json={
            "document": """
openapi: 3.0.3
paths:
  /dup:
    get:
      responses:
        \"200\":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  one:
                    type: string
  /dup/:
    get:
      responses:
        \"200\":
          description: ok
          content:
            application/json:
              schema:
                type: object
                properties:
                  two:
                    type: string
"""
        },
    )
    assert import_response.status_code == 200, import_response.text
    body = import_response.json()

    assert any("duplicate operation" in warning for warning in body["warnings"])
    assert any(item["action"] == "skipped" for item in body["items"])
