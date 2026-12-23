from __future__ import annotations

import os
import uuid
from pathlib import Path

os.environ["RESOLVEFLOW_DATABASE_URL"] = "sqlite:///./data/test_resolveflow.db"
os.environ["RESOLVEFLOW_LLM_PROVIDER"] = "demo"
os.environ["RESOLVEFLOW_EMBEDDING_PROVIDER"] = "demo"
os.environ["RESOLVEFLOW_TAVILY_API_KEY"] = ""
os.environ["RESOLVEFLOW_ENV"] = "test"
Path("data").mkdir(exist_ok=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)


import pytest  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        registered = test_client.post(
            "/auth/register",
            json={"name": "Test User", "email": f"test-{uuid.uuid4().hex}@example.com", "password": "test-password-123"},
        )
        assert registered.status_code == 201, registered.text
        test_client.headers.update({"X-CSRF-Token": registered.json()["csrf_token"]})
        yield test_client
