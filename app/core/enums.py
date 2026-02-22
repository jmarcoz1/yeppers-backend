from enum import Enum


class ProjectRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class EndpointStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class CompletionState(str, Enum):
    DONE = "done"
    STALE = "stale"


class NotificationType(str, Enum):
    ASSIGNMENT = "assignment"
    REVISIT_REQUIRED = "revisit_required"
    REVIEW_REQUIRED = "review_required"
    REVIEW_RESOLVED = "review_resolved"
    INVITE = "invite"
    CONTRACT_FAILED = "contract_failed"


class DtoFormat(str, Enum):
    JSON = "json"
    YAML = "yaml"
