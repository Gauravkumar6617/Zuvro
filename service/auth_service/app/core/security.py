import uuid
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from ..model.UserModel import User
from ..repositories.userRepositories import UserRepositories
from .config import settings
from .database import get_db

# RS256: only auth holds the private key. Other services get the public key,
# so they can check tokens but never create them.
ALGORITHM = "RS256"
PRIVATE_KEY = load_pem_private_key(settings.JWT_PRIVATE_KEY, password=None)
PUBLIC_KEY = PRIVATE_KEY.public_key()

password_hash = PasswordHash.recommended()
# Checked when the email is unknown, so both cases take the same time
DUMMY_HASH = password_hash.hash("no such user")

bearer = HTTPBearer()


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(claims, PRIVATE_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        claims = jwt.decode(
            credentials.credentials,
            PUBLIC_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:
        raise unauthorized
    user = UserRepositories(db).get(uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user
