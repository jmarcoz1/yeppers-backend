from __future__ import annotations

import uuid
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlmodel import Session

from app.models.entities import ContractCheckRun, Endpoint, Microservice
from app.services.dto import validate_payload


def _normalize_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


async def run_contract_check(
    session: Session,
    *,
    endpoint: Endpoint,
    microservice: Microservice,
    executed_by_id: uuid.UUID,
    staging_override: str | None = None,
) -> ContractCheckRun:
    base_url = staging_override or microservice.staging_base_url
    if not base_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing staging base URL. Set microservice.staging_base_url or provide staging_url_override.",
        )

    url = _normalize_url(base_url, endpoint.path)
    headers = microservice.staging_headers or {}

    status_code: int | None = None
    response_json: Any | None = None
    mismatches: list[dict[str, Any]] = []
    passed = False

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers=headers)
        status_code = response.status_code

        if status_code >= 400:
            mismatches.append({"path": "$", "message": f"HTTP {status_code} from staging service"})
        else:
            try:
                response_json = response.json()
            except ValueError:
                mismatches.append({"path": "$", "message": "Response is not valid JSON"})
                response_json = None

            if response_json is not None:
                expected_schema = endpoint.current_schema or {}
                mismatches.extend(validate_payload(expected_schema, response_json))

        passed = len(mismatches) == 0
    except httpx.HTTPError as exc:
        mismatches.append({"path": "$", "message": f"Request failed: {exc.__class__.__name__}"})

    run = ContractCheckRun(
        endpoint_id=endpoint.id,
        executed_by_id=executed_by_id,
        requested_url=url,
        request_headers=headers,
        passed=passed,
        status_code=status_code,
        response_excerpt=response_json if isinstance(response_json, dict) else None,
        mismatches=mismatches,
    )
    session.add(run)
    session.flush()
    return run
