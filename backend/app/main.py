"""The entry point of the backend.

Run it with:   uvicorn app.main:app --reload
Then open:     http://localhost:8000/docs   (automatic interactive API docs)
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import models  # noqa: F401  (importing registers the tables with SQLAlchemy)
from .database import Base, engine
from .routers import dashboard


@asynccontextmanager
async def lifespan(app: FastAPI):
    # On startup, create any tables that don't exist yet.
    # (Later you can replace this with Alembic migrations, which is the
    # standard way to evolve a database and to move to PostgreSQL.)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Lab Management API", version="0.1.0", lifespan=lifespan)

app.include_router(dashboard.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
