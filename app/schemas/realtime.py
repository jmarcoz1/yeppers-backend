import uuid
from datetime import datetime

from pydantic import BaseModel


class PresenceEvent(BaseModel):
    endpoint_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    editing_field: str | None = None
    last_seen: datetime


class RealtimeEvent(BaseModel):
    type: str
    payload: dict
