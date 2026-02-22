import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.deps import CurrentUserDep, SessionDep
from app.core.enums import EndpointStatus
from app.models.entities import Endpoint, Microservice
from app.schemas.microservice import (
    MicroserviceCreate,
    MicroserviceOut,
    MicroserviceUpdate,
    OpenApiImportItem,
    OpenApiImportRequest,
    OpenApiImportResult,
)
from app.services.endpoint_lifecycle import create_snapshot_version, mark_actor_completion_done, mark_completions_stale
from app.services.openapi_import import normalize_endpoint_path, parse_openapi_operations
from app.services.permissions import require_microservice_access, require_project_role

router = APIRouter(tags=["microservices"])


@router.post("/projects/{project_id}/microservices", response_model=MicroserviceOut, status_code=status.HTTP_201_CREATED)
def create_microservice(
    project_id: uuid.UUID,
    payload: MicroserviceCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MicroserviceOut:
    require_project_role(session, project_id, current_user.id)

    microservice = Microservice(
        project_id=project_id,
        name=payload.name,
        description=payload.description,
        staging_base_url=str(payload.staging_base_url) if payload.staging_base_url else None,
        staging_headers=payload.staging_headers,
    )
    session.add(microservice)
    session.commit()
    session.refresh(microservice)
    return MicroserviceOut.model_validate(microservice)


@router.get("/projects/{project_id}/microservices", response_model=list[MicroserviceOut])
def list_project_microservices(
    project_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[MicroserviceOut]:
    require_project_role(session, project_id, current_user.id)

    stmt = select(Microservice).where(Microservice.project_id == project_id).order_by(Microservice.created_at.asc())
    return [MicroserviceOut.model_validate(row) for row in session.exec(stmt).all()]


@router.get("/microservices/{microservice_id}", response_model=MicroserviceOut)
def get_microservice(
    microservice_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MicroserviceOut:
    microservice = require_microservice_access(session, microservice_id, current_user.id)
    return MicroserviceOut.model_validate(microservice)


@router.patch("/microservices/{microservice_id}", response_model=MicroserviceOut)
def update_microservice(
    microservice_id: uuid.UUID,
    payload: MicroserviceUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MicroserviceOut:
    microservice = require_microservice_access(session, microservice_id, current_user.id)

    if payload.name is not None:
        microservice.name = payload.name
    if payload.description is not None:
        microservice.description = payload.description
    if payload.staging_base_url is not None:
        microservice.staging_base_url = str(payload.staging_base_url)
    if payload.staging_headers is not None:
        microservice.staging_headers = payload.staging_headers

    session.add(microservice)
    session.commit()
    session.refresh(microservice)
    return MicroserviceOut.model_validate(microservice)


@router.post("/microservices/{microservice_id}/import-openapi", response_model=OpenApiImportResult)
def import_openapi_document(
    microservice_id: uuid.UUID,
    payload: OpenApiImportRequest,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OpenApiImportResult:
    microservice = require_microservice_access(session, microservice_id, current_user.id)

    try:
        result = parse_openapi_operations(payload.document)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    operations = result.operations

    if result.tag_descriptions:
        microservice.tag_descriptions = result.tag_descriptions
        session.add(microservice)

    existing_endpoints = session.exec(
        select(Endpoint).where(Endpoint.microservice_id == microservice.id).order_by(Endpoint.created_at.asc())
    ).all()

    endpoint_by_key: dict[tuple[str, str], Endpoint] = {}
    warnings = list(result.warnings)
    duplicate_tracker_keys: set[tuple[str, str]] = set()
    for endpoint in existing_endpoints:
        key = (endpoint.method.upper(), normalize_endpoint_path(endpoint.path))
        if key in endpoint_by_key:
            duplicate_tracker_keys.add(key)
            continue
        endpoint_by_key[key] = endpoint

    if duplicate_tracker_keys:
        for method, path in sorted(duplicate_tracker_keys):
            warnings.append(f"Tracker contains duplicate endpoint key {method} {path}; first match was updated")

    items: list[OpenApiImportItem] = []
    created_count = 0
    updated_count = 0
    unchanged_count = 0

    processed_keys: set[tuple[str, str]] = set()
    for operation in operations:
        key = (operation.method, normalize_endpoint_path(operation.path))
        if key in processed_keys:
            warning = f"OpenAPI document contains duplicate operation {operation.method} {operation.path}; later entry skipped"
            warnings.append(warning)
            items.append(
                OpenApiImportItem(
                    method=operation.method,
                    path=operation.path,
                    action="skipped",
                    status="warning",
                    warning=warning,
                )
            )
            continue
        processed_keys.add(key)

        warning = "; ".join(operation.warnings) if operation.warnings else None
        existing = endpoint_by_key.get(key)

        if existing is None:
            endpoint = Endpoint(
                microservice_id=microservice.id,
                created_by_id=current_user.id,
                assignee_id=None,
                method=operation.method,
                path=operation.path,
                status=EndpointStatus.COMPLETED,
                current_dto=operation.dto,
                current_schema=operation.schema,
                mock_token=secrets.token_urlsafe(18),
                tags=operation.tags or None,
                summary=operation.summary,
                description=operation.description,
                operation_id=operation.operation_id,
            )
            session.add(endpoint)
            session.flush()

            create_snapshot_version(session, endpoint=endpoint, created_by_id=current_user.id)
            mark_actor_completion_done(session, endpoint=endpoint, actor_id=current_user.id)
            session.add(endpoint)
            endpoint_by_key[key] = endpoint

            created_count += 1
            items.append(
                OpenApiImportItem(
                    method=operation.method,
                    path=operation.path,
                    action="created",
                    status="imported",
                    warning=warning,
                    tags=operation.tags or None,
                    summary=operation.summary,
                )
            )
            continue

        dto_changed = existing.current_dto != operation.dto
        schema_changed = existing.current_schema != operation.schema
        status_changed = existing.status != EndpointStatus.COMPLETED
        method_changed = existing.method != operation.method
        path_changed = normalize_endpoint_path(existing.path) != operation.path
        tags_changed = existing.tags != (operation.tags or None)
        summary_changed = existing.summary != operation.summary
        description_changed = existing.description != operation.description
        operation_id_changed = existing.operation_id != operation.operation_id
        metadata_changed = tags_changed or summary_changed or description_changed or operation_id_changed
        contract_changed = dto_changed or schema_changed or status_changed or method_changed or path_changed
        changed = contract_changed or metadata_changed

        if changed:
            existing.method = operation.method
            existing.path = operation.path
            existing.current_dto = operation.dto
            existing.current_schema = operation.schema
            existing.status = EndpointStatus.COMPLETED
            existing.tags = operation.tags or None
            existing.summary = operation.summary
            existing.description = operation.description
            existing.operation_id = operation.operation_id
            existing.revision += 1
            existing.updated_at = datetime.now(UTC)

            version = create_snapshot_version(session, endpoint=existing, created_by_id=current_user.id) if contract_changed else None
            if version and (dto_changed or schema_changed):
                mark_completions_stale(
                    session,
                    endpoint=existing,
                    version_id=version.id,
                    actor_id=current_user.id,
                    reason="openapi import dto update",
                )

            mark_actor_completion_done(session, endpoint=existing, actor_id=current_user.id)
            session.add(existing)

            updated_count += 1
            items.append(
                OpenApiImportItem(
                    method=operation.method,
                    path=operation.path,
                    action="updated",
                    status="imported",
                    warning=warning,
                    tags=operation.tags or None,
                    summary=operation.summary,
                )
            )
            continue

        mark_actor_completion_done(session, endpoint=existing, actor_id=current_user.id)
        unchanged_count += 1
        items.append(
            OpenApiImportItem(
                method=operation.method,
                path=operation.path,
                action="unchanged",
                status="imported",
                warning=warning,
                tags=operation.tags or None,
                summary=operation.summary,
            )
        )

    session.commit()

    return OpenApiImportResult(
        created_count=created_count,
        updated_count=updated_count,
        unchanged_count=unchanged_count,
        warnings=warnings,
        items=items,
    )
