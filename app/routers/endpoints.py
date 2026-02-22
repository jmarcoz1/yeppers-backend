import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlmodel import Session, desc, select

from app.core.deps import CurrentUserDep, SessionDep
from app.core.enums import EndpointStatus, NotificationType
from app.models.entities import (
    Endpoint,
    EndpointAttachment,
    EndpointCompletion,
    EndpointVersion,
    Microservice,
    ProjectMember,
)
from app.schemas.endpoint import (
    CompleteRequest,
    CompletionOut,
    ContractCheckOut,
    ContractCheckRequest,
    DtoUpdateRequest,
    EndpointAttachmentOut,
    EndpointCreate,
    EndpointOut,
    EndpointUpdate,
    EndpointVersionOut,
    TypeScriptExportOut,
)
from app.services.contracts import run_contract_check
from app.services.dto import infer_strict_schema, parse_dto_content
from app.services.endpoint_lifecycle import create_snapshot_version, mark_actor_completion_done, mark_completions_stale
from app.services.notifications import create_notification
from app.services.permissions import require_microservice_access, require_project_role
from app.services.storage import LocalStorageProvider
from app.services.typescript_export import export_typescript

router = APIRouter(tags=["endpoints"])
storage_provider = LocalStorageProvider()


def _get_endpoint_for_user(session: Session, endpoint_id: uuid.UUID, user_id: uuid.UUID) -> tuple[Endpoint, Microservice]:
    endpoint = session.get(Endpoint, endpoint_id)
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint not found")

    microservice = session.get(Microservice, endpoint.microservice_id)
    if not microservice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice not found")

    require_project_role(session, microservice.project_id, user_id)
    return endpoint, microservice


def _assert_assignee_member(
    session: Session,
    *,
    project_id: uuid.UUID,
    assignee_id: uuid.UUID | None,
) -> None:
    if not assignee_id:
        return
    membership = session.exec(
        select(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.user_id == assignee_id)
    ).first()
    if not membership:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Assignee must belong to project")


@router.post("/microservices/{microservice_id}/endpoints", response_model=EndpointOut, status_code=status.HTTP_201_CREATED)
def create_endpoint(
    microservice_id: uuid.UUID,
    payload: EndpointCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> EndpointOut:
    microservice = require_microservice_access(session, microservice_id, current_user.id)
    _assert_assignee_member(session, project_id=microservice.project_id, assignee_id=payload.assignee_id)

    endpoint = Endpoint(
        microservice_id=microservice.id,
        created_by_id=current_user.id,
        assignee_id=payload.assignee_id,
        method=payload.method.upper(),
        path=payload.path,
        status=EndpointStatus.PENDING,
        mock_token=secrets.token_urlsafe(18),
        summary=payload.summary,
        description=payload.description,
    )
    session.add(endpoint)

    if payload.assignee_id and payload.assignee_id != current_user.id:
        create_notification(
            session,
            user_id=payload.assignee_id,
            notification_type=NotificationType.ASSIGNMENT,
            title="New endpoint assigned",
            body=f"{payload.method.upper()} {payload.path}",
            data={"endpoint_id": str(endpoint.id)},
        )

    session.commit()
    session.refresh(endpoint)
    return EndpointOut.model_validate(endpoint)


@router.get("/microservices/{microservice_id}/endpoints", response_model=list[EndpointOut])
def list_microservice_endpoints(
    microservice_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[EndpointOut]:
    require_microservice_access(session, microservice_id, current_user.id)
    stmt = select(Endpoint).where(Endpoint.microservice_id == microservice_id).order_by(Endpoint.created_at.asc())
    return [EndpointOut.model_validate(row) for row in session.exec(stmt).all()]


@router.get("/endpoints/{endpoint_id}", response_model=EndpointOut)
def get_endpoint(endpoint_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> EndpointOut:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    return EndpointOut.model_validate(endpoint)


@router.get("/endpoints/{endpoint_id}/my-completion", response_model=CompletionOut | None)
def get_my_completion(endpoint_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> CompletionOut | None:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    completion = session.exec(
        select(EndpointCompletion).where(
            EndpointCompletion.endpoint_id == endpoint.id,
            EndpointCompletion.user_id == current_user.id,
        )
    ).first()
    if completion is None:
        return None
    return CompletionOut.model_validate(completion)


@router.patch("/endpoints/{endpoint_id}", response_model=EndpointOut)
def update_endpoint(
    endpoint_id: uuid.UUID,
    payload: EndpointUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> EndpointOut:
    endpoint, microservice = _get_endpoint_for_user(session, endpoint_id, current_user.id)

    if payload.expected_revision is not None and payload.expected_revision != endpoint.revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Endpoint revision conflict",
                "current_revision": endpoint.revision,
                "expected_revision": payload.expected_revision,
            },
        )

    if payload.status == EndpointStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use /complete endpoint for completion with contract checks",
        )

    if payload.assignee_id is not None:
        _assert_assignee_member(session, project_id=microservice.project_id, assignee_id=payload.assignee_id)

    changed = False
    path_changed = False
    if payload.method is not None:
        endpoint.method = payload.method.upper()
        changed = True
    if payload.path is not None:
        if payload.path != endpoint.path:
            endpoint.path = payload.path
            path_changed = True
            changed = True
    if payload.status is not None:
        endpoint.status = payload.status
        changed = True
    if payload.assignee_id is not None:
        endpoint.assignee_id = payload.assignee_id
        changed = True
        if payload.assignee_id and payload.assignee_id != current_user.id:
            create_notification(
                session,
                user_id=payload.assignee_id,
                notification_type=NotificationType.ASSIGNMENT,
                title="Endpoint assignment updated",
                body=f"{endpoint.method} {endpoint.path}",
                data={"endpoint_id": str(endpoint.id)},
            )

    if changed:
        endpoint.revision += 1
        endpoint.updated_at = datetime.now(UTC)

    if path_changed and endpoint.current_dto is not None and endpoint.current_schema is not None:
        version = create_snapshot_version(session, endpoint=endpoint, created_by_id=current_user.id)
        mark_completions_stale(
            session,
            endpoint=endpoint,
            version_id=version.id,
            actor_id=current_user.id,
            reason="path update",
        )

    session.add(endpoint)
    session.commit()
    session.refresh(endpoint)
    return EndpointOut.model_validate(endpoint)


@router.post("/endpoints/{endpoint_id}/dto", response_model=EndpointOut)
def update_endpoint_dto(
    endpoint_id: uuid.UUID,
    payload: DtoUpdateRequest,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> EndpointOut:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)

    if payload.expected_revision is not None and payload.expected_revision != endpoint.revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Endpoint revision conflict",
                "current_revision": endpoint.revision,
                "expected_revision": payload.expected_revision,
            },
        )

    try:
        dto = parse_dto_content(payload.content, payload.format)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    schema = infer_strict_schema(dto)

    endpoint.current_dto = dto
    endpoint.current_schema = schema
    endpoint.revision += 1
    endpoint.updated_at = datetime.now(UTC)
    if endpoint.status == EndpointStatus.PENDING:
        endpoint.status = EndpointStatus.IN_PROGRESS

    should_create_version = payload.create_new_version or endpoint.current_version_id is None

    if should_create_version:
        version = create_snapshot_version(session, endpoint=endpoint, created_by_id=current_user.id)

        if payload.create_new_version:
            mark_completions_stale(
                session,
                endpoint=endpoint,
                version_id=version.id,
                actor_id=current_user.id,
                reason="dto version update",
            )

    session.add(endpoint)
    session.commit()
    session.refresh(endpoint)
    return EndpointOut.model_validate(endpoint)


@router.get("/endpoints/{endpoint_id}/versions", response_model=list[EndpointVersionOut])
def list_versions(endpoint_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> list[EndpointVersionOut]:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    stmt = (
        select(EndpointVersion)
        .where(EndpointVersion.endpoint_id == endpoint.id)
        .order_by(desc(EndpointVersion.version_number))
    )
    return [EndpointVersionOut.model_validate(row) for row in session.exec(stmt).all()]


@router.get("/endpoints/{endpoint_id}/versions/{version_id}", response_model=EndpointVersionOut)
def get_version(
    endpoint_id: uuid.UUID,
    version_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> EndpointVersionOut:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    version = session.get(EndpointVersion, version_id)
    if not version or version.endpoint_id != endpoint.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    return EndpointVersionOut.model_validate(version)


@router.post("/endpoints/{endpoint_id}/contract-check", response_model=ContractCheckOut)
async def contract_check(
    endpoint_id: uuid.UUID,
    payload: ContractCheckRequest,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ContractCheckOut:
    endpoint, microservice = _get_endpoint_for_user(session, endpoint_id, current_user.id)

    if not endpoint.current_schema:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Endpoint DTO not set")

    run = await run_contract_check(
        session,
        endpoint=endpoint,
        microservice=microservice,
        executed_by_id=current_user.id,
        staging_override=payload.staging_url_override,
    )

    if payload.staging_url_override and not microservice.staging_base_url:
        microservice.staging_base_url = payload.staging_url_override
        session.add(microservice)

    if not run.passed:
        create_notification(
            session,
            user_id=current_user.id,
            notification_type=NotificationType.CONTRACT_FAILED,
            title="Contract check failed",
            body=f"{endpoint.method} {endpoint.path} did not match DTO",
            data={"endpoint_id": str(endpoint.id), "run_id": str(run.id)},
        )

    session.commit()
    session.refresh(run)

    return ContractCheckOut(
        id=run.id,
        endpoint_id=run.endpoint_id,
        passed=run.passed,
        status_code=run.status_code,
        requested_url=run.requested_url,
        mismatches=run.mismatches,
        created_at=run.created_at,
    )


@router.post("/endpoints/{endpoint_id}/complete", response_model=CompletionOut)
async def complete_endpoint(
    endpoint_id: uuid.UUID,
    payload: CompleteRequest,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CompletionOut:
    endpoint, microservice = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    should_run_contract_check = endpoint.current_schema is not None and bool(
        payload.staging_url_override or microservice.staging_base_url
    )

    if payload.staging_url_override and not microservice.staging_base_url:
        microservice.staging_base_url = payload.staging_url_override
        session.add(microservice)

    if should_run_contract_check:
        run = await run_contract_check(
            session,
            endpoint=endpoint,
            microservice=microservice,
            executed_by_id=current_user.id,
            staging_override=payload.staging_url_override,
        )

        if not run.passed:
            create_notification(
                session,
                user_id=current_user.id,
                notification_type=NotificationType.CONTRACT_FAILED,
                title="Cannot mark endpoint complete",
                body=f"Contract mismatch in {endpoint.method} {endpoint.path}",
                data={"endpoint_id": str(endpoint.id), "run_id": str(run.id), "mismatches": run.mismatches},
            )
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"message": "Contract check failed", "mismatches": run.mismatches, "run_id": str(run.id)},
            )

    endpoint.status = EndpointStatus.COMPLETED
    endpoint.revision += 1
    endpoint.updated_at = datetime.now(UTC)

    completion = mark_actor_completion_done(session, endpoint=endpoint, actor_id=current_user.id)

    session.add(endpoint)
    session.commit()
    session.refresh(completion)

    return CompletionOut.model_validate(completion)


@router.post("/endpoints/{endpoint_id}/attachments/image", status_code=status.HTTP_201_CREATED)
def upload_image_attachment(
    endpoint_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    image: UploadFile = File(...),
) -> dict:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    stored = storage_provider.save_endpoint_image(endpoint.id, image)

    attachment = EndpointAttachment(
        endpoint_id=endpoint.id,
        uploaded_by_id=current_user.id,
        storage_key=stored.key,
        original_name=stored.original_name,
        mime_type=stored.mime_type,
        size_bytes=stored.size_bytes,
    )
    session.add(attachment)
    session.commit()
    session.refresh(attachment)
    return EndpointAttachmentOut.model_validate(attachment)


@router.get("/endpoints/{endpoint_id}/attachments", response_model=list[EndpointAttachmentOut])
def list_attachments(
    endpoint_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[EndpointAttachmentOut]:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    stmt = (
        select(EndpointAttachment)
        .where(EndpointAttachment.endpoint_id == endpoint.id)
        .order_by(desc(EndpointAttachment.created_at))
    )
    return [EndpointAttachmentOut.model_validate(row) for row in session.exec(stmt).all()]


@router.get("/attachments/{attachment_id}")
def get_attachment(
    attachment_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> FileResponse:
    attachment = session.get(EndpointAttachment, attachment_id)
    if not attachment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    _get_endpoint_for_user(session, attachment.endpoint_id, current_user.id)
    file_path = storage_provider.resolve(attachment.storage_key)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing")

    return FileResponse(
        path=file_path,
        media_type=attachment.mime_type,
        filename=Path(attachment.original_name).name,
    )


@router.get("/endpoints/{endpoint_id}/export/typescript", response_model=TypeScriptExportOut)
def export_endpoint_typescript(
    endpoint_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    kind: str = Query(default="both", pattern="^(interface|zod|both)$"),
) -> TypeScriptExportOut:
    endpoint, _ = _get_endpoint_for_user(session, endpoint_id, current_user.id)
    if not endpoint.current_schema:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Endpoint DTO not set")

    output = export_typescript(endpoint.current_schema, kind)
    return TypeScriptExportOut(kind=kind, output=output)
