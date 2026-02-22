import uuid

from sqlmodel import select

from app.core.enums import CompletionState
from app.models.entities import EndpointCompletion, Notification


def _register(client, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-pass-123", "full_name": email.split("@")[0]},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_project_invite_and_dto_version_stale_flow(client, db_session) -> None:
    owner_tokens = _register(client, "owner@test.dev")
    member_tokens = _register(client, "member@test.dev")

    owner_headers = _auth_headers(owner_tokens["access_token"])
    member_headers = _auth_headers(member_tokens["access_token"])

    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Payments", "description": "Core payments endpoints"},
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
    invite_code = invite_response.json()["code"]

    consume_response = client.post(
        "/api/v1/invites/consume",
        json={"token_or_code": invite_code},
        headers=member_headers,
    )
    assert consume_response.status_code == 200, consume_response.text

    microservice_response = client.post(
        f"/api/v1/projects/{project_id}/microservices",
        json={"name": "billing", "description": "billing APIs"},
        headers=owner_headers,
    )
    assert microservice_response.status_code == 201, microservice_response.text
    microservice_id = microservice_response.json()["id"]

    endpoint_response = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/billing/invoices"},
        headers=owner_headers,
    )
    assert endpoint_response.status_code == 201, endpoint_response.text
    endpoint = endpoint_response.json()
    endpoint_id = endpoint["id"]
    endpoint_uuid = uuid.UUID(endpoint_id)
    member_uuid = uuid.UUID(member_tokens["user"]["id"])

    dto_v1 = client.post(
        f"/api/v1/endpoints/{endpoint_id}/dto",
        json={
            "format": "json",
            "content": '{"invoiceId": "abc", "total": 10}',
            "create_new_version": True,
            "expected_revision": endpoint["revision"],
        },
        headers=owner_headers,
    )
    assert dto_v1.status_code == 200, dto_v1.text
    endpoint_v1 = dto_v1.json()

    db_session.add(
        EndpointCompletion(
            endpoint_id=endpoint_uuid,
            user_id=member_uuid,
            state=CompletionState.DONE,
            version_id=uuid.UUID(endpoint_v1["current_version_id"]),
        )
    )
    db_session.commit()

    dto_v2 = client.post(
        f"/api/v1/endpoints/{endpoint_id}/dto",
        json={
            "format": "json",
            "content": '{"invoiceId": "abc", "total": 10, "currency": "USD"}',
            "create_new_version": True,
            "expected_revision": endpoint_v1["revision"],
        },
        headers=owner_headers,
    )
    assert dto_v2.status_code == 200, dto_v2.text

    completion = db_session.exec(select(EndpointCompletion).where(EndpointCompletion.endpoint_id == endpoint_uuid)).first()
    assert completion is not None
    assert completion.state == CompletionState.STALE

    notifications = db_session.exec(select(Notification).where(Notification.user_id == member_uuid)).all()
    assert notifications
    assert any(notification.type.value == "revisit_required" for notification in notifications)


def test_endpoint_and_versions_accept_array_dto_payload(client) -> None:
    owner_tokens = _register(client, "owner+array@test.dev")
    owner_headers = _auth_headers(owner_tokens["access_token"])

    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Array DTOs", "description": "DTO payload regression guard"},
        headers=owner_headers,
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]

    microservice_response = client.post(
        f"/api/v1/projects/{project_id}/microservices",
        json={"name": "arrays", "description": "array payload service"},
        headers=owner_headers,
    )
    assert microservice_response.status_code == 201, microservice_response.text
    microservice_id = microservice_response.json()["id"]

    endpoint_response = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/arrays/example"},
        headers=owner_headers,
    )
    assert endpoint_response.status_code == 201, endpoint_response.text
    endpoint = endpoint_response.json()
    endpoint_id = endpoint["id"]

    dto_response = client.post(
        f"/api/v1/endpoints/{endpoint_id}/dto",
        json={
            "format": "json",
            "content": "[]",
            "create_new_version": True,
            "expected_revision": endpoint["revision"],
        },
        headers=owner_headers,
    )
    assert dto_response.status_code == 200, dto_response.text
    assert dto_response.json()["current_dto"] == []

    endpoint_get = client.get(f"/api/v1/endpoints/{endpoint_id}", headers=owner_headers)
    assert endpoint_get.status_code == 200, endpoint_get.text
    assert endpoint_get.json()["current_dto"] == []

    versions_get = client.get(f"/api/v1/endpoints/{endpoint_id}/versions", headers=owner_headers)
    assert versions_get.status_code == 200, versions_get.text
    versions = versions_get.json()
    assert versions
    assert versions[0]["dto_content"] == []


def test_complete_endpoint_without_staging_url_succeeds(client) -> None:
    owner_tokens = _register(client, "owner+complete@test.dev")
    owner_headers = _auth_headers(owner_tokens["access_token"])

    project_response = client.post(
        "/api/v1/projects",
        json={"name": "Completion UX", "description": "completion without staging url"},
        headers=owner_headers,
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]

    microservice_response = client.post(
        f"/api/v1/projects/{project_id}/microservices",
        json={"name": "completion-service", "description": "no staging configured"},
        headers=owner_headers,
    )
    assert microservice_response.status_code == 201, microservice_response.text
    microservice_id = microservice_response.json()["id"]

    endpoint_response = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/completion/example"},
        headers=owner_headers,
    )
    assert endpoint_response.status_code == 201, endpoint_response.text
    endpoint = endpoint_response.json()
    endpoint_id = endpoint["id"]

    complete_response = client.post(
        f"/api/v1/endpoints/{endpoint_id}/complete",
        json={},
        headers=owner_headers,
    )
    assert complete_response.status_code == 200, complete_response.text
    assert complete_response.json()["state"] == "done"

    endpoint_get = client.get(f"/api/v1/endpoints/{endpoint_id}", headers=owner_headers)
    assert endpoint_get.status_code == 200, endpoint_get.text
    assert endpoint_get.json()["status"] == "completed"
