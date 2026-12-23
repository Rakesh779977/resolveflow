from __future__ import annotations

import sqlite3

_saver = None
_context = None
_connection = None


def get_checkpointer():
    """Return a durable LangGraph checkpointer.

    PostgreSQL deployments use PostgresSaver. SQLite deployments, including the
    automated test database, use SqliteSaver on a file. Neither path stores
    checkpoints in an in-memory dictionary.
    """
    global _saver, _context, _connection
    if _saver is not None:
        return _saver
    from app.config import get_settings

    settings = get_settings()
    if settings.checkpoint_postgres_url and settings.environment != "test":
        from langgraph.checkpoint.postgres import PostgresSaver

        _context = PostgresSaver.from_conn_string(settings.checkpoint_postgres_url)
        _saver = _context.__enter__()
        _saver.setup()
        return _saver

    from langgraph.checkpoint.sqlite import SqliteSaver

    settings.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    _connection = sqlite3.connect(str(settings.checkpoint_path), check_same_thread=False)
    _saver = SqliteSaver(_connection)
    if hasattr(_saver, "setup"):
        _saver.setup()
    return _saver


def reset_checkpointer() -> None:
    global _saver, _context, _connection
    if _context is not None:
        _context.__exit__(None, None, None)
    if _connection is not None:
        _connection.close()
    _saver = None
    _context = None
    _connection = None


def checkpoint_backend_name() -> str:
    from app.config import get_settings

    settings = get_settings()
    if settings.checkpoint_postgres_url and settings.environment != "test":
        return "postgres"
    return "sqlite"
