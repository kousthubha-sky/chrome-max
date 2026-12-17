import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")  # backend/.env is git-ignored. Variables already set in the environment win.

# Anchored to this file so the SQLite DB is the same no matter where uvicorn is started from.
DB_PATH = BASE_DIR / "leakhunt.db"


def database_url(raw: str | None = None) -> str:
    """The database to use: DATABASE_URL if set (for example a Neon connection string), else local SQLite.

    Neon and most hosts hand out `postgresql://...`, which SQLAlchemy would send to the old psycopg2
    driver. We ship psycopg 3, so those prefixes are rewritten to `postgresql+psycopg://`.
    """
    url = (os.environ.get("DATABASE_URL", "") if raw is None else raw).strip()
    if not url:
        return f"sqlite:///{DB_PATH}"
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        # check_same_thread=False: FastAPI serves requests from a thread pool.
        return create_engine(url, connect_args={"check_same_thread": False})
    # pool_pre_ping: Neon scales to zero and drops idle connections, so test a pooled
    # connection before using it instead of failing the first request after a quiet spell.
    return create_engine(url, pool_pre_ping=True)


# Named db_engine, not engine, so it never shadows the `engine` package (rules, chain, fingerprint).
db_engine = make_engine(database_url())


def create_db() -> None:
    """Create all tables (no-op for tables that already exist)."""
    SQLModel.metadata.create_all(db_engine)


def get_session():
    """FastAPI dependency yielding one Session per request."""
    with Session(db_engine) as session:
        yield session
