from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.checkpointer import initialize_checkpointer, reset_checkpointer
from app.agents.workflow import reset_compiled_graph
from app.api import router
from app.auth import router as auth_router
from app.config import get_settings
from app.database import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    await initialize_checkpointer()
    try:
        yield
    finally:
        reset_compiled_graph()
        await reset_checkpointer()


app = FastAPI(
    title="ResolveFlow API",
    description="Multi-agent case investigation and resolution assistant.",
    version="0.2.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)
app.include_router(router)
app.include_router(auth_router)


@app.get("/")
def root():
    return {"name": "ResolveFlow", "status": "running", "docs": "/docs"}
