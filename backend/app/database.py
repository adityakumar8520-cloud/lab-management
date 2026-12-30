"""Database connection setup.

This file answers one question: "How does the app talk to the database?"

- `engine`       : the connection to the database.
- `SessionLocal` : a factory that creates a "session" (one conversation with the DB).
- `Base`         : the parent class every table model inherits from.
- `get_db`       : a FastAPI dependency that gives each request its own session
                   and closes it afterwards.

To move to PostgreSQL later, you only change DATABASE_URL, for example:
    postgresql+psycopg://user:password@localhost:5432/labdb
"""

import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Anchor the default SQLite path to backend/lab.db so the same database file
# is used regardless of which directory you start the server from.
BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE_PATH = BACKEND_DIR / "lab.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}")

# SQLite needs this extra option when used with FastAPI; other databases don't.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """All table models inherit from this class."""


def get_db():
    """Give a route its own database session, and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
