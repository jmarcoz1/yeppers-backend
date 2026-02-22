import uuid

import pytest
from sqlmodel import Session, SQLModel, create_engine

from app.core.enums import EndpointStatus
from app.models.entities import Endpoint, Microservice
from app.services.contracts import run_contract_check
from app.services.dto import infer_strict_schema


class FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class FakeAsyncClient:
    def __init__(self, *_args, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, _url, headers=None):
        _ = headers
        return FakeResponse(200, {"name": "alice"})


@pytest.mark.asyncio
async def test_contract_check_reports_mismatch(monkeypatch) -> None:
    monkeypatch.setattr("app.services.contracts.httpx.AsyncClient", FakeAsyncClient)

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        microservice = Microservice(project_id=uuid.uuid4(), name="users")
        endpoint = Endpoint(
            microservice_id=microservice.id,
            created_by_id=uuid.uuid4(),
            method="GET",
            path="/users/1",
            status=EndpointStatus.PENDING,
            mock_token="mocktoken",
            current_dto={"userId": 1, "name": "alice"},
            current_schema=infer_strict_schema({"userId": 1, "name": "alice"}),
        )
        session.add(microservice)
        session.add(endpoint)
        session.commit()

        run = await run_contract_check(
            session,
            endpoint=endpoint,
            microservice=microservice,
            executed_by_id=uuid.uuid4(),
            staging_override="http://staging.local",
        )

        assert run.passed is False
        assert run.mismatches
