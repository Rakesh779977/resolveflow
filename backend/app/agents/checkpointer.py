from __future__ import annotations

from typing import Any

_saver: Any = None
_context: Any = None


async def initialize_checkpointer() -> None:
    """Open an async, durable LangGraph checkpointer for the application lifespan."""
    global _saver, _context
    if _saver is not None:
        return

    from app.config import get_settings

    settings = get_settings()
    if settings.checkpoint_postgres_url and settings.environment != "test":
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        _context = AsyncPostgresSaver.from_conn_string(settings.checkpoint_postgres_url)
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        settings.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        _context = AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_path))

    _saver = await _context.__aenter__()
    await _saver.setup()


def get_checkpointer():
    if _saver is None:
        raise RuntimeError("LangGraph checkpointer has not been initialized. Call initialize_checkpointer() during application startup.")
    return _saver


async def reset_checkpointer() -> None:
    global _saver, _context
    if _context is not None:
        await _context.__aexit__(None, None, None)
    _saver = None
    _context = None


def checkpoint_backend_name() -> str:
    from app.config import get_settings

    settings = get_settings()
    if settings.checkpoint_postgres_url and settings.environment != "test":
        return "postgres"
    return "sqlite"
