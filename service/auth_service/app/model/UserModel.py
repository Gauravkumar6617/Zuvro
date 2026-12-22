from sqlalchemy import Boolean, CheckConstraint, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from ..core.database import Base
from .TimestampMixin import TimeMixin
import uuid
class User(TimeMixin,Base):
    __tablename__ = "users"


    __table_args__=(
        CheckConstraint(
        "age >=0 AND age < 150" , name="Check_age_constraint"
    ),
    CheckConstraint(
        "char_lenght(name) >=0",name="Check_name_constarint"
    )
    )

    id:Mapped[uuid.UUID]=mapped_column(
        uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,     
    )

    name:Mapped[str]=mapped_column(String(100),nullable=False)
    email:Mapped[str]=mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True
    )

    age:Mapped[int | None]=mapped_column(
        nullable=True,

    )
    is_active:Mapped[bool]=mapped_column(
        Boolean,
        server_default=True,
        nullable=False
    )

    def __repr__(self) -> str:
        # Helps immensely when debugging logs
        return f"<User(id={self.id}, email={self.email!r})>"