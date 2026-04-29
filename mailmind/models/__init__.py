"""SQLAlchemy model package."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""


from mailmind.models.action_log import ActionLog  # noqa: E402,F401
from mailmind.models.classification_job import ClassificationJob  # noqa: E402,F401
from mailmind.models.email import (  # noqa: E402,F401
    AIConversation,
    Account,
    Email,
    EmailAIMetadata,
    EmailLabel,
)
from mailmind.models.label import Label  # noqa: E402,F401
from mailmind.models.rule import Rule  # noqa: E402,F401
from mailmind.models.stats import StatsSnapshot  # noqa: E402,F401
