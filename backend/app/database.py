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

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# SQLite stores everything in a single file (lab.db) next to where you run the server.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./lab.db")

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
