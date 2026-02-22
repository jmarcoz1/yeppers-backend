from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlmodel import Session, desc, select

from app.core.enums import CompletionState, NotificationType
from app.models.entities import Endpoint, EndpointCompletion, EndpointVersion
from app.services.notifications import create_many_notifications


def create_snapshot_version(
    session: Session,
    *,
    endpoint: Endpoint,
    created_by_id: uuid.UUID,
) -> EndpointVersion:
    latest_version = session.exec(
        select(EndpointVersion)
        .where(EndpointVersion.endpoint_id == endpoint.id)
        .order_by(desc(EndpointVersion.version_number))
    ).first()
    next_number = (latest_version.version_number + 1) if latest_version else 1

    version = EndpointVersion(
        endpoint_id=endpoint.id,
        version_number=next_number,
        path=endpoint.path,
        dto_content=endpoint.current_dto if endpoint.current_dto is not None else {},
        dto_schema=endpoint.current_schema if endpoint.current_schema is not None else {},
        created_by_id=created_by_id,
    )
    session.add(version)
    session.flush()
    endpoint.current_version_id = version.id
    return version


def mark_completions_stale(
    session: Session,
    *,
    endpoint: Endpoint,
    version_id: uuid.UUID,
    actor_id: uuid.UUID,
    reason: str,
) -> None:
    stale_rows = session.exec(
        select(EndpointCompletion).where(
            EndpointCompletion.endpoint_id == endpoint.id,
            EndpointCompletion.state == CompletionState.DONE,
        )
    ).all()

    stale_user_ids: list[uuid.UUID] = []
    for row in stale_rows:
        if row.user_id == actor_id:
            continue
        row.state = CompletionState.STALE
        row.version_id = version_id
        row.updated_at = datetime.now(UTC)
        session.add(row)
        stale_user_ids.append(row.user_id)

    if stale_user_ids:
        create_many_notifications(
            session,
            user_ids=stale_user_ids,
            notification_type=NotificationType.REVISIT_REQUIRED,
            title="Endpoint needs revisit",
            body=f"{endpoint.method} {endpoint.path} changed ({reason})",
            data={"endpoint_id": str(endpoint.id), "reason": reason, "version_id": str(version_id)},
        )


def mark_actor_completion_done(
    session: Session,
    *,
    endpoint: Endpoint,
    actor_id: uuid.UUID,
) -> EndpointCompletion:
    completion = session.exec(
        select(EndpointCompletion).where(
            EndpointCompletion.endpoint_id == endpoint.id,
            EndpointCompletion.user_id == actor_id,
        )
    ).first()

    if completion is None:
        completion = EndpointCompletion(
            endpoint_id=endpoint.id,
            user_id=actor_id,
            state=CompletionState.DONE,
            version_id=endpoint.current_version_id,
        )
    else:
        completion.state = CompletionState.DONE
        completion.version_id = endpoint.current_version_id
        completion.updated_at = datetime.now(UTC)

    session.add(completion)
    return completion
