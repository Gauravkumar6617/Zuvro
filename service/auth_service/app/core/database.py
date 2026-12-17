import os
from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(
    DATABASE_URL,
    pool_size=3,            # Small warm pool per worker (~3–5 is usually enough)
    max_overflow=5,         # Burst cap during spikes (max 8 sockets/worker)
    pool_timeout=30,        # Seconds to wait for a pool slot before raising TimeoutError
    pool_recycle=300,       # Recycle connections every 5 min to beat stale NAT/idle drops
    pool_pre_ping=True,     # Quick health ping before checkout to catch closed sockets
    connect_args={
        "connect_timeout": 10,  # Fail fast if network/Supabase is unreachable
    },
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)

# Pin every model to the auth_service schema explicitly (safe for Transaction mode)
class Base(DeclarativeBase):
    metadata = MetaData(schema="auth_service")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        # Rolls back any open read transaction and returns the socket to QueuePool
        # so Supavisor immediately releases the Postgres backend slot
        db.close()