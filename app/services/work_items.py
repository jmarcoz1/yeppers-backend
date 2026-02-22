import uuid

from sqlmodel import Session, select

from app.core.enums import CompletionState, EndpointStatus
from app.models.entities import Endpoint, EndpointCompletion, Microservice


def fetch_work_items(session: Session, user_id: uuid.UUID) -> list[dict]:
    stmt = (
        select(Endpoint, Microservice)
        .join(Microservice, Microservice.id == Endpoint.microservice_id)
        .where(Endpoint.assignee_id == user_id)
    )
    rows = session.exec(stmt).all()

    completions_stmt = select(EndpointCompletion).where(EndpointCompletion.user_id == user_id)
    completion_map = {row.endpoint_id: row for row in session.exec(completions_stmt).all()}

    items: list[dict] = []
    for endpoint, microservice in rows:
        reason = "assigned"
        completion = completion_map.get(endpoint.id)
        if completion and completion.state == CompletionState.STALE:
            reason = "revisit_required"
        elif endpoint.status != EndpointStatus.COMPLETED:
            reason = "pending_assignment"

        items.append(
            {
                "endpoint_id": endpoint.id,
                "microservice_id": endpoint.microservice_id,
                "project_id": microservice.project_id,
                "path": endpoint.path,
                "method": endpoint.method,
                "status": endpoint.status,
                "reason": reason,
            }
        )
    return items
