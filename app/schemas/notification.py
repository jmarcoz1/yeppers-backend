import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.core.enums import NotificationType
from app.schemas.base import ORMModel


class NotificationOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    data: dict[str, Any] | None
    read_at: datetime | None
    created_at: datetime
