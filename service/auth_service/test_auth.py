"""Runs against a throwaway local Postgres, never the database in .env:

docker run -d --rm --name auth-test-db -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:17-alpine
uv run --no-project --with-requirements requirements.txt --with httpx --with pytest pytest test_auth.py
"""

import base64
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def new_pem() -> bytes:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


# Set before importing the app. These win over .env, so the real database is not used.
os.environ["DATABASE_URL"] = (
    "postgresql+psycopg2://postgres:test@127.0.0.1:55432/postgres"
)
os.environ["JWT_PRIVATE_KEY"] = base64.b64encode(new_pem()).decode()
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, update  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.core.security import PRIVATE_KEY  # noqa: E402
from app.main import app  # noqa: E402
from app.model.RefreshSessionModel import RefreshSession  # noqa: E402
from app.model.UserModel import User  # noqa: E402

client = TestClient(app)
PASSWORD = "correct horse"


def signup(**extra):
    email = f"{uuid.uuid4().hex}@example.com"
    body = {"name": "Asha", "email": email, "password": PASSWORD, "age": 30, **extra}
    return client.post("/signup", json=body)


def login(email, password=PASSWORD):
    return client.post("/login", json={"email": email, "password": password})


def refresh(token):
    return client.post("/refresh", json={"refresh_token": token})


def me(token):
    return client.get("/me", headers={"Authorization": f"Bearer {token}"})


def change_user(user_id, **values):
    with SessionLocal() as db:
        db.execute(update(User).where(User.id == uuid.UUID(user_id)).values(**values))
        db.commit()


def test_signup():
    created = signup(role="admin")
    assert created.status_code == 201
    assert created.json()["role"] == "passenger"  # nobody can sign up as admin
    assert "password" not in created.text

    email = created.json()["email"]
    assert signup(email=email.upper()).status_code == 409
    assert signup(name="   ").status_code == 422
    assert signup(password="short").status_code == 422


def test_simultaneous_signups_create_one_account():
    email = f"{uuid.uuid4().hex}@example.com"
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda _: signup(email=email).status_code, range(5)))
    assert sorted(codes) == [201, 409, 409, 409, 409]


def test_access_token():
    user = signup().json()
    assert login("nobody@example.com").status_code == 401
    token = login(user["email"].upper()).json()["access_token"]
    assert me(token).json() == user
    assert client.get("/me").status_code == 401

    now = datetime.now(timezone.utc)
    claims = {"sub": user["id"], "role": "admin", "exp": now + timedelta(hours=1)}
    expired = {**claims, "exp": now - timedelta(seconds=1)}
    other_key = serialization.load_pem_private_key(new_pem(), None)
    header, payload, signature = token.split(".")
    forged_payload = jwt.encode(claims, other_key, "RS256").split(".")[1]

    assert me(jwt.encode(expired, PRIVATE_KEY, "RS256")).status_code == 401
    assert me(jwt.encode(claims, other_key, "RS256")).status_code == 401
    assert me(jwt.encode(claims, None, "none")).status_code == 401
    assert me(f"{header}.{forged_payload}.{signature}").status_code == 401

    change_user(user["id"], is_active=False)
    assert me(token).status_code == 401
    assert login(user["email"]).status_code == 403


def test_refresh_rotates_and_reuse_ends_the_session():
    email = signup().json()["email"]
    first = login(email).json()["refresh_token"]
    other_device = login(email).json()["refresh_token"]

    second = refresh(first)
    assert second.status_code == 200
    assert me(second.json()["access_token"]).status_code == 200

    assert refresh(first).status_code == 401  # already used
    assert refresh(second.json()["refresh_token"]).status_code == 401  # session ended
    assert refresh(other_device).status_code == 200  # other logins are unaffected
    assert refresh("garbage").status_code == 401


def test_logout_and_expiry():
    email = signup().json()["email"]
    token = login(email).json()["refresh_token"]
    assert client.post("/logout", json={"refresh_token": token}).status_code == 204
    assert refresh(token).status_code == 401

    token = login(email).json()["refresh_token"]
    with SessionLocal() as db:
        db.execute(
            update(RefreshSession)
            .where(RefreshSession.id == uuid.UUID(token.split(".")[0]))
            .values(expires_at=func.now() - timedelta(seconds=1))
        )
        db.commit()
    assert refresh(token).status_code == 401


def test_lockout():
    user = signup().json()
    for _ in range(4):
        assert login(user["email"], "wrong password").status_code == 401
    assert login(user["email"]).status_code == 200  # success clears the count
    for _ in range(5):
        assert login(user["email"], "wrong password").status_code == 401
    assert login(user["email"]).status_code == 429  # even with the right password

    change_user(user["id"], locked_until=func.now() - timedelta(seconds=1))
    assert login(user["email"]).status_code == 200


def test_only_admin_changes_roles():
    admin, target = signup().json(), signup().json()
    headers = {
        "Authorization": f"Bearer {login(admin['email']).json()['access_token']}"
    }

    def set_role(user_id, role):
        return client.patch(
            f"/users/{user_id}/role", json={"role": role}, headers=headers
        )

    assert set_role(admin["id"], "admin").status_code == 403
    change_user(admin["id"], role="admin")
    assert set_role(target["id"], "operator").json()["role"] == "operator"
    assert set_role(target["id"], "king").status_code == 422
    assert set_role(uuid.uuid4(), "operator").status_code == 404

    token = login(target["email"]).json()["access_token"]
    assert jwt.decode(token, options={"verify_signature": False})["role"] == "operator"
