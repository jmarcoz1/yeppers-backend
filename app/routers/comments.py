import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.deps import CurrentUserDep, SessionDep
from app.core.enums import NotificationType
from app.models.entities import Comment, Endpoint, Microservice
from app.schemas.comment import CommentCreate, CommentOut, CommentReply
from app.services.notifications import create_notification
from app.services.permissions import require_project_role

router = APIRouter(tags=["comments"])


def _get_endpoint_and_microservice(session: SessionDep, endpoint_id: uuid.UUID, user_id: uuid.UUID) -> tuple[Endpoint, Microservice]:
    endpoint = session.get(Endpoint, endpoint_id)
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint not found")

    microservice = session.get(Microservice, endpoint.microservice_id)
    if not microservice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Microservice not found")

    require_project_role(session, microservice.project_id, user_id)
    return endpoint, microservice


def _normalize_comment_location(payload: CommentCreate) -> tuple[str, int | None, int | None, str | None]:
    target = payload.target
    line_start = payload.line_start
    line_end = payload.line_end
    dto_format = payload.dto_format.value if payload.dto_format is not None else None

    has_line_location = line_start is not None or line_end is not None
    if has_line_location:
        if line_start is None:
            line_start = line_end
        if line_end is None:
            line_end = line_start

        if line_start is None or line_end is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Line range is required for DTO comments")
        if line_start < 1 or line_end < 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Line numbers must be positive")
        if line_end < line_start:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="line_end must be greater than or equal to line_start")
        if dto_format is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="dto_format is required for line comments")

        target = "dto"

    return target, line_start, line_end, dto_format


@router.get("/endpoints/{endpoint_id}/comments", response_model=list[CommentOut])
def list_comments(endpoint_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> list[CommentOut]:
    _get_endpoint_and_microservice(session, endpoint_id, current_user.id)
    stmt = select(Comment).where(Comment.endpoint_id == endpoint_id).order_by(Comment.created_at.asc())
    return [CommentOut.model_validate(row) for row in session.exec(stmt).all()]


@router.post("/endpoints/{endpoint_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def create_comment(
    endpoint_id: uuid.UUID,
    payload: CommentCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommentOut:
    endpoint, _ = _get_endpoint_and_microservice(session, endpoint_id, current_user.id)
    target, line_start, line_end, dto_format = _normalize_comment_location(payload)

    comment = Comment(
        endpoint_id=endpoint.id,
        user_id=current_user.id,
        body=payload.body,
        requires_review=payload.requires_review,
        target=target,
        line_start=line_start,
        line_end=line_end,
        dto_format=dto_format,
    )
    session.add(comment)

    if payload.requires_review and endpoint.assignee_id and endpoint.assignee_id != current_user.id:
        create_notification(
            session,
            user_id=endpoint.assignee_id,
            notification_type=NotificationType.REVIEW_REQUIRED,
            title="Review requested",
            body=f"New review comment on {endpoint.method} {endpoint.path}",
            data={"endpoint_id": str(endpoint.id), "comment_id": str(comment.id)},
        )

    session.commit()
    session.refresh(comment)
    return CommentOut.model_validate(comment)


@router.post("/comments/{comment_id}/reply", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def reply_comment(
    comment_id: uuid.UUID,
    payload: CommentReply,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommentOut:
    parent = session.get(Comment, comment_id)
    if not parent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")

    endpoint, _ = _get_endpoint_and_microservice(session, parent.endpoint_id, current_user.id)

    comment = Comment(
        endpoint_id=endpoint.id,
        user_id=current_user.id,
        parent_comment_id=parent.id,
        body=payload.body,
        requires_review=payload.requires_review,
        target=parent.target,
        line_start=parent.line_start,
        line_end=parent.line_end,
        dto_format=parent.dto_format,
    )
    session.add(comment)

    if parent.user_id != current_user.id:
        create_notification(
            session,
            user_id=parent.user_id,
            notification_type=NotificationType.REVIEW_REQUIRED,
            title="New reply on comment",
            body=f"Reply on {endpoint.method} {endpoint.path}",
            data={"endpoint_id": str(endpoint.id), "comment_id": str(comment.id)},
        )

    session.commit()
    session.refresh(comment)
    return CommentOut.model_validate(comment)


@router.post("/comments/{comment_id}/resolve", response_model=CommentOut)
def resolve_comment(comment_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep) -> CommentOut:
    comment = session.get(Comment, comment_id)
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")

    endpoint, _ = _get_endpoint_and_microservice(session, comment.endpoint_id, current_user.id)

    comment.resolved_at = datetime.now(UTC)
    comment.resolved_by_id = current_user.id
    session.add(comment)

    if comment.user_id != current_user.id:
        create_notification(
            session,
            user_id=comment.user_id,
            notification_type=NotificationType.REVIEW_RESOLVED,
            title="Comment resolved",
            body=f"Your comment on {endpoint.method} {endpoint.path} was resolved",
            data={"endpoint_id": str(endpoint.id), "comment_id": str(comment.id)},
        )

    session.commit()
    session.refresh(comment)
    return CommentOut.model_validate(comment)
