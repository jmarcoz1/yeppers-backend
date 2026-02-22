from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.enums import EndpointStatus
from app.core.deps import SessionDep
from app.models.entities import Endpoint

router = APIRouter(tags=["mocks"])


@router.get("/mock/{mock_token}")
def serve_mock(mock_token: str, session: SessionDep) -> dict:
    endpoint = session.exec(select(Endpoint).where(Endpoint.mock_token == mock_token)).first()
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock not found")

    if endpoint.status not in {EndpointStatus.PENDING, EndpointStatus.IN_PROGRESS}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock is disabled for completed endpoint")

    if endpoint.current_dto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No DTO configured")

    return {
        "endpoint_id": str(endpoint.id),
        "path": endpoint.path,
        "method": endpoint.method,
        "status": endpoint.status,
        "dto": endpoint.current_dto,
        "schema": endpoint.current_schema,
        "version_id": str(endpoint.current_version_id) if endpoint.current_version_id else None,
    }
