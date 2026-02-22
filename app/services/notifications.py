import uuid
from typing import Any

from sqlmodel import Session

from app.core.enums import NotificationType
from app.models.entities import Notification


def create_notification(
    session: Session,
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    title: str,
    body: str,
    data: dict[str, Any] | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        type=notification_type,
        title=title,
        body=body,
        data=data,
    )
    session.add(notification)
    return notification


def create_many_notifications(
    session: Session,
    *,
    user_ids: list[uuid.UUID],
    notification_type: NotificationType,
    title: str,
    body: str,
    data: dict[str, Any] | None = None,
) -> list[Notification]:
    result = []
    for user_id in user_ids:
        result.append(
            create_notification(
                session,
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                body=body,
                data=data,
            )
        )
    return result
