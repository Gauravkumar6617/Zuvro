import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import (
    DUMMY_HASH,
    create_access_token,
    get_current_user,
    password_hash,
    require_admin,
)
from ..model.UserModel import User
from ..repositories.sessionRepositories import SessionRepositories
from ..repositories.userRepositories import UserRepositories
from ..schema.userSchema import (
    RefreshRequest,
    RoleUpdate,
    TokenPair,
    UserLogin,
    UserRegister,
    UserResponse,
)

router = APIRouter()


@router.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def signup(body: UserRegister, db: Session = Depends(get_db)):
    user = UserRepositories(db).create(
        User(
            name=body.name,
            email=body.email,
            age=body.age,
            hashed_password=password_hash.hash(body.password),
        )
    )
    if user is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    return user


@router.post("/login", response_model=TokenPair)
def login(body: UserLogin, db: Session = Depends(get_db)):
    users = UserRepositories(db)
    user = users.get_by_email(body.email)

    if user and user.locked_until and user.locked_until > datetime.now(timezone.utc):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed logins. Try again later",
        )

    password_ok = password_hash.verify(
        body.password, user.hashed_password if user else DUMMY_HASH
    )
    if user is None or not password_ok:
        if user:
            users.record_failed_login(user)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")

    users.reset_failed_logins(user)
    return TokenPair(
        access_token=create_access_token(user),
        refresh_token=SessionRepositories(db).create(user.id),
    )


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    rotated = SessionRepositories(db).rotate(body.refresh_token)
    user = UserRepositories(db).get(rotated[0]) if rotated else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return TokenPair(access_token=create_access_token(user), refresh_token=rotated[1])


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshRequest, db: Session = Depends(get_db)):
    SessionRepositories(db).revoke(body.refresh_token)


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch(
    "/users/{user_id}/role",
    response_model=UserResponse,
    dependencies=[Depends(require_admin)],
)
def change_role(user_id: uuid.UUID, body: RoleUpdate, db: Session = Depends(get_db)):
    users = UserRepositories(db)
    user = users.get(user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    users.set_role(user, body.role)
    return user
