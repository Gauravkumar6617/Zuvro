import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .TimestampMixin import TimeMixin


class User(TimeMixin, Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint("age >= 0 AND age < 150", name="Check_age_constraint"),
        CheckConstraint("char_length(name) > 0", name="Check_name_constraint"),
        CheckConstraint(
            "role IN ('passenger', 'operator', 'admin')", name="Check_role_constraint"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)

    # 254 is the longest valid email address
    email: Mapped[str] = mapped_column(
        String(254),
        unique=True,
        nullable=False,
        index=True,
    )

    age: Mapped[int | None] = mapped_column(nullable=True)

    role: Mapped[str] = mapped_column(
        String(20),
        server_default="passenger",
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default=text("true"),
        nullable=False,
    )

    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    # Wrong passwords in a row. Reaching the limit sets locked_until.
    attempt_try: Mapped[int] = mapped_column(server_default=text("0"), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def __repr__(self) -> str:
        # Helps immensely when debugging logs
        return f"<User(id={self.id}, email={self.email!r})>"
