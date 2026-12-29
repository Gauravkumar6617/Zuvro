import uuid
from datetime import timedelta

from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..model.UserModel import User

MAX_LOGIN_ATTEMPTS = 5
LOCK_TIME = timedelta(minutes=15)


class UserRepositories:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email))

    def create(self, user: User) -> User | None:
        """Returns None if the email is taken. The unique index decides, so two
        simultaneous signups cannot both succeed."""
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return None
        return user

    def record_failed_login(self, user: User) -> None:
        # Counted in SQL, so parallel guesses cannot overwrite each other's count
        limit_reached = User.attempt_try + 1 >= MAX_LOGIN_ATTEMPTS
        self.db.execute(
            update(User)
            .where(User.id == user.id)
            .values(
                attempt_try=case((limit_reached, 0), else_=User.attempt_try + 1),
                locked_until=case(
                    (limit_reached, func.now() + LOCK_TIME), else_=User.locked_until
                ),
            )
            .execution_options(synchronize_session=False)
        )
        self.db.commit()

    def reset_failed_logins(self, user: User) -> None:
        user.attempt_try = 0
        self.db.commit()

    def set_role(self, user: User, role: str) -> None:
        user.role = role
        self.db.commit()
