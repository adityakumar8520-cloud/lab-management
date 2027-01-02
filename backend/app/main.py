"""The entry point of the backend.

Run it with:   uvicorn app.main:app --reload
Then open:     http://localhost:8000/docs   (automatic interactive API docs)
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (importing registers the tables with SQLAlchemy)
from .database import Base, SessionLocal, engine
from .db_migrations import ensure_schema_columns
from .routers import (
    auth,
    dashboard,
    doctors,
    orders,
    patients,
    public_reports,
    results,
    samples,
    settings,
    staff,
    tests,
)
from .seed import ensure_stage1_bootstrap


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create missing tables, safely add missing columns, and bootstrap staff/settings/doctors.
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    with SessionLocal() as db:
        ensure_stage1_bootstrap(db)
    yield


app = FastAPI(title="LabPulse LIMS API", version="0.2.0", lifespan=lifespan)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(patients.router)
app.include_router(doctors.router)
app.include_router(tests.router)
app.include_router(orders.router)
app.include_router(samples.router)
app.include_router(results.router)
app.include_router(public_reports.router)
app.include_router(public_reports.uploads_router)
app.include_router(staff.router)
app.include_router(settings.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
