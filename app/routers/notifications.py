import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlmodel import desc, select

from app.core.deps import CurrentUserDep, SessionDep
from app.models.entities import Notification
from app.schemas.endpoint import WorkItemOut
from app.schemas.notification import NotificationOut
from app.services.work_items import fetch_work_items

router = APIRouter(prefix="/me", tags=["notifications"])


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(session: SessionDep, current_user: CurrentUserDep) -> list[NotificationOut]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .limit(200)
    )
    return [NotificationOut.model_validate(row) for row in session.exec(stmt).all()]


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> NotificationOut:
    notification = session.get(Notification, notification_id)
    if not notification or notification.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    notification.read_at = datetime.now(UTC)
    session.add(notification)
    session.commit()
    session.refresh(notification)
    return NotificationOut.model_validate(notification)


@router.get("/work-items", response_model=list[WorkItemOut])
def list_work_items(session: SessionDep, current_user: CurrentUserDep) -> list[WorkItemOut]:
    return [WorkItemOut.model_validate(item) for item in fetch_work_items(session, current_user.id)]
