from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket


class EndpointRealtimeManager:
    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, dict[uuid.UUID, WebSocket]] = defaultdict(dict)
        self._lock = asyncio.Lock()

    async def connect(self, endpoint_id: uuid.UUID, user_id: uuid.UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[endpoint_id][user_id] = websocket

    async def disconnect(self, endpoint_id: uuid.UUID, user_id: uuid.UUID) -> None:
        async with self._lock:
            room = self._connections.get(endpoint_id)
            if not room:
                return
            room.pop(user_id, None)
            if not room:
                self._connections.pop(endpoint_id, None)

    async def broadcast(self, endpoint_id: uuid.UUID, payload: dict[str, Any]) -> None:
        room = self._connections.get(endpoint_id, {})
        stale_users: list[uuid.UUID] = []
        for user_id, websocket in room.items():
            try:
                await websocket.send_json(payload)
            except Exception:
                stale_users.append(user_id)

        for user_id in stale_users:
            await self.disconnect(endpoint_id, user_id)

    async def publish_presence(
        self,
        endpoint_id: uuid.UUID,
        user_id: uuid.UUID,
        email: str,
        editing_field: str | None,
    ) -> None:
        await self.broadcast(
            endpoint_id,
            {
                "type": "presence",
                "payload": {
                    "endpoint_id": str(endpoint_id),
                    "user_id": str(user_id),
                    "email": email,
                    "editing_field": editing_field,
                    "last_seen": datetime.now(UTC).isoformat(),
                },
            },
        )


realtime_manager = EndpointRealtimeManager()
