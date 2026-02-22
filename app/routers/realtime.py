import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.database import engine
from app.models.entities import Endpoint, EndpointPresence, Microservice, ProjectMember, User
from app.realtime.manager import realtime_manager

router = APIRouter(tags=["realtime"])


def _authenticate_websocket(token: str) -> uuid.UUID | None:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None

    if payload.get("type") != "access":
        return None

    try:
        return uuid.UUID(payload.get("sub"))
    except Exception:
        return None


def _user_has_endpoint_access(session: Session, user_id: uuid.UUID, endpoint_id: uuid.UUID) -> tuple[User, Endpoint] | None:
    user = session.get(User, user_id)
    endpoint = session.get(Endpoint, endpoint_id)
    if not user or not endpoint:
        return None

    microservice = session.get(Microservice, endpoint.microservice_id)
    if not microservice:
        return None

    member = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == microservice.project_id,
            ProjectMember.user_id == user_id,
        )
    ).first()
    if not member:
        return None

    return user, endpoint


@router.websocket("/ws/endpoints/{endpoint_id}")
async def endpoint_realtime(
    websocket: WebSocket,
    endpoint_id: uuid.UUID,
    token: str = Query(...),
) -> None:
    user_id = _authenticate_websocket(token)
    if user_id is None:
        await websocket.close(code=4401)
        return

    with Session(engine) as session:
        access = _user_has_endpoint_access(session, user_id, endpoint_id)
        if access is None:
            await websocket.close(code=4403)
            return
        user, _ = access

        presence = session.exec(
            select(EndpointPresence).where(
                EndpointPresence.endpoint_id == endpoint_id,
                EndpointPresence.user_id == user_id,
            )
        ).first()
        if presence is None:
            presence = EndpointPresence(endpoint_id=endpoint_id, user_id=user_id)
        presence.last_seen = datetime.now(UTC)
        session.add(presence)
        session.commit()

    await realtime_manager.connect(endpoint_id, user_id, websocket)
    await realtime_manager.publish_presence(endpoint_id, user_id, user.email, None)

    try:
        while True:
            message = await websocket.receive_json()
            message_type = message.get("type", "presence")
            editing_field = message.get("editing_field")

            with Session(engine) as session:
                presence = session.exec(
                    select(EndpointPresence).where(
                        EndpointPresence.endpoint_id == endpoint_id,
                        EndpointPresence.user_id == user_id,
                    )
                ).first()
                if presence:
                    presence.last_seen = datetime.now(UTC)
                    presence.editing_field = editing_field
                    session.add(presence)
                    session.commit()

            if message_type == "edit":
                await realtime_manager.broadcast(
                    endpoint_id,
                    {
                        "type": "edit",
                        "payload": {
                            "endpoint_id": str(endpoint_id),
                            "user_id": str(user_id),
                            "email": user.email,
                            "editing_field": editing_field,
                            "data": message.get("data", {}),
                            "timestamp": datetime.now(UTC).isoformat(),
                        },
                    },
                )
            else:
                await realtime_manager.publish_presence(endpoint_id, user_id, user.email, editing_field)
    except WebSocketDisconnect:
        pass
    finally:
        with Session(engine) as session:
            presence = session.exec(
                select(EndpointPresence).where(
                    EndpointPresence.endpoint_id == endpoint_id,
                    EndpointPresence.user_id == user_id,
                )
            ).first()
            if presence:
                session.delete(presence)
                session.commit()
        await realtime_manager.disconnect(endpoint_id, user_id)
        await realtime_manager.broadcast(
            endpoint_id,
            {
                "type": "presence:leave",
                "payload": {
                    "endpoint_id": str(endpoint_id),
                    "user_id": str(user_id),
                },
            },
        )
