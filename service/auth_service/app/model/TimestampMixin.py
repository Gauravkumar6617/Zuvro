from datetime import datetime
from sqlalchemy import DateTime,func
from sqlalchmey import Mapped,mapped_column


class TimeMixin:
    created_at:Mapped[DateTime]=mapped_column(
        DateTime(Timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at:Mapped[DateTime]=mapped_column(
        DateTime(Timezone=True),
        server_default=func.now(),
        onUpdate=func.now(),
        nullable=False
    )