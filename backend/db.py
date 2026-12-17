from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

# Anchored to this file so the DB is the same no matter where uvicorn is started from.
DB_PATH = Path(__file__).parent / "leakhunt.db"

# check_same_thread=False: FastAPI serves requests from a thread pool.
# Named db_engine, not engine, so it never shadows the `engine` package (rules, chain, fingerprint).
db_engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})


def create_db() -> None:
    """Create all tables (no-op for tables that already exist)."""
    SQLModel.metadata.create_all(db_engine)


def get_session():
    """FastAPI dependency yielding one Session per request."""
    with Session(db_engine) as session:
        yield session
