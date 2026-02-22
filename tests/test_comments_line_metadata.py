
def _register(client, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-pass-123", "full_name": email.split("@")[0]},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _bootstrap_endpoint(client) -> tuple[dict[str, str], str]:
    owner_tokens = _register(client, "owner+comments@test.dev")
    owner_headers = _auth_headers(owner_tokens["access_token"])

    project = client.post(
        "/api/v1/projects",
        json={"name": "Comments", "description": "line comments"},
        headers=owner_headers,
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    microservice = client.post(
        f"/api/v1/projects/{project_id}/microservices",
        json={"name": "comments-ms", "description": "comments"},
        headers=owner_headers,
    )
    assert microservice.status_code == 201, microservice.text
    microservice_id = microservice.json()["id"]

    endpoint = client.post(
        f"/api/v1/microservices/{microservice_id}/endpoints",
        json={"method": "GET", "path": "/comments"},
        headers=owner_headers,
    )
    assert endpoint.status_code == 201, endpoint.text

    return owner_tokens, endpoint.json()["id"]


def test_create_reply_resolve_line_comment_flow(client) -> None:
    owner_tokens, endpoint_id = _bootstrap_endpoint(client)
    headers = _auth_headers(owner_tokens["access_token"])

    create_response = client.post(
        f"/api/v1/endpoints/{endpoint_id}/comments",
        headers=headers,
        json={
            "body": "Line level review",
            "requires_review": True,
            "target": "dto",
            "line_start": 3,
            "line_end": 3,
            "dto_format": "json",
        },
    )
    assert create_response.status_code == 201, create_response.text
    comment = create_response.json()
    assert comment["target"] == "dto"
    assert comment["line_start"] == 3
    assert comment["line_end"] == 3
    assert comment["dto_format"] == "json"

    reply_response = client.post(
        f"/api/v1/comments/{comment['id']}/reply",
        headers=headers,
        json={"body": "Addressed", "requires_review": False},
    )
    assert reply_response.status_code == 201, reply_response.text
    reply = reply_response.json()
    assert reply["parent_comment_id"] == comment["id"]
    assert reply["target"] == "dto"
    assert reply["line_start"] == 3
    assert reply["line_end"] == 3
    assert reply["dto_format"] == "json"

    resolve_response = client.post(
        f"/api/v1/comments/{comment['id']}/resolve",
        headers=headers,
    )
    assert resolve_response.status_code == 200, resolve_response.text
    resolved = resolve_response.json()
    assert resolved["resolved_at"] is not None


def test_create_comment_rejects_invalid_line_range(client) -> None:
    owner_tokens, endpoint_id = _bootstrap_endpoint(client)
    headers = _auth_headers(owner_tokens["access_token"])

    response = client.post(
        f"/api/v1/endpoints/{endpoint_id}/comments",
        headers=headers,
        json={
            "body": "Bad range",
            "requires_review": False,
            "target": "dto",
            "line_start": 10,
            "line_end": 2,
            "dto_format": "json",
        },
    )
    assert response.status_code == 400, response.text
    assert "line_end" in response.text


def test_general_comments_remain_supported(client) -> None:
    owner_tokens, endpoint_id = _bootstrap_endpoint(client)
    headers = _auth_headers(owner_tokens["access_token"])

    response = client.post(
        f"/api/v1/endpoints/{endpoint_id}/comments",
        headers=headers,
        json={"body": "General comment", "requires_review": False},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["target"] == "general"
    assert payload["line_start"] is None
    assert payload["line_end"] is None
    assert payload["dto_format"] is None
