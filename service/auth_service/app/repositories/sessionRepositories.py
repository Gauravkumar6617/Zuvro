import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..model.RefreshSessionModel import RefreshSession


def _hash(secret: str) -> str:
    # Plain SHA-256 is enough: the secret is 256 random bits, not a guessable password
    return hashlib.sha256(secret.encode()).hexdigest()


def _split(token: str) -> tuple[uuid.UUID, str] | None:
    session_id, _, secret = token.partition(".")
    try:
        return uuid.UUID(session_id), secret
    except ValueError:
        return None


class SessionRepositories:
    """A refresh token is "<session id>.<secret>". Each use replaces the secret."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: uuid.UUID) -> str:
        # ponytail: expired rows go when their owner next logs in; add a cleanup job
        # if abandoned accounts pile up
        self.db.execute(
            delete(RefreshSession).where(
                RefreshSession.user_id == user_id,
                RefreshSession.expires_at < func.now(),
            )
        )
        secret = secrets.token_urlsafe(32)
        session = RefreshSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=_hash(secret),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
        self.db.add(session)
        self.db.commit()
        return f"{session.id}.{secret}"

    def rotate(self, token: str) -> tuple[uuid.UUID, str] | None:
        """Swaps a refresh token for a new one. Returns (user id, new token)."""
        parts = _split(token)
        if parts is None:
            return None
        session_id, secret = parts
        # The row lock makes simultaneous refreshes of one session take turns
        session = self.db.scalar(
            select(RefreshSession)
            .where(
                RefreshSession.id == session_id,
                RefreshSession.expires_at > func.now(),
            )
            .with_for_update()
        )
        if session is None:
            return None
        if not hmac.compare_digest(session.token_hash, _hash(secret)):
            # A used token came back, so someone copied it. We cannot tell the thief
            # from the owner, so end the session and make them log in again.
            self.db.delete(session)
            self.db.commit()
            return None
        new_secret = secrets.token_urlsafe(32)
        session.token_hash = _hash(new_secret)
        self.db.commit()
        return session.user_id, f"{session.id}.{new_secret}"

    def revoke(self, token: str) -> None:
        parts = _split(token)
        if parts:
            self.db.execute(delete(RefreshSession).where(RefreshSession.id == parts[0]))
            self.db.commit()
